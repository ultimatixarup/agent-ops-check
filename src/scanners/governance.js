"use strict";
const { loadRules, re, allMatches, code, finding, lineOf } = require("../util");

// The loop's body: Python = the following lines indented deeper than the while line;
// brace languages = the text between the first "{" after the loop head and its matching "}".
function loopBody(c, idx) {
  const ls = c.lastIndexOf("\n", idx) + 1;
  const head = c.slice(ls, c.indexOf("\n", idx) < 0 ? c.length : c.indexOf("\n", idx));
  if (/while\s+True\s*:/.test(head)) {
    const ind = head.match(/^\s*/)[0].length; const out = [];
    for (const ln of c.slice(ls).split("\n").slice(1)) {
      if (!ln.trim()) { out.push(ln); continue; }
      if (ln.match(/^\s*/)[0].length <= ind) break;
      out.push(ln);
    }
    return out.join("\n");
  }
  const open = c.indexOf("{", idx); if (open < 0) return c.slice(idx, idx + 1500);
  let d = 0;
  for (let i = open; i < c.length && i < open + 20000; i++) { if (c[i] === "{") d++; else if (c[i] === "}" && --d === 0) return c.slice(open, i + 1); }
  return c.slice(open, open + 1500);
}

function scan(files, opts) {
  const R = loadRules("governance", opts && opts.rulesDir);
  const findings = [];
  const inv = { providers: {}, frameworks: {}, models: {} };
  const perAgent = {};
  for (const f of files) {
    const c = code(f.text);
    const a = (perAgent[f.agent] = perAgent[f.agent] || { text: "", files: [], llmCalls: [] });
    a.text += "\n" + c; a.files.push(f);
    for (const [k, src] of Object.entries(R.providers)) if (re(src).test(c)) (inv.providers[k] = inv.providers[k] || new Set()).add(f.display);
    for (const [k, src] of Object.entries(R.frameworks)) if (/\.(js|mjs|cjs|ts|tsx|py|ipynb|json|toml)$/i.test(f.rel) && re(src).test(c)) (inv.frameworks[k] = inv.frameworks[k] || new Set()).add(f.display);
    for (const x of allMatches(c, R.model_ref)) {
      const name = x.match;
      (inv.models[name] = inv.models[name] || []).push(f.display + ":" + x.line);
    }
    for (const x of allMatches(c, R.llm_call)) a.llmCalls.push({ file: f.display, line: x.line });
    for (const x of allMatches(c, R.loop_risk)) {
      const after = c.slice(x.index, x.index + 1500);
      // Only an AGENT loop burns tokens: its body must call a model or a tool. Pagination, stream and
      // input-prompt loops are not flagged.
      const body = loopBody(c, x.index);
      if (!re(R.llm_call).test(body) && !re(R.tool_invoke).test(body)) continue;
      if (!re(R.recursion_cap).test(after) && !/\bbreak\b/.test(after.slice(0, 600)))
        findings.push(finding({ rule: "governance.unbounded_loop", severity: "high", file: f.display, line: x.line, message: "Infinite loop with no step cap or break nearby. A stuck agent here burns tokens until someone notices." }));
    }
  }
  for (const [name, where] of Object.entries(inv.models)) {
    const [file, line] = where[0].split(/:(?=\d+$)/);
    if (!re(R.pinned_model).test(name)) findings.push(finding({ rule: "governance.unpinned_model", severity: "low", file, line: +line, message: "Model '" + name + "' is not pinned to a dated version, so behavior and price can change under you.", evidence: name }));
    if (re(R.expensive_model).test(name)) findings.push(finding({ rule: "governance.expensive_model", severity: "low", file, line: +line, message: "Premium model '" + name + "'. Check it isn't used for simple routing or classification calls.", evidence: name }));
  }
  const all = Object.values(perAgent).map((a) => a.text).join("\n");
  const docs = files.filter((f) => /readme|owners|codeowners|agent\.md|\.md$/i.test(f.rel)).map((f) => f.text).join("\n");
  for (const [agent, a] of Object.entries(perAgent)) {
    const where = a.llmCalls[0] || { file: a.files[0].display, line: 1 };
    const usesLLM = a.llmCalls.length > 0 || Object.values(R.providers).some((s) => re(s).test(a.text));
    if (!usesLLM) continue;
    const miss = (rule, sev, pat, msg) => { if (!re(pat).test(a.text)) findings.push(finding({ rule, severity: sev, file: where.file, line: where.line, message: "[" + agent + "] " + msg })); };
    miss("governance.no_max_tokens", "medium", R.max_tokens, "No max_tokens / output cap set on model calls.");
    miss("governance.no_timeout", "medium", R.timeout, "No timeout on model or tool calls.");
    miss("governance.no_retry_cap", "low", R.retry_cap, "No explicit retry limit or backoff.");
    miss("governance.no_recursion_cap", "medium", R.recursion_cap, "No step / iteration / recursion cap for the agent loop.");
    miss("governance.no_budget", "medium", R.budget, "No budget, spend cap or usage alert referenced. Set one in the provider console and note it here.");
    miss("governance.no_tracing", "medium", R.tracing, "No tracing (OpenTelemetry, LangSmith, Langfuse or similar). You can't see what the agent did or what it cost.");
  }
  if (!re(R.owner_doc).test(docs + "\n" + all)) findings.push(finding({ rule: "governance.no_owner", severity: "medium", file: "(project)", line: 0, message: "No owner/maintainer documented. Every agent needs a named person who answers for it." }));
  if (!re(R.review_doc).test(docs)) findings.push(finding({ rule: "governance.no_review_record", severity: "low", file: "(project)", line: 0, message: "No documented review (reviewed-by / review date / changelog)." }));
  scanLlmFallback(files, R, findings);
  const inventory = {
    providers: Object.fromEntries(Object.entries(inv.providers).map(([k, v]) => [k, [...v]])),
    frameworks: Object.fromEntries(Object.entries(inv.frameworks).map(([k, v]) => [k, [...v]])),
    models: inv.models
  };
  return { id: "governance", title: "Governance + cost", findings, inventory };
}

// Test, eval, and CI paths. A generic test run does not count unless it names the fallback.
function evidenceKind(rel) {
  const r = String(rel || "").split(/[/\\]/).join("/");
  if (/(^|\/)\.github\/workflows\/[^/]+\.ya?ml$/i.test(r)) return "ci";
  if (/(^|\/)(evals?|tests?|__tests__|spec)\//i.test(r)) return "eval";
  if (/(^|\/)(test_.+\.(py|js|ts)|.+_test\.(py|go)|.+\.(test|spec)\.(js|jsx|ts|tsx|mjs|cjs))$/i.test(r)) return "eval";
  if (/(^|\/)[^/]*(promptfoo|deepeval|golden)[^/]*\.(jsonl|json|ya?ml|py|js|ts)$/i.test(r)) return "eval";
  return "";
}

// Code and config that select a model. Lockfiles and test/eval/CI files are not the agent's dependency.
function isDependencyFile(rel) {
  const r = String(rel || "").split(/[/\\]/).join("/");
  const base = r.split("/").pop();
  if (/^(package(-lock)?|npm-shrinkwrap|pnpm-lock)\.(json|ya?ml)$/i.test(base)) return false;
  if (evidenceKind(r)) return false;
  if (/\.(py|js|mjs|cjs|ts|tsx|ipynb|json|ya?ml|toml)$/i.test(base) || /\.env\.(example|sample|template)$/i.test(base)) return true;
  return /\.(md|txt)$/i.test(base) && /(prompt|instruction|system)/i.test(base);
}

// True when the model id sits in an assignment (model=, MODEL=, "model":, models: [...]), not in a sentence.
function isConfiguredModel(text, index) {
  const before = text.slice(Math.max(0, index - 200), index);
  const assigned = /(?:^|[{,\n(=]|["'])\s*[\w.-]*models?\s*["']?\s*[:=]\s*(?:\[[^\]]*|\[?\s*["']?)\s*$/i;
  const named = /(?:^|[{,\n(=]|["'])\s*(?:model_id|modelId|model_name|deployment_name|deployment)\s*["']?\s*[:=]\s*(?:\[[^\]]*|\[?\s*["']?)\s*$/i;
  return assigned.test(before) || named.test(before);
}

function familyOf(name, prefixes) {
  const n = String(name).toLowerCase();
  for (const [fam, src] of Object.entries(prefixes || {})) if (new RegExp(src, "i").test(n)) return fam;
  return null;
}

function keyHits(text, src) {
  const r = new RegExp(src, "gi"); const out = []; let m;
  while ((m = r.exec(text))) {
    out.push({ index: m.index, line: lineOf(text, m.index) });
    if (m[0] === "") r.lastIndex++;
    if (out.length > 40) break;
  }
  return out;
}

// The fallback value: the key's line, a bracket/paren list that continues, or an indented YAML block.
function fallbackWindows(text, src) {
  return keyHits(text, src).map((h) => {
    const lines = text.slice(h.index).split("\n");
    let acc = lines[0] || "";
    const depth = (s) => (s.match(/[\[{(]/g) || []).length - (s.match(/[\]})]/g) || []).length;
    let open = depth(lines[0] || "");
    for (let i = 1; i < lines.length && i < 12 && open > 0; i++) { acc += "\n" + lines[i]; open += depth(lines[i]); }
    if (/[:=]\s*$/.test(lines[0] || "")) {
      for (let i = 1; i < lines.length && i < 8; i++) {
        if (!/^\s+\S/.test(lines[i])) break;
        if (!acc.endsWith("\n" + lines[i])) acc += "\n" + lines[i];
      }
    }
    return { index: h.index, end: h.index + acc.length, line: h.line };
  });
}

function inWindow(windows, index) { return windows.some((w) => index >= w.index && index < w.end); }

function listWords(items) {
  const a = [...items].sort();
  if (a.length <= 1) return a.join("");
  return a.slice(0, -1).join(", ") + " and " + a[a.length - 1];
}

const FALLBACK_WHY = "One model can go dark on every router and host at once, and a prompt tuned for one model often scores worse on another.";
const FALLBACK_FIX = "Add a fallback from a different provider family, keep a small golden eval set, and run that set in CI against the fallback model on a schedule.";

function fallbackIsExercised(cross, evidence, R) {
  const names = []; const seen = new Set();
  for (const m of cross) {
    if (!m.name) continue;
    const k = m.name.toLowerCase();
    if (seen.has(k)) continue;
    seen.add(k); names.push(m.name);
  }
  const runner = new RegExp(R.eval_runner, "i");
  const key = new RegExp(R.fallback_key, "i");
  const files = evidence.map((f) => ({ ci: evidenceKind(f.rel) === "ci", text: code(f.text) }));
  const hit = (pred) => files.some((f) => pred(f.text) && (!f.ci || runner.test(f.text)));
  if (names.length && names.every((n) => hit((t) => t.toLowerCase().includes(n.toLowerCase())))) return true;
  if (hit((t) => key.test(t))) return true;
  return false;
}

function scanLlmFallback(files, R, findings) {
  if (!R.model_family_prefix || !R.fallback_key || !R.eval_runner) return;
  const evidence = files.filter((f) => evidenceKind(f.rel));
  const agents = new Map();
  const slot = (name) => {
    if (!agents.has(name)) agents.set(name, { primary: new Set(), hosts: new Set(), fallbackModels: [], anchor: null, keyAt: null });
    return agents.get(name);
  };
  for (const f of files) {
    if (!isDependencyFile(f.rel)) continue;
    const c = code(f.text);
    const wins = fallbackWindows(c, R.fallback_key);
    const a = slot(f.agent);
    for (const w of wins) if (!a.keyAt) a.keyAt = { file: f.display, line: w.line };
    for (const x of allMatches(c, R.model_ref)) {
      const fam = familyOf(x.match, R.model_family_prefix);
      if (!fam) continue;
      if (inWindow(wins, x.index)) a.fallbackModels.push({ name: x.match, family: fam, file: f.display, line: x.line });
      else if (isConfiguredModel(c, x.index)) {
        a.primary.add(fam);
        if (!a.anchor) a.anchor = { file: f.display, line: x.line };
      }
    }
    for (const [fam, pat] of Object.entries(R.provider_family || {})) {
      for (const x of allMatches(c, pat)) {
        if (inWindow(wins, x.index)) a.fallbackModels.push({ name: null, family: fam, file: f.display, line: x.line });
        else {
          a.primary.add(fam);
          if (!a.anchor) a.anchor = { file: f.display, line: x.line };
        }
      }
    }
    if (R.model_host) for (const x of allMatches(c, R.model_host)) {
      if (inWindow(wins, x.index)) continue;
      a.hosts.add(x.match.toLowerCase());
      if (!a.anchor) a.anchor = { file: f.display, line: x.line };
    }
  }
  for (const [agent, a] of agents) {
    let primary = a.primary;
    const familiesInFallback = new Set(a.fallbackModels.map((m) => m.family));
    if (primary.size === 0 && familiesInFallback.size >= 2 && a.fallbackModels.length) {
      primary = new Set([a.fallbackModels[0].family]);
    }
    let cross = a.fallbackModels.filter((m) => !primary.has(m.family));
    if (primary.size === 0 && familiesInFallback.size === 1) {
      familiesInFallback.forEach((fam) => primary.add(fam));
      cross = [];
    }
    const where = (cross.length && (a.keyAt || { file: cross[0].file, line: cross[0].line })) || a.keyAt || a.anchor;
    if (!where) continue;
    if (cross.length) {
      if (fallbackIsExercised(cross, evidence, R)) continue;
      const names = []; const seen = new Set();
      for (const m of cross) if (m.name && !seen.has(m.name.toLowerCase())) { seen.add(m.name.toLowerCase()); names.push(m.name); }
      const lead = names.length > 1
        ? "Fallback models " + names.slice(0, 3).map((n) => "'" + n + "'").join(", ") + " are configured, and no eval, test, or CI step references them."
        : names.length === 1
          ? "Fallback model '" + names[0] + "' is configured, and no eval, test, or CI step references it."
          : "A fallback from the " + listWords(new Set(cross.map((m) => m.family))) + " family is configured, and no eval, test, or CI step references it.";
      findings.push(finding({ rule: "governance.llm_fallback", severity: "medium", file: where.file, line: where.line,
        message: "[" + agent + "] " + lead + " " + FALLBACK_WHY + " Keep a small golden eval set and run it in CI against this fallback model on a schedule.",
        evidence: names[0] || [...new Set(cross.map((m) => m.family))].sort().join(", ") }));
      continue;
    }
    if (primary.size >= 2) continue;
    if (primary.size !== 1 && a.hosts.size === 0) continue;
    const same = a.fallbackModels.find((m) => m.name && primary.has(m.family));
    let lead;
    if (same) lead = "Fallback model '" + same.name + "' stays in the " + listWords(primary) + " family.";
    else if (a.keyAt && primary.size === 1) lead = "A fallback setting is present, and every model id in this agent stays in the " + listWords(primary) + " family.";
    else if (primary.size === 1) lead = "This agent depends on one provider family (" + listWords(primary) + ").";
    else lead = "This agent depends on model host" + (a.hosts.size > 1 ? "s " : " ") + listWords(a.hosts) + " and names no fallback model from a different provider family.";
    findings.push(finding({ rule: "governance.llm_fallback", severity: "medium", file: where.file, line: where.line,
      message: "[" + agent + "] " + lead + " " + FALLBACK_WHY + " " + FALLBACK_FIX,
      evidence: primary.size ? listWords(primary) : listWords(a.hosts) }));
  }
}

module.exports = { scan, loopBody };

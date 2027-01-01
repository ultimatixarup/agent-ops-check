"use strict";
const fs = require("fs");
const path = require("path");
const { analyze } = require("./index");

const HELP = `agent-ops-check <dir|files...> [options]

Scans agent code, prompts, MCP configs, .env.example, chat transcripts (.jsonl) and bill exports (.csv)
on THIS machine. The scan makes no network calls unless you pass --llm.
agent-ops-check eval is separate: it contacts only the agent in your config, and only when you opt in.
agent-ops-check verify-policy is separate: it proves properties of a declared policy with local Z3.

agent-ops-check eval <agent-evals.yaml> [--live] [--dry-run] [--out results.json]
  dry-run unless you pass --live or set live: true. Needs the optional Python package.
agent-ops-check verify-policy <policy.yaml> [--out DIR] [--format LIST]
  prove that a declared tool-permission policy cannot allow a forbidden action. Needs optional Z3.

  --out <dir>          report folder (default ./agent-ops-report)
  --format <list>      html,json,md,sarif (default html,json,md,sarif)
  --fail-on <sev>      exit 1 if any finding at or above high|medium|low (for CI)
  --ignore <glob>      skip paths (repeatable)
  --rules <dir>        use your own edited rules/*.yaml
  --no-labs            skip the Agent Health Checker / bill / observability pass
  --llm <provider>     optional review with YOUR key: openai | anthropic | openrouter
  --no-ste             skip the STE tab
  --docs <file|dir>    extra docs/knowledge files for the prompt-injection scan (ADSF) (repeatable)
  --no-injection       skip the ADSF tab
  --no-evals           don't write generated eval sets (report/evals/)

Simplified Technical English (STE) style checks (not a certified ASD-STE100 checker):
  --ste <file|dir|->   check any text file or folder; "-" reads stdin (repeatable)
  --ste-text "..."     check pasted text
  --ste-all            STE-check every .md/.txt file, not only prompt/instruction files
  --ste-dict <path>    your own approved-word list (one word per line); flags other words
  --ste-compare <original> <rewrite>   list facts and constraints missing from the STE rewrite

agent-ops-check ./agent.zip   scans a zipped agent (extracted to a temp folder, deleted after)
agent-ops-check config-audit [--home DIR] [--project DIR] [--out DIR] [--format LIST] [--fail-on SEV]
  read Codex, Claude Code, and Cursor plugins, hooks, and MCP servers on this computer.
  Also compares a local Claude Code install with 2.1.317 and scans local User-Agent log lines for an email address.
  Does not change those files and does not send them anywhere. --home is a fixture root for tests.
agent-ops-check ui [--port N] [--open]
  local page on 127.0.0.1 to pick a folder path or .zip and start a scan, audit local configs, and read the data-sharing checklist
agent-ops-check ste-ui [--out <file>] [--open]
  writes an offline STE page (paste box + file picker), default ./agent-ops-report/ste.html
  -h, --help`;

function parse(argv) {
  const o = { inputs: [], ignore: [], steInputs: [], stePaths: [], docs: [], format: ["html", "json", "md", "sarif"], out: "agent-ops-report" };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]; const v = () => argv[++i];
    if (a === "-h" || a === "--help") o.help = true;
    else if (a === "--out") o.out = v();
    else if (a === "--format") o.format = v().split(",").map((s) => s.trim());
    else if (a === "--fail-on") o.failOn = v();
    else if (a === "--ignore") o.ignore.push(v());
    else if (a === "--ste-all") o.steAll = true;
    else if (a === "--rules") o.rulesDir = path.resolve(v());
    else if (a === "--no-labs") o.noLabs = true;
    else if (a === "--llm") o.llm = v();
    else if (a === "--no-ste") o.noSte = true;
    else if (a === "--docs") o.docs.push(v());
    else if (a === "--no-injection") o.noInjection = true;
    else if (a === "--no-evals") o.noEvals = true;
    else if (a === "--ste") o.stePaths.push(v());
    else if (a === "--ste-text") o.steInputs.push({ name: "(pasted text)", text: v() });
    else if (a === "--ste-dict") o.steDict = path.resolve(v());
    else if (a === "--ste-compare") o.steCompare = [v(), v()];
    else if (a === "--open") o.open = true;
    else if (a === "ste-ui" && !o.inputs.length && !o.ui) o.ui = true;
    else if (a === "ui" && !o.inputs.length && !o.localUi) o.localUi = true;
    else if (a === "--port") o.port = +v();
    else if (a.startsWith("-")) throw new Error("Unknown option " + a);
    else o.inputs.push(a);
  }
  return o;
}

function readStdin() { try { return fs.readFileSync(0, "utf8"); } catch (_) { return ""; } }

// Directory walks only. A path the user named with --ste is read whatever its extension is.
const STE_DIR_EXT = /\.(md|txt|prompt|rst|adoc|html?)$/i;

function steReadError(p, why) { return "Cannot read " + p + " as text: " + why; }

function readExplicitSte(p) {
  let buf;
  try { buf = fs.readFileSync(p); }
  catch (e) { return { error: steReadError(p, e.code === "EACCES" || e.code === "EPERM" ? "unreadable" : e.message) }; }
  if (buf.includes(0)) return { error: steReadError(p, "binary file") };
  try { new TextDecoder("utf-8", { fatal: true }).decode(buf); }
  catch (_) { return { error: steReadError(p, "binary file") }; }
  return { text: buf.toString("utf8") };
}

// explicit is true only for the path named with --ste. Children of a directory are walked
// with explicit false, so the extension list and the node_modules/.git skip apply there only.
function steFiles(p, out, explicit) {
  const st = fs.statSync(p);
  if (st.isDirectory()) {
    for (const e of fs.readdirSync(p).sort()) if (!["node_modules", ".git"].includes(e)) steFiles(path.join(p, e), out, false);
    return;
  }
  const name = path.relative(process.cwd(), p) || p;
  if (!explicit) {
    if (path.extname(p) && !STE_DIR_EXT.test(p)) return;
    out.push({ name, text: fs.readFileSync(p, "utf8") });
    return;
  }
  const read = readExplicitSte(p);
  if (read.error) return read.error;
  out.push({ name, text: read.text });
}

function configAudit(argv) {
  const o = { format: ["html", "json", "md", "sarif"], out: "agent-ops-report" };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]; const v = () => argv[++i];
    if (a === "-h" || a === "--help") { console.log(HELP); return 0; }
    else if (a === "--out") o.out = v();
    else if (a === "--format") o.format = v().split(",").map((s) => s.trim());
    else if (a === "--fail-on") o.failOn = v();
    else if (a === "--home") o.home = path.resolve(v());
    else if (a === "--project") o.project = path.resolve(v());
    else throw new Error("Unknown option " + a);
  }
  if (o.home && !fs.existsSync(o.home)) { console.error("Not found: " + o.home); return 2; }
  if (o.project && !fs.existsSync(o.project)) { console.error("Not found: " + o.project); return 2; }
  const r = require("./scanners/config-audit").buildReport({ home: o.home || require("os").homedir(), project: o.project, system: !o.home, env: !o.home, homeExplicit: !!o.home });
  return emit(r, o);
}

function emit(r, o) {
  fs.mkdirSync(o.out, { recursive: true });
  const W = { html: ["index.html", require("./report/html")], json: ["report.json", (x) => JSON.stringify(x, null, 2)], md: ["report.md", require("./report/md")], sarif: ["report.sarif", require("./report/sarif")] };
  const written = [];
  for (const f of o.format) { if (!W[f]) { console.error("Unknown format " + f); return 2; } const p = path.join(o.out, W[f][0]); fs.writeFileSync(p, W[f][1](r)); written.push(p); }
  const lb = r.groups.find((g) => g.id === "labs");
  if (r.evals) {
    const ev = require("./evals"); const d = path.join(o.out, "evals"); fs.mkdirSync(d, { recursive: true });
    const jl = (a) => a.map((x) => JSON.stringify(x)).join("\n") + (a.length ? "\n" : "");
    fs.writeFileSync(path.join(d, "functional.jsonl"), jl(r.evals.functional)); fs.writeFileSync(path.join(d, "security.jsonl"), jl(r.evals.security)); fs.writeFileSync(path.join(d, "README.md"), ev.toMarkdown(r.evals));
    written.push(d + "/ (" + r.evals.functional.length + " functional, " + r.evals.security.length + " security cases)");
  }
  if (r.groups.some((g) => g.id === "ste")) { const p = path.join(o.out, "ste.html"); fs.writeFileSync(p, require("./ste/ui")(o.rulesDir)); written.push(p); }
  if (lb && lb.redteam) { const p = path.join(o.out, "redteam-pack.txt"); fs.writeFileSync(p, lb.redteam); written.push(p); }
  if (r.configAudit) {
    const g = r.groups.find((x) => x.id === "configaudit");
    const n = (k) => g.inventory.filter((it) => it.kind === k).length;
    console.log("agent-ops-check config-audit: score " + r.score + "/100 · " + r.filesScanned + " config file(s) opened");
    console.log("  " + g.title.padEnd(36) + String(g.score).padStart(3) + "/100  high " + g.counts.high + " · medium " + g.counts.medium + " · low " + g.counts.low);
    console.log("  plugins " + n("plugin") + " · marketplaces " + n("marketplace") + " · hooks " + n("hook") + " · MCP servers " + n("mcp"));
  } else {
    console.log("agent-ops-check: score " + r.score + "/100 · " + r.filesScanned + " files · " + r.agents.length + " agent(s)" + (o.steInputs.length ? " · " + o.steInputs.length + " STE input(s)" : ""));
    for (const g of r.groups) console.log("  " + g.title.padEnd(36) + String(g.score).padStart(3) + "/100  high " + g.counts.high + " · medium " + g.counts.medium + " · low " + g.counts.low);
    if (r.standards) console.log("  Standards map: " + r.standards.length + " frameworks (maps to, not compliance)");
  }
  if (r.rules) console.log("Rules " + r.rules.version + " (" + r.rules.date + "). " + r.rules.hint);
  console.log(r.network);
  if (r.llm && r.llm.error) console.log("LLM: " + r.llm.error);
  console.log("Report: " + written.join(", "));
  if (o.failOn) {
    const order = ["low", "medium", "high"]; const min = order.indexOf(o.failOn);
    if (min < 0) { console.error("--fail-on must be high|medium|low"); return 2; }
    if (r.groups.some((g) => g.findings.some((f) => order.indexOf(f.severity) >= min))) return 1;
  }
  return 0;
}

async function main(argv) {
  if (argv[0] === "eval") return require("./eval-cli").main(argv.slice(1));
  if (argv[0] === "verify-policy") return require("./verify-cli").main(argv.slice(1));
  if (argv[0] === "config-audit") {
    try { return configAudit(argv.slice(1)); }
    catch (e) { console.error(e.message + "\n\n" + HELP); return 2; }
  }
  let o;
  try { o = parse(argv); } catch (e) { console.error(e.message + "\n\n" + HELP); return 2; }
  if (o.localUi) return require("./ui-server").start(o);
  if (o.ui) {
    const file = o.out && /\.html?$/.test(o.out) ? o.out : path.join(o.out, "ste.html");
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, require("./ste/ui")(o.rulesDir));
    console.log("Offline STE page: " + path.resolve(file) + "\nOpen it in any browser. It makes no network requests.");
    if (o.open) { const cmd = process.platform === "darwin" ? "open" : process.platform === "win32" ? "start" : "xdg-open"; try { require("child_process").spawn(cmd, [path.resolve(file)], { detached: true, stdio: "ignore", shell: process.platform === "win32" }).unref(); } catch (_) {} }
    return 0;
  }
  for (const p of o.stePaths) {
    if (p === "-") o.steInputs.push({ name: "(stdin)", text: readStdin() });
    else {
      if (!fs.existsSync(p)) { console.error("Not found: " + p); return 2; }
      const err = steFiles(p, o.steInputs, true);
      if (err) { console.error(err); return 2; }
    }
  }
  for (const d of o.docs) if (!fs.existsSync(d)) { console.error("Not found: " + d); return 2; }
  const steAsked = o.steInputs.length || o.steCompare || o.docs.length;
  if (o.help || (!o.inputs.length && !steAsked)) { console.log(HELP); return o.help ? 0 : 2; }
  o.inputsLabel = o.inputs.slice();
  const r = analyze(o.inputs, o);
  if (o.llm) r.llm = await require("./llm/optional").review(r, o.llm);
  return emit(r, o);
}
module.exports = { main, parse };

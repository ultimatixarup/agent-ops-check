"use strict";
const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { execFileSync } = require("child_process");
const { main } = require("../src/cli");
const { MISSING, resolveRunner } = require("../src/verify-cli");

const ROOT = path.join(__dirname, "..");
const BIN = path.join(ROOT, "bin", "agent-ops-check.js");
const OK = path.join(ROOT, "examples", "policies", "support-desk-ok.yaml");
const BAD = path.join(ROOT, "examples", "policies", "unapproved-send.yaml");
const NO_NET = path.join(__dirname, "no-network.js");

function quiet(fn) {
  const log = console.log, err = console.error;
  const out = [], errors = [];
  console.log = (m) => out.push(String(m));
  console.error = (m) => errors.push(String(m));
  return fn().finally(() => { console.log = log; console.error = err; }).then((code) => ({ out, errors, code }));
}

function runNoNetwork(args) {
  return execFileSync(process.execPath, ["--require", NO_NET, BIN, ...args], { encoding: "utf8" });
}

test("verify-policy --help works with no solver and describes the optional install", async () => {
  const saved = process.env.AGENT_OPS_POLICY_RUNNER;
  process.env.AGENT_OPS_POLICY_RUNNER = "missing";
  try {
    const { out, errors, code } = await quiet(() => Promise.resolve(main(["verify-policy", "--help"])));
    assert.strictEqual(code, 0);
    assert.strictEqual(errors.length, 0);
    const text = out.join("\n");
    assert.match(text, /verify-policy/);
    assert.match(text, /z3-solver/);
    assert.match(text, /optional Python package/);
  } finally {
    if (saved === undefined) delete process.env.AGENT_OPS_POLICY_RUNNER;
    else process.env.AGENT_OPS_POLICY_RUNNER = saved;
  }
});

test("verify-policy without Z3 prints the install hint and does not scan", async () => {
  const saved = process.env.AGENT_OPS_POLICY_RUNNER;
  process.env.AGENT_OPS_POLICY_RUNNER = "missing";
  try {
    const { errors, code } = await quiet(() => Promise.resolve(main(["verify-policy", OK])));
    assert.strictEqual(code, 2);
    const text = errors.join("\n");
    assert.match(text, /optional Python package agent-ops-policy/);
    assert.ok(text.includes(MISSING.split("\n")[0]));
    assert.match(text, /z3-solver/);
  } finally {
    if (saved === undefined) delete process.env.AGENT_OPS_POLICY_RUNNER;
    else process.env.AGENT_OPS_POLICY_RUNNER = saved;
  }
});

test("scan help mentions verify-policy", async () => {
  const { out } = await quiet(() => Promise.resolve(main(["--help"])));
  const text = out.join("\n");
  assert.match(text, /agent-ops-check verify-policy/);
  assert.match(text, /The scan makes no network calls unless you pass --llm/);
});

test("verify-policy help and missing-solver path make no network calls", () => {
  const help = runNoNetwork(["verify-policy", "--help"]);
  assert.match(help, /local Z3/);
  const saved = process.env.AGENT_OPS_POLICY_RUNNER;
  process.env.AGENT_OPS_POLICY_RUNNER = "missing";
  try {
    assert.throws(
      () => runNoNetwork(["verify-policy", OK]),
      (err) => err.status === 2 && /z3-solver/.test(String(err.stderr))
    );
  } finally {
    if (saved === undefined) delete process.env.AGENT_OPS_POLICY_RUNNER;
    else process.env.AGENT_OPS_POLICY_RUNNER = saved;
  }
});

test("verify-policy proves the ok sample and reports a counterexample when Z3 is installed", (t) => {
  const runner = resolveRunner(ROOT);
  if (!runner) {
    t.skip("z3-solver / agent-ops-policy is not installed");
    return;
  }
  const out = fs.mkdtempSync(path.join(os.tmpdir(), "aoc-verify-"));
  const okText = runNoNetwork(["verify-policy", OK, "--out", out, "--format", "json,md,html"]);
  assert.match(okText, /PROVED/);
  assert.match(okText, /No network calls were made/);
  const report = JSON.parse(fs.readFileSync(path.join(out, "report.json"), "utf8"));
  assert.strictEqual(report.failed, 0);
  assert.ok(report.proved >= 1);
  const html = fs.readFileSync(path.join(out, "index.html"), "utf8");
  assert.match(html, /default-src 'none'/);

  let failed;
  try {
    runNoNetwork(["verify-policy", BAD, "--out", out, "--format", "json,md"]);
    assert.fail("expected exit 1");
  } catch (err) {
    failed = err;
  }
  assert.strictEqual(failed.status, 1);
  const text = String(failed.stdout);
  assert.match(text, /FAILED\s+send-needs-approval/);
  assert.match(text, /role=agent/);
  assert.match(text, /tool=send_reply/);
  assert.match(text, /human_approved=false/);
  const bad = JSON.parse(fs.readFileSync(path.join(out, "report.json"), "utf8"));
  assert.strictEqual(bad.findings[0].rule, "policy.requires_approval");
  assert.strictEqual(bad.findings[0].counterexample.tool, "send_reply");
});

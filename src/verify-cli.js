"use strict";
// Thin shim: Node does not run Z3. It finds the optional Python package and
// passes a policy path. The prover stays local and makes no network calls.
const fs = require("fs");
const path = require("path");
const { spawnSync } = require("child_process");

const HELP = `agent-ops-check verify-policy <policy.yaml> [--out DIR] [--format LIST]

Prove properties of a declared agent tool-permission policy with the local Z3
solver. This command is opt-in. The static scan does not use it.

  --out <dir>          write report.json, report.md, and index.html
  --format <list>      html,json,md (default: all three, only when --out is set)

The policy file lists roles, tools, boolean conditions, ordered allow/deny
rules, and the properties to prove. See docs/VERIFIED-POLICY.md.

Needs the optional Python package agent-ops-policy (z3-solver). From a checkout:
  python -m pip install -e "./verify[dev]"
  agent-ops-check verify-policy examples/policies/support-desk-ok.yaml
`;

const MISSING = `agent-ops-check verify-policy needs the optional Python package agent-ops-policy.
It uses the local Z3 solver (z3-solver) and is not required for the static scan.

Python was not found, or z3-solver / agent-ops-policy is not installed, so the prover could not be started.

From a checkout of this repo:
  python -m pip install -e "./verify[dev]"
  python -m agent_ops_policy check examples/policies/support-desk-ok.yaml

Or install the solver and this package:
  python -m pip install z3-solver PyYAML
  python -m pip install -e "./verify"

The static scan (agent-ops-check <folder>) keeps working with no Python installed.
`;

function commandExists(cmd) {
  const finder = process.platform === "win32" ? "where" : "which";
  const found = spawnSync(finder, [cmd], { stdio: "ignore" });
  return found.status === 0;
}

function canImport(bin, extraEnv) {
  const found = spawnSync(bin, ["-c", "import agent_ops_policy, z3"], { stdio: "ignore", env: extraEnv || process.env });
  return found.status === 0;
}

function resolveRunner(root) {
  if (process.env.AGENT_OPS_POLICY_RUNNER === "missing") return null;
  if (process.env.AGENT_OPS_POLICY_PYTHON) {
    return { command: process.env.AGENT_OPS_POLICY_PYTHON, args: ["-m", "agent_ops_policy"], via: "env-python", env: process.env };
  }
  const verifyDir = path.join(root, "verify");
  const hasLocal = fs.existsSync(path.join(verifyDir, "pyproject.toml"));
  for (const bin of ["python3", "python"]) {
    if (canImport(bin)) return { command: bin, args: ["-m", "agent_ops_policy"], via: "python", env: process.env };
  }
  if (hasLocal) {
    const env = Object.assign({}, process.env, { PYTHONPATH: verifyDir + (process.env.PYTHONPATH ? path.delimiter + process.env.PYTHONPATH : "") });
    for (const bin of ["python3", "python"]) {
      if (canImport(bin, env)) return { command: bin, args: ["-m", "agent_ops_policy"], via: "pythonpath", env };
    }
  }
  if (hasLocal && commandExists("uv")) {
    return { command: "uv", args: ["run", "--project", verifyDir, "python", "-m", "agent_ops_policy"], via: "uv", env: process.env };
  }
  return null;
}

function parseVerify(argv) {
  const o = { out: null, format: "json,md,html", policy: null };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    const next = () => {
      if (i + 1 >= argv.length) throw new Error("Missing value for " + a);
      return argv[++i];
    };
    if (a === "-h" || a === "--help") o.help = true;
    else if (a === "--out") o.out = next();
    else if (a === "--format") o.format = next();
    else if (a.startsWith("-")) throw new Error("Unknown option " + a);
    else if (o.policy) throw new Error("Unexpected extra argument " + a);
    else o.policy = a;
  }
  return o;
}

function main(argv) {
  let o;
  try { o = parseVerify(argv); } catch (e) { console.error(e.message + "\n\n" + HELP); return 2; }
  if (o.help) { console.log(HELP); return 0; }
  if (!o.policy) { console.error("Missing policy file.\n\n" + HELP); return 2; }
  if (!fs.existsSync(o.policy)) { console.error("Policy not found: " + o.policy); return 2; }
  const root = path.join(__dirname, "..");
  const runner = resolveRunner(root);
  if (!runner) { console.error(MISSING); return 2; }
  const args = runner.args.concat(["check", path.resolve(o.policy)]);
  if (o.out) {
    args.push("--out", path.resolve(o.out), "--format", o.format);
  }
  const child = spawnSync(runner.command, args, { stdio: "inherit", env: runner.env });
  if (child.error) {
    console.error("Could not start " + runner.command + ": " + child.error.message);
    console.error(MISSING);
    return 2;
  }
  return child.status === null ? 2 : child.status;
}

module.exports = { main, parseVerify, resolveRunner, HELP, MISSING };

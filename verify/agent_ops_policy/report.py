"""Write the same report shapes the rest of agent-ops-check uses."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agent_ops_policy.config import Policy
from agent_ops_policy.prove import PropertyResult

DISCLAIMER = (
    "Prototype formal check of a declared policy model, not a security audit of the agent runtime. "
    "It proves properties of the YAML policy, not of the code that is supposed to enforce it."
)
NETWORK = "No network calls were made. Nothing left this machine."
P_LABEL = {"high": "P0", "medium": "P1", "low": "P2", "info": "OK"}


def build_report(policy: Policy, results: list[PropertyResult], version: str) -> dict[str, Any]:
    findings = []
    for result in results:
        if result.status == "proved":
            continue
        cex = result.counterexample
        evidence = cex.summary() if cex else result.detail
        findings.append(
            {
                "rule": "policy." + result.property.kind,
                "severity": "high",
                "file": str(policy.path),
                "line": result.property.line,
                "message": _fail_message(result),
                "evidence": evidence,
                "property": result.property.id,
                "counterexample": None if cex is None else cex.as_dict(),
            }
        )
    proved = sum(1 for r in results if r.status == "proved")
    failed = sum(1 for r in results if r.status != "proved")
    return {
        "tool": "agent-ops-check",
        "command": "verify-policy",
        "version": version,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "policy": {
            "name": policy.name,
            "path": str(policy.path),
            "roles": list(policy.roles),
            "tools": [{"id": t.id, "action": t.action} for t in policy.tools],
            "conditions": list(policy.conditions),
            "rules": len(policy.rules),
            "description": policy.description,
        },
        "proved": proved,
        "failed": failed,
        "results": [r.as_dict() for r in results],
        "findings": findings,
        "network": NETWORK,
        "disclaimer": DISCLAIMER,
        "solver": "z3",
    }


def render_text(report: dict[str, Any]) -> str:
    lines = [
        f"agent-ops-check verify-policy: {report['policy']['name']}",
        f"  {len(report['results'])} propert{'y' if len(report['results']) == 1 else 'ies'} · {report['proved']} proved · {report['failed']} failed",
    ]
    for result in report["results"]:
        mark = "PROVED" if result["status"] == "proved" else "FAILED"
        lines.append(f"  {mark}  {result['id']}")
        if result["status"] != "proved":
            finding = next(f for f in report["findings"] if f["property"] == result["id"])
            loc = finding["file"] + (f":{finding['line']}" if finding["line"] else "")
            lines.append(f"    - **{P_LABEL[finding['severity']]}** `{finding['rule']}` {loc} — {finding['message']} (`{finding['evidence']}`)")
    lines.append(report["network"])
    lines.append(report["disclaimer"])
    return "\n".join(lines) + "\n"


def render_md(report: dict[str, Any]) -> str:
    p = report["policy"]
    lines = [
        "# Verified policy memo (self-run)",
        "",
        f"_Generated locally by agent-ops-check {report['version']} on {report['generatedAt']}. {report['network']}_",
        "",
        "> " + report["disclaimer"],
        "",
        f"**Policy:** `{p['name']}` · {report['proved']} proved · {report['failed']} failed",
        "",
        f"- File: `{p['path']}`",
        f"- Roles: {', '.join(p['roles'])}",
        f"- Tools: {', '.join(t['id'] + ' (' + t['action'] + ')' for t in p['tools'])}",
        f"- Conditions: {', '.join(p['conditions']) or 'none'}",
        f"- Rules: {p['rules']} (ordered first-match, default deny)",
        f"- Solver: {report['solver']} (local SMT, no network)",
        "",
        "## Properties",
        "",
        "| Property | Kind | Result |",
        "|---|---|---|",
    ]
    for result in report["results"]:
        lines.append(f"| `{result['id']}` | {result['kind']} | {result['status']} |")
    lines += ["", "## Findings (P0 = a property failed)", ""]
    if not report["findings"]:
        lines.append("No findings. Every listed property was proved for this declared model.")
        lines.append("")
    for finding in report["findings"]:
        loc = finding["file"] + (f":{finding['line']}" if finding["line"] else "")
        lines.append(
            f"- **{P_LABEL[finding['severity']]}** `{finding['rule']}` {loc} — {finding['message']} (`{finding['evidence']}`)"
        )
        cex = finding.get("counterexample") or {}
        if cex:
            lines.append(f"  - Counterexample: role `{cex['role']}`, tool `{cex['tool']}`, action `{cex['action']}`")
            if cex.get("conditions"):
                conds = ", ".join(f"{k}={str(v).lower()}" for k, v in cex["conditions"].items())
                lines.append(f"  - Conditions: {conds}")
            lines.append(f"  - Decision: {cex['decision']}" + (f" by rule `{cex['first_rule']}`" if cex.get("first_rule") else " (default deny)"))
            if cex.get("matching_deny_rules"):
                lines.append("  - Matching deny rule(s): " + ", ".join(f"`{r}`" for r in cex["matching_deny_rules"]))
        lines.append("")
    return "\n".join(lines) + "\n"


def render_html(report: dict[str, Any]) -> str:
    def esc(value: Any) -> str:
        return (
            str("" if value is None else value)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )

    rows = []
    for result in report["results"]:
        klass = "ok" if result["status"] == "proved" else "high"
        cex = result.get("counterexample") or {}
        detail = result["detail"]
        if cex:
            detail += " Counterexample: " + ", ".join(
                [f"role={cex['role']}", f"tool={cex['tool']}"]
                + [f"{k}={str(v).lower()}" for k, v in (cex.get("conditions") or {}).items()]
            )
        rows.append(
            f"<tr class={klass}><td>{esc(result['status'])}</td><td><code>{esc(result['id'])}</code></td>"
            f"<td>{esc(result['kind'])}</td><td>{esc(detail)}</td></tr>"
        )
    findings = "".join(
        f"<tr class=high><td>{esc(f['severity'])}</td><td><code>{esc(f['rule'])}</code></td>"
        f"<td>{esc(f['file'])}{(':' + str(f['line'])) if f['line'] else ''}</td>"
        f"<td>{esc(f['message'])}<br><small><code>{esc(f['evidence'])}</code></small></td></tr>"
        for f in report["findings"]
    ) or "<tr><td colspan=4>No findings.</td></tr>"
    p = report["policy"]
    return (
        "<!doctype html><html lang=en><head><meta charset=utf-8>"
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        "<meta http-equiv=Content-Security-Policy content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        "<title>verified policy report</title>"
        "<style>body{font:14px/1.45 system-ui,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;color:#1b1b1b}"
        "h1{margin:0}.note{background:#f3f6fa;padding:8px 12px;border-radius:6px}"
        "table{border-collapse:collapse;width:100%;margin:8px 0 16px}"
        "td,th{border:1px solid #ddd;padding:5px 7px;text-align:left;vertical-align:top}"
        "tr.high td:first-child,td.bad{color:#b00020;font-weight:600}td.ok,tr.ok td:first-child{color:#11743a}"
        "code{font-size:12px}</style></head><body>"
        "<h1>Verified policy report</h1>"
        f"<p class=note>{esc(report['network'])} {esc(report['disclaimer'])}</p>"
        f"<p>Policy <code>{esc(p['name'])}</code> · {report['proved']} proved · {report['failed']} failed · {esc(report['generatedAt'])}</p>"
        "<h2>Properties</h2><table><tr><th>Result</th><th>Property</th><th>Kind</th><th>Detail</th></tr>"
        + "".join(rows)
        + "</table><h2>Findings</h2><table><tr><th>Sev</th><th>Rule</th><th>File:line</th><th>What and why</th></tr>"
        + findings
        + "</table></body></html>"
    )


def write_reports(report: dict[str, Any], out_dir: Path, formats: list[str]) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    writers = {
        "json": ("report.json", lambda r: json.dumps(r, indent=2) + "\n"),
        "md": ("report.md", render_md),
        "html": ("index.html", render_html),
    }
    written = []
    for name in formats:
        if name not in writers:
            raise ValueError("Unknown format " + name)
        filename, render = writers[name]
        path = out_dir / filename
        path.write_text(render(report), encoding="utf-8")
        written.append(str(path))
    return written


def _fail_message(result: PropertyResult) -> str:
    prop = result.property
    if result.status == "unknown":
        return f"Property {prop.id} could not be proved ({result.detail})."
    if prop.kind == "requires_approval":
        target = _target(prop)
        return f"{target} can run while {prop.condition} is false."
    if prop.kind == "role_cannot":
        who = prop.role or ", ".join(prop.roles or ())
        return f"Role {who} can reach {_target(prop)}."
    if prop.kind == "never_allowed":
        return f"{_target(prop)} can be allowed."
    if prop.kind == "deny_not_shadowed":
        return "An allow rule fires on a request that a deny rule also matches."
    return f"Property {prop.id} failed."


def _target(prop: Property) -> str:
    bits = []
    if prop.tools:
        bits.append("tool " + ", ".join(prop.tools))
    if prop.actions:
        bits.append("action " + ", ".join(prop.actions))
    return " / ".join(bits) or "a matching tool"

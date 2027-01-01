"""`agent-ops-policy check <policy.yaml>`. The Node shim shells out to this."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from agent_ops_policy import __version__
from agent_ops_policy.config import load_policy
from agent_ops_policy.errors import PolicyError
from agent_ops_policy.prove import prove_policy
from agent_ops_policy.report import build_report, render_text, write_reports

HELP_EPILOG = """
The prover stays on this machine. It imports Z3 and reads the policy file.
It does not open a network connection.

Install (optional; the static scan does not need this):
  python -m pip install -e "./verify[dev]"
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agent-ops-policy",
        description="Prove properties of a declared agent tool-permission policy with Z3.",
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="prove each property, or print a counterexample")
    check.add_argument("policy", help="path to a verified-policy YAML or JSON file")
    check.add_argument("--out", help="report folder (writes report.json / report.md / index.html)")
    check.add_argument("--format", default="json,md,html", help="html,json,md (default: all three)")
    args = parser.parse_args(argv)
    if args.command != "check":
        parser.error("unknown command")
    try:
        policy = load_policy(Path(args.policy).resolve())
        results = prove_policy(policy)
    except PolicyError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    report = build_report(policy, results, __version__)
    sys.stdout.write(render_text(report))
    if args.out:
        formats = [part.strip() for part in args.format.split(",") if part.strip()]
        try:
            written = write_reports(report, Path(args.out).resolve(), formats)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        print("Report: " + ", ".join(written))
    if any(result.status != "proved" for result in results):
        return 1
    return 0

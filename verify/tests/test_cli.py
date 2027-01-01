from __future__ import annotations

import json
from pathlib import Path

from agent_ops_policy.cli import main

REPO = Path(__file__).resolve().parents[2]
SAMPLES = REPO / "examples" / "policies"


def test_ok_sample_exits_zero(capsys):
    code = main(["check", str(SAMPLES / "support-desk-ok.yaml")])
    out = capsys.readouterr().out
    assert code == 0
    assert "PROVED" in out
    assert "FAILED" not in out
    assert "No network calls were made" in out


def test_failing_sample_prints_counterexample_and_writes_reports(tmp_path: Path, capsys):
    out_dir = tmp_path / "report"
    code = main(["check", str(SAMPLES / "unapproved-send.yaml"), "--out", str(out_dir)])
    text = capsys.readouterr().out
    assert code == 1
    assert "FAILED  send-needs-approval" in text
    assert "role=agent" in text
    assert "tool=send_reply" in text
    assert "human_approved=false" in text
    report = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
    assert report["command"] == "verify-policy"
    assert report["failed"] == 1
    finding = report["findings"][0]
    assert finding["rule"] == "policy.requires_approval"
    assert finding["counterexample"]["role"] == "agent"
    md = (out_dir / "report.md").read_text(encoding="utf-8")
    assert "**P0**" in md
    assert "Counterexample" in md
    html = (out_dir / "index.html").read_text(encoding="utf-8")
    assert "default-src 'none'" in html
    assert "send-needs-approval" in html


def test_bad_policy_exits_two(tmp_path: Path, capsys):
    path = tmp_path / "bad.yaml"
    path.write_text("version: 1\nname: x\n", encoding="utf-8")
    code = main(["check", str(path)])
    assert code == 2
    assert "roles" in capsys.readouterr().err

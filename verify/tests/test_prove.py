from __future__ import annotations

from pathlib import Path

from agent_ops_policy.config import load_policy
from agent_ops_policy.prove import prove_policy

REPO = Path(__file__).resolve().parents[2]
SAMPLES = REPO / "examples" / "policies"


def _results(name: str):
    policy = load_policy(SAMPLES / name)
    return {r.property.id: r for r in prove_policy(policy)}


def test_support_desk_ok_proves_every_property():
    results = _results("support-desk-ok.yaml")
    assert results
    assert all(r.status == "proved" for r in results.values())
    assert all(r.counterexample is None for r in results.values())


def test_unapproved_send_fails_with_counterexample():
    results = _results("unapproved-send.yaml")
    failed = results["send-needs-approval"]
    assert failed.status == "failed"
    cex = failed.counterexample
    assert cex is not None
    assert cex.role == "agent"
    assert cex.tool == "send_reply"
    assert cex.conditions["human_approved"] is False
    assert cex.decision == "allow"
    assert cex.first_rule == "allow-send"
    assert results["reader-cannot-send"].status == "proved"


def test_readonly_write_fails_with_counterexample():
    results = _results("readonly-write.yaml")
    failed = results["reader-cannot-write"]
    assert failed.status == "failed"
    cex = failed.counterexample
    assert cex.role == "reader"
    assert cex.tool == "update_ticket"
    assert cex.action == "write"
    assert cex.decision == "allow"


def test_never_allowed_fails_when_a_tool_can_run(tmp_path: Path):
    path = tmp_path / "wipe.yaml"
    path.write_text(
        "version: 1\nname: wipe-open\nroles: [agent]\n"
        "tools: [{id: wipe_store, action: delete}]\n"
        "rules: [{id: allow-wipe, effect: allow, tools: [wipe_store]}]\n"
        "properties: [{id: wipe-never, kind: never_allowed, tools: [wipe_store]}]\n",
        encoding="utf-8",
    )
    result = prove_policy(load_policy(path))[0]
    assert result.status == "failed"
    assert result.counterexample.tool == "wipe_store"
    assert result.counterexample.role == "agent"


def test_allow_shadows_deny_fails_both_properties():
    results = _results("allow-shadows-deny.yaml")
    shadow = results["denies-are-not-shadowed"]
    approval = results["delete-needs-approval"]
    assert shadow.status == "failed"
    assert approval.status == "failed"
    cex = shadow.counterexample
    assert cex.role == "supervisor"
    assert cex.tool == "delete_ticket"
    assert cex.conditions["human_approved"] is False
    assert cex.first_rule == "allow-supervisor-delete"
    assert "deny-unapproved-delete" in cex.matching_deny_rules

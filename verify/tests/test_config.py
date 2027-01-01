from __future__ import annotations

from pathlib import Path

import pytest

from agent_ops_policy.config import load_policy
from agent_ops_policy.errors import PolicyError

REPO = Path(__file__).resolve().parents[2]


def test_ok_sample_loads():
    policy = load_policy(REPO / "examples" / "policies" / "support-desk-ok.yaml")
    assert policy.name == "support-desk-ok"
    assert "reader" in policy.roles
    assert policy.tool_by_id["send_reply"].action == "send"
    assert {p.kind for p in policy.properties} >= {"requires_approval", "role_cannot", "deny_not_shadowed"}
    shadowed = load_policy(REPO / "examples" / "policies" / "allow-shadows-deny.yaml")
    lines = {p.id: p.line for p in shadowed.properties}
    assert lines["denies-are-not-shadowed"] > 0
    assert {r.id: r.line for r in shadowed.rules}["deny-unapproved-delete"] > 0


def test_unknown_key_is_rejected(tmp_path: Path):
    path = tmp_path / "bad.yaml"
    path.write_text(
        "version: 1\nname: x\nroles: [reader]\ntools: [{id: read_ticket, action: read}]\n"
        "rules: []\nproperties: [{id: p, kind: never_allowed, tools: [read_ticket]}]\nextra: 1\n",
        encoding="utf-8",
    )
    with pytest.raises(PolicyError, match="unknown key"):
        load_policy(path)


def test_requires_approval_needs_declared_condition(tmp_path: Path):
    path = tmp_path / "bad.yaml"
    path.write_text(
        "version: 1\nname: x\nroles: [reader]\nconditions: []\n"
        "tools: [{id: send_reply, action: send}]\nrules: []\n"
        "properties: [{id: p, kind: requires_approval, tools: [send_reply]}]\n",
        encoding="utf-8",
    )
    with pytest.raises(PolicyError, match="human_approved"):
        load_policy(path)


def test_missing_file():
    with pytest.raises(PolicyError, match="not found"):
        load_policy(Path("/no/such/policy.yaml"))

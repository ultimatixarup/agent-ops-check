"""The prover must not open sockets. Importing z3 is local."""

from __future__ import annotations

import socket
from pathlib import Path

from agent_ops_policy.cli import main

REPO = Path(__file__).resolve().parents[2]


def test_check_makes_no_socket(monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("network call attempted")

    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    code = main(["check", str(REPO / "examples" / "policies" / "support-desk-ok.yaml")])
    assert code == 0

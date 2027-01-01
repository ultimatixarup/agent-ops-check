# agent-ops-policy

Optional Z3 prover for [agent-ops-check](../README.md). It loads a declared tool-permission policy, asks Z3 whether each property can be violated, and prints a counterexample when a property fails.

The Node command `agent-ops-check verify-policy` starts this package. The static scan does not need it. The prover makes no network calls.

```bash
python -m pip install -e "./verify[dev]"
python -m agent_ops_policy check examples/policies/support-desk-ok.yaml
python -m pytest verify/tests -q
```

User-facing docs: the "Verified policy" section of the repository README and [docs/VERIFIED-POLICY.md](../docs/VERIFIED-POLICY.md).

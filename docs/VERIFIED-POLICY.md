# Verified policy

`agent-ops-check verify-policy` is an opt-in prototype. It does not lint a folder of agent code. It reads a declared tool-permission policy and asks the local Z3 SMT solver whether each listed property can be violated.

A proof means: in this finite model, no combination of role, tool, and condition values can make the policy allow a forbidden request. A failure prints one concrete counterexample in the same finding style as the rest of the tool (`**P0**`, rule id, file, evidence).

This checks the YAML policy, not the running agent. If the code ignores the policy, the proof does not see that.

## Command

```bash
python -m pip install -e "./verify[dev]"
agent-ops-check verify-policy examples/policies/support-desk-ok.yaml
agent-ops-check verify-policy examples/policies/unapproved-send.yaml --out policy-report
```

The static scan does not need Python or Z3. If they are missing, `verify-policy` prints the install lines and exits.

The command makes no network calls. Z3 runs in-process on this machine.

## Policy format

YAML or JSON, `version: 1`. Unknown keys are errors.

| Field | Meaning |
|---|---|
| `name` | Identifier used in the report |
| `roles` | Finite list of role ids |
| `conditions` | Finite list of boolean flags on a request, such as `human_approved` |
| `tools` | Finite list of `{id, action}`. Actions: `read`, `write`, `delete`, `send`, `execute`, `admin` |
| `rules` | Ordered allow/deny rules. First match wins. No match means deny |
| `properties` | The statements to prove |

A rule may set `roles`, `tools`, `actions`, and `when` (condition name → `true` or `false`). An omitted matcher means "any". `when` must hold for the rule to match.

Example request the solver considers: role `reader`, tool `update_ticket`, `human_approved=false`.

## Properties

| Kind | Proved when |
|---|---|
| `requires_approval` | No matching tool is allowed unless the named condition (default `human_approved`) is true |
| `role_cannot` | The named role is never allowed to invoke the matching tools or actions |
| `never_allowed` | The matching tools or actions are never allowed (optionally only for named roles) |
| `deny_not_shadowed` | If any deny rule matches a request, the policy denies that request. An earlier allow cannot hide the deny |

These cover the prototype goals: a send, delete, or similar tool running without a human-approval step; a read-only role reaching a write tool; an allow rule shadowing a deny rule.

## Samples

| File | Result |
|---|---|
| [examples/policies/support-desk-ok.yaml](../examples/policies/support-desk-ok.yaml) | Every property is proved |
| [examples/policies/unapproved-send.yaml](../examples/policies/unapproved-send.yaml) | `send_reply` can run with `human_approved=false` |
| [examples/policies/readonly-write.yaml](../examples/policies/readonly-write.yaml) | Role `reader` can call write tool `update_ticket` |
| [examples/policies/allow-shadows-deny.yaml](../examples/policies/allow-shadows-deny.yaml) | Allow `allow-supervisor-delete` hides deny `deny-unapproved-delete` |

## What the proof covers

The solver enumerates the declared roles, tools, and boolean conditions. For each property it asks whether a violating request exists. UNSAT is a proof for that model. SAT is a counterexample: the role, tool, condition values, first matching rule, and any deny rules that also matched.

Default deny is part of the model. A tool with no matching allow rule cannot run.

## Limits

- The file is a model you write. The command does not extract a policy from agent source.
- Conditions are booleans only. There are no string arguments, amounts, or path globs.
- Rule order is first-match. There is no separate deny-overrides mode.
- Roles, tools, and conditions must be finite lists.
- A proof does not show that prompts, wrappers, or a host runtime enforce the policy.
- Z3 `unknown` (timeout or incomplete) is treated as a failed property, not a proof.
- This is a prototype, not a certification.

## Later: Lean

A later phase could re-check the same policy in Lean, so the proof term is independent of Z3. This version uses only the local `z3-solver` Python package.

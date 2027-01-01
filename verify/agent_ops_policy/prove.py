"""Encode a policy in Z3 and search for a counterexample of each property.

The model is finite: every role, every tool, and every assignment of the
declared boolean conditions. Rules use ordered first-match. If no rule
matches, the request is denied.

A property is proved when Z3 shows that no request can violate it (UNSAT).
A SAT result is a concrete counterexample: one role, one tool, and the
condition values that the policy allows.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from agent_ops_policy.config import Policy, Property, Rule, Tool

TIMEOUT_MS = 10_000


@dataclass
class Counterexample:
    role: str
    tool: str
    action: str
    conditions: dict[str, bool]
    decision: str
    first_rule: str | None
    matching_rules: list[str]
    matching_deny_rules: list[str]

    def as_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            "tool": self.tool,
            "action": self.action,
            "conditions": dict(self.conditions),
            "decision": self.decision,
            "first_rule": self.first_rule,
            "matching_rules": list(self.matching_rules),
            "matching_deny_rules": list(self.matching_deny_rules),
        }

    def summary(self) -> str:
        conds = " ".join(f"{k}={str(v).lower()}" for k, v in self.conditions.items())
        parts = [f"role={self.role}", f"tool={self.tool}", f"action={self.action}"]
        if conds:
            parts.append(conds)
        parts.append(f"decision={self.decision}")
        if self.first_rule:
            parts.append(f"rule={self.first_rule}")
        return " ".join(parts)


@dataclass
class PropertyResult:
    property: Property
    status: str  # proved | failed | unknown
    counterexample: Counterexample | None = None
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.property.id,
            "kind": self.property.kind,
            "status": self.status,
            "detail": self.detail,
            "counterexample": None if self.counterexample is None else self.counterexample.as_dict(),
            "line": self.property.line,
        }


def prove_policy(policy: Policy) -> list[PropertyResult]:
    try:
        import z3
    except ImportError as exc:
        raise RuntimeError("z3-solver is not installed") from exc
    encoding = _Encoding(policy, z3)
    return [encoding.check(prop) for prop in policy.properties]


class _Encoding:
    def __init__(self, policy: Policy, z3: Any):
        self.policy = policy
        self.z3 = z3
        self.role = z3.Int("role")
        self.tool = z3.Int("tool")
        self.conds = {name: z3.Bool(name) for name in policy.conditions}
        self.role_index = {name: i for i, name in enumerate(policy.roles)}
        self.tool_index = {tool.id: i for i, tool in enumerate(policy.tools)}
        self.rule_match = [self._match_rule(rule) for rule in policy.rules]
        self.allowed = self._allowed()

    def domain(self) -> list[Any]:
        z3 = self.z3
        constraints = [
            self.role >= 0,
            self.role < len(self.policy.roles),
            self.tool >= 0,
            self.tool < len(self.policy.tools),
        ]
        return constraints

    def check(self, prop: Property) -> PropertyResult:
        z3 = self.z3
        solver = z3.Solver()
        solver.set("timeout", TIMEOUT_MS)
        solver.add(self.domain())
        solver.add(self._violation(prop))
        outcome = solver.check()
        if outcome == z3.unsat:
            return PropertyResult(property=prop, status="proved", detail="No request in the declared model violates this property.")
        if outcome == z3.unknown:
            return PropertyResult(property=prop, status="unknown", detail="Z3 returned unknown: " + solver.reason_unknown())
        model = solver.model()
        cex = self._counterexample(model)
        return PropertyResult(
            property=prop,
            status="failed",
            counterexample=cex,
            detail="Z3 found a request the policy allows that violates this property.",
        )

    def _violation(self, prop: Property) -> Any:
        z3 = self.z3
        if prop.kind == "requires_approval":
            tools = self.policy.tools_matching(prop.tools, prop.actions)
            return z3.And(
                self.allowed,
                self._tool_in(tools),
                z3.Not(self.conds[prop.condition]),
            )
        if prop.kind == "role_cannot":
            roles = list(prop.roles or ())
            if prop.role:
                roles.append(prop.role)
            tools = self.policy.tools_matching(prop.tools, prop.actions)
            return z3.And(self.allowed, self._role_in(roles), self._tool_in(tools))
        if prop.kind == "never_allowed":
            tools = self.policy.tools_matching(prop.tools, prop.actions)
            role_clause = True
            roles = list(prop.roles or ())
            if prop.role:
                roles.append(prop.role)
            if roles:
                role_clause = self._role_in(roles)
            return z3.And(self.allowed, role_clause, self._tool_in(tools))
        if prop.kind == "deny_not_shadowed":
            deny_matches = [
                self.rule_match[i]
                for i, rule in enumerate(self.policy.rules)
                if rule.effect == "deny"
            ]
            if not deny_matches:
                return z3.BoolVal(False)
            return z3.And(self.allowed, z3.Or(deny_matches))
        raise ValueError("unknown property kind " + prop.kind)

    def _allowed(self) -> Any:
        z3 = self.z3
        clauses = []
        no_earlier = z3.BoolVal(True)
        for rule, matched in zip(self.policy.rules, self.rule_match):
            if rule.effect == "allow":
                clauses.append(z3.And(no_earlier, matched))
            no_earlier = z3.And(no_earlier, z3.Not(matched))
        if not clauses:
            return z3.BoolVal(False)
        return z3.Or(clauses)

    def _match_rule(self, rule: Rule) -> Any:
        z3 = self.z3
        parts = []
        if rule.roles is not None:
            parts.append(self._role_in(rule.roles))
        if rule.tools is not None or rule.actions is not None:
            parts.append(self._tool_in(self.policy.tools_matching(rule.tools, rule.actions)))
        for name, value in rule.when.items():
            parts.append(self.conds[name] if value else z3.Not(self.conds[name]))
        if not parts:
            return z3.BoolVal(True)
        return z3.And(parts)

    def _role_in(self, roles: list[str] | tuple[str, ...]) -> Any:
        z3 = self.z3
        if not roles:
            return z3.BoolVal(False)
        return z3.Or([self.role == self.role_index[name] for name in roles])

    def _tool_in(self, tools: tuple[Tool, ...]) -> Any:
        z3 = self.z3
        if not tools:
            return z3.BoolVal(False)
        return z3.Or([self.tool == self.tool_index[tool.id] for tool in tools])

    def _counterexample(self, model: Any) -> Counterexample:
        role_i = model.eval(self.role, model_completion=True).as_long()
        tool_i = model.eval(self.tool, model_completion=True).as_long()
        role = self.policy.roles[role_i]
        tool = self.policy.tools[tool_i]
        conditions = {}
        for name, var in self.conds.items():
            conditions[name] = bool(self.z3.is_true(model.eval(var, model_completion=True)))
        matching = []
        first = None
        decision = "deny"
        for rule in self.policy.rules:
            if _rule_matches(rule, role, tool, conditions):
                matching.append(rule.id)
                if first is None:
                    first = rule.id
                    decision = rule.effect
        deny_ids = [rule.id for rule in self.policy.rules if rule.effect == "deny" and rule.id in matching]
        return Counterexample(
            role=role,
            tool=tool.id,
            action=tool.action,
            conditions=conditions,
            decision=decision,
            first_rule=first,
            matching_rules=matching,
            matching_deny_rules=deny_ids,
        )


def _rule_matches(rule: Rule, role: str, tool: Tool, conditions: dict[str, bool]) -> bool:
    if rule.roles is not None and role not in rule.roles:
        return False
    if rule.tools is not None and tool.id not in rule.tools:
        return False
    if rule.actions is not None and tool.action not in rule.actions:
        return False
    for name, value in rule.when.items():
        if conditions.get(name) is not value:
            return False
    return True

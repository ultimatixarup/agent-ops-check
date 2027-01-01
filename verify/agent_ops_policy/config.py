"""Load and validate a verified-policy YAML (or JSON) file.

The schema is documented in docs/VERIFIED-POLICY.md. Unknown keys are rejected
so a typo cannot silently drop a deny rule.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from agent_ops_policy.errors import PolicyError

ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]*$")
EFFECTS = frozenset({"allow", "deny"})
KINDS = frozenset({"requires_approval", "role_cannot", "deny_not_shadowed", "never_allowed"})
ACTIONS = frozenset({"read", "write", "delete", "send", "execute", "admin"})


@dataclass(frozen=True)
class Tool:
    id: str
    action: str
    line: int = 0


@dataclass(frozen=True)
class Rule:
    id: str
    effect: str
    roles: tuple[str, ...] | None
    tools: tuple[str, ...] | None
    actions: tuple[str, ...] | None
    when: dict[str, bool]
    line: int = 0


@dataclass(frozen=True)
class Property:
    id: str
    kind: str
    role: str | None = None
    roles: tuple[str, ...] | None = None
    tools: tuple[str, ...] | None = None
    actions: tuple[str, ...] | None = None
    condition: str | None = None
    line: int = 0


@dataclass
class Policy:
    path: Path
    name: str
    version: int
    roles: tuple[str, ...]
    conditions: tuple[str, ...]
    tools: tuple[Tool, ...]
    rules: tuple[Rule, ...]
    properties: tuple[Property, ...]
    description: str = ""
    tool_by_id: dict[str, Tool] = field(default_factory=dict)

    def tools_matching(self, tools: tuple[str, ...] | None, actions: tuple[str, ...] | None) -> tuple[Tool, ...]:
        chosen = []
        for tool in self.tools:
            if tools is not None and tool.id not in tools:
                continue
            if actions is not None and tool.action not in actions:
                continue
            chosen.append(tool)
        return tuple(chosen)


def load_policy(path: Path) -> Policy:
    if not path.is_file():
        raise PolicyError(f"Policy not found: {path}")
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise PolicyError(f"Could not read {path}: {exc}") from exc
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise PolicyError(f"{path} is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise PolicyError(f"{path} must be a YAML mapping.")
    lines = _id_lines(text)
    return parse_policy(data, path, lines)


def parse_policy(data: dict[str, Any], path: Path, lines: dict[str, int] | None = None) -> Policy:
    lines = lines or {}
    _forbid_unknown(data, {"version", "name", "description", "roles", "conditions", "tools", "rules", "properties"}, "policy")
    version = data.get("version")
    if version != 1:
        raise PolicyError("version must be 1.")
    name = data.get("name")
    if not isinstance(name, str) or not ID_RE.match(name):
        raise PolicyError("name must be an identifier (letter, then letters, digits, _ . -).")
    description = data.get("description") or ""
    if not isinstance(description, str):
        raise PolicyError("description must be a string.")

    roles = _id_list(data.get("roles"), "roles", required=True)
    conditions = _id_list(data.get("conditions") or [], "conditions", required=False)
    tools = _parse_tools(data.get("tools"), lines)
    rules = _parse_rules(data.get("rules") or [], roles, {t.id for t in tools}, set(conditions), lines)
    properties = _parse_properties(data.get("properties"), roles, {t.id for t in tools}, set(conditions), lines)
    if not properties:
        raise PolicyError("properties must list at least one property to prove.")

    policy = Policy(
        path=path,
        name=name,
        version=1,
        roles=roles,
        conditions=conditions,
        tools=tools,
        rules=rules,
        properties=properties,
        description=description,
        tool_by_id={t.id: t for t in tools},
    )
    return policy


def _parse_tools(raw: Any, lines: dict[str, int]) -> tuple[Tool, ...]:
    if not isinstance(raw, list) or not raw:
        raise PolicyError("tools must be a non-empty list.")
    tools: list[Tool] = []
    seen: set[str] = set()
    for i, item in enumerate(raw):
        if isinstance(item, str):
            item = {"id": item, "action": "execute"}
        if not isinstance(item, dict):
            raise PolicyError(f"tools[{i}] must be a mapping or an id string.")
        _forbid_unknown(item, {"id", "action"}, f"tools[{i}]")
        tid = _need_id(item.get("id"), f"tools[{i}].id")
        if tid in seen:
            raise PolicyError(f"Duplicate tool id {tid}.")
        seen.add(tid)
        action = item.get("action") or "execute"
        if action not in ACTIONS:
            raise PolicyError(f"tools[{i}].action must be one of {', '.join(sorted(ACTIONS))}.")
        tools.append(Tool(id=tid, action=action, line=lines.get("tool:" + tid, 0)))
    return tuple(tools)


def _parse_rules(
    raw: Any,
    roles: tuple[str, ...],
    tools: set[str],
    conditions: set[str],
    lines: dict[str, int],
) -> tuple[Rule, ...]:
    if not isinstance(raw, list):
        raise PolicyError("rules must be a list.")
    rules: list[Rule] = []
    seen: set[str] = set()
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise PolicyError(f"rules[{i}] must be a mapping.")
        _forbid_unknown(item, {"id", "effect", "roles", "tools", "actions", "when"}, f"rules[{i}]")
        rid = _need_id(item.get("id"), f"rules[{i}].id")
        if rid in seen:
            raise PolicyError(f"Duplicate rule id {rid}.")
        seen.add(rid)
        effect = item.get("effect")
        if effect not in EFFECTS:
            raise PolicyError(f"rules[{i}].effect must be allow or deny.")
        rule_roles = _optional_refs(item.get("roles"), roles, f"rules[{i}].roles", "role")
        rule_tools = _optional_refs(item.get("tools"), tools, f"rules[{i}].tools", "tool")
        rule_actions = _optional_actions(item.get("actions"), f"rules[{i}].actions")
        when = _parse_when(item.get("when"), conditions, f"rules[{i}].when")
        rules.append(
            Rule(
                id=rid,
                effect=effect,
                roles=rule_roles,
                tools=rule_tools,
                actions=rule_actions,
                when=when,
                line=lines.get("rule:" + rid, 0),
            )
        )
    return tuple(rules)


def _parse_properties(
    raw: Any,
    roles: tuple[str, ...],
    tools: set[str],
    conditions: set[str],
    lines: dict[str, int],
) -> tuple[Property, ...]:
    if not isinstance(raw, list) or not raw:
        raise PolicyError("properties must be a non-empty list.")
    props: list[Property] = []
    seen: set[str] = set()
    for i, item in enumerate(raw):
        if not isinstance(item, dict):
            raise PolicyError(f"properties[{i}] must be a mapping.")
        _forbid_unknown(
            item,
            {"id", "kind", "role", "roles", "tools", "actions", "condition"},
            f"properties[{i}]",
        )
        pid = _need_id(item.get("id"), f"properties[{i}].id")
        if pid in seen:
            raise PolicyError(f"Duplicate property id {pid}.")
        seen.add(pid)
        kind = item.get("kind")
        if kind not in KINDS:
            raise PolicyError(f"properties[{i}].kind must be one of {', '.join(sorted(KINDS))}.")
        role = item.get("role")
        if role is not None:
            role = _need_id(role, f"properties[{i}].role")
            if role not in roles:
                raise PolicyError(f"properties[{i}].role {role} is not declared.")
        prop_roles = _optional_refs(item.get("roles"), roles, f"properties[{i}].roles", "role")
        prop_tools = _optional_refs(item.get("tools"), tools, f"properties[{i}].tools", "tool")
        prop_actions = _optional_actions(item.get("actions"), f"properties[{i}].actions")
        condition = item.get("condition")
        if kind == "requires_approval":
            condition = condition or "human_approved"
            if condition not in conditions:
                raise PolicyError(
                    f"properties[{i}] needs condition {condition!r} declared under conditions."
                )
            if prop_tools is None and prop_actions is None:
                raise PolicyError(f"properties[{i}] (requires_approval) needs tools or actions.")
        elif kind == "role_cannot":
            if role is None and prop_roles is None:
                raise PolicyError(f"properties[{i}] (role_cannot) needs role or roles.")
            if prop_tools is None and prop_actions is None:
                raise PolicyError(f"properties[{i}] (role_cannot) needs tools or actions.")
        elif kind == "never_allowed":
            if prop_tools is None and prop_actions is None:
                raise PolicyError(f"properties[{i}] (never_allowed) needs tools or actions.")
        elif kind == "deny_not_shadowed":
            if any(item.get(k) is not None for k in ("role", "roles", "tools", "actions", "condition")):
                raise PolicyError(f"properties[{i}] (deny_not_shadowed) takes only id and kind.")
        props.append(
            Property(
                id=pid,
                kind=kind,
                role=role,
                roles=prop_roles,
                tools=prop_tools,
                actions=prop_actions,
                condition=condition if kind == "requires_approval" else None,
                line=lines.get("property:" + pid, 0),
            )
        )
    return tuple(props)


def _id_list(raw: Any, field: str, required: bool) -> tuple[str, ...]:
    if raw is None:
        raw = []
    if not isinstance(raw, list) or (required and not raw):
        raise PolicyError(f"{field} must be a non-empty list." if required else f"{field} must be a list.")
    out: list[str] = []
    seen: set[str] = set()
    for i, item in enumerate(raw):
        if isinstance(item, dict):
            _forbid_unknown(item, {"id"}, f"{field}[{i}]")
            item = item.get("id")
        value = _need_id(item, f"{field}[{i}]")
        if value in seen:
            raise PolicyError(f"Duplicate {field} id {value}.")
        seen.add(value)
        out.append(value)
    return tuple(out)


def _optional_refs(raw: Any, allowed: set[str] | tuple[str, ...], field: str, noun: str) -> tuple[str, ...] | None:
    if raw is None:
        return None
    allowed_set = set(allowed)
    if not isinstance(raw, list) or not raw:
        raise PolicyError(f"{field} must be a non-empty list when present.")
    out: list[str] = []
    for i, item in enumerate(raw):
        value = _need_id(item, f"{field}[{i}]")
        if value not in allowed_set:
            raise PolicyError(f"{field} names unknown {noun} {value}.")
        out.append(value)
    return tuple(out)


def _optional_actions(raw: Any, field: str) -> tuple[str, ...] | None:
    if raw is None:
        return None
    if not isinstance(raw, list) or not raw:
        raise PolicyError(f"{field} must be a non-empty list when present.")
    out: list[str] = []
    for i, item in enumerate(raw):
        if item not in ACTIONS:
            raise PolicyError(f"{field}[{i}] must be one of {', '.join(sorted(ACTIONS))}.")
        out.append(item)
    return tuple(out)


def _parse_when(raw: Any, conditions: set[str], field: str) -> dict[str, bool]:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise PolicyError(f"{field} must be a mapping of condition names to true or false.")
    when: dict[str, bool] = {}
    for key, value in raw.items():
        name = _need_id(key, field)
        if name not in conditions:
            raise PolicyError(f"{field} names unknown condition {name}.")
        if not isinstance(value, bool):
            raise PolicyError(f"{field}.{name} must be true or false.")
        when[name] = value
    return when


def _need_id(value: Any, field: str) -> str:
    if not isinstance(value, str) or not ID_RE.match(value):
        raise PolicyError(f"{field} must be an identifier.")
    return value


def _forbid_unknown(data: dict[str, Any], allowed: set[str], field: str) -> None:
    extra = sorted(set(data) - allowed)
    if extra:
        raise PolicyError(f"{field} has unknown key(s): {', '.join(extra)}.")


def _id_lines(text: str) -> dict[str, int]:
    """Best-effort line numbers for ids, used in counterexample reports."""
    lines: dict[str, int] = {}
    section = None
    for n, line in enumerate(text.splitlines(), 1):
        if line and not line[0].isspace() and not line.startswith("#"):
            key = line.split(":", 1)[0].strip()
            if key == "tools":
                section = "tool"
            elif key == "rules":
                section = "rule"
            elif key == "properties":
                section = "property"
            elif key in {"roles", "conditions", "version", "name", "description"}:
                section = None
        stripped = line.strip()
        match = re.search(r"\bid:\s*([A-Za-z][A-Za-z0-9_.-]*)", line)
        if match and section:
            lines[section + ":" + match.group(1)] = n
        elif section == "tool":
            bare = re.match(r"^-\s+([A-Za-z][A-Za-z0-9_.-]*)\s*$", stripped)
            if bare:
                lines["tool:" + bare.group(1)] = n
    return lines

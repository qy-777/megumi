"""Declarative UI protocol for ``ui.yaml`` / ``ui/protocol.yaml``.

LLM-friendly and safe by construction: only plain data (no code) is accepted,
every field is validated against a closed vocabulary, and each violation is a
structured ``llm_fix``-ready pack with ``field_path`` and ``expected_example``.
Lenient mode supplies defaults for absent/invalid optional data so an existing
world without a protocol falls back to the classic interface untouched.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Sequence, Tuple

LAYOUT_PRESETS: Tuple[str, ...] = ("classic", "chat_feed", "desk_panel")
THEME_KEYS: Tuple[str, ...] = ("primary", "accent", "mode")
THEME_MODES: Tuple[str, ...] = ("light", "dark")
ACTION_TAGS: Tuple[str, ...] = ("production", "verify", "defense", "broadcast",
                                "relay", "unclassified")
REQUIRED_FIELDS: Tuple[str, ...] = ("layout_preset", "theme", "terminology",
                                    "action_tags", "hud_metrics", "review_cards")
HEX = re.compile(r"^#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?$")

DEFAULT_PROTOCOL: Dict[str, Any] = dict(
    layout_preset="classic",
    theme=dict(primary="#137766", accent="#137766", mode="light"),
    terminology={}, action_tags={}, hud_metrics=[], review_cards=[])

EXAMPLES: Dict[str, Any] = {
    "layout_preset": "chat_feed",
    "theme": {"primary": "#137766", "accent": "#e06c4f", "mode": "dark"},
    "terminology": {"resource": "精力", "turn": "天数", "action": "表态"},
    "action_tags": {"send": "production", "check": "verify", "broadcast": "broadcast"},
    "hud_metrics": ["resources", "round"],
    "review_cards": ["misreading_chains", "effort_ledger"],
}


@dataclass(frozen=True)
class UIProtocol:
    layout_preset: str = "classic"
    theme: Mapping[str, str] = field(default_factory=lambda: dict(DEFAULT_PROTOCOL["theme"]))
    terminology: Mapping[str, str] = field(default_factory=dict)
    action_tags: Mapping[str, str] = field(default_factory=dict)
    hud_metrics: Tuple[str, ...] = ()
    review_cards: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return dict(layout_preset=self.layout_preset, theme=dict(self.theme),
                    terminology=dict(self.terminology),
                    action_tags=dict(self.action_tags),
                    hud_metrics=list(self.hud_metrics),
                    review_cards=list(self.review_cards))


def _violation(code: str, path: str, invariant: str, message: str,
               *, example: Any = None, file: str = "ui/protocol.yaml") -> Dict[str, Any]:
    return dict(file=file, field_path=path, error_code=code,
                violated_invariant=invariant, message=message,
                expected_example=(EXAMPLES.get(path.split(".")[-1], example)
                                  if example is None else example))


def _string_list(raw: Any, path: str, violations: List[Dict[str, Any]]) -> Tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, (list, tuple)):
        violations.append(_violation("invalid_type", path,
                                     f"{path} must be a list of identifiers",
                                     f"{path} is {type(raw).__name__}, expected a list",
                                     example=EXAMPLES.get(path, [])))
        return ()
    out = []
    for k, item in enumerate(raw):
        name = item.get("id") if isinstance(item, Mapping) else item
        if not isinstance(name, str) or not name.strip() or len(name) > 64:
            violations.append(_violation("invalid_entry", f"{path}[{k}]",
                                         "each entry is a non-empty identifier",
                                         f"{path}[{k}] = {item!r}",
                                         example=EXAMPLES.get(path, [])))
            continue
        out.append(name.strip())
    if len(out) > 12:
        violations.append(_violation("too_many_entries", path,
                                     "at most 12 entries", f"{len(out)} entries",
                                     example=EXAMPLES.get(path, [])))
        out = out[:12]
    return tuple(out)


def validate_ui_protocol(raw: Any, *, strict: bool = False,
                         file: str = "ui/protocol.yaml") -> Tuple[UIProtocol, List[Dict[str, Any]]]:
    """Validate a declarative UI protocol; return (protocol, violations)."""
    doc = raw if isinstance(raw, Mapping) else {}
    violations: List[Dict[str, Any]] = []
    if raw is not None and not isinstance(raw, Mapping):
        violations.append(_violation("invalid_document", "ui_protocol",
                                     "ui_protocol must be a YAML mapping",
                                     f"got {type(raw).__name__}", file=file,
                                     example=DEFAULT_PROTOCOL))
    if strict:
        for name in REQUIRED_FIELDS:
            if name not in doc:
                violations.append(_violation("missing_field", name,
                                             f"{name} is required in strict mode",
                                             f"missing required field {name}", file=file))

    def v(code, path, invariant, message, example=None):
        violations.append(_violation(code, path, invariant, message,
                                     example=example, file=file))

    # layout_preset
    layout = doc.get("layout_preset", DEFAULT_PROTOCOL["layout_preset"])
    if layout not in LAYOUT_PRESETS:
        v("invalid_layout_preset", "layout_preset",
          f"layout_preset ∈ {list(LAYOUT_PRESETS)}",
          f"unknown layout_preset {layout!r}")
        layout = "classic"

    # theme
    theme_raw = doc.get("theme", {})
    theme = dict(DEFAULT_PROTOCOL["theme"])
    if not isinstance(theme_raw, Mapping):
        v("invalid_type", "theme", "theme must be a mapping",
          f"theme is {type(theme_raw).__name__}")
    else:
        for key in THEME_KEYS:
            if key not in theme_raw:
                continue
            val = theme_raw[key]
            if key == "mode":
                if val not in THEME_MODES:
                    v("invalid_theme_mode", "theme.mode",
                      f"theme.mode ∈ {list(THEME_MODES)}", f"mode={val!r}",
                      example="dark")
                else:
                    theme["mode"] = str(val)
            elif not isinstance(val, str) or not HEX.fullmatch(val):
                v("invalid_theme_color", f"theme.{key}",
                  f"theme.{key} is a #rgb / #rrggbb hex colour",
                  f"theme.{key}={val!r}", example="#137766")
            else:
                theme[key] = val

    # terminology
    terms: Dict[str, str] = {}
    term_raw = doc.get("terminology", {})
    if not isinstance(term_raw, Mapping):
        v("invalid_type", "terminology", "terminology must be a mapping",
          f"terminology is {type(term_raw).__name__}")
    else:
        for key, val in term_raw.items():
            if not isinstance(key, str) or not key.strip() or not isinstance(val, str) \
                    or not val.strip() or len(str(val)) > 40:
                v("invalid_terminology", f"terminology.{key}",
                  "terminology maps a key to a short display word",
                  f"terminology.{key} = {val!r}",
                  example={"resource": "精力"})
            else:
                terms[str(key)] = str(val)[:40]

    # action_tags
    tags: Dict[str, str] = {}
    tag_raw = doc.get("action_tags", {})
    if not isinstance(tag_raw, Mapping):
        v("invalid_type", "action_tags", "action_tags must be a mapping",
          f"action_tags is {type(tag_raw).__name__}")
    else:
        for key, val in tag_raw.items():
            if not isinstance(key, str) or not key.strip() or val not in ACTION_TAGS:
                v("unknown_action_tag", f"action_tags.{key}",
                  f"tag ∈ {list(ACTION_TAGS)}",
                  f"action_tags.{key} = {val!r}", example="production")
            else:
                tags[str(key)] = str(val)

    hud = _string_list(doc.get("hud_metrics"), "hud_metrics", violations)
    cards = _string_list(doc.get("review_cards"), "review_cards", violations)
    for item in violations:
        item["file"] = file
    return (UIProtocol(layout_preset=layout, theme=theme, terminology=terms,
                       action_tags=tags, hud_metrics=hud, review_cards=cards),
            violations)


__all__ = ["LAYOUT_PRESETS", "THEME_KEYS", "THEME_MODES", "ACTION_TAGS",
           "REQUIRED_FIELDS", "DEFAULT_PROTOCOL", "EXAMPLES", "UIProtocol",
           "validate_ui_protocol"]


def split_protocol(ui, external=None):
    """One schema at every data entry. Legacy flat keys become protocol fields."""
    ui=dict(ui)
    inline=ui.pop('protocol',{})
    if not isinstance(inline,dict) or set(inline)-set(REQUIRED_FIELDS):
        raise ValueError('ui.yaml: invalid protocol keys')
    fields={k:ui.pop(k) for k in REQUIRED_FIELDS if k in ui}
    if fields.keys() & inline.keys():
        raise ValueError('ui.yaml: duplicate protocol fields')
    fields.update(inline)
    def checked(data):
        if not isinstance(data,dict) or set(data)-set(REQUIRED_FIELDS):
            raise ValueError('invalid UI protocol keys')
        cfg,errors=validate_ui_protocol(data)
        if errors:
            raise ValueError('invalid UI protocol: '+errors[0]['field_path'])
        return cfg.to_dict()
    base=checked(external) if external is not None else None
    if fields:
        cfg=checked(fields)
        if base and base!=cfg:
            raise ValueError('ui.yaml: conflicting protocol declarations')
        base=cfg
    return ui,base

"""Shared intervention decoding for trusted world files and replay data."""
from __future__ import annotations

import importlib
from types import ModuleType
from typing import Any, Mapping

from megumi.kernel import defaults as D, sandbox as _sandbox
from megumi.kernel.interventions import Scope, do


DEFAULT_NAMES = {
    "cost": {"static": "StaticCost", "context": "ContextCost"},
    "gain": {"zero": "ZeroGain", "baseline": "BaselineGain"},
    "value": {"table": "TableValueSignal", "constant": "ConstantValueSignal"},
    "info": {"full": "FullInformation", "window": "SlidingWindowFilter",
             "truncate": "TruncatedFilter"},
    "shock": {"none": "NoShock", "discrete": "DiscreteShock", "exogenous": "ExogenousShock"},
    "discovery": {"marginal": "MarginalDiscovery"},
    "channel": {"symmetric": "SymmetricChannelLayer", "context": "ContextChannel"},
    "objective": {"count": "CountObjective"},
    "preference": {"first": "FirstComponentPreference", "risk": "RiskPreference"},
    "policy": {"uniform": "UniformPolicy"},
}


def _resolve(value: Any, slot: str, hooks: ModuleType | None = None,
             *, sandbox: bool | None = None):
    """Resolve a declaration to a callable/class.

    Accepted forms:
      * a live callable (already registered in-process);
      * a built-in short name in DEFAULT_NAMES[slot];
      * ``hooks:attr`` -- an attribute of the Mod's local hooks.py;
      * a fully qualified ``module.path:attr`` string (imported lazily).
    """
    _sandbox.assert_builtin_declaration(value, slot, sandbox_mode=_sandbox.effective(sandbox))
    if callable(value):
        return _instantiate_class(value, value)
    if isinstance(value, str):
        if value.startswith("hooks:"):
            attr = value.split(":", 1)[1]
            if hooks is None or not hasattr(hooks, attr):
                raise ValueError(f"hooks.py has no callable {attr!r}")
            obj = getattr(hooks, attr)
            if not callable(obj):
                raise ValueError(f"hooks.{attr} is not callable")
            return _instantiate_class(obj, value)
        if ":" in value:
            module_path, attr = value.split(":", 1)
            mod = importlib.import_module(module_path)
            obj = getattr(mod, attr)
            if not callable(obj):
                raise ValueError(f"{value} is not callable")
            return _instantiate_class(obj, value)
        name = DEFAULT_NAMES.get(slot, {}).get(value.lower())
        if name:
            return _instantiate_class(getattr(D, name), value)
    raise ValueError(f"unresolvable engine declaration for {slot}: {value!r}")


def _instantiate_class(obj, label):
    """A declared class (no ctor args) is a hook; instances/functions pass through."""
    if isinstance(obj, type):
        try:
            return obj()
        except TypeError as exc:
            raise ValueError(
                f"{label!r} is a class needing constructor args; expose a "
                f"configured instance or a module-level factory instead") from exc
    return obj


def _parse_interventions(decl, hooks: ModuleType | None,
                         *, sandbox: bool | None = None) -> "do":
    """Turn a declarative intervention list into an ordered ``do()`` sequence.

    Each entry is ``{"op": "<builder>", ...kwargs}``. Bare ``{"set": slot,
    "value": "hooks:fn"}`` entries are also accepted.
    """
    seq = do()
    for item in decl or ():
        if not isinstance(item, Mapping):
            continue
        scope_raw = item.get("scope") or {}
        scope = Scope(**{k: v for k, v in scope_raw.items() if k in
                         ("t_from", "t_to", "actors", "pairs")}) if scope_raw else None
        meta = item.get("meta")
        if "set" in item:
            slot = item["set"]
            value = _resolve(item.get("value"), slot, hooks, sandbox=sandbox)
            seq = seq.set(slot, value, scope=scope, meta=meta)
            continue
        op = item.get("op", "")
        method = getattr(seq, op, None) if isinstance(op, str) and op.isidentifier() and not op.startswith("_") else None
        if method is None:
            raise ValueError(f"unknown intervention op: {op!r}")
        kwargs = {k: v for k, v in item.items() if k not in ("op", "scope", "meta")}
        for key in ("channel", "information_filter", "filter", "policy", "preference",
                    "gain", "shock", "objective", "value"):
            if key in kwargs and isinstance(kwargs[key], str):
                kwargs[key] = _resolve(kwargs[key], key, hooks, sandbox=sandbox)
        if "coupla" in kwargs:  # tolerate a common misspelling
            kwargs["copula"] = kwargs.pop("coupla")
        seq = method(scope=scope, meta=meta, **kwargs)
    return seq

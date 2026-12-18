"""Shared intervention decoding for trusted world files and replay data."""
from __future__ import annotations

import importlib
from math import isfinite
from types import ModuleType
from typing import Any, Mapping

from megumi.kernel import defaults as D, sandbox as _sandbox
from megumi.kernel.interventions import Scope, do


__all__ = ["parse_interventions"]

_DEFAULT_NAMES = {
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
      * a built-in short name for the selected slot;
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
        name = _DEFAULT_NAMES.get(slot, {}).get(value.lower())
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


# Expose declared transformations only. Adding a method to do must not expose it to data.
_BUILDERS = {
    "replace_layer", "filter_for", "override_discovery", "override_preference",
    "override_policy", "override_cost", "override_gain", "override_objective",
    "override_shock", "override_value", "clamp_budget",
}
SLOTS = (*_DEFAULT_NAMES, "active_actors", "feasible", "resolver", "visibility")


def _scope(raw):
    if raw is None:
        return None
    if not isinstance(raw, Mapping) or set(raw) - {"t_from", "t_to", "actors", "pairs"}:
        raise ValueError("invalid scope fields")
    start, stop = raw.get("t_from"), raw.get("t_to")
    if any(v is not None and (type(v) is not int or v < 0) for v in (start, stop)):
        raise ValueError("invalid scope bounds")
    actors = frozenset(raw.get("actors", ()))
    pairs = frozenset(tuple(pair) for pair in raw.get("pairs", ()))
    if any(type(a) is not int for a in actors) or any(
        len(pair) != 2 or any(type(a) is not int for a in pair) for pair in pairs
    ):
        raise ValueError("invalid scope actors or pairs")
    return Scope(start, stop, actors, pairs)


def _append(seq, item, hooks, sandbox):
    if not isinstance(item, Mapping):
        raise ValueError("expected a mapping")
    kwargs = dict(item)
    scope = _scope(kwargs.pop("scope", None))
    meta = kwargs.pop("meta", None)
    if meta is not None and not isinstance(meta, Mapping):
        raise ValueError("expected a metadata mapping")
    if "set" in kwargs:
        if set(kwargs) != {"set", "value"} or kwargs["set"] not in SLOTS:
            raise ValueError("expected a binding slot and its value")
        slot = kwargs["set"]
        value = _resolve(kwargs["value"], slot, hooks, sandbox=sandbox)
        return seq.set(slot, value, scope=scope, meta=meta)
    op = kwargs.pop("op", None)
    if op not in _BUILDERS:
        raise ValueError(f"unknown intervention op: {op!r}")
    if op == "clamp_budget":
        actor, amount = kwargs.get("actor"), kwargs.get("amount")
        if (type(actor) is not int or actor < 0 or type(amount) not in (float, int)
                or not isfinite(amount) or amount < 0):
            raise ValueError("invalid budget clamp")
    for key in ("channel", "information_filter", "policy", "preference",
                "gain", "shock", "objective", "value"):
        if key in kwargs:
            slot = "info" if key == "information_filter" else key
            kwargs[key] = _resolve(kwargs[key], slot, hooks, sandbox=sandbox)
    return getattr(seq, op)(scope=scope, meta=meta, **kwargs)


def parse_interventions(
    declarations: list[Mapping[str, Any]] | tuple[Mapping[str, Any], ...] | None,
    hooks: ModuleType | None = None, *, sandbox: bool = True,
) -> do:
    """Compile ordered descriptors into a do sequence. Pass its .ops to the runtime.

    None or an empty sequence means no intervention. Invalid descriptors raise
    ValueError with a zero-based index. External references require explicit
    sandbox=False and a trusted process. MEGUMI_SANDBOX_MODE=1 always wins.
    SandboxLimitError propagates with its original status and diagnostic.
    """
    seq = do()
    if declarations is None:
        return seq
    if not isinstance(declarations, (list, tuple)):
        raise ValueError("expected an intervention list or tuple")
    for index, item in enumerate(declarations):
        try:
            seq = _append(seq, item, hooks, sandbox is not False)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"interventions[{index}]: {exc}") from exc
    return seq

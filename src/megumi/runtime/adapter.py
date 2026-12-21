"""Compile explicitly supplied declarations into kernel bindings and interventions."""
from __future__ import annotations

import hashlib
import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any, Dict, Mapping, Tuple

from megumi.kernel import defaults as D, sandbox as _sandbox
from megumi.kernel.bindings import Bindings
from megumi.kernel.interventions import do
from megumi.kernel.protocols import ActionModel, SCOPES

from megumi.interventions import SLOTS, _resolve, parse_interventions

HOOK_CACHE: Dict[str, Tuple[str, ModuleType]] = {}


def load_hooks(folder: str | Path | None, *, sandbox: bool | None = None, expected_sha256=None) -> ModuleType | None:
    """Load a trusted directory hook or a single-world companion by path.

    Hot reload is supported: the module name embeds the source digest so a
    freshly edited hooks.py always produces a new module object. Syntax or
    runtime errors during execution propagate as structured diagnostics from
    the caller (never silently swallowed). In sandbox mode the import is
    refused outright with a 403-structured diagnostic.
    """
    _sandbox.assert_no_external_code(folder, sandbox_mode=_sandbox.effective(sandbox))
    if not folder:
        return None
    path = Path(folder)
    if path.is_dir():
        path = path / "hooks.py"
    elif path.suffix != '.py' or path.is_symlink():
        raise ValueError('invalid hook path')
    if path.is_symlink():
        raise ValueError('invalid linked hook')
    if not path.is_file():
        if expected_sha256:
            raise ValueError('missing declared hook')
        return None
    key = str(path.resolve())
    source = path.read_bytes()
    if expected_sha256 and hashlib.sha256(source).hexdigest()!=expected_sha256:
        raise ValueError('hook changed during compilation')
    digest = hashlib.blake2b(source, digest_size=8).hexdigest()
    cached = HOOK_CACHE.get(key)
    if cached and cached[0] == digest:
        return cached[1]
    name = f"megumi_hook_{digest}"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load hooks from {path}")
    module = importlib.util.module_from_spec(spec)
    exec(compile(source, str(path), "exec"), module.__dict__)
    HOOK_CACHE[key] = (digest, module)
    return module


def has_custom_engine(manifest: Mapping[str, Any] | None) -> bool:
    """Whether a manifest requests engine semantics (overrides or interventions)."""
    if not isinstance(manifest, Mapping):
        return False
    decl = manifest.get("engine")
    if not isinstance(decl, Mapping) or not decl:
        return False
    return (any(k in decl for k in SLOTS) or bool(decl.get("interventions"))
            or decl.get("events") is not None or decl.get("action_model") is not None)


def parse_action_model(raw: Any, hooks: ModuleType | None = None,
                       *, sandbox: bool | None = None) -> ActionModel | None:
    """Parse the declarative ``engine.events`` block into an ``ActionModel``.

    Supported fields: ``simultaneous``, ``default_scope``,
    ``scopes`` (action id -> scope), ``groups`` (name -> actor indices),
    ``mutex`` (list of mutually exclusive action-id lists),
    ``ambient_detection``, ``relay`` and ``bundle_policy`` (a hook reference).
    All fields are optional and validated here so a broken Mod surfaces a
    clear error at lint/reload time instead of mid-simulation.
    """
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValueError("engine.events must be a mapping")
    known={"simultaneous","default_scope","scopes","groups","mutex","ambient_detection",
           "relay","receipt_visible","bundle_policy","interventions"}
    if set(raw)-known:
        raise ValueError(f"unsupported engine.events fields {sorted(set(raw)-known)}")
    for key in ('simultaneous','relay','receipt_visible'):
        if key in raw and type(raw[key]) is not bool:
            raise ValueError(f'engine.events.{key} must be boolean')
    if raw.get('bundle_policy') and not raw.get('simultaneous',True):
        raise ValueError('bundle policy requires simultaneous events')
    scopes = {str(k): str(v) for k, v in (raw.get("scopes") or {}).items()}
    unknown = sorted({v for v in scopes.values() if v not in SCOPES})
    if unknown:
        raise ValueError(f"unknown action scope(s): {unknown}; expected {list(SCOPES)}")
    default_scope = str(raw.get("default_scope", "private"))
    if default_scope not in SCOPES:
        raise ValueError(f"unknown default_scope {default_scope!r}; expected {list(SCOPES)}")
    groups = {str(k): tuple(int(x) for x in v)
              for k, v in (raw.get("groups") or {}).items()}
    mutex = tuple(tuple(x) for x in (raw.get("mutex") or ()))
    bundle_policy = None
    if raw.get("bundle_policy"):
        bundle_policy = _resolve(raw["bundle_policy"], "policy", hooks, sandbox=sandbox)
    model = ActionModel(
        simultaneous=bool(raw.get("simultaneous", True)),
        default_scope=default_scope, scopes=scopes, groups=groups, mutex=mutex,
        ambient_detection=float(raw.get("ambient_detection", 0.0)),
        relay=bool(raw.get("relay", True)),
        receipt_visible=bool(raw.get("receipt_visible", False)),
        bundle_policy=bundle_policy,
    )
    if not 0.0 <= model.ambient_detection <= 1.0:
        raise ValueError("engine.events.ambient_detection must lie in [0,1]")
    return model


class ActionSignals:
    """The declarative value depends on the action, not on the edge."""
    def __init__(self, pairs, signals):
        self.pairs = frozenset(pairs)
        self.signals = signals

    def __call__(self, H_t, a_t, i, j, t):
        from megumi.kernel.protocols import ABSENT
        return self.signals.get(a_t.get(i), ABSENT) if (i,j) in self.pairs else ABSENT


def build_bindings(scenario, manifest: Mapping[str, Any] | None = None,
                   folder: str | Path | None = None, *,
                   sandbox: bool | None = None) -> Bindings:
    """Construct a Bindings from a ScenarioTemplate + optional Mod manifest."""
    return build_runtime(scenario, manifest, folder, sandbox=sandbox)[0]


def build_runtime(scenario, manifest: Mapping[str, Any] | None = None,
                  folder: str | Path | None = None, *,
                  sandbox: bool | None = None) -> Tuple[Bindings, "do"]:
    """Return ``(Bindings, do-sequence)`` for a scenario + Mod manifest.

    The default binding reproduces the classic model. Custom callables from a
    Mod's ``engine`` block (including ``hooks.py``) are resolved lazily so hot
    reload sees the latest code. ``do()`` interventions are parsed into a
    composable sequence the kernel applies at every step.
    """
    manifest = manifest or {}
    decl = manifest.get("engine", {}) if isinstance(manifest, Mapping) else {}
    if not isinstance(decl,Mapping):
        raise ValueError('engine must be a mapping')
    unknown=set(decl)-set(SLOTS)-{'initial_budget','events','action_model','interventions'}
    if unknown:
        raise ValueError('unsupported engine field '+str(sorted(unknown)))
    sb = _sandbox.effective(sandbox)
    if sb or (scenario.runtime and scenario.runtime.bounded):
        _sandbox.enforce_shape(scenario, standard=not decl and not manifest.get('events'))
    _sandbox.assert_no_external_code(folder, sandbox_mode=sb)
    opts=getattr(scenario,'runtime',None)
    needs_hooks=opts and (opts.parser=='hook' or 'objective' in opts.observation)
    hooks=load_hooks(folder,sandbox=sb,expected_sha256=manifest.get('hook_sha256')) if decl or needs_hooks else None
    actors = list(scenario.actors)
    idx = {name: k for k, name in enumerate(actors)}
    actions = [a.id for a in scenario.action_pool()]
    pairs = [(idx[e.source], idx[e.target]) for e in scenario.edges]
    from megumi.runtime.world import resource_layout, SignalPreference
    axes, budgets, costs = resource_layout(scenario)
    vectors = {row:D.ResourceVec(tuple(map(float,row))) for row in set(costs.values())}
    cost_table = {key:vectors[row] for key,row in costs.items()}
    values = {a.id:a.signal for a in scenario.action_pool() if a.signal is not None}
    discovery_p = {(idx[e.source], idx[e.target]): float(e.detection) for e in scenario.edges}
    b = Bindings.standard(
        actions=actions, actors=tuple(idx.values()), pairs=tuple(pairs),
        values=values if pairs else {}, value=ActionSignals(pairs, values), cost_table=cost_table, discovery_p=discovery_p,
        # Signal reporting profile. Generic physical bindings have no score.
        objective=D.CountObjective(),
        preference=SignalPreference(scenario.false_cost, scenario.signal_count),
        resource_dim=len(axes), rounds=scenario.rounds,
        disclosure=float(scenario.controls.visibility),
        accuracy=1.0 - float(scenario.controls.friction),
        meta={"template": manifest.get("name", "unknown")},
    )
    if not decl:
        b = b.replace_meta(actor_budgets={i: (budgets[i] if isinstance(a.budget,dict) else (a.budget,a.attention if a.attention is not None else a.budget))
                                         for i,a in enumerate(scenario.actors.values())},
                           actor_spaces={idx[name]: scenario.actor_actions(name) for name in actors})
    if decl.get("initial_budget") is not None:
        b = b.replace_meta(initial_budget=decl["initial_budget"])
    overrides = {}
    for slot in SLOTS:
        if slot in decl:
            overrides[slot] = _resolve(decl[slot], slot, hooks, sandbox=sb)
    if overrides:
        b = b.replace(**overrides)
    # Optional simultaneous multi-action / broadcast model. The model lives in
    # Bindings.meta so do() interventions and fork() inherit it copy-on-write.
    if sum(x is not None for x in (decl.get('events'),decl.get('action_model'),manifest.get('events')))>1:
        raise ValueError('ambiguous events declaration')
    events_decl = decl.get("events", decl.get("action_model"))
    if events_decl is None and isinstance(manifest, Mapping):
        events_decl = manifest.get("events")
    model = parse_action_model(events_decl, hooks, sandbox=sb)
    if model is not None:
        if set(model.scopes)-set(b.actions) or any(set(g)-set(b.actions) for g in model.mutex):
            raise ValueError('unknown event action')
        if any(set(g)-set(b.actors) for g in model.groups.values()):
            raise ValueError('unknown event actor')
        b = b.replace_meta(action_model=model)
        # In-game do() operators that a JointResolver may mount at runtime.
        library = {}
        for name, spec in ((events_decl or {}).get("interventions") or {}).items():
            library[str(name)] = parse_interventions(
                spec if isinstance(spec, (list, tuple)) else [spec], hooks,
                sandbox=sb).ops
        if library:
            b = b.replace_meta(intervention_library=library)
    interventions = parse_interventions(decl.get("interventions"), hooks, sandbox=sb)
    from megumi.runtime.world import WorldCompiler
    from megumi.schemas import ScenarioTemplate
    if isinstance(scenario,ScenarioTemplate):
        b=WorldCompiler.compile(scenario).bind(b,scenario,decl,hooks)
    if sb and b.rounds!=scenario.rounds*max(1,len(opts.phases) if opts else 1):
        _sandbox.enforce_limits(sandbox_mode=True,turns=b.rounds)
    if sb:
        b = b.replace_meta(sandbox_menu=True)
    return b, interventions

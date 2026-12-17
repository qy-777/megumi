"""Main-path bridge: make custom Mod hooks and do() interventions take effect.

The legacy ``schemas.simulate`` NumPy path is intentionally left as the default
(zero regression). When a world's manifest declares engine semantics
(``manifest.engine``), the functions here run the *same* mod through the
immutable engine and return compact, JSON-safe summaries that the server
attaches to its normal responses. There is no side channel: simulate / lint /
replay all call through this module with the resolved bindings.

Design invariants
  * factual and counterfactual runs share the coordinate RNG, so a hook or a
    do() operator changes only the coordinates it touches;
  * results are keyed by actor / edge *ids* (not internal indices) so the
    frontend can render them without knowing engine internals;
  * exceptions from custom hooks become structured diagnostics, never a 500.
"""
from __future__ import annotations

from collections import Counter
from typing import Any, Dict, Mapping, Sequence, Tuple

from .adapter import build_runtime, has_custom_engine
from .bindings import Bindings
from .guards import ContractViolation, RuntimeGuard, audit_bindings
from .interventions import do
from .kernel import run as engine_run, replay as engine_replay, terminal_preference
from .multiaction import action_model
from .rng import CoordinateRNG
from .events import describe_events


def _step_fn(b):
    """Whether the declarative simultaneous / broadcast model is active.

    The kernel's phase barrier reads ``meta['action_model']`` itself, so no
    alternative step function is injected here.
    """
    model = action_model(b)
    return bool(model and model.simultaneous)


def _actor_names(s) -> list:
    return list(s.actors)


def _edge_keys(s) -> list:
    return [f"{e.source}->{e.target}" for e in s.edges]


def engine_summary(s, manifest, folder=None, *, seed: int = 20261215,
                   paths: int = 64, guard: bool = True,
                   sandbox: bool | None = None) -> Dict[str, Any]:
    """Run ``paths`` counterfactual episodes of a Mod through the engine.

    Every episode is an independent coordinate stream (``episode_id``), so the
    aggregate reflects the custom hooks / interventions deterministically for a
    fixed seed. The returned dict is JSON-safe and self-describing.
    """
    from .sandbox import enforce_limits
    enforce_limits(sandbox_mode=sandbox, turns=s.rounds, episodes=paths)
    b, seq = build_runtime(s, manifest, folder, sandbox=sandbox)
    g = RuntimeGuard() if guard else None
    sfn = _step_fn(b)
    model = action_model(b)
    actor_names = _actor_names(s)
    edge_keys = _edge_keys(s)
    pref_totals = {name: 0.0 for name in actor_names}
    obj_dim: Dict[str, int] = {}
    obs_counter: Counter = Counter()
    action_counter: Counter = Counter()
    disc_counter: Counter = Counter()
    errors: list = []
    event_log: list = []
    scope_counter: Counter = Counter()
    relay_count = 0

    for ep in range(paths):
        try:
            H = engine_run(b, seed=seed, episode_id=ep, interventions=seq.ops,
                           guard=g, step_fn=None)
        except ContractViolation as exc:
            errors.append(exc.detail)
            break
        if sfn and ep == 0:
            event_log = describe_events(H)
            relay_count = sum(1 for row in event_log if row["relay_from"])
            for row in event_log:
                scope_counter[row["scope"]] += len(row["targets"]) or 1
        for i, name in enumerate(actor_names):
            pref_totals[name] += terminal_preference(b, H, i)
            obj = b.objective(H, i)
            obj_dim[name] = len(obj)
        for rec in H:
            # b.pairs and s.edges share the same order (see adapter.build_runtime).
            for k, pair in enumerate(b.pairs):
                obs_counter[(edge_keys[k], str(rec.observations.get(pair)))] += 1
                disc_counter[(edge_keys[k], int(rec.discoveries.get(pair, 0)))] += 1
            for i, name in enumerate(actor_names):
                action_counter[(name, str(rec.actions.get(i)))] += 1

    def _freq(counter, limit=64):
        return [dict(key=list(k) if isinstance(k, tuple) else str(k), count=n)
                for k, n in counter.most_common(limit)]

    episodes = max(1, paths - len(errors))
    return dict(
        backend="immutable-engine",
        custom=has_custom_engine(manifest),
        seed=seed, paths=paths, rounds=b.rounds,
        interventions=seq.describe(),
        actors=actor_names, edges=edge_keys,
        preference={name: round(v / episodes, 6) for name, v in pref_totals.items()},
        objective_dim=obj_dim,
        observations=_freq(obs_counter),
        discoveries=_freq(disc_counter),
        actions=_freq(action_counter),
        events=dict(enabled=bool(sfn),
                    model=dict(simultaneous=bool(model and model.simultaneous),
                               resource_names=list(b.meta.get("resource_names",())),
                               default_scope=model.default_scope if model else "private",
                               scopes=dict(model.scopes) if model else {},
                               mutex=[list(g) for g in (model.mutex if model else ())],
                               groups={k: list(v) for k, v in
                                       (model.groups.items() if model else {})},
                               ambient_detection=model.ambient_detection if model else 0.0),
                    scopes=dict(scope_counter), relays=relay_count,
                    log=event_log[:200]),
        contract=dict(status="error" if errors else "ok", violations=errors),
    )


def engine_contract(s, manifest, folder=None, *, seed: int = 20261215,
                    steps: int = 2, sandbox: bool | None = None) -> Dict[str, Any]:
    """Static audit + a short guarded run so bad hook *outputs* are caught.

    Complements ``audit_bindings`` (which probes shapes) by actually executing
    the kernel with a RuntimeGuard, locating violations at module/function/t.
    """
    from .sandbox import enforce_limits
    enforce_limits(sandbox_mode=sandbox, turns=s.rounds, episodes=1)
    b, seq = build_runtime(s, manifest, folder, sandbox=sandbox)
    sfn = _step_fn(b)
    try:
        audit = audit_bindings(b)
    except Exception as exc:  # resolution errors are structured too
        return dict(status="error", checks=[],
                    violations=[dict(code="resolution_error",
                                     message=f"{type(exc).__name__}: {exc}")])
    violations = list(audit["violations"])
    runtime_ok = True
    if steps > 0:
        g = RuntimeGuard()
        try:
            engine_run(b, seed=seed, episode_id=0, interventions=seq.ops[:1],
                       guard=g, step_fn=None)
            # Run factual + first operator; the guard inspects every step.
            engine_run(b, seed=seed, episode_id=0, guard=g, step_fn=None)
        except ContractViolation as exc:
            runtime_ok = False
            violations.append(exc.detail)
    status = "error" if (violations or not runtime_ok) else audit["status"]
    return dict(status=status, checks=audit["checks"], violations=violations,
                runtime_steps=steps, interventions=len(seq.ops))


def engine_counterfactual(s, manifest, folder=None, *, seed: int = 20261215,
                          from_step: int = 0, interventions=(),
                          actor: str | None = None,
                          sandbox: bool | None = None) -> Dict[str, Any]:
    """Replay a Mod from ``from_step`` under do() operators via native CRN.

    Returns per-actor decision-preference deltas (single-step regret) and the
    step indices where the counterfactual diverges from the factual trajectory.
    """
    from .adapter import _parse_interventions
    from .adapter import load_hooks
    from .sandbox import enforce_limits
    enforce_limits(sandbox_mode=sandbox, turns=s.rounds, episodes=1)
    b, seq = build_runtime(s, manifest, folder, sandbox=sandbox)
    sfn = _step_fn(b)
    if interventions and isinstance(next(iter(interventions)), dict):
        ops = _parse_interventions(interventions, load_hooks(folder, sandbox=sandbox),
                                    sandbox=sandbox).ops
    else:
        ops = list(interventions)
    factual = engine_run(b, seed=seed, episode_id=0, step_fn=None, interventions=seq.ops)
    ops = [*seq.ops, *ops]
    prefix, branch = engine_replay(b, seed, factual, from_step=from_step,
                                   interventions=ops, step_fn=None)
    names = _actor_names(s)
    deltas: Dict[str, float] = {}
    for i, name in enumerate(names):
        deltas[name] = round(float(terminal_preference(b, branch, i)
                                   - terminal_preference(b, factual, i)), 6)
    diff_steps = [k for k in range(min(len(factual), len(branch)))
                  if factual[k] != branch[k]]
    return dict(backend="immutable-engine", seed=seed, from_step=from_step,
                interventions=[op.name if hasattr(op, "name") else str(op) for op in ops],
                regret=deltas if actor is None else {actor: deltas.get(actor, 0.0)},
                diverged_steps=diff_steps, steps=len(branch))


__all__ = ["engine_summary", "engine_contract", "engine_counterfactual"]

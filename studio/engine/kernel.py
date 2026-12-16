"""The immutable MEGUMI kernel: discrete-step advance, hard guards, append-only history.

Design contract (enforced by construction and by guards.py):
  * ``step()`` contains NO scenario-name branches, NO hard-coded matrix and NO
    preference formula. Every generalization is read from ``Bindings``.
  * For t = 0..T-1, the legal action set is
        A_i(b_it) = { a in A_i : c_i(a) <= b_it }   (component-wise, non-negative)
    and the policy samples only inside that feasible region.
  * D_ij,t = 0 short-circuits: y_ij,t = ∅ ∉ Y (no channel entry).
    D_ij,t = 1 runs the three layers strictly out -> base -> in.
  * Resource settlement: b_{i,t+1} = [b_it - c_i(a_t,H_t) + g_i(H_t,a_t)]_+.
  * History is append-only: H_{t+1} = H_t ⊕ step_record_t (never overwritten).
"""
from __future__ import annotations

from typing import Dict, List, Mapping, Tuple

import numpy as np

from .bindings import Bindings
from .protocols import ABSENT, History, InfoSet, ResourceVec, ShockState, StepRecord
from .rng import (STAGE_ACTION, STAGE_OUT, STAGE_BASE, STAGE_IN, CoordinateRNG)
from .interventions import apply_clamps


def initial_budgets(b: Bindings, amount: float | None = None) -> Dict[int, ResourceVec]:
    """Starting resource vector for each actor (default: 1 per component)."""
    amount = 1.0 if amount is None else amount
    return {i: ResourceVec(tuple(float(amount) for _ in range(b.resource_dim)))
            for i in b.actors}


def legal_actions(b: Bindings, budgets: Mapping[int, ResourceVec], i: int) -> Dict[object, bool]:
    """A_i(b_it): an action is legal iff every cost component fits the budget."""
    mask: Dict[object, bool] = {}
    for a in b.actions:
        c = b.cost(a, (), i, 0)
        mask[a] = all(v >= 0 for v in c.values) and c <= budgets[i]
    if not any(mask.values()):
        # The free silent action must always remain legal (schema invariant).
        raise ValueError(f"empty feasible action set for actor {i}")
    return mask


def step(b: Bindings, H_t: History, budgets: Mapping[int, ResourceVec],
         t: int, rng: CoordinateRNG, *, interventions=(), guard=None) -> StepRecord:
    """Advance exactly one discrete time step and return the new step record.

    ``budgets`` is the resource state carried in from the previous step (or the
    initial state at t=0). The caller appends the returned record to history;
    the kernel itself never mutates ``H_t`` or ``budgets``.
    """
    if not 0 <= t < b.rounds:
        raise ValueError(f"step index {t} outside [0, {b.rounds})")
    if guard is not None:
        guard.pre_step(b, H_t, budgets, t)

    budgets = apply_clamps(budgets, b)

    info_sets: Dict[int, InfoSet] = {}
    shocks: Dict[int, ShockState] = {}
    for i in b.actors:
        info_sets[i] = b.info(H_t, i, t)
        shocks[i] = b.shock(H_t, t, rng.stream(t, 1, actor_i=i))

    actions: Dict[int, object] = {}
    costs: Dict[int, ResourceVec] = {}
    for i in b.actors:
        mask = legal_actions(b, budgets, i)
        if guard is not None:
            guard.pre_policy(b, mask, budgets[i], i, t)
            # Contract #4: equal information sets must induce equal policies.
            guard.check_info_consistency(b.policy, info_sets[i], mask, i, t)
        ctx = dict(t=t, actor=i, budget=budgets[i], info=info_sets[i])
        dist = b.policy(info_sets[i], mask, ctx)
        if guard is not None:
            guard.pre_sample(b, dist, mask, i, t)
        actions[i] = rng.choice(list(dist), list(dist.values()), t, STAGE_ACTION, actor_i=i)
        costs[i] = b.cost(actions[i], H_t, i, t)

    discoveries: Dict[Tuple[int, int], int] = {}
    observations: Dict[Tuple[int, int], object] = {}
    stage_of = {"out": STAGE_OUT, "base": STAGE_BASE, "in": STAGE_IN}
    for (i, j) in b.pairs:
        disc = b.discovery(H_t, actions, shocks[i], i, rng)
        d = int(round(float(disc[(i, j)])))
        discoveries[(i, j)] = d
        if d == 0:
            observations[(i, j)] = ABSENT            # short-circuit: y ∉ Y
            continue
        # D=1: strict cascade out -> base -> in. The input to the first layer
        # is the value signal V(a_t, i, j); each layer's sampled output feeds
        # the next. Sampling is coordinate-deterministic per (t, stage, i, j).
        u = b.value(H_t, actions, i, j, t)
        for layer in ("out", "base", "in"):
            dist = b.channel(u, H_t, actions, shocks[i], i, j, layer, rng)
            if guard is not None:
                guard.pre_channel(b, dist, i, j, layer, t)
            u = rng.choice(list(dist), list(dist.values()), t, stage_of[layer],
                           actor_i=i, target_j=j)
        observations[(i, j)] = u

    new_budgets: Dict[int, ResourceVec] = {}
    for i in b.actors:
        gain = b.gain(H_t, actions, i, t)
        new_budgets[i] = (budgets[i] - costs[i] + gain).clamp_min(0.0)

    record = StepRecord(
        t=t, actions=dict(actions), discoveries=discoveries,
        observations=dict(observations), budgets=dict(new_budgets),
        costs=dict(costs),
        gains={i: b.gain(H_t, actions, i, t) for i in b.actors},
        shocks=dict(shocks), info_sets=dict(info_sets),
    )
    if guard is not None:
        guard.post_step(b, record, H_t, t)
    return record


def advance(b: Bindings, H_t: History, budgets: Mapping[int, ResourceVec],
            t: int, rng: CoordinateRNG, *, interventions=(), guard=None):
    """Append one step: returns (H_{t+1}, budgets_{t+1})."""
    rec = step(b, H_t, budgets, t, rng, interventions=interventions, guard=guard)
    return H_t + (rec,), dict(rec.budgets)


def run(b: Bindings, *, seed: int = 20261215, episode_id: int = 0,
        budgets=None, interventions=(), guard=None) -> History:
    """Run a full episode, returning the immutable history (no mutation)."""
    rng = CoordinateRNG(master_seed=seed, episode_id=episode_id)
    H: History = ()
    bud = dict(budgets) if budgets is not None else initial_budgets(b)
    for t in range(b.rounds):
        H, bud = advance_with_interventions(
            b, H, bud, t, rng, interventions=interventions, guard=guard)
    return H


def advance_with_interventions(b, H_t, bud, t, rng, *, interventions=(), guard=None):
    """Apply an ordered intervention list, then advance one kernel step."""
    eff = b
    for op in interventions:
        eff = op.apply(eff, H_t, t) if hasattr(op, "apply") else op(eff, H_t, t)
    rec = step(eff, H_t, bud, t, rng, guard=guard)
    return H_t + (rec,), dict(rec.budgets)


def terminal_objective(b: Bindings, H_T: History, i: int):
    return b.objective(H_T, i)


def terminal_preference(b: Bindings, H_T: History, i: int) -> float:
    """s_i(H_T, i): decoupled from u_i -- the kernel never assumes monotonicity."""
    return b.preference(H_T, i)


__all__ = ["initial_budgets", "legal_actions", "step", "advance", "run",
           "advance_with_interventions", "terminal_objective", "terminal_preference"]

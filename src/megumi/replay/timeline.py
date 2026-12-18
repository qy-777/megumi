"""Immutable, copy-on-write timeline with zero-copy counterfactual forks.

A ``Timeline`` is a snapshot of an immutable history plus the resource state
at its tip. ``fork(at_step)`` creates a branch that reuses the shared prefix
(no array copies) and re-runs from ``at_step`` under new bindings/interventions.
This is the single primitive behind single-step regret attribution, save/load
rewrites and solver counterfactual replay.

The unified replay primitive is ``replay(from_step, interventions)``: it
delegates to ``kernel.replay`` (native CRN) and returns a second ``Timeline``
whose prefix is literally the same StepRecord objects as the source. Regret,
branch rewind and solver what-if all route through it.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Tuple

from megumi.kernel.bindings import Bindings
from megumi.kernel.kernel import advance_record, initial_budgets, step
from megumi.kernel.protocols import History, ResourceVec, StepRecord, WorldState
from megumi.kernel.rng import CoordinateRNG, for_world, validate_episode


@dataclass(frozen=True)
class Timeline:
    """An immutable history snapshot; every mutating method returns a new one."""

    bindings: Bindings
    history: History = ()
    budgets: Mapping[int, ResourceVec] = field(default_factory=dict)
    rng: CoordinateRNG = field(default_factory=CoordinateRNG)
    step_fn: Any = None   # optional alternative kernel (default: phase barrier)
    world_state: WorldState = field(default_factory=WorldState)

    @classmethod
    def start(cls, b: Bindings, amount: float | None = None,
              rng: CoordinateRNG | None = None, step_fn=None) -> "Timeline":
        if b.meta.get('requires_initialization') and 'sample_coordinate' not in b.meta:
            raise ValueError('initialize sampled worlds through World.session')
        return cls(bindings=b, history=(), budgets=initial_budgets(b, amount),
                   rng=rng or for_world(b, 20261215), step_fn=step_fn,
                   world_state=WorldState().patch(b.meta.get("initial_state", {})))

    @property
    def t(self) -> int:
        """Next step index (= length of the shared history)."""
        return len(self.history)

    def _replay_budgets(self) -> Dict[int, ResourceVec]:
        """Reconstruct the budget state at the tip from the append-only history."""
        if self.budgets:
            return dict(self.budgets)
        return initial_budgets(self.bindings)

    def advance(self, *, interventions=(), guard=None,
                episode_id: int | None = None) -> "Timeline":
        """Append one step; returns a NEW timeline. Original is untouched."""
        if episode_id is not None:
            validate_episode(episode_id)
        t = self.t
        b = self.bindings
        if 'sample_coordinate' in b.meta and episode_id not in (None, self.rng.episode_id):
            raise ValueError('start a new sampled session for changed coordinates')
        if self.world_state.terminated:
            return self            # Terminate effect: no further steps on this branch
        rng = self.rng.replace_episode(episode_id) if episode_id is not None else self.rng
        # Fixed-patch counterfactuals retain realized external transfers.
        ws=self.world_state
        if b.meta.get("fixed_transfers"):
            from megumi.schemas.continuation import replay_boundary
            ws=replay_boundary(self,b.meta["fixed_transfers"],strict=False).world_state
        rec = advance_record(b, self.history, self._replay_budgets(), t, rng,
                             interventions=interventions, guard=guard,
                             step_fn=self.step_fn, world_state=ws)
        new_history = self.history + (rec,)     # tuple concat: O(1) prefix share
        return Timeline(bindings=self.bindings, history=new_history,
                        budgets=dict(rec.budgets), rng=rng, step_fn=self.step_fn,
                        world_state=rec.world_state or WorldState(t + 1))

    def run(self, steps: int, *, interventions=(), guard=None,
            episode_id: int | None = None) -> "Timeline":
        if episode_id is not None:
            validate_episode(episode_id)
        out = self
        for _ in range(steps):
            nxt = out.advance(interventions=interventions, guard=guard,
                              episode_id=episode_id)
            if nxt is out:         # terminated branch stays frozen
                break
            out = nxt
        return out

    def prefix(self, at_step: int) -> "Timeline":
        """Stop before the indexed decision. Never sample the suffix."""
        if not 0 <= at_step <= self.t:
            raise ValueError('prefix outside history')
        history=self.history[:at_step]
        state=history[-1].world_state if history else WorldState(state=self.bindings.meta.get('initial_state',{}))
        return Timeline(bindings=self.bindings,history=history,budgets=self._budgets_at(history),
                        rng=self.rng,step_fn=self.step_fn,world_state=state)

    def fork(self, at_step: int, *, bindings: Bindings | None = None,
             interventions=(), guard=None, episode_id: int | None = None) -> "Timeline":
        """Zero-copy fork from a shared prefix at ``at_step``.

        The prefix ``history[:at_step]`` is shared by reference. The budget
        state is reconstructed from the prefix tip, and the branch re-runs from
        ``at_step`` with the given bindings / interventions. The parent timeline
        is never modified.
        """
        if not 0 <= at_step <= len(self.history):
            raise ValueError(f"at_step {at_step} outside [0, {len(self.history)}]")
        prefix = self.history[:at_step]
        if episode_id is not None:
            validate_episode(episode_id)
        base_b = bindings or self.bindings
        if 'sample_coordinate' in self.bindings.meta and (
                base_b.meta.get('sample_coordinate') != self.bindings.meta['sample_coordinate']
                or base_b.meta.get('streams') != self.bindings.meta['streams']
                or episode_id not in (None, self.rng.episode_id)):
            raise ValueError('start a new sampled session for changed coordinates')
        budget_state = self._budgets_at(prefix)
        state_at = prefix[-1].world_state if prefix else WorldState(state=base_b.meta.get('initial_state',{}))
        state_at = state_at or WorldState()
        rng = self.rng.replace_episode(episode_id) if episode_id is not None else self.rng
        branch = Timeline(bindings=base_b, history=prefix, budgets=budget_state,
                          rng=rng, step_fn=self.step_fn, world_state=state_at)
        return branch.run(len(self.history) - at_step,
                          interventions=interventions, guard=guard)

    def replay(self, from_step: int, *, interventions=(), guard=None,
               episode_id: int | None = None) -> "Timeline":
        """Unified counterfactual replay via native coordinate RNG.

        Re-runs from ``from_step`` (inclusive) under ``interventions`` while the
        shared prefix is kept by reference. Unlike ``fork`` this uses
        ``kernel.replay`` so RNG coordinates at untouched steps are identical
        to the original run -- the primitive used by regret attribution.
        """
        from megumi.kernel.kernel import replay as kernel_replay
        if not 0 <= from_step <= len(self.history):
            raise ValueError(f"from_step {from_step} outside [0, {len(self.history)}]")
        eid = self.rng.episode_id if episode_id is None else episode_id
        if self.rng.actor_ids:
            return self.fork(from_step,interventions=interventions,guard=guard,episode_id=eid)
        _, full = kernel_replay(self.bindings, self.rng.master_seed, self.history,
                                from_step=from_step, interventions=interventions,
                                guard=guard, episode_id=eid,
                                step_fn=self.step_fn)
        return Timeline(bindings=self.bindings, history=full,
                        budgets=dict(full[-1].budgets) if full else {},
                        rng=self.rng.replace_episode(eid), step_fn=self.step_fn,
                        world_state=(full[-1].world_state if full
                                     else WorldState()) or WorldState())

    def regret_at(self, from_step: int, actor: int, *, interventions=(),
                  guard=None) -> float:
        """Single-step regret: Δs_i from replaying at ``from_step``.

        s_i is the scalar decision preference (decoupled from u_i). A positive
        delta means the counterfactual policy at that step improved the score.
        """
        from megumi.kernel.kernel import terminal_preference
        base_score = terminal_preference(self.bindings, self.history, actor)
        branch = self.replay(from_step, interventions=interventions, guard=guard)
        cf_score = terminal_preference(self.bindings, branch.history, actor)
        return float(cf_score - base_score)

    def _budgets_at(self, prefix: History) -> Dict[int, ResourceVec]:
        if not prefix:
            return initial_budgets(self.bindings)
        return dict(prefix[-1].budgets)

    def observations(self, pair):
        return [rec.observations.get(pair) for rec in self.history]

    def actions_of(self, i: int):
        return [rec.actions.get(i) for rec in self.history]

    def diff(self, other: "Timeline") -> List[int]:
        """Step indices where two timelines' records differ (shared prefix skipped)."""
        n = min(len(self.history), len(other.history))
        return [t for t in range(n) if self.history[t] != other.history[t]]


__all__ = ["Timeline"]

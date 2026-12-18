"""One-click counterfactual comparison layered on ``Timeline`` (native CRN).

``CounterfactualRunner(base_history, at_step, overrides)`` forks the immutable
prefix at ``at_step`` and re-runs to the terminal step under the SAME
``CoordinateRNG`` coordinates, so unchanged coordinates keep identical draws.
It returns a structured, JSON-stable ``TimelineDiff`` carrying Δu_i, Δs_i, the
first behavioural divergence step and the key observation differences.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Dict, Hashable, Mapping, Sequence, Tuple

from megumi._declarations import _parse_interventions
from megumi.kernel.bindings import Bindings
from megumi.kernel.kernel import terminal_objective, terminal_preference
from megumi.kernel.protocols import History, WorldState
from megumi.replay.bundle import scripted_bindings
from megumi.kernel.rng import CoordinateRNG
from megumi.replay.timeline import Timeline


def _split_overrides(raw, *, sandbox: bool | None = None):
    """Return (action_map, intervention_ops) from the accepted override forms."""
    actions: Dict[Tuple[int, int], Tuple[Hashable, ...]] = {}
    descriptors = []
    if raw is None:
        return actions, ()
    if isinstance(raw, Mapping):
        if "actions" in raw and isinstance(raw["actions"], (list, tuple)):
            descriptors = []
            for row in raw["actions"]:
                if not isinstance(row, Mapping):
                    continue
                t, actor = int(row.get("t", 0)), int(row.get("actor", 0))
                ids = row.get("actions", row.get("action"))
                ids = ids if isinstance(ids, (list, tuple)) else ([] if ids is None else [ids])
                actions[(t, actor)] = tuple(ids)
        if "interventions" in raw:
            descriptors = list(raw["interventions"])
        if not actions and not descriptors and any(
                isinstance(k, (tuple, list)) for k in raw):
            for key, value in raw.items():
                if isinstance(key, (tuple, list)) and len(key) == 2:
                    t, actor = int(key[0]), int(key[1])
                    ids = value if isinstance(value, (list, tuple)) else (value,)
                    actions[(t, actor)] = tuple(ids)
        return actions, tuple(_parse_interventions(descriptors, None,
                                                   sandbox=sandbox).ops)
    if isinstance(raw, (list, tuple)):
        rows = [x for x in raw if isinstance(x, Mapping)]
        return actions, tuple(_parse_interventions(rows, None, sandbox=sandbox).ops)
    raise ValueError(f"unsupported counterfactual override: {type(raw).__name__}")


@dataclass(frozen=True)
class TimelineDiff:
    """Structured, deterministic comparison of factual vs counterfactual."""

    at_step: int
    master_seed: int
    episode_id: int
    delta_U: Dict[str, Tuple[float, ...]]
    delta_s: Dict[str, float]
    first_divergence_step: int | None
    observation_differences: Tuple[Dict[str, Any], ...]
    prefix_identical: bool
    base_steps: int
    branch_steps: int

    def to_dict(self) -> Dict[str, Any]:
        return dict(at_step=self.at_step, master_seed=self.master_seed,
                    episode_id=self.episode_id,
                    delta_U={k: list(v) for k, v in sorted(self.delta_U.items())},
                    delta_s={k: v for k, v in sorted(self.delta_s.items())},
                    first_divergence_step=self.first_divergence_step,
                    observation_differences=[dict(x) for x in self.observation_differences],
                    prefix_identical=self.prefix_identical,
                    base_steps=self.base_steps, branch_steps=self.branch_steps)

    def to_json(self) -> str:
        """Canonical text: repeated runs must match character for character."""
        return json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False,
                          separators=(",", ":"))


class CounterfactualRunner:
    """Fork at ``at_step`` and run to the terminal step under locked CRN."""

    def __init__(self, base_history: History, at_step: int,
                 override_actions_or_interventions=None, *, bindings: Bindings,
                 seed: int = 20261215, episode_id: int = 0,
                 sandbox: bool | None = None, base_ops=()):
        if not 0 <= at_step <= len(base_history):
            raise ValueError(f"at_step {at_step} outside [0, {len(base_history)}]")
        self.base_history = base_history
        self.at_step = at_step
        self.bindings = bindings
        self.seed = seed
        self.episode_id = episode_id
        self.sandbox = sandbox
        self.action_map, self.ops = _split_overrides(
            override_actions_or_interventions, sandbox=sandbox)

        self.ops = tuple(base_ops) + tuple(self.ops)

    def _base_timeline(self) -> Timeline:
        last = self.base_history[-1] if self.base_history else None
        return Timeline(bindings=self.bindings, history=self.base_history,
                        budgets=dict(last.budgets) if last else {},
                        rng=CoordinateRNG(self.seed, self.episode_id,self.bindings.meta.get("stable_ids",())),
                        world_state=(last.world_state if last else None) or WorldState())

    def branch(self) -> Timeline:
        base = self._base_timeline()
        b = (scripted_bindings(self.bindings, self.action_map)
             if self.action_map else self.bindings)
        if self.action_map:
            # fork() shares the prefix by reference and re-runs the suffix with
            # the same coordinate RNG object (same master_seed / episode_id).
            return base.fork(self.at_step, bindings=b, interventions=self.ops)
        return base.replay(self.at_step, interventions=self.ops)

    def run(self) -> TimelineDiff:
        base, branch = self._base_timeline(), self.branch()
        H0, H1 = base.history, branch.history
        delta_U, delta_s = {}, {}
        for actor in self.bindings.actors:
            if self.bindings.objective is not None:
                u0 = tuple(float(x) for x in terminal_objective(self.bindings, H0, actor))
                u1 = tuple(float(x) for x in terminal_objective(self.bindings, H1, actor))
                n = max(len(u0), len(u1))
                u0, u1 = u0 + (0.0,) * (n - len(u0)), u1 + (0.0,) * (n - len(u1))
                delta_U[str(actor)] = tuple(round(a - b, 9) for a, b in zip(u1, u0))
            if self.bindings.preference is None:
                continue
            delta_s[str(actor)] = round(
                float(terminal_preference(self.bindings, H1, actor)
                      - terminal_preference(self.bindings, H0, actor)), 9)
        diverged = base.diff(branch)
        obs_diff = []
        for t in range(self.at_step, min(len(H0), len(H1))):
            keys = set(H0[t].observations) | set(H1[t].observations)
            for key in sorted(keys, key=str):
                a, c = H0[t].observations.get(key), H1[t].observations.get(key)
                if a != c:
                    obs_diff.append(dict(t=t, pair=f"{key[0]}:{key[1]}",
                                         factual=str(a), counterfactual=str(c)))
        return TimelineDiff(
            at_step=self.at_step, master_seed=self.seed,
            episode_id=self.episode_id, delta_U=delta_U, delta_s=delta_s,
            first_divergence_step=diverged[0] if diverged else None,
            observation_differences=tuple(obs_diff),
            prefix_identical=H0[:self.at_step] == H1[:self.at_step],
            base_steps=len(H0), branch_steps=len(H1))


__all__ = ["CounterfactualRunner", "TimelineDiff"]

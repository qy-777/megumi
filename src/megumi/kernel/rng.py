"""Coordinate-deterministic (counter-based) random numbers -- native CRN.

Every random draw is keyed by the coordinate
``(master_seed, episode_id, t, stage, actor_i, target_j)`` rather than by the
position in a global sequential stream. Consequence: rewriting a single step's
action or a single edge in a counterfactual branch leaves the random stream at
all *other* coordinates byte-for-byte identical. This is the engine-level
primitive that makes single-step regret attribution and do()-replay stable
without re-sampling the whole trajectory.

Pure NumPy: no torch, no global RNG state, no dependence on call order.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Dict, Hashable, Sequence

import numpy as np

from .protocols import CounterfactualRNG

# Stable stage codes. Callers may pass any int, but named stages avoid collisions.
STAGE_SHOCK = 1
STAGE_LEGAL = 2
STAGE_ACTION = 3
STAGE_DISCOVERY = 4
STAGE_OUT = 5
STAGE_BASE = 6
STAGE_IN = 7
STAGE_BUNDLE = 8    # sampling an action bundle (simultaneous multi-action)
STAGE_RELAY = 9     # optional relay/forwarding draws


STAGE_VERIFY = 10
STAGE_EXECUTION = 11
STAGE_OBJECTIVE = 12
STAGE_DISTORTION = 13
STAGE_AUDIT = 14


def stable_id(name):
    from hashlib import blake2b
    return int.from_bytes(blake2b(name.encode(),digest_size=8,person=b"studio-id").digest(),"big")


def validate_seed(seed):
    if type(seed) is not int or not 0 <= seed < 2**64:
        raise ValueError('expected unsigned 64-bit integer seed')


def validate_episode(episode):
    if type(episode) is not int or not 0 <= episode < 2**32:
        raise ValueError('expected unsigned 32-bit integer episode_id')


def for_world(b,seed,episode=0):
    if (b.meta.get('requires_initialization') or 'sample_coordinate' in b.meta) and (
            b.meta.get('sample_coordinate') != (seed, episode)):
        raise ValueError('use a session initialized for this seed and episode')
    return CoordinateRNG(seed,episode,b.meta.get("stable_ids",()),b.meta.get("streams",()))


def _derive_seed(master_seed: int, episode_id: int, t: int, stage: int,
                 actor_i: int, target_j: int, event_idx: int = -1) -> int:
    """Derive a 64-bit seed from a coordinate via a collision-resistant hash.

    ``event_idx`` is appended to the coordinate *only when non-negative*, so a
    single-action run (the default) derives byte-identical seeds to the
    classic 6-field coordinate. Multi-action / broadcast runs get one
    independent stream per event index, keeping fork/replay aligned.
    """
    payload = f"{master_seed}|{episode_id}|{t}|{stage}|{actor_i}|{target_j}"
    if event_idx >= 0:
        payload += f"|{event_idx}"
    digest = hashlib.blake2b(payload.encode("ascii"), digest_size=8,
                             person=b"megumi-crn").digest()
    return int.from_bytes(digest, "big")


@dataclass(frozen=True)
class CoordinateRNG:
    """A counter-based RNG factory; ``stream()`` returns an isolated generator.

    Two ``CoordinateRNG`` objects with equal fields produce identical streams,
    and streams for distinct coordinates are statistically independent. Streaming
    order never matters: requesting stage 7 before stage 3 does not shift either.
    """

    master_seed: int = 20261215
    episode_id: int = 0
    actor_ids: tuple = ()
    streams: tuple = ()  # initial, policy, channel

    def __post_init__(self) -> None:
        validate_seed(self.master_seed)
        validate_episode(self.episode_id)
        if type(self.streams) is not tuple or len(self.streams) not in (0, 3):
            raise ValueError('expected zero or three stream seeds')
        for seed in self.streams:
            validate_seed(seed)

    def seed_for(self, t: int, stage: int, actor_i: int = -1, target_j: int = -1,
                 event_idx: int = -1) -> int:
        if self.actor_ids:
            if actor_i>=0:
                actor_i=self.actor_ids[actor_i]
            if target_j>=0:
                target_j=self.actor_ids[target_j]
        seed = self.master_seed
        if self.streams:
            if stage == STAGE_OBJECTIVE:
                seed = self.streams[0]
            elif stage in (STAGE_ACTION, STAGE_BUNDLE, STAGE_VERIFY):
                seed = self.streams[1]
            elif stage in (STAGE_OUT, STAGE_BASE, STAGE_IN):
                seed = self.streams[2]
        return _derive_seed(seed, self.episode_id, t, stage,
                            actor_i, target_j, event_idx)

    def stream(self, t: int, stage: int, actor_i: int = -1,
               target_j: int = -1, event_idx: int = -1) -> np.random.Generator:
        return np.random.default_rng(
            self.seed_for(t, stage, actor_i, target_j, event_idx)
        )

    def uniform(self, t: int, stage: int, actor_i: int = -1, target_j: int = -1,
                event_idx: int = -1) -> float:
        if not self.actor_ids or not self.episode_id:
            return float(self.stream(t, stage, actor_i, target_j, event_idx).random())
        return float(self.uniform_batch(1,t,stage,actor_i,target_j,event_idx)[0])

    def uniform_batch(self, size, t, stage, actor_i=-1, target_j=-1, event_idx=-1):
        """One scalar per episode on a PCG64 coordinate lane, invariant to chunk size.
        Multi-draw hook streams remain separately keyed by episode via stream().
        """
        if not self.actor_ids or size < 1 or self.episode_id + size > 2**32:
            raise ValueError('invalid compiled coordinate range')
        base = self.replace_episode(0).stream(t, stage, actor_i, target_j, event_idx)
        base.bit_generator.advance(self.episode_id)
        return base.random(size)

    def choice(self, options: Sequence[Hashable], probs: Sequence[float],
               t: int, stage: int, actor_i: int = -1, target_j: int = -1,
               event_idx: int = -1) -> Hashable:
        """Sample from a discrete distribution using this exact coordinate."""
        p = np.asarray(probs, dtype=float)
        if self.actor_ids and self.episode_id:
            if not len(p) or not np.isfinite(p).all() or (p < 0).any() or abs(p.sum()-1)>1.5e-8:
                raise ValueError("invalid distribution")
            cdf = p.cumsum()
            u = self.uniform(t, stage, actor_i, target_j, event_idx)
            return options[int(np.searchsorted(cdf/cdf[-1],u,side='right'))]
        rng = self.stream(t, stage, actor_i, target_j, event_idx)
        # Index the original sequence: tuples/ActionEvent bundles must survive
        # intact (np.asarray would silently reshape equal-length bundles).
        return options[int(rng.choice(len(options), p=p))]

    def for_event(self, event_idx: int):
        """A view whose coordinates are pinned to one action event index.

        ``for_event(-1)`` returns the base RNG itself: the classic
        single-action path therefore keeps its exact 6-field coordinates.
        """
        return self if event_idx < 0 else EventRNG(self, event_idx)

    def replace_episode(self, episode_id: int) -> "CoordinateRNG":
        return CoordinateRNG(self.master_seed, episode_id,self.actor_ids,self.streams)


@dataclass(frozen=True)
class EventRNG:
    """Coordinate RNG scoped to one ``event_idx``.

    Existing discovery / channel hooks accept ``rng`` and call
    ``stream/uniform/choice`` with their usual arguments; this view appends the
    event index automatically so each simultaneous event owns an independent
    random stream while the unchanged coordinates stay CRN-aligned.
    """

    base: CoordinateRNG
    event_idx: int

    @property
    def master_seed(self) -> int:
        return self.base.master_seed

    @property
    def episode_id(self) -> int:
        return self.base.episode_id

    def seed_for(self, t: int, stage: int, actor_i: int = -1,
                 target_j: int = -1) -> int:
        return self.base.seed_for(t, stage, actor_i, target_j, self.event_idx)

    def stream(self, t: int, stage: int, actor_i: int = -1,
               target_j: int = -1) -> np.random.Generator:
        return self.base.stream(t, stage, actor_i, target_j, self.event_idx)

    def uniform(self, t: int, stage: int, actor_i: int = -1, target_j: int = -1) -> float:
        return self.base.uniform(t, stage, actor_i, target_j, self.event_idx)

    def choice(self, options, probs, t: int, stage: int, actor_i: int = -1,
               target_j: int = -1):
        return self.base.choice(options, probs, t, stage, actor_i, target_j,
                                self.event_idx)

    def for_event(self, event_idx: int) -> "EventRNG":
        return EventRNG(self.base, event_idx)


# Runtime-checkable protocol conformance is structural; assert shape in tests.
assert isinstance(CoordinateRNG(), CounterfactualRNG)


def stream_cache(rng: CoordinateRNG, coordinates) -> Dict[tuple, np.random.Generator]:
    """Materialise streams for a set of coordinates (useful for batched replay)."""
    return {
        tuple(c): rng.stream(*c) for c in coordinates
    }


__all__ = ["CoordinateRNG", "EventRNG", "STAGE_SHOCK", "STAGE_LEGAL",
           "STAGE_ACTION", "STAGE_DISCOVERY", "STAGE_OUT", "STAGE_BASE",
           "STAGE_IN", "STAGE_BUNDLE", "STAGE_RELAY", "STAGE_VERIFY", "STAGE_EXECUTION", "STAGE_OBJECTIVE", "stream_cache"]

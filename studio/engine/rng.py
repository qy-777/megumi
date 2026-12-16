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


def _derive_seed(master_seed: int, episode_id: int, t: int, stage: int,
                 actor_i: int, target_j: int) -> int:
    """Derive a 64-bit seed from a coordinate via a collision-resistant hash."""
    payload = f"{master_seed}|{episode_id}|{t}|{stage}|{actor_i}|{target_j}".encode("ascii")
    digest = hashlib.blake2b(payload, digest_size=8, person=b"megumi-crn").digest()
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

    def __post_init__(self) -> None:
        if not (0 <= self.master_seed < 2**64):
            raise ValueError("master_seed out of range")
        if not (0 <= self.episode_id < 2**32):
            raise ValueError("episode_id out of range")

    def seed_for(self, t: int, stage: int, actor_i: int = -1, target_j: int = -1) -> int:
        return _derive_seed(self.master_seed, self.episode_id, t, stage, actor_i, target_j)

    def stream(self, t: int, stage: int, actor_i: int = -1,
               target_j: int = -1) -> np.random.Generator:
        return np.random.default_rng(
            self.seed_for(t, stage, actor_i, target_j)
        )

    def uniform(self, t: int, stage: int, actor_i: int = -1, target_j: int = -1) -> float:
        return float(self.stream(t, stage, actor_i, target_j).random())

    def choice(self, options: Sequence[Hashable], probs: Sequence[float],
               t: int, stage: int, actor_i: int = -1, target_j: int = -1) -> Hashable:
        """Sample from a discrete distribution using this exact coordinate."""
        rng = self.stream(t, stage, actor_i, target_j)
        arr = np.asarray(options, dtype=object)
        p = np.asarray(probs, dtype=float)
        return arr[int(rng.choice(len(arr), p=p))]

    def replace_episode(self, episode_id: int) -> "CoordinateRNG":
        return CoordinateRNG(self.master_seed, episode_id)


# Runtime-checkable protocol conformance is structural; assert shape in tests.
assert isinstance(CoordinateRNG(), CounterfactualRNG)


def stream_cache(rng: CoordinateRNG, coordinates) -> Dict[tuple, np.random.Generator]:
    """Materialise streams for a set of coordinates (useful for batched replay)."""
    return {
        tuple(c): rng.stream(*c) for c in coordinates
    }


__all__ = ["CoordinateRNG", "STAGE_SHOCK", "STAGE_LEGAL", "STAGE_ACTION",
           "STAGE_DISCOVERY", "STAGE_OUT", "STAGE_BASE", "STAGE_IN", "stream_cache"]

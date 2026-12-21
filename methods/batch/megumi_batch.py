"""Trusted offline channel sampling for fixed plans in standard static worlds."""

import json
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

import numpy as np

import megumi
from megumi import HostSession, World
from megumi.kernel.defaults import MarginalDiscovery
from megumi.kernel.protocols import ABSENT, CONTACT
from megumi.kernel.rng import (
    STAGE_BASE,
    STAGE_DISCOVERY,
    STAGE_IN,
    STAGE_OUT,
    CoordinateRNG,
)
from megumi.runtime.documents import decode

_ENGINE = "14e95bd0091f34564c460e11de99d2af00ec03ab1ef0ef045cb211fca1360e62"
MISSING = -1
ERASED = -2


class Event(NamedTuple):
    schedule: int
    step: int
    source: str
    target: str
    event: int
    action: str
    attempted: bool
    data: bytes

    @property
    def trace(self):
        """Read-only int64 [coordinate, V/x/u/y]. Missing gates have four -1."""
        return np.frombuffer(self.data, dtype="<i8").reshape(-1, 4)


class Batch(NamedTuple):
    key: str
    config_hash: str
    events: tuple[Event, ...]
    checksum: str


def _check_engine():
    root = Path(megumi.__file__).parent
    h = sha256()
    for n in sorted(root.rglob("*.py"), key=lambda p: p.as_posix()):
        h.update(
            n.relative_to(root).as_posix().encode()
            + b"\0"
            + n.read_text("utf8").encode()
            + b"\0"
        )
    if h.hexdigest() != _ENGINE:
        raise ValueError("unreviewed engine sources")


def _check_world(w):
    opts = w.rules.runtime
    if opts:
        extra = set(opts.model_dump(exclude_defaults=True)) - {
            "joint",
            "systems",
            "mutex",
        }
        if extra or (
            opts.systems
            and set(opts.systems.model_dump(exclude_defaults=True))
            - {"shared_expression"}
        ):
            raise ValueError("unsupported runtime")
    if (
        w.bindings.meta.get("joint", ({}, {}))[1]
        or any(a.distortion for a in w.rules.actors.values())
        or type(w.bindings.discovery) is not MarginalDiscovery
        or w.bindings.discovery.copula != "independent"
    ):
        raise ValueError("requires static channels and independent detection")


def _digest(key, config, events):
    h = sha256(json.dumps([key, config]).encode())
    for e in events:
        h.update(json.dumps([*e[:-1], len(e.data)]).encode())
        h.update(e.data)
    return h.hexdigest()


def _lanes(seeds, episodes, ids):
    """Coalesce only consecutive episodes of a common master seed."""
    by_seed = defaultdict(lambda: defaultdict(list))
    for k, (s, e) in enumerate(zip(seeds, episodes, strict=True)):
        CoordinateRNG(s, e, ids)
        by_seed[s][e].append(k)
    for s, index in by_seed.items():
        order = sorted(index)
        start = 0
        for end in range(1, len(order) + 1):
            if end == len(order) or order[end] != order[end - 1] + 1:
                yield (
                    CoordinateRNG(s, order[start], ids),
                    [index[e] for e in order[start:end]],
                )
                start = end


def _draw(lanes, count, coord):
    values = np.empty(count)
    for rng, indices in lanes:
        if len(indices) == 1:
            value = rng.uniform(*coord)
            if len(indices[0]) == 1:
                values[indices[0][0]] = value
            else:
                values[indices[0]] = value
        else:
            for dest, x in zip(
                indices, rng.uniform_batch(len(indices), *coord), strict=True
            ):
                values[dest] = x
    return values


def _encode(x):
    return MISSING if x == ABSENT else ERASED if x == CONTACT else x


def _apply(dist, indices, coord, draw, out):
    # A point mass cannot change a later draw on these coordinate streams.
    # CoordinateRNG.choice normalizes by the last cumulative value.
    p = np.asarray(list(dist.values()), dtype=float)
    if not np.isfinite(p).all() or (p < 0).any() or abs(p.sum() - 1) > 1.49e-8:
        raise ValueError("invalid channel probabilities")
    options = np.array([_encode(x) for x in dist], dtype=np.int64)
    if np.count_nonzero(p) == 1:
        out[indices] = options[p.argmax()]
    else:
        cdf = p.cumsum()
        out[indices] = options[
            np.searchsorted(cdf / cdf[-1], draw(coord)[indices], side="right")
        ]


def _expand(w, jobs, lanes, count):
    b = w.bindings
    names = tuple(w.rules.actors)
    groups = b.meta.get("joint", ({}, {}))[0]
    shared = b.meta.get("shared_expression", ())
    cache = {}

    def draw(coord):
        if coord not in cache:
            cache[coord] = _draw(lanes, count, coord)
        return cache[coord]

    for number, job in enumerate(jobs):
        host = HostSession(w, seed=0)
        for t, plans in enumerate(job):
            host.advance(step=t, plans=plans)
        history = w.replay(host.export())
        for rec in history:
            t = rec.t
            actions = {
                (i, ev.event_idx): ev.action_id
                for i, events in rec.events.items()
                for ev in events
            }
            for i, j, e in sorted(rec.event_observations):
                action = actions[i, e]
                a = {**rec.actions, i: action}
                v = b.value(history[:t], a, i, j, t)
                p = b.discovery.p[i, j]
                tr = np.full((count, 4), MISSING, dtype="<i8")
                if v != ABSENT and p:
                    if p == 1:
                        tr[:, 0] = v
                    else:
                        tr[draw((t, STAGE_DISCOVERY, i, j, e)) < p, 0] = v
                    for col, (layer, stage) in enumerate(
                        (("out", STAGE_OUT), ("base", STAGE_BASE), ("in", STAGE_IN))
                    ):
                        group = groups.get((i, j, layer))
                        target = -1 if layer == "out" and i in shared else j
                        coord = (
                            (t, stage, i, target, e)
                            if group is None
                            else (t, stage, -1, -1, group)
                        )
                        for x in np.unique(tr[:, col]):
                            if x == MISSING:
                                continue
                            dist = b.channel(
                                CONTACT if x == ERASED else int(x),
                                history[:t],
                                a,
                                rec.shocks[i],
                                i,
                                j,
                                layer,
                                None,
                            )
                            _apply(dist, tr[:, col] == x, coord, draw, tr[:, col + 1])
                yield Event(
                    number, t, names[i], names[j], e, action, v != ABSENT, tr.tobytes()
                )


def sample(source, schedules, seeds, *, episodes=None, reuse=None):
    """Return private audit traces. Reject stale, damaged or unsupported inputs."""
    _check_engine()
    seeds = list(seeds)
    episodes = [0] * len(seeds) if episodes is None else list(episodes)
    if (
        type(source) is not str
        or not seeds
        or type(schedules) is not list
        or not schedules
    ):
        raise ValueError("expected world text, schedules and seed coordinates")
    for job in schedules:
        if type(job) is not list or any(
            type(plan) is not dict
            or any(
                type(k) is not str
                or type(v) is not list
                or any(type(x) is not str for x in v)
                for k, v in plan.items()
            )
            for plan in job
        ):
            raise ValueError("expected lists of explicit plans")
    if {"engine", "hooks"} & decode(source, "world.yaml").keys():
        raise ValueError("inline engine or hooks unsupported")
    w = World.from_yaml(source)
    _check_world(w)
    lanes = list(_lanes(seeds, episodes, w.bindings.meta["stable_ids"]))
    payload = json.dumps(
        [
            _ENGINE,
            sha256(Path(__file__).read_bytes()).hexdigest(),
            np.__version__,
            source,
            schedules,
            seeds,
            episodes,
        ]
    )
    key = sha256(payload.encode()).hexdigest()
    if reuse is not None:
        if (
            type(reuse) is not Batch
            or key != reuse.key
            or w.config_hash != reuse.config_hash
            or type(reuse.events) is not tuple
            or any(
                type(e) is not Event
                or type(e.data) is not bytes
                or len(e.data) != 32 * len(seeds)
                for e in reuse.events
            )
            or reuse.checksum != _digest(key, w.config_hash, reuse.events)
        ):
            raise ValueError("stale or damaged channel batch")
        return reuse
    # Execute the same snapshot as was hashed even if the caller edits a plan.
    events = tuple(_expand(w, json.loads(payload)[4], lanes, len(seeds)))
    return Batch(key, w.config_hash, events, _digest(key, w.config_hash, events))

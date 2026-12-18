"""Read the realized channel trace without re-executing Mod callbacks."""
from __future__ import annotations

from typing import Any, Dict, Hashable, List, Mapping, Sequence, Tuple

from .protocols import ABSENT, CONTACT, EventRef, History, InfoSet
from .rng import (CoordinateRNG, STAGE_BASE, STAGE_IN, STAGE_OUT)

LABELS = ("accurate", "distorted", "content_missing", "unobserved", "relayed")
INTERNAL_TAGS = ()  # Only the host can classify a cost as internal.
STAGE_OF = {"out": STAGE_OUT, "base": STAGE_BASE, "in": STAGE_IN}


def extract_misreading_chains(history: History, *, bindings=None,
                              seed: int = 20261215,
                              episode_id: int = 0) -> List[Dict[str, Any]]:
    """One chain per (event, receiver) with a precise misreading label."""

    chains: List[Dict[str, Any]] = []
    for t, rec in enumerate(history):

        by_actor = {actor: {ev.event_idx: ev for ev in events}
                    for actor, events in rec.events.items()}
        relays = set(rec.relays)
        for (i, j, e), observed in sorted(rec.event_observations.items(), key=str):
            ev = by_actor.get(i, {}).get(e)
            relayed = (ev is not None and ev.relay_from is not None) or \
                      EventRef(rec.t, i, e) in relays
            truth = None
            layers: Dict[str, Any] = {"out": None, "base": None, "in": None}
            trace = rec.channel_trace.get((i, j, e))
            if trace:
                truth, *stages = trace
                layers = dict(zip(("out", "base", "in"), stages))
            if observed == ABSENT:
                label = "unobserved"
            elif observed == CONTACT:
                label = "content_missing"
            elif relayed:
                label = "relayed"
            elif truth is not None and observed != truth:
                label = "distorted"
            else:
                label = "accurate"
            flags = {label}
            if relayed:
                flags.add("relayed")
            if truth is not None and observed != truth and observed not in (ABSENT, CONTACT):
                flags.add("distorted")
            chains.append(dict(
                t=rec.t, actor=i, receiver=j, event_idx=e,
                action=str(ev.action_id) if ev is not None else None,
                scope=ev.scope if ev is not None else None,
                truth=truth, out=layers["out"], base=layers["base"],
                **{"in": layers["in"]}, observed=observed,
                classification=label, labels=sorted(flags),
                relayed=relayed,
                relay_from=(ev.relay_from.as_tuple()
                            if ev is not None and ev.relay_from else None),
                chain_consistent=(trace is not None and
                                  layers["in"] == observed),
            ))
    return chains


def extract_effort_ledger(history: History, action_tags: Mapping[str, str] | None = None,
                          *, internal_tags: Sequence[str] = INTERNAL_TAGS) -> Dict[str, Any]:
    """Resource consumption shares by host-supplied action tag.

    ``shares`` and every ``by_actor[...].shares`` are normalised to sum to 1.
    ``internal_fraction`` counts only tags explicitly designated by the host.
    """
    tags = {str(k): str(v) for k, v in (action_tags or {}).items()}
    by_actor: Dict[int, Dict[str, float]] = {}
    by_tag: Dict[str, float] = {}
    for rec in history:
        for actor, events in rec.events.items():
            bucket = by_actor.setdefault(int(actor), {})
            for ev in events:
                tag = tags.get(str(ev.action_id), "unclassified")
                amount = float(sum(abs(float(v)) for v in ev.cost.values))
                bucket[tag] = bucket.get(tag, 0.0) + amount
                by_tag[tag] = by_tag.get(tag, 0.0) + amount
    total = float(sum(by_tag.values()))

    def shares_of(bucket):
        sub = float(sum(bucket.values()))
        return {tag: round(v / sub, 9) for tag, v in sorted(bucket.items())} if sub > 0 else {}

    actors = {str(actor): dict(total=round(float(sum(bucket.values())), 9),
                               shares=shares_of(bucket))
              for actor, bucket in sorted(by_actor.items())}
    internal = float(sum(v for tag, v in by_tag.items() if tag in set(internal_tags)))
    return dict(total=round(total, 9), by_actor=actors,
                by_tag={k: round(v, 9) for k, v in sorted(by_tag.items())},
                shares=shares_of(by_tag),
                internal=round(internal, 9),
                internal_fraction=round(internal / total, 9) if total > 0 else 0.0,
                internal_tags=list(internal_tags))


def telemetry_report(history: History, *, bindings=None,
                     action_tags: Mapping[str, str] | None = None,
                     internal_tags: Sequence[str] = INTERNAL_TAGS,
                     seed: int = 20261215,
                     episode_id: int = 0) -> Dict[str, Any]:
    """Privileged audit data for a completed trajectory."""
    chains = extract_misreading_chains(history, bindings=bindings, seed=seed,
                                       episode_id=episode_id)
    counts = {label: sum(1 for c in chains if c["classification"] == label)
              for label in LABELS}
    return dict(steps=len(history), events=len(chains), label_counts=counts,
                chains=chains,
                effort=extract_effort_ledger(history, action_tags, internal_tags=internal_tags))


__all__ = ["LABELS", "INTERNAL_TAGS", "extract_misreading_chains",
           "extract_effort_ledger", "telemetry_report"]

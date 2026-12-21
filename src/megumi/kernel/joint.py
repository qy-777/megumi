"""Sparse per-inbox factor, evaluated only after all detected inputs are fixed."""

from .protocols import ABSENT, CONTACT
from .rng import STAGE_IN


def conflicts(traces, candidates):
    first = {}
    result = set()
    for key, trace in traces.items():
        _, receiver, _ = key
        u = trace[2]
        if candidates[key] not in (ABSENT, CONTACT) and u not in (ABSENT, CONTACT):
            if first.setdefault(receiver, u) != u:
                result.add(receiver)
    return result


def decode(traces, candidates, rates, rng, turn):
    disagree = conflicts(traces, candidates)
    for key, trace in traces.items():
        sender, receiver, event = key
        y = candidates[key]
        rate = rates.get(receiver, 0)
        # Native stable event IDs occupy 53 bits (legacy singleton = -1).
        # Reserve a disjoint lane of the channel stream for conditional erasure.
        if (
            rate
            and receiver in disagree
            and y not in (ABSENT, CONTACT)
            and rng.uniform(turn, STAGE_IN, sender, receiver, (1 << 60) + event) < rate
        ):
            y = CONTACT
        traces[key] = (*trace, y)
        yield key, y

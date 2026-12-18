"""Data-only finite initial laws. No implicit utility or belief model."""
from fractions import Fraction
from math import gcd, lcm
from typing import Annotated

from pydantic import Field

from .structures import Name, Spec


class Outcome(Spec):
    weight: (Annotated[int, Field(strict=True, ge=0, le=2**53-1)] |
             Annotated[str, Field(pattern=r'^[0-9]{1,128}([./][0-9]{1,128})?$')])
    state: dict[Name, Annotated[float, Field(strict=True)]] = Field(default_factory=dict)
    goals: dict[Name, Name] = Field(default_factory=dict)


class Factor(Spec):
    parent: Name | None = None
    rows: dict[str, dict[Name, Outcome]] = Field(min_length=1)


def integer_weights(row):
    try:
        weights = [Fraction(row[k].weight) for k in sorted(row)]
    except ZeroDivisionError as exc:
        raise ValueError('zero weight denominator') from exc
    scale = 1
    for w in weights:
        scale = lcm(scale, w.denominator)
        if scale.bit_length() > 4096:
            raise ValueError('row denominator exceeds 4096 bits')
    counts = [int(w * scale) for w in weights]
    divisor = gcd(*counts)
    if not divisor:
        raise ValueError('empty sampling support')
    return [n // divisor for n in counts]


def ordered(factors):
    pending = set(factors)
    while pending:
        ready = sorted(k for k in pending if factors[k].parent not in pending)
        if not ready:
            raise ValueError('cyclic initial distribution')
        for k in ready:
            if factors[k].parent is not None and factors[k].parent not in factors:
                raise ValueError(f'{k}: unknown parent')
            yield k
            pending.remove(k)


def validate_factors(world):
    rt = world.runtime
    factors = rt.initial_distribution
    if len(rt.initial_state) > 128:
        raise ValueError('initial state exceeds replay capacity')
    writers = set()
    for key in ordered(factors):
        factor = factors[key]
        parent = factor.parent
        expected = ({'*'} if parent is None else
                    {v for row in factors[parent].rows.values() for v in row})
        if factor.rows.keys() != expected:
            raise ValueError(f'{key}: missing or unexpected conditional row')
        targets = None
        for row in factor.rows.values():
            integer_weights(row)
            for item in row.values():
                keys = {('state', k) for k in item.state} | {('goal', k) for k in item.goals}
                if not keys or (targets is not None and targets != keys):
                    raise ValueError(f'{key}: inconsistent assignment targets')
                targets = keys
                if item.state.keys() - rt.initial_state.keys():
                    raise ValueError(f'{key}: undeclared initial field')
                if item.state.keys() & (rt.imports.keys() | set(rt.continuation.values())):
                    raise ValueError(f'{key}: continuation overlaps sampled state')
                if rt.systems:
                    for field, value in item.state.items():
                        if field not in rt.systems.accounts and field in rt.systems.protected_fields():
                            raise ValueError('cannot sample an exchange completion or process timer')
                        rt.systems.check_account(field, value)
                        if field in rt.systems.fields:
                            rt.systems.fields[field].check(field, value)
                for actor, goal in item.goals.items():
                    if actor not in world.actors:
                        raise ValueError(f'{key}: unknown actor')
                    ids = [g.id for g in world.actors[actor].hidden_objectives]
                    if len(set(ids)) != len(ids) or goal not in ids:
                        raise ValueError(f'{key}: unknown or ambiguous goal')
        if writers & targets:
            raise ValueError(f'{key}: multiple writers')
        writers.update(targets)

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


# Previous worst-case compact JSON envelope: 128 fields, 32 ASCII
# bytes per key, 24 for a finite binary64, two quotes, colon, comma.
INITIAL_BYTES = 1 + 128*(32+24+4)
INITIAL_WORK = 131072


def check_initial(state, *, steps=None, reserve=None):
    """Validate the same bounded numeric payload at compilation and wire entry."""
    import math
    import re
    if not isinstance(state,dict):
        raise ValueError("invalid replay parameters: initial must be a mapping")
    size = 1 if state else 2
    for k,v in state.items():
        if (type(k) is not str or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,31}',k) or
                type(v) not in (int,float) or (type(v) is int and v.bit_length()>1024)):
            raise ValueError("invalid replay parameters: expected initial name and finite number")
        try:
            x=float(v)
        except OverflowError as exc:
            raise ValueError("invalid initial number") from exc
        if not math.isfinite(x):
            raise ValueError("invalid replay parameters: nonfinite initial value")
        width=max(len(repr(x)),len(str(v)))
        if reserve:
            width=max(width,reserve.get(k,0))
        size+=len(k)+4+width
        if size>INITIAL_BYTES:
            raise ValueError(f"initial payload exceeds {INITIAL_BYTES} compact JSON bytes")
    if steps and len(state)>128 and len(state)*steps>INITIAL_WORK:
        raise ValueError(f"initial field-steps exceed {INITIAL_WORK}")
    return size


def validate_factors(world):
    rt = world.runtime
    factors = rt.initial_distribution
    reserve = {k:24 for k in rt.continuation.values()}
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
                for field,value in item.state.items():
                    reserve[field]=max(reserve.get(field,0),len(repr(value)))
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
    state=dict(rt.initial_state)
    for k in rt.continuation.values():
        state.setdefault(k,0.)
    steps=world.rounds*max(1,len(rt.phases))
    check_initial(state, steps=steps, reserve=reserve)
    if len(state)>128:
        projections=sum(map(len,rt.visible_fields.values()))+sum(map(len,rt.visible_equal.values()))
        if (len(state)+projections)*steps>INITIAL_WORK:
            raise ValueError(f"initial and projected field-steps exceed {INITIAL_WORK}")

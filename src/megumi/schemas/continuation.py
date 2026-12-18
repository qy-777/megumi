"""Opt-in numeric transfers at settled boundaries. No dynamic mapping code."""
from collections.abc import Mapping
from dataclasses import fields, is_dataclass, replace
import hashlib
import json
import math
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Name = Annotated[str, Field(pattern=r'^[A-Za-z][A-Za-z0-9_]{0,31}$')]
Digest = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]


class Contract(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, frozen=True)


class Bounds(Contract):
    type: Literal['number'] = 'number'
    min: float | None = None
    max: float | None = None

    @model_validator(mode='after')
    def ordered(self):
        if self.min is not None and self.max is not None and self.min>self.max:
            raise ValueError('inverted import bounds')
        return self

    def check(self, x):
        if (type(x) not in (int,float) or not math.isfinite(x) or
                self.min is not None and x<self.min or self.max is not None and x>self.max):
            raise ValueError('import outside declared numeric bounds')


class MappingRule(Contract):
    source: Name = Field(alias='from')
    op: Literal['set','add','scale'] = 'set'
    model_config = ConfigDict(populate_by_name=True)


class ContinuationLink(Contract):
    at_step: int | None = Field(default=None, ge=1, strict=True)
    id: Name
    target: Name
    enter: dict[Name,MappingRule] = Field(default_factory=dict)
    back: dict[Name,MappingRule] | None = Field(default=None,alias='return')
    model_config = ConfigDict(populate_by_name=True)


class Transfer(Contract):
    link_id: Name
    event_id: Digest
    next_step: int = Field(ge=0,strict=True)
    direction: Literal['enter','return']
    source_hash: Digest
    mapping_hash: Digest
    patch: dict[Name,Annotated[float,Field(strict=True)]] = Field(max_length=128)
    before: Digest
    after: Digest


def canonical(x):
    if is_dataclass(x):
        return [type(x).__qualname__, {f.name:canonical(getattr(x,f.name)) for f in fields(x)}]
    if isinstance(x,Mapping):
        return sorted([(canonical(k),canonical(v)) for k,v in x.items()],key=lambda pair:json.dumps(pair[0]))
    if isinstance(x,(list,tuple)):
        return [canonical(v) for v in x]
    if isinstance(x,(set,frozenset)):
        return sorted(map(canonical,x),key=json.dumps)
    # JSON.stringify writes integral doubles as integers.
    if type(x) is float and x.is_integer():
        return int(x)
    if type(x) in (str,int,float,bool,type(None)):
        return x
    raise ValueError('non-portable state in continuation')


def digest(data):
    raw=json.dumps(canonical(data),ensure_ascii=False,allow_nan=False,separators=(',',':'))
    return hashlib.sha256(raw.encode()).hexdigest()


def state_hash(line):
    return digest((line.t,line.world_state,line.budgets))


def child_seed(parent, link_id, occurrence):
    rng=parent.line.rng
    return int(digest(('child-v1',rng.master_seed,rng.episode_id,parent.line.t,link_id,occurrence))[:13],16)  # 52 bits survive JS Number round trips


def checked_patch(line, values):
    opts=line.bindings.meta.get('options')
    if not opts or values.keys()-opts.imports.keys():
        raise ValueError('undeclared continuation import')
    for key,x in values.items():
        opts.imports[key].check(x)
    return replace(line,world_state=line.world_state.patch(values))


def map_state(source, target, rules):
    opts=source.line.bindings.meta.get('options')
    exported=opts.exports if opts else ()
    view={key:source.line.world_state.state[key] for key in exported
          if key in source.line.world_state.state}
    patch={}
    for key,rule in rules.items():
        x=view.get(rule.source)
        if type(x) not in (int,float) or not math.isfinite(x):
            raise ValueError('missing or unauthorized numeric export')
        if rule.op!='set':
            old=target.line.world_state.state.get(key)
            if type(old) not in (int,float):
                raise ValueError('add/scale requires existing numeric state')
            x=old+x if rule.op=='add' else old*x
        patch[key]=float(x)
    return patch


def transfer(source, target, link, direction, identity, source_hash):
    rules=link.enter if direction=='enter' else link.back
    patch=map_state(source,target,rules)
    new=checked_patch(target.line,patch)
    event=Transfer(link_id=link.id,event_id=identity,next_step=target.line.t,direction=direction,
                   source_hash=source_hash,mapping_hash=digest(link.model_dump(by_alias=True)),
                   patch=patch,before=state_hash(target.line),after=state_hash(new))
    if any(e.event_id==identity for e in target.transfers):
        raise ValueError('duplicate continuation')
    target.line=new
    target.transfers.append(event)


def replay_boundary(line, events, *, strict=True):
    for event in events:
        if event.next_step!=line.t:
            continue
        if event.direction=='return':
            opts=line.bindings.meta.get('options')
            link=next((x for x in opts.links if x.id==event.link_id),None) if opts else None
            if (not link or link.back is None or event.next_step==0 or
                    event.mapping_hash!=digest(link.model_dump(by_alias=True)) or
                    event.patch.keys()!=link.back.keys()):
                raise ValueError('invalid return mapping')
        if strict and state_hash(line)!=event.before:
            raise ValueError('continuation pre-state mismatch')
        line=checked_patch(line,event.patch)
        if strict and state_hash(line)!=event.after:
            raise ValueError('continuation post-state mismatch')
    return line


def chain_hash(bundle):
    keys=('world_id','config_hash','master_seed','episode_id','settings','overrides',
          'initial','rng_version','interventions','actions','fingerprint','transfers','final_state_hash')
    return digest({key:bundle.get(key) for key in keys})

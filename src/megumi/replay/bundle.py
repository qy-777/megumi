"""Deterministic replay bundles: world + config hash + seed + actions only.

A ``ReplayBundle`` never serialises a trajectory, random stream or engine
output. It keeps the smallest sufficient statistic -- world id, configuration
hash, ``master_seed``, declarative intervention descriptors and the player
action sequence -- and relies on the coordinate RNG to reproduce the entire
immutable history (and therefore every review/telemetry figure) bit for bit.
"""
from __future__ import annotations

import math
import hashlib
import re
import json
from dataclasses import dataclass, replace as _dc_replace
from typing import Any, Dict, Hashable, Iterable, Mapping, Sequence, Tuple

from megumi.kernel.protocols import ABSENT, ActionModel, History, InfoSet
from megumi.kernel.rng import validate_episode, validate_seed

FIELDS = ("world_id", "config_hash", "master_seed", "interventions", "actions")


def validate_descriptor(item):
    import math
    if not isinstance(item, dict) or item.get("op") != "clamp_budget" or set(item) - {"op", "actor", "amount", "scope"}:
        raise ValueError("replay accepts only declarative budget clamps")
    scope = item.get("scope", {})
    if (type(item.get("actor")) is not int or type(item.get("amount")) not in (int, float)
            or not math.isfinite(item["amount"]) or item["amount"] < 0
            or not isinstance(scope, dict) or set(scope) - {"t_from", "t_to"}
            or any(type(v) is not int or v < 0 for v in scope.values())):
        raise ValueError("invalid clamp parameters")


def hash_config(*parts: Any) -> str:
    """Stable hash over the declarative world configuration (not its outputs)."""
    payload = json.dumps([p if isinstance(p, (str, int, float, type(None)))
                          else json.dumps(p, sort_keys=True, ensure_ascii=False,
                                          default=str)
                          for p in parts], ensure_ascii=False, separators=(",", ":"))
    return hashlib.blake2b(payload.encode("utf8"), digest_size=16,
                           person=b"megumi-cfg").hexdigest()


def history_fingerprint(history: History) -> str:
    """Canonical digest of an immutable history (for reproducibility asserts)."""
    rows = []
    for rec in history:
        rows.append(dict(
            t=rec.t,
            actions=[[str(k), str(v)] for k, v in sorted(rec.actions.items(), key=str)],
            observations=[[f"{k[0]}:{k[1]}", str(v)]
                          for k, v in sorted(rec.observations.items(), key=str)],
            event_observations=[[f"{k[0]}:{k[1]}:{k[2]}", str(v)]
                                for k, v in sorted(rec.event_observations.items(), key=str)],
            channel_trace=[[list(k), list(v)] for k,v in sorted(rec.channel_trace.items())],
            state=dict(rec.world_state.state) if rec.world_state else {},
            active=list(rec.active_actors),
            budgets=[[str(k), list(v.values)] for k, v in sorted(rec.budgets.items(), key=str)],
            events=[[str(k), [[str(e.action_id), e.scope, list(e.targets),
                               list(e.cost.values),
                               e.relay_from.as_tuple() if e.relay_from else None]
                              for e in evs]]
                    for k, evs in sorted(rec.events.items(), key=str)],
            receipts=[[str(k), [list(x) for x in v]]
                      for k, v in sorted(rec.receipts.items(), key=str)],
            fired=[[type(x).__name__, str(x)] for x in rec.fired],
            effects=[[type(x).__name__, str(x)] for x in rec.effects],
        ))
    from megumi.schemas.continuation import canonical
    blob = json.dumps(canonical(rows), sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))
    return hashlib.blake2b(blob.encode("utf8"), digest_size=16,
                           person=b"megumi-hst").hexdigest()


@dataclass(frozen=True)
class ReplayBundle:
    """The minimal sufficient statistic of one deterministic episode."""

    world_id: str
    config_hash: str
    master_seed: int
    interventions: Tuple[Dict[str, Any], ...] = ()
    actions: Tuple[Tuple[int, int, Tuple[Hashable, ...]], ...] = ()
    episode_id: int = 0
    extension: dict | None = None

    def __post_init__(self):
        validate_seed(self.master_seed)
        validate_episode(self.episode_id)

    def action_map(self) -> Dict[Tuple[int, int], Tuple[Hashable, ...]]:
        return {(int(t), int(actor)): tuple(ids) for t, actor, ids in self.actions}

    def to_dict(self) -> Dict[str, Any]:
        return dict(world_id=self.world_id, config_hash=self.config_hash,
                    master_seed=self.master_seed,
                    interventions=[dict(x) for x in self.interventions],
                    actions=[[t, actor, list(ids)]
                             for t, actor, ids in self.actions],
                    episode_id=self.episode_id, **(self.extension or {}))

    def to_json(self, **kw) -> str:
        return json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False, **kw)

    def verify(self, config_hash: str) -> bool:
        return self.config_hash == config_hash

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> "ReplayBundle":
        if not isinstance(raw, Mapping):
            raise ValueError("ReplayBundle must be a JSON object")
        missing = [k for k in FIELDS if k not in raw]
        if missing:
            raise ValueError(f"ReplayBundle missing field(s): {missing}")
        seed = raw["master_seed"]
        eid = raw.get("episode_id", 0)
        validate_seed(seed)
        validate_episode(eid)
        extension=None
        if raw.get('version') in (2,3,4):
            fields=('version','initial','settings','overrides','fingerprint')
            extension={k:raw.get(k) for k in fields}
            from megumi.schemas.initial import check_initial
            check_initial(extension['initial'])
            if extension['settings'] != {}:
                raise ValueError('host settings cannot be applied during replay')
            if 'rng_version' in raw:
                if raw['rng_version']!=2:
                    raise ValueError('unsupported coordinates')
                extension['rng_version']=2
            if raw['version'] == 4:
                from megumi.schemas.wire import Sampling
                from megumi.schemas.continuation import digest
                if (extension.get('rng_version') != 2 or 'episode_id' not in raw
                        or raw.get('integrity') != digest({k:v for k,v in raw.items() if k!='integrity'})):
                    raise ValueError('invalid sampling integrity')
                sampling = Sampling.model_validate(raw.get('sampling')).model_dump()
                extension.update(sampling=sampling, integrity=raw['integrity'])
            if raw['version']==3 or (raw['version']==4 and 'transfers' in raw):
                from megumi.schemas.continuation import Transfer, chain_hash
                rows=raw.get('transfers')
                if not isinstance(rows,list) or not 1<=len(rows)<=128 or extension.get('rng_version')!=2:
                    raise ValueError('invalid continuation list')
                events=[Transfer.model_validate(row) for row in rows]
                times=[e.next_step for e in events]
                if times!=sorted(times) or len({e.event_id for e in events})!=len(events):
                    raise ValueError('duplicate or out-of-order transfers')
                if any(e.direction=='enter' and (i or e.next_step) for i,e in enumerate(events)):
                    raise ValueError('invalid entry boundary')
                extension.update(transfers=[e.model_dump() for e in events],
                                 final_state_hash=raw.get('final_state_hash'),chain_hash=raw.get('chain_hash'))
                if not re.fullmatch('[0-9a-f]{64}',str(extension['final_state_hash'])) or raw.get('chain_hash')!=chain_hash(raw):
                    raise ValueError('invalid continuation digest')
            if 'delegated' in raw:
                markers=raw['delegated']
                if not isinstance(markers,list) or any(
                        not isinstance(x,list) or len(x)!=2 or any(type(v) is not int for v in x)
                        for x in markers):
                    raise ValueError('invalid delegation markers')
                extension['delegated']=markers
            if 'analysis' in raw:
                from pydantic import TypeAdapter, ConfigDict
                attachment=TypeAdapter(list[tuple[int,int,dict[str,tuple[str,float|list[float]|None,float|None]]]],
                                       config=ConfigDict(allow_inf_nan=False)).validate_python(raw['analysis'])
                extension['analysis']=attachment
            if not re.fullmatch('[0-9a-f]{32}',str(extension['fingerprint'])):
                raise ValueError('invalid fingerprint')
            for k in ('settings','overrides'):
                d=extension[k]
                if not isinstance(d,dict) or len(d)>128 or any(
                        type(x) not in (int,float) or not math.isfinite(x) for x in d.values()):
                    raise ValueError('invalid replay parameters')
        unknown = [k for k in raw if k not in FIELDS + ("episode_id",) and k not in (extension or {})]
        if unknown:
            raise ValueError(f"ReplayBundle has unknown field(s): {unknown}")
        if not isinstance(raw["world_id"], str) or not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,31}", raw["world_id"]):
            raise ValueError("invalid world_id")
        cfg = str(raw["config_hash"])
        if len(cfg) != 32 or any(c not in "0123456789abcdef" for c in cfg):
            raise ValueError("ReplayBundle.config_hash must be a blake2b-16 hex digest")
        inter = raw["interventions"]
        if not isinstance(inter, (list, tuple)) or not all(isinstance(x, Mapping) for x in inter):
            raise ValueError("ReplayBundle.interventions must be a list of objects")
        if len(inter) > 64:
            raise ValueError("too many interventions")
        for item in inter:
            validate_descriptor(item)
        acts = raw["actions"]
        if not isinstance(acts, (list, tuple)):
            raise ValueError("ReplayBundle.actions must be a list")
        from megumi.kernel.sandbox import effective
        if effective(False) and len(acts) > 24 * 12 * 12:
            raise ValueError("too many action rows")
        coords = set()
        parsed = []
        for row in acts:
            if not isinstance(row, (list, tuple)) or len(row) != 3:
                raise ValueError("each action row must be [t, actor, [action ids]]")
            t, actor, ids = row
            if not isinstance(ids, (list, tuple)):
                raise ValueError("action ids must be a list")
            if (type(t) is not int or type(actor) is not int or t < 0 or actor < 0
                    or (t, actor) in coords
                    or any(type(a) not in (str, int) for a in ids)):
                raise ValueError("invalid action coordinate or bundle")
            coords.add((t, actor))
            parsed.append((t, actor, tuple(ids)))
        markers=(extension or {}).get('delegated',[])
        tagged={tuple(x) for x in markers}
        if len(tagged)!=len(markers) or not tagged.issubset(coords):
            raise ValueError('invalid delegation coordinates')
        return cls(world_id=str(raw["world_id"]), config_hash=cfg,
                   master_seed=seed, interventions=tuple(dict(x) for x in inter),
                   actions=tuple(parsed), episode_id=eid, extension=extension)

    @classmethod
    def from_json(cls, text: str) -> "ReplayBundle":
        return cls.from_dict(json.loads(text))


def export_bundle(history: History, *, world_id: str, config_hash: str,
                  master_seed: int, interventions: Iterable[Mapping[str, Any]] = (),
                  episode_id: int = 0) -> ReplayBundle:
    """Derive a bundle from a REAL engine history (never invented actions)."""
    actions = []
    for rec in history:
        for actor, events in sorted(rec.events.items(), key=lambda x: str(x[0])):
            actions.append((rec.t, actor, tuple(e.action_id for e in events)))
    return ReplayBundle(world_id=world_id, config_hash=config_hash,
                        master_seed=master_seed,
                        interventions=tuple(dict(x) for x in interventions),
                        actions=tuple(actions), episode_id=episode_id)


# --- Scripted policies: real Protocol slots, not kernel mocks ---------------
@dataclass(frozen=True)
class ScriptedPolicy:
    """Classic ``Policy`` replaying recorded actions; elsewhere the base law.

    ``fallback`` is the original injected policy, so a counterfactual with a
    single-step override changes exactly that (t, actor) coordinate.
    """

    actions: Mapping[Tuple[int, int], Tuple[Hashable, ...]]
    fallback: Any = None

    def __call__(self, I_it: InfoSet, legal_mask, ctx):
        t, actor = ctx["t"], ctx["actor"]
        chosen = self.actions.get((t, actor))
        if chosen is None and self.fallback is not None:
            return self.fallback(I_it, legal_mask, ctx)
        action = chosen[0] if chosen else next(
            (a for a, ok in legal_mask.items() if ok), None)
        if not legal_mask.get(action):
            raise ValueError("illegal scripted action")
        return {action: 1.0}


@dataclass(frozen=True)
class ScriptedBundlePolicy:
    """``BundlePolicy`` reading the recorded simultaneous action bundle."""

    actions: Mapping[Tuple[int, int], Tuple[Hashable, ...]]
    fallback: Any = None

    def __call__(self, I_it: InfoSet, legal_mask, ctx):
        t = ctx.t if hasattr(ctx, "t") else ctx["t"]
        actor = I_it.actor if I_it.actor >= 0 else ctx.get("actor", 0)
        bundle = self.actions.get((t, actor))
        if bundle is None and self.fallback is not None:
            return self.fallback(I_it, legal_mask, ctx)
        if any(not legal_mask.get(a) for a in bundle or ()):
            raise ValueError("illegal scripted bundle")
        return {tuple(bundle or ()): 1.0}


def scripted_bindings(bindings, actions: Mapping[Tuple[int, int], Tuple[Hashable, ...]]):
    """Copy-on-write binding whose policy slots replay the recorded actions."""
    out = bindings.replace(policy=ScriptedPolicy(actions, bindings.policy))
    model = bindings.meta.get("action_model")
    if isinstance(model, ActionModel):
        out = out.replace_meta(action_model=_dc_replace(
            model, bundle_policy=ScriptedBundlePolicy(
                actions, model.bundle_policy)))
    return out


def replay_bundle(bundle: ReplayBundle, bindings, *, config_hash: str | None = None,
                  interventions: Sequence = (), guard=None,
                  sandbox: bool | None = None) -> History:
    """Reproduce a complete episode. Partial histories are checkpoint-only."""
    return replay_line(bundle,bindings,config_hash=config_hash,
                       interventions=interventions,guard=guard).history


from megumi.kernel.sandbox import request_budget


@request_budget()
def replay_line(bundle,bindings,*,config_hash,interventions=(),guard=None,prefix_steps=None):
    if config_hash is not None and not bundle.verify(config_hash):
        raise ValueError(f"config hash mismatch for world {bundle.world_id!r}")
    from megumi.interventions import parse_interventions
    bundle = ReplayBundle.from_dict(bundle.to_dict())
    ops = list(interventions) + list(parse_interventions(bundle.interventions, None, sandbox=True).ops)
    if any(t >= bindings.rounds or i not in bindings.actors or any(a not in bindings.actions for a in ids)
           for t, i, ids in bundle.actions):
        raise ValueError("out-of-domain action")
    from megumi.kernel.protocols import WorldState
    from .initial import verify_initial
    overrides = (bundle.extension or {}).get('overrides', {})
    if overrides:
        scenario = bindings.meta.get('scenario')
        if scenario is None:
            raise ValueError('replay overrides require a compiled world')
        actual = dict(scenario.controls.model_dump(),
                      **dict(zip(('noise_out', 'noise_base', 'noise_in'), scenario.noise)))
        if any(actual.get(k) != v for k,v in overrides.items()):
            raise ValueError('replay overrides disagree with compiled rules')
    bindings = verify_initial(bindings, bundle)
    initial=(bundle.extension or {}).get('initial',bindings.meta.get('initial_state',{}))
    opts=bindings.meta.get('options')
    allowed=set(opts.initial_state)|set(opts.continuation.values()) if opts else set()
    if set(initial)-allowed:
        raise ValueError('undeclared initial state')
    b = scripted_bindings(bindings, bundle.action_map())
    from megumi.replay.timeline import Timeline
    from megumi.kernel.rng import for_world
    line=Timeline.start(b,rng=for_world(b,bundle.master_seed,bundle.episode_id))
    from megumi.schemas.continuation import Transfer, replay_boundary, state_hash
    ext=bundle.extension or {}
    events=[Transfer.model_validate(e) for e in ext.get('transfers',[])]
    line=_dc_replace(line,world_state=WorldState(state=initial))
    stop=b.rounds if prefix_steps is None else prefix_steps
    if not 0<=stop<=b.rounds:
        raise ValueError('invalid checkpoint step')
    for _ in range(stop):
        if line.world_state.terminated:
            break
        line=replay_boundary(line,events).advance(interventions=ops,guard=guard)
    if prefix_steps is not None:
        line=replay_boundary(line,events)
    if events and (any(e.next_step>line.t or (prefix_steps is None and e.next_step==line.t)
                       for e in events) or state_hash(line)!=ext['final_state_hash']):
        raise ValueError('invalid continuation terminal state')
    history=line.history
    if bundle.extension and history_fingerprint(history)!=bundle.extension['fingerprint']:
        raise ValueError('replay divergence')
    observed = {(r.t, i): tuple(ev.action_id for ev in events)
                for r in history for i, events in r.events.items()}
    if observed != bundle.action_map():
        raise ValueError("incomplete or inconsistent action sequence")
    return _dc_replace(line,bindings=bindings)


def describe_history(history: History) -> Dict[str, Any]:
    """Compact, JSON-safe review payload reproduced wholesale by a bundle."""
    return dict(steps=len(history), fingerprint=history_fingerprint(history),
                actions=[[rec.t, i, [str(e.action_id) for e in evs]]
                         for rec in history
                         for i, evs in sorted(rec.events.items(), key=lambda x: str(x[0]))],
                observations=[[rec.t, f"{k[0]}:{k[1]}", str(v)]
                              for rec in history
                              for k, v in sorted(rec.observations.items(), key=str)
                              if v != ABSENT],
                budgets=[[rec.t, i, list(v.values)]
                         for rec in history
                         for i, v in sorted(rec.budgets.items(), key=str)])


__all__ = ["ReplayBundle", "FIELDS", "hash_config", "history_fingerprint",
           "export_bundle", "import_bundle", "replay_bundle", "scripted_bindings",
           "ScriptedPolicy", "ScriptedBundlePolicy", "describe_history"]


def import_bundle(data: Any) -> ReplayBundle:
    """Import from dict or JSON text (the /api/replay/import payload)."""
    if isinstance(data, (str, bytes, bytearray)):
        return ReplayBundle.from_json(data.decode("utf8") if isinstance(data, (bytes, bytearray))
                                      else data)
    return ReplayBundle.from_dict(data)

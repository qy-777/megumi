"""BENCH-002: reject lossy coordinates before selecting any action or draw."""
from dataclasses import replace
import json
import runpy

import pytest

from megumi import CounterfactualRunner, ReplayBundle, World, history_fingerprint
from megumi.kernel.rng import CoordinateRNG
from megumi.schemas.continuation import digest
from megumi.schemas.wire import replay_wire
from megumi.schemas.wire import ReplayV1

WIRE = runpy.run_path("docs/rc2_examples.py")["WIRE"]
PLAIN = WIRE.split("runtime:")[0]
BAD = (True, False, 1.0, 0.5, "1", None, -1)


@pytest.mark.parametrize("source,streams", [(PLAIN,None), (PLAIN,{}),
    (PLAIN,{"policy":2}), (WIRE,None), (WIRE,{"channel":3})])
def test_session_preflight(source, streams, monkeypatch):
    w = World.from_yaml(source)
    def no_draw(*args):
        pytest.fail("sampled before validation")
    monkeypatch.setattr("megumi.replay.initial.ticket", no_draw)
    for value in (*BAD, 2**64):
        with pytest.raises(ValueError):
            w.session(value, streams=streams)
    for value in (*BAD, 2**32):
        with pytest.raises(ValueError):
            w.session(1, episode=value, streams=streams)


def test_batch_rejects_before_first_seat(monkeypatch):
    from megumi.runtime.session import BatchRunner, Session
    from megumi import ScriptSeat
    w = World.from_yaml(PLAIN)
    runner = BatchRunner(w.bindings,{i:ScriptSeat() for i in w.bindings.actors})
    monkeypatch.setattr(Session, 'events', lambda *a, **kw: pytest.fail('started invalid batch'))
    with pytest.raises(ValueError, match='64-bit'):
        runner.run([1, True])


def test_coordinate_entrypoints():
    w = World.from_yaml(PLAIN)
    line = w.session(1).line
    for value in (*BAD, 2**64):
        with pytest.raises(ValueError):
            CoordinateRNG(value)
        with pytest.raises(ValueError):
            CounterfactualRunner((), 0, bindings=w.bindings, seed=value)
        with pytest.raises(ValueError):
            ReplayV1(master_seed=value, world_id="w", config_hash="0"*32, actions=[], interventions=[])
        for name in ("initial", "policy", "channel"):
            with pytest.raises(ValueError):
                w.session(1, streams={name:value})
            with pytest.raises(ValueError):
                CoordinateRNG(1, streams=(1,value,2))
    for value in (*BAD, 2**32):
        with pytest.raises(ValueError):
            CoordinateRNG(1,value)
        with pytest.raises(ValueError):
            CounterfactualRunner((),0,bindings=w.bindings,episode_id=value)
        if value is not None:  # Optional timeline override uses None for inheritance.
            for fn in (line.fork, line.run, line.replay):
                with pytest.raises(ValueError):
                    fn(0,episode_id=value)


@pytest.mark.parametrize("source", [PLAIN, WIRE])
def test_invalid_wire_and_restoration(source):
    w = World.from_yaml(source)
    s = w.session(1)
    list(s.events(auto=True))
    bundle = w.export(s)
    for field,limit in [('master_seed',2**64), ('episode_id',2**32)]:
        for value in (*BAD,limit):
            d = dict(bundle.to_dict(), **{field:value})
            if 'integrity' in d:
                d.pop('integrity')
                d['integrity'] = digest(d)
            text = json.dumps(d)
            for fn in (ReplayBundle.from_json, replay_wire.validate_json, w.replay,
                       lambda data: w.resume(data,0)):
                with pytest.raises(ValueError):
                    fn(text)
            with pytest.raises(ValueError):
                replace(bundle, **{field:value})
            cp = s.checkpoint(w.id,w.config_hash).model_dump(exclude={'checksum'})
            cp['bundle'] = d
            with pytest.raises(ValueError):
                w.restore(dict(cp,checksum=digest(cp)))


@pytest.mark.parametrize("source", [PLAIN, WIRE])
@pytest.mark.parametrize("seed,episode", [(0,0),(2**64-1,2**32-1)])
def test_endpoints(source,seed,episode):
    assert ReplayV1(master_seed=seed, world_id="w", config_hash="0"*32,
                    actions=[], interventions=[]).master_seed == seed
    w = World.from_yaml(source)
    for streams in (None, dict(initial=seed,policy=seed,channel=seed)):
        s = w.session(seed,episode=episode,streams=streams)
        list(s.events(auto=True))
        bundle = w.export(s)
        text = bundle.to_json()
        raw = replay_wire.validate_json(text)
        assert (raw.master_seed,raw.episode_id) == (seed,episode)
        assert history_fingerprint(w.replay(text)) == bundle.to_dict()['fingerprint']
        takeover = w.resume(text,1)
        restored = w.restore(json.loads(takeover.checkpoint(w.id,w.config_hash).model_dump_json()))
        list(restored.events(auto=True))
        assert w.export(restored).to_json() == text

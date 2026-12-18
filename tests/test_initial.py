import asyncio
import json
from pathlib import Path
import runpy

import pytest
import yaml

from megumi import CounterfactualRunner, HumanSeat, World, history_fingerprint
from megumi.replay.initial import ticket, pick
from megumi.schemas.continuation import digest
from megumi.schemas.initial import Outcome, integer_weights
from megumi.schemas.wire import replay_wire

examples = runpy.run_path("docs/rc2_examples.py")


def compile_world(doc):
    return World.from_yaml(json.dumps(doc))


def play(w, **kwargs):
    s = w.session(17, **kwargs)
    list(s.events(auto=True))
    return s, w.export(s).to_dict()


def test_vectors():
    expected = json.loads(Path("tests/fixtures/initial.json").read_text())
    for name in ["lab", "benchmark", "encounters"]:
        assert asyncio.run(examples[name]()) == expected[name]
    assert asyncio.run(examples['wire']()) == expected['wire']
    w = World.from_yaml(examples['WIRE'])
    assert history_fingerprint(w.replay(expected['wire'])) == expected['wire']['fingerprint']


def test_exact_weights(monkeypatch):
    assert [ticket(10, i, 0, 'arrival') for i in range(12)] == [8,6,9,2,7,2,7,8,4,2,6,5]
    assert ticket(2**210+7,4,1,'wide') == 809128629336880715196490644028475799336040924292329517420109521
    row = {k: Outcome(weight=v) for k,v in zip('dcba', ['3/10', '0.4', 0, '0.30'])}
    assert integer_weights(row) == [3,0,4,3]
    for n, key in enumerate('aaaccccddd'):
        monkeypatch.setattr('megumi.replay.initial.ticket', lambda *args: n)
        assert pick(row, 4, 1, 'x') == key


@pytest.mark.parametrize('weight', [False, -1, 0.1, 'NaN', '2/0', '1e-4', '1'*129, 2**53])
def test_invalid_weights(weight):
    d = yaml.safe_load(examples['LAB'])
    d['runtime']['initial_distribution']['arrival']['rows']['*']['a']['weight'] = weight
    with pytest.raises(ValueError):
        compile_world(d)


@pytest.mark.parametrize('error', ['cycle', 'unknown', 'missing', 'extra', 'zero', 'unequal',
                                   'overlap', 'bad_goal', 'duplicate', 'domain', 'import', 'leak'])
def test_invalid_law(error):
    d = yaml.safe_load(examples['BENCHMARK'])
    rt = d['runtime']
    factors = rt['initial_distribution']
    supply, assignment = factors.values()
    low = supply['rows']['*']['low']
    if error == 'cycle':
        supply['parent'] = 'assignment'
    elif error == 'unknown':
        assignment['parent'] = 'other'
    elif error == 'missing':
        del assignment['rows']['low']
    elif error == 'extra':
        assignment['rows']['other'] = assignment['rows']['low']
    elif error == 'zero':
        assignment['rows']['low']['a']['weight'] = 0
    elif error == 'unequal':
        low['goals'] = {'a': 'hold'}
    elif error == 'overlap':
        factors['extra'] = supply
    elif error == 'bad_goal':
        assignment['rows']['low']['a']['goals']['a'] = 'unknown'
    elif error == 'duplicate':
        d['actors']['a']['hidden_objectives'][1]['id'] = 'hold'
    elif error == 'domain':
        rt['systems'] = dict(fields=dict(stock=dict(kind='flag')))
        low['state']['stock'] = 2
    elif error == 'import':
        rt['imports'] = dict(stock={})
    elif error == 'leak':
        rt['availability'] = dict(send=dict(at_least=dict(stock=1)))
    with pytest.raises(ValueError):
        compile_world(d)


def test_stable_goal_and_order():
    d = yaml.safe_load(examples['BENCHMARK'])
    w = compile_world(d)
    d['actors']['renamed'] = d['actors'].pop('a')
    rt = d['runtime']
    rt['visible_fields'] = {'renamed':['stock']}
    factors = rt['initial_distribution']
    for row in factors['assignment']['rows'].values():
        for item in row.values():
            item['goals']['renamed'] = item['goals'].pop('a')
    factors['supply']['rows']['*'] = dict(reversed(factors['supply']['rows']['*'].items()))
    rt['initial_distribution'] = dict(reversed(factors.items()))
    other = compile_world(d)
    for i in range(20):
        a,b = w.session(i), other.session(i)
        assert a.sampling['goals'] == b.sampling['goals']
        assert a.sampling['outcomes'] == b.sampling['outcomes']
        assert w.observe(a,'a').info.private_goal == other.observe(b,'renamed').info.private_goal


def test_private_channel_and_menu():
    d = yaml.safe_load(examples['LAB'])
    d['edges'] = [dict(source='guest', target='host', detection=1, disclosure=1)]
    d['runtime'].update(observation=['channel'], compact_plans=True,
        channel_modifiers=[dict(target='guest', layer='out', when={'short':1}, fidelity_scale=0)])
    w = compile_world(d)
    logs = []

    class Probe:
        async def decide(self,info,legal,**kw):
            logs.append((info, list(legal), kw['draw']))
            return ('idle',), {}

    a,b = [w.session(17, streams={'initial':n}, seats={'host': Probe(), 'guest': HumanSeat()})
           for n in (0,3)]
    assert w.observe(a,'host') == w.observe(b,'host')
    assert w.observe(a,'guest').info.channel != w.observe(b,'guest').info.channel
    for s in (a,b):
        list(s.events(actions={0:['send']}))
    assert logs[0] == logs[1]
    assert a.line.history[0].channel_trace != b.line.history[0].channel_trace
    assert w.rules.runtime.initial_state['short'] == 0
    assert 'sampling' not in w.observe(a, 'host').model_dump_json()


def test_stream_coordinates():
    w = World.from_yaml(examples['LAB'])
    def coords(**streams):
        rng = w.session(7, streams=streams, episode=2).line.rng
        return {i: rng.for_event(3).uniform(2,i,0,1) for i in range(1,15)}
    ref = coords()
    for source,expected in [('initial',{12}), ('policy',{3,8,10}), ('channel',{5,6,7})]:
        alt = coords(**{source: 22})
        assert {k for k in ref if ref[k]!=alt[k]} == expected
    for streams in [dict(missing=1), dict(initial=-1), dict(channel=True), dict(policy=2**64)]:
        with pytest.raises(ValueError):
            w.session(17, streams=streams)


def test_streams_only_and_legacy():
    w = World.load('examples/minimal.yaml')
    base, old = play(w)
    assert old['version'] == 2
    game, new = play(w, streams={'channel':17})
    assert new['version'] == 4
    assert new['fingerprint'] == old['fingerprint']
    assert history_fingerprint(w.replay(new)) == old['fingerprint']
    assert not base.sampling and game.sampling['outcomes'] == {}


def test_actual_stream_substitution_and_counterfactual():
    w = World.from_yaml(examples['WIRE'])
    policies, channels = set(), set()
    for n in range(12):
        _, policy = play(w, streams=dict(initial=4, policy=n, channel=5), episode=1)
        s, channel = play(w, streams=dict(initial=4, policy=6, channel=n), episode=1)
        policies.add(json.dumps(policy['actions']))
        channels.add(channel['fingerprint'])
        assert channel['initial'] == policy['initial'] == {'x':1}
        assert channel['actions'] == json.loads(Path('tests/fixtures/initial.json').read_text())['wire']['actions']
        assert history_fingerprint(w.replay(channel)) == channel['fingerprint']
        changed = w.resume(channel, 2, seats={'a':HumanSeat()})
        list(changed.events(actions={0:['idle']}))
        fork = w.export(changed).to_dict()
        assert fork['actions'] != channel['actions']
        assert fork['actions'][:4] == channel['actions'][:4]
        assert fork['sampling'] == channel['sampling']
        assert history_fingerprint(w.replay(fork)) == fork['fingerprint']
    assert len(policies) > 1 and len(channels) > 1


def test_legacy_uniform_objective_stream():
    d = yaml.safe_load(examples['BENCHMARK'])
    del d['runtime']['initial_distribution']
    w = compile_world(d)
    goals = set()
    for n in range(12):
        old = w.observe(w.session(n),'a').info.private_goal
        goals.add(old)
        s, data = play(w, streams=dict(initial=n))
        assert w.observe(s,'a').info.private_goal == old
        assert w.observe(w.resume(data,0),'a').info.private_goal == old
    assert goals == {'keep','give'}


@pytest.mark.parametrize('at', [0,1])
def test_sampled_branch(at):
    w = World.from_yaml(examples['BENCHMARK'])
    game, data = play(w, streams={'initial':41, 'channel':9, 'policy':11}, episode=2)
    replay_wire.validate_json(json.dumps(data))
    replay = w.resume(data, at)
    cp = replay.checkpoint(w.id,w.config_hash)
    restored = w.restore(json.loads(cp.model_dump_json()))
    assert restored.sampling == game.sampling
    list(restored.events(auto=True))
    assert w.export(restored).to_dict() == data
    fixed = {(t,i):ids for t,i,ids in data['actions']}
    branch = CounterfactualRunner(game.line.history, at, fixed, bindings=game.line.bindings,
                                  seed=17, episode_id=2).branch()
    assert branch.rng == game.line.rng
    assert history_fingerprint(branch.history) == data['fingerprint']
    with pytest.raises(ValueError):
        game.line.fork(at,episode_id=5)
    with pytest.raises(ValueError):
        CounterfactualRunner(game.line.history, at, fixed, bindings=w.bindings, seed=17).branch()


@pytest.mark.parametrize('field', ['initial','outcomes','goals','streams','definition','episode_id','strip'])
def test_provenance(field):
    w = World.from_yaml(examples['BENCHMARK'])
    _, data = play(w)
    if field == 'strip':
        data.pop('sampling')
        data.pop('integrity')
        data['version'] = 2
    elif field == 'initial':
        data['initial']['stock'] = 99
    elif field == 'episode_id':
        data['episode_id'] += 1
    elif field == 'definition':
        data['sampling']['definition'] = '0'*64
    elif field == 'streams':
        data['sampling']['streams']['policy'] += 1
    else:
        data['sampling'][field] = {}
    with pytest.raises(ValueError):
        w.replay(data)
    if field in ('initial','definition','outcomes','goals'):
        data.pop('integrity')
        data['integrity'] = digest(data)
        with pytest.raises(ValueError, match='provenance'):
            w.replay(data)

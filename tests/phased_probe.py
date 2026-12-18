"""Portable sandbox gate using only generated declarations."""
import json

from megumi import HumanSeat, World, history_fingerprint
from megumi.kernel.sandbox import SandboxLimitError, effective


def document(count=95, signals=87, steps=11, seats=3, edges=6):
    names = [f'p{i}' for i in range(seats)]
    ids = [f'a{i}' for i in range(count)]
    return dict(
        rounds=1, signal_count=signals,
        actors={k:dict(actions=ids, budget={'unit':1}) for k in names},
        edges=[dict(source=i, target=j, detection=1) for i in names for j in names if i!=j][:edges],
        actions=[dict(id=k, signal=i%signals, cost={'unit':1}) for i,k in enumerate(ids)],
        runtime=dict(
            initial_state=dict(position=0), renewable=['unit'],
            visible_fields={k:['position'] for k in names},
            effects=[dict(add={'position':1})],
            phases=[dict(id=f'phase{i}', active=names) for i in range(steps)],
            availability={k:dict(at_least={'position':i%steps}, below={'position':i%steps+1})
                          for i,k in enumerate(ids)}))


async def verify_phases():
    assert effective(False)
    w = World.from_yaml(json.dumps(document()))
    s = w.session(7, seats={k:HumanSeat() for k in w.rules.actors})
    for t in range(11):
        plans = w.observe(s, 'p0').plans
        assert sorted(a for a, in plans) == sorted(['idle']+[f'a{i}' for i in range(t,95,11)])
        async for event in s.stream(actions={i:[f'a{t}'] for i in range(3)}):
            assert event['event'] != 'waiting'
    bundle = w.export(s)
    assert history_fingerprint(w.replay(bundle)) == bundle.to_dict()['fingerprint']
    for invalid in (document(signals=89),document(count=127,signals=32,steps=10)):
        try:
            World.from_yaml(json.dumps(invalid))
        except SandboxLimitError:
            continue
        raise AssertionError('excessive phased world accepted')
    return bundle.to_dict()['fingerprint']


def separate_menus():
    d = document(count=95, signals=21, steps=8, seats=5, edges=20)
    names = list(d['actors'])
    gates = d['runtime']['availability'] = {}
    for i, name in enumerate(names):
        ids = [f'a{19*i+j}' for j in range(19)]
        d['actors'][name]['actions'] = ids
        for j, sender in enumerate(k for k in names if k != name):
            for offset, symbol in enumerate(('0', '0', '1')):
                gates[ids[7+3*j+offset]] = dict(received=dict(
                    sender=sender, symbols=[symbol], within=1))
    return d


async def verify_separate():
    assert effective(False)
    d = separate_menus()
    # Make every sender emit zero so both replies to each sender are legal.
    for a in d['actions']:
        a['signal'] = 0
    w = World.from_yaml(json.dumps(d))
    s = w.session(17,seats={k:HumanSeat() for k in w.rules.actors})
    for t in range(8):
        actions = {}
        for i,k in enumerate(w.rules.actors):
            plans = w.observe(s,k).plans
            assert len(plans) == (8 if t == 0 else 16)  # includes idle
            assert all(len(plan) == 1 for plan in plans)
            actions[i] = [f'a{19*i}']
        async for event in s.stream(actions=actions):
            assert event['event'] != 'waiting'
    bundle = w.export(s)
    assert history_fingerprint(w.replay(bundle)) == bundle.to_dict()['fingerprint']
    for gate in d['runtime']['availability'].values():
        gate['received']['within'] = 2
    try:
        World.from_yaml(json.dumps(d))
    except SandboxLimitError:
        return bundle.to_dict()['fingerprint']
    raise AssertionError('multi-step observations treated as mutually exclusive')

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

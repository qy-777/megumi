"""Independent authoring example. No engine internals required."""
import json
import time
from megumi import HumanSeat, World, history_fingerprint


def document(n=8, public=False, explicit=False):
    names = [f'p{i}' for i in range(n)]
    verbs = ['ask', 'accept', 'decline', 'finish']
    cost = {'slot': 1}
    locations = {k:'loc_'+k for k in names}
    social = dict(positions=locations, meetings={}, requests={})
    state = {key:0 for key in locations.values()}
    state.update({'done_'+k:0 for k in names}, total=0, milestone=0)
    rt = dict(renewable=['slot'], social=social, initial_state=state,
              visible_fields={k:[locations[k], 'done_'+k] for k in names},
              availability={}, effects=[dict(actions=['task0','task1'], set_state={'milestone':1})],
              groups={}, channels={}, phases=[dict(id=f't{i}', active=names) for i in range(8)])
    actors = {k:dict(budget=dict(slot=1, energy=3), actions=[]) for k in names}
    actions = []
    for i,k in enumerate(names):
        for j in range(3):
            aid = f'move_{k}_{j}'
            actors[k]['actions'].append(aid)
            actions.append(dict(id=aid, cost=cost))
            rt['effects'].append(dict(actions=[aid], set_state={locations[k]:j}))
        if i < 2:
            actors[k]['actions'].append(f'task{i}')
            actions.append(dict(id=f'task{i}', cost=dict(slot=1,energy=1)))
    doc = dict(rounds=1, actors=actors, actions=actions, runtime=rt,
               edges=[dict(source=i,target=j,detection=1) for i in names for j in names if i!=j],
               signal_count=4*n if public else 4)
    def code(v,k):
        return verbs.index(v)*n+names.index(k) if public else verbs.index(v)
    previous = dict(accept='ask', decline='ask', finish='accept')
    if not explicit:
        pairs = {}
        for v in verbs:
            signal = {k:code(v,k) for k in names} if public else code(v,None)
            pairs[v] = dict(owners=list(names), targets=list(names), cost=cost, signal=signal, public=public)
            if v in previous:
                pairs[v]['received'] = previous[v]
        pairs['ask'].update(colocated=True, answers=['accept','decline'], within=1)
        pairs['finish'].update(add={'done_{owner}':1, 'total':1})
        doc['blueprint'] = dict(pairs=pairs)
        return doc
    families = {}
    rt['systems'] = dict(families=families)
    for v in verbs:
        for a in names:
            for b in names:
                if a==b:
                    continue
                key = f'{v}_{a}_{b}'
                actions.append(dict(id=key, cost=cost, signal=code(v,b)))
                actors[a]['actions'].append(key)
                families.setdefault(v,[]).append(key)
                if not public:
                    rt['groups'][key] = [a,b]
                    rt['channels'][key] = [key]
                if v=='ask':
                    social['meetings'][key] = dict(require=[b])
                    social['requests'][key] = dict(sender=b,within=1,answers=[code('accept',a),code('decline',a)])
                else:
                    cue = dict(sender=b, symbols=[str(code(previous[v],a))], within=1)
                    rt['availability'][key] = dict(received=cue)
                if v=='finish':
                    rt['effects'].append(dict(actions=[key], add={'done_'+a:1,'total':1}))
    return doc


async def verify(n=8, public=False, explicit=False):
    raw = json.dumps(document(n,public,explicit),separators=(',',':'))
    t = time.perf_counter()
    w = World.from_yaml(raw)
    start = time.perf_counter()
    s = w.session(7, seats={k:HumanSeat() for k in w.rules.actors}, streams={'policy':4})
    for step in range(8):
        actions = {i:['idle'] for i in range(n)}
        menus = [w.observe(s,k).legal for k in w.rules.actors]
        if step==0:
            actions.update({0:['ask_p0_p1'],2:['ask_p2_p1']})
        if step==1:
            assert 'accept_p1_p0' in menus[1] and 'decline_p1_p2' in menus[1]
            assert all(not any(x.startswith('accept_') for x in menu) for i,menu in enumerate(menus) if i!=1)
            actions[1] = ['accept_p1_p0']
        if step==2:
            assert 'finish_p0_p1' in menus[0]
            assert all(not any(x.startswith('finish_') for x in menu) for menu in menus[1:])
            actions[0] = ['finish_p0_p1']
        if step==3:
            actions.update({0:['task0'],1:['task1']})
        if step==4:
            actions[1] = ['move_p1_2']
        if step==5:
            assert 'ask_p0_p1' not in menus[0]
        async for event in s.stream(actions=actions):
            assert event['event']!='waiting'
    stop = time.perf_counter()
    final = s.line.history[-1].world_state.state
    assert final['total']==final['done_p0']==final['milestone']==1 and not final['done_p2']
    wire = w.export(s).to_dict()
    assert wire['version']==4
    assert history_fingerprint(w.replay(wire)) == wire['fingerprint']
    print(n, public, len(raw), 'compile/play/replay ms',
          *(round(x*1000,1) for x in (start-t,stop-start,time.perf_counter()-stop)),wire['fingerprint'])
    return wire


def many():
    from megumi import PlanSpace
    d = dict(rounds=1, actors={'a':dict(budget=dict(x=8), require_action=True)},
             actions=[dict(id=f'a{i}',cost={'x':1}) for i in range(16)],
             runtime=dict(compact_plans=True, mutex=[['a0','a1']]))
    w = World.from_yaml(json.dumps(d))
    view = w.observe(w.session(2),'a')
    space = PlanSpace.restore(json.loads(json.dumps(view.space)))
    assert space.count()==660857 and space.rank(space[660856])==660856
    assert space.canonical(['a2','a0'])==('a0','a2')
    assert ('a0','a1') not in space and 'a1' not in space.extend(['a0'])
    assert ('a2',)*8 in space and not space.extend(['a2']*8)
    return space


if __name__=='__main__':
    many()
    import asyncio
    for seats in (6,7,8):
        asyncio.run(verify(seats))
    asyncio.run(verify(8,True))

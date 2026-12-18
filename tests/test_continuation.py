import json
import yaml
import pytest
from megumi.runtime.chain import Chain
from megumi.runtime.loader import load
from megumi.policies import ScriptSeat, HumanSeat
from megumi.runtime.session import Session
from megumi.replay.bundle import import_bundle,replay_bundle,history_fingerprint,scripted_bindings
from megumi.runtime.session import SessionCheckpoint
from megumi.schemas.continuation import state_hash


def scenario(root,name,opts,rounds=3):
    folder=root/name
    folder.mkdir()
    data=dict(rounds=rounds,actors=dict(a=dict(budget=3,send=1),b=dict(budget=0)),
              edges=[dict(source='a',target='b',detection=.6)],noise=[.7,.8,.9],
              controls=dict(verification=0,visibility=.9,audit=0),runtime=opts)
    (folder/'world.yaml').write_text(yaml.safe_dump(data),encoding='utf8')
    return folder


def pair(root,back=True,empty=False):
    link=dict(id='talk',target='child',enter={'inbox':{'from':'coins'}})
    if back:
        link['return']={} if empty else {'coins':{'from':'change','op':'add'}}
    a=scenario(root,'parent',dict(initial_state={'coins':4,'secret':12},exports=['coins'],
               imports={'coins':{'min':0,'max':8}},links=[link]))
    b=scenario(root,'child',dict(initial_state={'change':-2},exports=['change'],
               imports={'inbox':{'min':0,'max':8}}),2)
    return a,b


def seats():
    return {0:ScriptSeat(),1:ScriptSeat()}


def open_parent(folder):
    _,b,ops,cfg=load(folder)
    game=Session(b,seats(),31,ops)
    list(game.events())
    return game,b,ops,cfg


def test_roundtrip_idempotent_and_portable(tmp_path):
    a,b=pair(tmp_path)
    game,bindings,ops,cfg=open_parent(a)
    h=game.line.history
    chain=Chain.start(game,'parent',cfg,'talk',seats(),target=b)
    assert game.state=='SUSPENDED'
    with pytest.raises(ValueError):
        list(game.events())
    assert chain.child.line.world_state.state=={'inbox':4,'change':-2}
    assert chain.child.seed!=game.seed
    list(chain.child.events(auto=True))
    cb=chain.child.report('child',chain.child_config)['bundle']
    assert cb['version']==3 and 'secret' not in str(cb)
    replay_bundle(import_bundle(cb),chain.child.line.bindings,config_hash=chain.child_config)
    assert chain.finish() is game and chain.finish() is game
    assert len(game.transfers)==1 and game.line.world_state.state['coins']==2
    assert game.line.history is h and game.line.t==1 and game.line.budgets==h[0].budgets
    cp=game.checkpoint('parent',cfg)
    clone=Session.from_checkpoint(SessionCheckpoint.model_validate_json(cp.model_dump_json()),seats(),
                                   bindings=bindings,config_hash=cfg,ops=ops)
    assert state_hash(clone.line)==state_hash(game.line)
    for g in (game,clone):
        list(g.events(auto=True))
    bundle=game.report('parent',cfg)['bundle']
    assert bundle==clone.report('parent',cfg)['bundle']
    hist=replay_bundle(import_bundle(bundle),bindings,config_hash=cfg)
    assert hist[-1].world_state.state['coins']==2
    taken=Session.resume(bundle,1,{0:HumanSeat(),1:ScriptSeat()},bindings=bindings,config_hash=cfg)
    assert taken.line.world_state.state['coins']==2
    bundle['transfers'][0]['patch']['coins']=7
    with pytest.raises(ValueError,match='digest'):
        import_bundle(bundle)


def test_sampling_and_chain_boundaries(tmp_path):
    from megumi import World
    a,b=pair(tmp_path)
    for folder, field, value in [(a,'secret',17), (b,'change',-1)]:
        path=folder/'world.yaml'
        doc=yaml.safe_load(path.read_text('utf8'))
        doc['runtime']['initial_distribution']={
            'law':{'rows':{'*':{'only':{'weight':1,'state':{field:value}}}}}}
        path.write_text(yaml.safe_dump(doc),'utf8')
    parent,child=World.load(a),World.load(b)
    game=parent.session(8,streams={'policy':11})
    list(game.events())
    chain=Chain.start(game,parent.id,parent.config_hash,'talk',seats(),target=b)
    assert chain.child.line.world_state.state=={'inbox':4,'change':-1}
    list(chain.child.events(auto=True))
    entered=child.export(chain.child).to_dict()
    assert entered['version']==4 and len(entered['transfers'])==1
    assert child.resume(entered,0).line.world_state.state['inbox']==4
    chain.finish()
    clone=parent.restore(game.checkpoint(parent.id,parent.config_hash))
    assert clone.line.world_state.state=={'coins':3,'secret':17}
    list(clone.events(auto=True))
    data=parent.export(clone).to_dict()
    assert data['sampling']==game.sampling
    resumed=parent.resume(data,1)
    list(resumed.events(auto=True))
    assert parent.export(resumed).to_dict()==data


def test_one_way_and_empty_patch_crn(tmp_path):
    a,b=pair(tmp_path,empty=True)
    game,bindings,ops,cfg=open_parent(a)
    base,*_=open_parent(a)
    chain=Chain.start(game,'parent',cfg,'talk',seats(),target=b)
    list(chain.child.events(auto=True))
    chain.finish()
    for g in (game,base):
        list(g.events(auto=True))
    assert history_fingerprint(game.line.history)==history_fingerprint(base.line.history)
    sub=tmp_path/'one'
    sub.mkdir()
    a,b=pair(sub,back=False)
    parent,_,_,cfg=open_parent(a)
    list(parent.events(auto=True))
    other=Chain.start(parent,'parent',cfg,'talk',seats(),target=b)
    list(other.child.events(auto=True))
    assert other.finish() is other.child and parent.state=='FINISHED'
    assert other.child.line.world_state.state['inbox']==4


def test_rollback_and_budget(tmp_path):
    a,b=pair(tmp_path)
    game,_,_,cfg=open_parent(a)
    start=game.line
    chain=Chain.start(game,'parent',cfg,'talk',seats(),target=b)
    assert chain.child.budget.reserve(['test'])
    assert game.budget.calls==63
    list(chain.child.events(auto=True))
    from dataclasses import replace
    child=chain.child
    child.line=replace(child.line,world_state=child.line.world_state.patch({'change':-10}))
    with pytest.raises(ValueError,match='bounds'):
        chain.finish()
    assert game.line is start and game.state=='SUSPENDED'
    chain.cancel()
    assert game.state=='PAUSED' and game.budget.calls==63


def test_delayed_effect_frozen(tmp_path):
    a,b=pair(tmp_path)
    (a/'manifest.json').write_text(json.dumps({'engine':{'resolver':'hooks:resolve'}}))
    (a/'hooks.py').write_text("""from megumi.kernel.defaults import StandardResolver
from megumi.kernel.protocols import ScheduleEffect, StatePatch
def resolve(events,ctx):
    effects=list(StandardResolver()(events,ctx))
    if ctx.t==0:
        effects.append(ScheduleEffect(1,StatePatch({'due':1})))
    return tuple(effects)
""")
    game,bindings,_,cfg=open_parent(a)
    chain=Chain.start(game,'parent',cfg,'talk',seats(),target=b)
    list(chain.child.events(auto=True))
    chain.finish()
    assert len(game.line.world_state.scheduled)==1
    list(game.events(auto=True))
    restored=replay_bundle(import_bundle(game.report('parent',cfg)['bundle']),bindings)
    assert [len(r.fired) for r in restored]==[0,1,0]
    assert restored[-1].world_state.state['due']==1

def test_reopen_suspended_pair(tmp_path):
    a,b=pair(tmp_path)
    game,bindings,ops,cfg=open_parent(a)
    flow=Chain.start(game,'parent',cfg,'talk',seats(),target=b)
    list(flow.child.events())
    assert flow.child.budget.reserve(['one request'])
    progress=flow.child.checkpoint('child',flow.child_config)
    restored=Chain.reopen(flow.checkpoint.model_dump(),progress.model_dump(),seats(),seats(),
                          parent_args=dict(bindings=bindings,ops=ops,config_hash=cfg),
                          child_args=dict(bindings=load(b)[1],config_hash=flow.child_config))
    assert restored.parent.state=='SUSPENDED' and restored.child.line.t==1
    assert restored.parent.budget.calls==63
    for chain in (flow,restored):
        list(chain.child.events(auto=True))
        chain.finish()
    assert flow.parent.transfers==restored.parent.transfers

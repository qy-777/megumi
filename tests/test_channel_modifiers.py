"""Runtime integration, including compound actions and private projections."""
from pathlib import Path

import pytest
import yaml
from megumi.runtime.session import Session
from megumi.policies.seats import HumanSeat
from megumi.replay.bundle import history_fingerprint, import_bundle, replay_bundle
from megumi.runtime.loader import load
from megumi.schemas.channels import attenuate
from megumi.schemas import ScenarioTemplate


def example(layer):
    doc=yaml.safe_load((Path(__file__).resolve().parents[1] / 'examples/communication.yaml').read_text('utf8'))
    doc['runtime'].update(initial_state={'fog':0}, renewable=['post','sign','oil'],
        effects=[dict(set_state={'fog':0}),dict(actions=['seal'],set_state={'fog':1})],
        visible_fields={'sender':['fog']},observation=['channel','resources'],
        channel_modifiers=[dict(target='receiver' if layer=='in' else 'sender',
            layer=layer,when={'fog':1},fidelity_scale=0)])
    return doc


@pytest.mark.parametrize('layer,offset',[('out',1),('base',2),('in',3)])
def test_modulated_rows_and_replay(tmp_path,layer,offset):
    path=tmp_path/'fixture.yaml'
    path.write_text(yaml.safe_dump(example(layer),sort_keys=False),'utf8')
    _,b,ops,cfg=load(path)
    g=Session(b,{i:HumanSeat() for i in b.actors},79,ops)
    def step(plan):
        list(g.events(actions={0:plan,1:['idle'],2:['idle'],3:['idle']}))
        return list(g.line.history[-1].channel_trace.values())
    assert step(['seal'])==[(0,0,0,0)]
    owner=list(g.events())[-1]
    assert owner['info']['channel']['0:1'][layer][0][1]==1
    receiver=list(g.events(actions={0:['release','ferry']}))[-1]
    assert receiver['info']['channel']['0:1'][layer][0][1]==0
    list(g.events(actions={1:['idle'],2:['idle'],3:['idle']}))
    traces=list(g.line.history[-1].channel_trace.values())
    assert {r[0] for r in traces}=={0,1}
    for r in traces:
        assert r==(r[0],)*offset+(1-r[0],)*(4-offset)
    assert step(['release'])==[(1,1,1,1)]
    step(['idle'])
    bundle=g.report('fixture',cfg)['bundle']
    assert history_fingerprint(replay_bundle(import_bundle(bundle),b,config_hash=cfg,
                                            interventions=ops))==bundle['fingerprint']


def test_modulation_does_not_redistribute_contact():
    assert attenuate((.6,.1,.1,.2),0,.5,[0,1,0])==pytest.approx((.3,.4,.1,.2))
    assert attenuate((0,0,0,1),3,0)==(0,0,0,1)


@pytest.mark.parametrize('bad',[dict(when={'oops':1}),dict(peer='clerk'),dict(weights=[0,1])])
def test_reject_unwired_modifier(bad):
    doc=example('out')
    doc['runtime']['channel_modifiers'][0].update(bad)
    with pytest.raises(ValueError,match='channel_modifiers'):
        ScenarioTemplate.model_validate(doc)


def test_noise_prior_expansion():
    from megumi.schemas.channels import raw_matrices
    doc=example('out')
    doc.update(noise=[.96,.88,.95],theory={'noise_prior':[.2,.8]})
    s=ScenarioTemplate.model_validate(doc)
    for layer,p in zip(raw_matrices(s,s.edges[0],s.controls),s.noise):
        assert layer[0]==pytest.approx([p+.2*(1-p),.8*(1-p)])
        assert layer[1]==pytest.approx([.2*(1-p),p+.8*(1-p)])
    for prior in ([.4,.4],[.5,.25,.25]):
        doc['theory']['noise_prior']=prior
        with pytest.raises(ValueError,match='noise_prior'):
            ScenarioTemplate.model_validate(doc)

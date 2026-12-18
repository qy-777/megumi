import json
import httpx
import pytest

from megumi import World, HumanSeat, LLMSeat, history_fingerprint


def doc():
    identity=[[1,0],[0,1]]
    flip=[[0,1],[1,0]]
    return dict(rounds=2,actors=dict(a=dict(budget=4),b=dict(budget=4,reception='identity'),
                                    c=dict(budget=4,reception='faithful'),d=dict(budget=4)),
                theory={'matrices':[identity,flip,flip]},
                edges=[dict(source='a',target=k,detection=1) for k in 'bcd'],
                runtime=dict(dialogue=True,observation=['channel']))


def send(d):
    w=World.from_yaml(json.dumps(d))
    s=w.session(7,seats={'a':HumanSeat()},streams={'channel':53})
    for _ in range(2):
        list(s.events({0:['send']},texts={0:'message'}))
    wire=w.export(s)
    assert history_fingerprint(w.replay(wire))==history_fingerprint(s.line.history)
    return w,s


def test_custom_matrix_and_modifier_precedence():
    d=doc()
    d['edges'][0]['matrices']=[None,None,[[0,1],[1,0]]]
    d['edges'][1]['noise']=[0,0,0]
    d['runtime'].update(initial_state=dict(flag=1), channel_modifiers=[
        dict(layer='in',target='b',fidelity_scale=0,when=dict(flag=1)),
        dict(layer='base',target='a',peer='c',fidelity_scale=0,when=dict(flag=1))])
    w,s=send(d)
    assert s.line.history[0].observations=={(0,1):0,(0,2):1,(0,3):1}
    traces={j:v for (_,j,_),v in s.line.history[0].channel_trace.items()}
    assert traces=={1:(1,1,0,0),2:(1,1,1,1),3:(1,1,0,1)}
    assert w.observe(s,'b').info.messages[0]['text'] is None
    assert w.observe(s,'c').info.messages[0]['text']=='message'
    assert w.observe(s,'b').info.channel['0:1']['in'][1]==(0.,1.,0.)
    assert w.capabilities()['wiring']['edges.0.matrices.2']['status']=='MASKED'
    assert w.capabilities()['wiring']['runtime.channel_modifiers.1']['status']=='MASKED'
    d['actors']['b']['decoding']=.1
    with pytest.raises(ValueError,match='conflicts'):
        send(d)


@pytest.mark.parametrize('mode',['identity','faithful'])
@pytest.mark.parametrize('case',['absent','contact','hidden','trace','group'])
def test_preserve_discovery_erasure_and_routing(mode,case):
    d=doc()
    d['actors']['c']['reception']=mode
    if case=='absent':
        d['edges'][1]['detection']=0
    if case=='contact':
        d['edges'][1]['disclosure']=0
    if case=='hidden':
        d['actors']['c']['contact_only']=True
    if case in ('group','trace'):
        d['runtime'].update(groups={'pair':['a','b']},channels={'send':['pair']})
        if case=='trace':
            d['runtime']['contact_traces']={'send':['c']}
    w,s=send(d)
    info=w.observe(s,'c').info
    if case in ('absent','group'):
        assert not info.observations and not info.messages
    else:
        assert all(x[-1]=='⊥' for x in info.observations)
        assert len(info.messages)==2 and all(x['text'] is None for x in info.messages)
    for layer in ('out','base','in'):
        for marker in ('⊥','∅'):
            assert w.bindings.channel(marker,(),{},None,0,2,layer,None)=={marker:1.}


def test_no_effect_on_other_receiver_and_http():
    d=doc()
    d.pop('theory')
    d['actors']['a']['distortion']=1
    d['noise']=[1,1,0]
    w,s=send(d)
    assert s.line.history[0].observations=={(0,1):0,(0,2):1,(0,3):1}
    del d['actors']['c']['reception']
    _,standard=send(d)
    assert [r.observations[0,3] for r in standard.line.history]==[r.observations[0,3] for r in s.line.history]
    bodies=[]
    def respond(req):
        body=json.loads(req.content)
        assert body['temperature']==.1
        bodies.append(json.loads(body['messages'][-1]['content'])['private'])
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(
            dict(actions=['idle'],valuations={'price':9}))}}]})
    game=w.session(7,seats={'a':HumanSeat(),'c':LLMSeat(httpx.MockTransport(respond),valuation_keys=['price'])},
                   streams={'channel':53})
    for _ in range(2):
        list(game.events({0:['send']},texts={0:'message'},credentials={2:{'temperature':.1}}))
    assert bodies[1]['messages'][0]['text']=='message'
    assert bodies[1]['valuations']=={'price':9}
    assert w.export(game).to_dict()==w.export(s).to_dict()


def test_signal_and_budget_condition():
    d=doc()
    d['actors']['b'].update(budget=2, reactions=[
        dict(sender='a',signals=['0'],budget_min={'time':2},choose=dict(send=1))])
    w,s=send(d)
    assert [r.actions[1] for r in s.line.history]==['idle','send']
    d['actors']['b']['budget']=1
    w,s=send(d)
    assert [r.actions[1] for r in s.line.history]==['idle','idle']

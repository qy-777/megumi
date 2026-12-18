"""Offline CPython model adapter example. All HTTP requests use MockTransport."""
import json
import httpx
from megumi import World, LLMSeat, HumanSeat, history_fingerprint


def verify():
    spec = {'resale':dict(description='Expected resale proceeds in tokens',minimum=0,maximum=80)}
    def reply(req):
        assert req.url.host=='mock.invalid'
        prompt = json.loads(json.loads(req.content)['messages'][-1]['content'])
        assert prompt['valuation_items']==spec
        info = prompt['private']
        if info['turn']==0:
            assert info['valuations']=={}
            answer = dict(actions=['idle'],valuations={'resale':10})
        elif info['turn']==1:
            assert info['observations']==[[0,0,1]]
            answer = dict(actions=['idle'],valuations={'resale':46.57})
        else:
            answer = dict(actions=['send' if info['valuations']['resale']>40 else 'idle'])
        return httpx.Response(200,json={'choices':[{'message':{'content':json.dumps(answer)}}]})

    world = World.from_yaml(json.dumps(dict(rounds=3,actors=dict(seller=dict(budget=4),
        buyer=dict(budget=4,reception='identity')),edges=[dict(source='seller',target='buyer',detection=1)])))
    buyer = LLMSeat(httpx.MockTransport(reply),valuation_keys=spec)
    session = world.session(7,seats=dict(seller=HumanSeat(),buyer=buyer),streams={'channel':2})
    for action in ('send','idle','idle'):
        list(session.events({0:[action]},credentials={1:dict(base_url='https://mock.invalid/v1')}))
    # A trusted host must authorize this role separately before exposing any reads.
    log = session.valuation_history('buyer',authorized=True)
    assert log[1]['before']=={'resale':10} and log[1]['updates']=={'resale':46.57}
    assert log[2]['actual']==['send'] and log[2]['updates']=={}
    wire = world.export(session).to_dict()
    assert 'resale' not in str(wire) and 'resale' not in world.observe(session,'seller').model_dump_json()
    assert history_fingerprint(world.replay(wire))==wire['fingerprint']
    return wire['fingerprint']


if __name__=='__main__':
    print(verify())

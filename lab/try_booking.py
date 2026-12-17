"""Local opt-in. No credentials or responses are packaged with Lab."""
import argparse
import asyncio
import json
import os

from lab.booking import ENDPOINT, booking_view, payload
from lab.social import stories, source
from lab.experiment import prepare, play
from engine.sandbox import effective


async def attempt(story,condition,request):
    raw = source(story, hide_contact=condition=='unseen')
    last = 'yes' if condition=='explicit' else 'later'
    changes = [[0,0,['ask']],[3,0,['soft']],[5,0,[last]]]
    prepared = prepare(raw,story['id'],{})
    async def simulate(moves,stop_at=None):
        return await play(prepared,story['id'],4,[],moves,stop_at=stop_at)
    menu = await simulate(changes,stop_at=(6,1))
    view = booking_view(story,menu['info'])
    action,tokens = await request(payload(story,view))
    if action not in ('in','out') or (action,) not in menu['plans']:
        raise ValueError('No valid decision')
    result = await simulate(changes+[[6,1,[action]]])
    state = result['frames'][-1]['state']
    if state['reply']!=int(action=='in'):
        raise ValueError('Payment failed')
    return dict(condition=condition,paid=3+int(state['reply']),arrived=3+int(state['offer']==1),
                tokens=tokens,fingerprint=result['bundle']['fingerprint'])


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--calls', type=int, choices=range(1,7), required=True)
    args=parser.parse_args()
    if effective(False):
        raise SystemExit('Sandbox: network disabled')
    import httpx
    if os.name=='nt':
        from lab.local_secret import read_key
        key=read_key()
    else:
        key=os.environ['DEEPSEEK_API_KEY']
    async def request(body):
        async with httpx.AsyncClient(timeout=25,trust_env=False,follow_redirects=False) as client:
            response=await client.post(ENDPOINT,headers={'Authorization':'Bearer '+key},json=body)
        if response.status_code!=200:
            raise SystemExit(f'DeepSeek HTTP {response.status_code}. Stopped.')
        data=response.json()
        return json.loads(data['choices'][0]['message']['content'])['action'],data['usage']['total_tokens']
    story=next(s for s in stories() if s.get('reservation'))
    for condition in ('trace','unseen','explicit','explicit','unseen','trace')[:args.calls]:
        try:
            print(await attempt(story,condition,request),flush=True)
        except Exception as exc:
            raise SystemExit('Stopped without retry: '+type(exc).__name__) from None


if __name__=='__main__':
    asyncio.run(main())

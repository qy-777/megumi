import json
import secrets
from collections import OrderedDict
from typing import Literal
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, SecretStr
from engine.llm_bridge import PRESETS, decide
from engine.seats import ScriptSeat, SolverSeat, LLMSeat, HumanSeat
from engine.session import Session, BatchRunner
from engine.sandbox import SandboxLimitError

class Options(BaseModel):
    provider: Literal['ollama','deepseek','openai','openrouter','custom']='ollama'
    system_prompt: str=Field(default='',max_length=4000)
    model: str=''
    base_url: str=''
    api_key: SecretStr=SecretStr('')

    def config(self):
        return dict(self.model_dump(exclude={'api_key'}),api_key=self.api_key.get_secret_value())


class Setup(BaseModel):
    template: str
    settings: dict[str,float]={}
    overrides: dict[str,float]={}
    previous: str | None=None
    seats: dict[int,Literal['human','solver','cfr','llm','script','random']]
    seed: int=Field(default=20261215,ge=0,lt=2**32)
    iterations: int=Field(default=2,ge=1,le=2000)


class Start(Setup):
    parent_id: str | None=None
    link_id: str | None=None


class Return(BaseModel):
    session_id: str
    cancel: bool=False


class Batch(Setup):
    seeds: list[int]=Field(min_length=1,max_length=256)
    credentials: dict[int,Options]={}


class Move(BaseModel):
    session_id: str
    command: Literal['step','auto','pause','abort']='step'
    actions: dict[int,list[str]]={}
    beliefs: dict[int,dict]={}
    texts: dict[int,str]={}
    credentials: dict[int,Options]={}


def install(app,resolve,limits,public):
    from benchmark.chain import Chain,link_for
    sessions=OrderedDict()
    chains={}

    @app.get('/api/llm/presets')
    def presets():
        return PRESETS

    @app.post('/api/llm/probe')
    def probe(req:Options):
        if public():
            raise HTTPException(403,'local only')
        _,m=decide({},[('ok',)],req.config())
        return dict(ok=not m['fallback'],message=m['rationale'] if m['fallback'] else '连接正常，JSON 可用')

    def setup(req,count=1):
        ctx=resolve(world_id=req.template, settings=req.settings, overrides=req.overrides)
        b=ctx['bindings']
        if set(req.seats)!=set(b.actors):
            raise HTTPException(400,'座位与参与人不匹配')
        if public() and ('llm' in req.seats.values() or
                         (ctx['s'].runtime and ctx['s'].runtime.parser=='model')):
            raise HTTPException(403,'local only')
        limits(turns=b.rounds,episodes=count,solver_iters=req.iterations)
        factories=dict(human=HumanSeat,solver=lambda:SolverSeat(iterations=req.iterations),
                       cfr=lambda:SolverSeat('cfr',req.iterations),llm=LLMSeat,
                       script=ScriptSeat,random=lambda:ScriptSeat(True))
        return ctx,{i:factories[req.seats[i]]() for i in b.actors}

    @app.post('/api/seats/start')
    async def start(req:Start):
        ctx,seats=setup(req)
        b=ctx['bindings']
        if bool(req.parent_id)!=bool(req.link_id) or (req.previous and req.parent_id):
            raise HTTPException(400,'ambiguous continuation')
        if len(sessions)>=128:
            victim=next((k for k,(g,_,_) in sessions.items()
                         if k!=req.parent_id and g.state!='SUSPENDED' and not g.lock.locked()
                         and not (k in chains and chains[k].status=='OPEN')),None)
            if not victim:
                raise HTTPException(400,'session capacity reached')
        if req.previous:
            prior=sessions.get(req.previous)
            opts=b.meta.get('options')
            if not prior or prior[0].state!='FINISHED' or prior[1:]!=(req.template,ctx['config_hash']) or not opts or not opts.continuation:
                raise HTTPException(400,'invalid continuation')
            state=prior[0].line.world_state.state
            initial=dict(opts.initial_state)
            for source,target in opts.continuation.items():
                if source in state and type(state[source]) in (float,int):
                    initial[target]=state[source]
            b=b.replace_meta(initial_state=initial)
        sid=secrets.token_urlsafe(24)
        if req.parent_id:
            prior=sessions.get(req.parent_id)
            if not prior or req.parent_id in chains:
                raise HTTPException(400,'invalid parent')
            try:
                link=link_for(prior[0],req.link_id)
                if link.target!=req.template:
                    raise ValueError('child world mismatch')
                flow=Chain.start(*prior,link.id,seats,compiled=(b,ctx['ops'],ctx['config_hash']))
            except ValueError as exc:
                raise HTTPException(400,str(exc)) from None
            game=flow.child
            if link.back is not None:
                chains[sid]=flow
        else:
            game=Session(b,seats,req.seed,ctx['ops'],ctx['action_tags'])
        if len(sessions)>=128:
            sessions.pop(victim)
            chains.pop(victim,None)
        sessions[sid]=(game,req.template,ctx['config_hash'])
        return dict(session_id=sid,state=game.state)

    @app.post('/api/seats/return')
    async def return_to_parent(req:Return):
        chain=chains.get(req.session_id)
        if not chain:
            raise HTTPException(404,'unknown transfer')
        try:
            if req.cancel:
                chain.cancel()
            else:
                chain.finish()
        except ValueError as exc:
            raise HTTPException(400,str(exc)) from None
        return dict(status=chain.status,next_step=chain.parent.line.t)

    @app.post('/api/seats/preview')
    def preview(req:Setup):
        from statistics import mean
        ctx,seats=setup(req,16)
        if any(isinstance(x,(HumanSeat,LLMSeat)) for x in seats.values()):
            raise HTTPException(400,'offline preview only')
        samples=[]
        for j in range(16):
            g=Session(ctx['bindings'],seats,req.seed+j,ctx['ops'],ctx['action_tags'])
            list(g.events(auto=True))
            samples.append(g.report(req.template,ctx['config_hash'])['scores'])
        stats={}
        for name,col in zip(ctx['s'].actors,zip(*samples)):
            ordered=sorted(col)
            stats[name]=dict(mean=mean(col),cvar10=(ordered[0]+.6*ordered[1])/1.6)
        return dict(stats=stats)

    @app.post('/api/seats/batch')
    def batch(req:Batch):
        ctx,seats=setup(req,len(req.seeds))
        if public() and req.credentials:
            raise HTTPException(403,'sandbox disallows credentials')
        return BatchRunner(ctx['bindings'],seats,ctx['ops'],ctx['action_tags']).run(
            req.seeds,{i:o.config() for i,o in req.credentials.items()})

    @app.post('/api/seats/advance')
    async def advance(req:Move):
        if req.session_id not in sessions:
            raise HTTPException(404,'unknown session')
        game,name,digest=sessions[req.session_id]
        if game.state=='SUSPENDED':
            raise HTTPException(400,'原局挂起中，请先完成或取消子局')
        if public() and any(isinstance(s,LLMSeat) for s in game.seats.values()):
            raise HTTPException(403,'local only')
        if req.command in ('pause','abort'):
            game.control(req.command)
            return dict(state=game.state)
        if public() and req.credentials:
            raise HTTPException(403,'sandbox disallows credentials')
        async def stream():
            from contextlib import aclosing
            events=game.stream(req.actions,{i:o.config() for i,o in req.credentials.items()},req.command=='auto',req.texts,req.beliefs)
            try:
                async with aclosing(events):
                    async for row in events:
                        if (any(isinstance(s,HumanSeat) for s in game.seats.values())
                                and row['event'] in ('seat_thinking','seat_decided')):
                            continue
                        yield 'data: '+json.dumps(row,default=str)+'\n\n'
                if game.state=='FINISHED':
                    yield 'data: '+json.dumps(dict(event='report',**game.report(name,digest)),default=str)+'\n\n'
            except SandboxLimitError:
                raise
            except (ValueError,TypeError,KeyError):
                yield 'data: {"event":"error","message":"Invalid move or session state"}\n\n'
        return StreamingResponse(iter([r async for r in stream()]) if public() else stream(),media_type='text/event-stream')

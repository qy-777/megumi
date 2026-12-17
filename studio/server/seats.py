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
    model: str=''
    base_url: str=''
    api_key: SecretStr=SecretStr('')

    def config(self):
        return dict(self.model_dump(exclude={'api_key'}),api_key=self.api_key.get_secret_value())


class Setup(BaseModel):
    template: str
    seats: dict[int,Literal['human','solver','cfr','llm','script','random']]
    seed: int=Field(default=20261215,ge=0,lt=2**32)
    iterations: int=Field(default=2,ge=1,le=2000)


class Batch(Setup):
    seeds: list[int]=Field(min_length=1,max_length=256)
    credentials: dict[int,Options]={}


class Move(BaseModel):
    session_id: str
    command: Literal['step','auto','pause','abort']='step'
    actions: dict[int,list[str]]={}
    credentials: dict[int,Options]={}


def install(app,resolve,limits,public):
    sessions=OrderedDict()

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
        ctx=resolve(world_id=req.template)
        b=ctx['bindings']
        if set(req.seats)!=set(b.actors):
            raise HTTPException(400,'座位与参与人不匹配')
        if public() and 'llm' in req.seats.values():
            raise HTTPException(403,'local only')
        limits(turns=b.rounds,episodes=count,solver_iters=req.iterations)
        factories=dict(human=HumanSeat,solver=lambda:SolverSeat(iterations=req.iterations),
                       cfr=lambda:SolverSeat('cfr',req.iterations),llm=LLMSeat,
                       script=ScriptSeat,random=lambda:ScriptSeat(True))
        return ctx,{i:factories[req.seats[i]]() for i in b.actors}

    @app.post('/api/seats/start')
    def start(req:Setup):
        ctx,seats=setup(req)
        game=Session(ctx['bindings'],seats,req.seed,ctx['ops'],ctx['action_tags'])
        sid=secrets.token_urlsafe(24)
        sessions[sid]=(game,req.template,ctx['config_hash'])
        if len(sessions)>128:
            sessions.popitem(last=False)
        return dict(session_id=sid,state=game.state)

    @app.post('/api/seats/batch')
    def batch(req:Batch):
        ctx,seats=setup(req,len(req.seeds))
        return BatchRunner(ctx['bindings'],seats,ctx['ops'],ctx['action_tags']).run(
            req.seeds,{i:o.config() for i,o in req.credentials.items()})

    @app.post('/api/seats/advance')
    def advance(req:Move):
        if req.session_id not in sessions:
            raise HTTPException(404,'unknown session')
        game,name,digest=sessions[req.session_id]
        if public() and any(isinstance(s,LLMSeat) for s in game.seats.values()):
            raise HTTPException(403,'local only')
        if req.command in ('pause','abort'):
            game.control(req.command)
            return dict(state=game.state)
        def stream():
            try:
                for row in game.events(req.actions,{i:o.config() for i,o in req.credentials.items()},req.command=='auto'):
                    yield 'data: '+json.dumps(row,default=str)+'\n\n'
                if game.state=='FINISHED':
                    yield 'data: '+json.dumps(dict(event='report',**game.report(name,digest)),default=str)+'\n\n'
            except SandboxLimitError:
                raise
            except (ValueError,TypeError,KeyError):
                yield 'data: {"event":"error","message":"Invalid move or session state"}\n\n'
        return StreamingResponse(iter(list(stream())) if public() else stream(),media_type='text/event-stream')

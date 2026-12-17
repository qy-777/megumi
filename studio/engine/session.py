"""Turn transactions. Only fully settled steps become visible to the next turn."""
import asyncio
from runtime.dialogue import project, resolve, deliver
from .llm_bridge import CallBudget
from .replay_bundle import history_fingerprint
from dataclasses import replace
from statistics import mean
from threading import Lock
from types import MappingProxyType as frozen
from .events import legal_bundles
from .kernel import prepare_step, apply_interventions, terminal_preference
from .replay_bundle import scripted_bindings, export_bundle
from .timeline import Timeline
from .rng import CoordinateRNG
from .seats import HumanSeat, SolverSeat, LLMSeat
from .telemetry import telemetry_report


class Session:
    def __init__(self, bindings, seats, seed, ops=(), tags=None):
        self.line=Timeline.start(bindings,rng=CoordinateRNG(seed))
        self.seats,self.seed,self.ops,self.tags=seats,seed,ops,tags
        self.state='IDLE'
        self.lock=Lock()
        self.pending={}
        self.text={}
        self.rows=[]
        self.work=None
        opts=bindings.meta.get('options')
        self.budget=CallBudget(opts.calls,opts.tokens) if opts else CallBudget()
        self.initial=dict(bindings.meta.get('initial_state',{}))
        self.line=replace(self.line,world_state=self.line.world_state.patch(self.initial))

    def control(self, command):
        if self.state not in ('FINISHED','ABORTED'):
            self.state={'pause':'PAUSED','abort':'ABORTED'}[command]
            work=self.work
            if work and not work.done():
                work.get_loop().call_soon_threadsafe(work.cancel)
            if command=='abort':
                self.pending.clear()
                self.text.clear()

    def events(self, actions=None, credentials=None, auto=False, texts=None):
        stream=self.stream(actions,credentials,auto,texts)
        with asyncio.Runner() as runner:
            while True:
                try:
                    yield runner.run(anext(stream))
                except StopAsyncIteration:
                    return

    async def stream(self, actions=None, credentials=None, auto=False, texts=None):
        keys=[x.get('api_key') for x in (credentials or {}).values() if x.get('api_key')]
        if any(k in text for text in (texts or {}).values() for k in keys):
            raise ValueError('secret in dialogue')
        if not self.lock.acquire(False):
            raise ValueError('session busy')
        try:
            if self.state in ('FINISHED','ABORTED'):
                raise ValueError('session closed')
            self.state='RUNNING'
            while self.state=='RUNNING':
                from .sandbox import check_deadline
                check_deadline()
                line=self.line
                t=line.t
                b=apply_interventions(line.bindings,self.ops,line.history,t)
                ctx,active,_=prepare_step(b,line.history,line.budgets,t,line.rng,world_state=line.world_state)
                model=b.meta.get('action_model')
                menus={}
                for i in active:
                    mask=b.feasible(ctx,i)
                    allowed=b.meta.get('actor_spaces',{}).get(i,b.actions)
                    mask={a:ok and a in allowed for a,ok in mask.items()}
                    choices=(legal_bundles(b,ctx.budgets[i],i,t,model,mask)
                             if model and model.simultaneous else [(a,) for a in b.actions if mask.get(a)])
                    legal=[a for a in choices if a]
                    if not legal:
                        raise ValueError('no legal action')
                    menus[i]=(project(b,ctx,i,self.rows),legal)
                for i,(info,legal) in menus.items():
                    if isinstance(self.seats[i],HumanSeat) and i not in self.pending:
                        if i not in (actions or {}):
                            self.state='WAITING_HUMAN'
                            yield dict(event='waiting',state=self.state,info=dict(info,budget=ctx.budgets[i].values),legal=legal)
                            return
                        self.pending[i]=self.seats[i].choose(info,legal,action=actions[i])[0]
                        if (texts or {}).get(i):
                            self.text[i]=texts[i]
                selected={}
                metadata={}
                for i in menus:
                    yield dict(event='seat_thinking',actor=i)
                if self.state!='RUNNING':
                    return
                async def choose(i):
                    info,legal=menus[i]
                    def evaluate(a,k):
                        trial=replace(line,bindings=scripted_bindings(line.bindings,{(t,i):a}),
                                      rng=CoordinateRNG(self.seed,k+1))
                        return terminal_preference(b,trial.run(b.rounds-t,interventions=self.ops).history,i)
                    seat=self.seats[i]
                    config=(credentials or {}).get(i,{})
                    opts=b.meta.get('options')
                    from runtime.world import scripted_choice
                    draw=line.rng.uniform(t,3,actor_i=i)
                    def script():
                        return scripted_choice(b.meta['scenario'],i,legal,line.history,
                                               draw,line.rng.uniform(t,10,actor_i=i))
                    private=dict(info,persona=b.meta.get('personas',{}).get(i,''))
                    act,meta=await seat.decide(private,legal,action=self.pending.get(i),
                        draw=draw,evaluate=evaluate,script=script if 'scenario' in b.meta else None,
                        config=dict(config,dialogue=bool(opts and opts.dialogue)),budget=self.budget)
                    text=self.text.get(i) or meta.pop('utterance',None)
                    if any(k in (text or '') or k in meta.get('rationale','') for k in keys):
                        text=None
                        meta['rationale']=''
                    act,parsed=await resolve(b,info,legal,act,text,config,self.budget,getattr(seat,'transport',None))
                    record=dict(rationale='',retry_count=0,fallback=False,latency_ms=0,action_probs={})
                    record.update(meta,**parsed)
                    return i,act,record,text

                async def barrier():
                    async with asyncio.TaskGroup() as group:
                        tasks=[group.create_task(choose(i)) for i in menus]
                    return [task.result() for task in tasks]
                self.work=asyncio.create_task(barrier())
                try:
                    decisions=await asyncio.wait_for(self.work,timeout=30)
                except asyncio.CancelledError:
                    if self.state in ('PAUSED','ABORTED'):
                        return
                    raise
                except (ExceptionGroup,TimeoutError) as exc:
                    self.pending.clear()
                    self.text.clear()
                    raise ValueError('decision failed') from exc
                finally:
                    self.work=None
                if self.state!='RUNNING':
                    return
                for i,act,record,text in decisions:
                    selected[t,i]=act
                    metadata[i]=frozen(dict(record,action_probs=frozen(record['action_probs'])))
                new=replace(line,bindings=scripted_bindings(line.bindings,selected)).advance(interventions=self.ops)
                rec=replace(new.history[-1],decision_meta=frozen(metadata))
                self.line=replace(new,bindings=line.bindings,history=line.history+(rec,))
                if b.meta.get('options') and b.meta['options'].dialogue:
                    self.rows.extend(deliver(rec,{i:text for i,_,_,text in decisions}))
                self.text.clear()
                actions=None
                self.pending.clear()
                if new.world_state.terminated or new.t==b.rounds:
                    self.state='FINISHED'
                elif not auto:
                    self.state='PAUSED'
                for i,act,record,text in decisions:
                    yield dict(event='seat_decided',actor=i,actions=act,**record)
                yield dict(event='step_settled',turn=new.t,state=self.state)
        finally:
            if self.state=='RUNNING':
                self.state='PAUSED'
            self.lock.release()

    def report(self, world_id, config_hash):
        h=self.line.history
        bundle=export_bundle(h,world_id=world_id,config_hash=config_hash,master_seed=self.seed).to_dict()
        b=self.line.bindings
        if b.meta.get('compiler'):
            bundle.update(version=2,initial=self.initial,settings=b.meta.get('settings',{}),
                          overrides=b.meta.get('overrides',{}),fingerprint=history_fingerprint(h))
        decisions=[dict(turn=r.t,actor=i,rationale=m['rationale'],retry_count=m['retry_count'],
                        fallback=m['fallback'],actions=[e.action_id for e in r.events[i]])
                   for r in h for i,m in r.decision_meta.items()]
        model_rows=[m for r in h for i,m in r.decision_meta.items() if isinstance(self.seats[i],LLMSeat)]
        usage=[m.get('token_usage') for m in model_rows]
        attempts=dict(decisions=len(model_rows),retries=sum(m['retry_count'] for m in model_rows),
                      retry_rate=sum(m['retry_count']>0 for m in model_rows)/max(1,len(model_rows)),
                      fallback_rate=sum(m['fallback'] for m in model_rows)/max(1,len(model_rows)),
                      tokens=sum(usage) if usage and None not in usage else None)
        return dict(bundle=bundle,decisions=decisions,model_usage=attempts,telemetry=telemetry_report(h,action_tags=self.tags),
                    messages=self.rows,state_values=dict(self.line.world_state.state),
                    remaining=[list(self.line.budgets[i].values) for i in self.seats],
                    scores=[terminal_preference(self.line.bindings,h,i) for i in self.seats])


class BatchRunner:
    def __init__(self, bindings, seats, ops=(), tags=None):
        if any(isinstance(s,HumanSeat) for s in seats.values()):
            raise ValueError('batch requires automated seats')
        self.args=bindings,seats,ops,tags

    def run(self,seeds,credentials=None):
        b,seats,ops,tags=self.args
        effort,retries,gaps=[],[],[]
        for seed in seeds:
            game=Session(b,seats,seed,ops,tags)
            baseline=Session(b,{i:SolverSeat(iterations=1) for i in seats},seed,ops,tags)
            for event in game.events(credentials=credentials,auto=True):
                if event['event']=='seat_decided' and isinstance(seats[event['actor']],LLMSeat):
                    retries.append(event['retry_count']>0)
            list(baseline.events(auto=True))
            effort.append(telemetry_report(game.line.history,action_tags=tags)['effort']['internal_fraction'])
            gaps.append([terminal_preference(b,game.line.history,i)-terminal_preference(b,baseline.line.history,i)
                         for i in seats])
        return dict(internal_fraction=mean(effort),retry_rate=mean(retries or [0]),
                    solver_delta=list(map(mean,zip(*gaps))),episodes=len(seeds))

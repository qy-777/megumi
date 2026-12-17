"""Turn transactions. Only fully settled steps become visible to the next turn."""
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

    def control(self, command):
        if self.state not in ('FINISHED','ABORTED'):
            self.state={'pause':'PAUSED','abort':'ABORTED'}[command]

    def events(self, actions=None, credentials=None, auto=False):
        if not self.lock.acquire(False):
            raise ValueError('session busy')
        try:
            if self.state in ('FINISHED','ABORTED'):
                raise ValueError('session closed')
            self.state='RUNNING'
            while self.state=='RUNNING':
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
                    legal=[a for a in choices if a] or [()]
                    menus[i]=(dict(actor=i,turn=t,observations=ctx.info_sets[i].observations,
                                  budget=ctx.budgets[i].values),legal)
                for i,(info,legal) in menus.items():
                    if isinstance(self.seats[i],HumanSeat) and i not in self.pending:
                        if i not in (actions or {}):
                            self.state='WAITING_HUMAN'
                            yield dict(event='waiting',state=self.state,info=info,legal=legal)
                            return
                        self.pending[i]=self.seats[i].choose(info,legal,action=actions[i])[0]
                selected={}
                metadata={}
                for i,(info,legal) in menus.items():
                    if self.state!='RUNNING':
                        return
                    yield dict(event='seat_thinking',actor=i)
                    def evaluate(a,k):
                        trial=replace(line,bindings=scripted_bindings(line.bindings,{(t,i):a}),
                                      rng=CoordinateRNG(self.seed,k+1))
                        return terminal_preference(b,trial.run(b.rounds-t,interventions=self.ops).history,i)
                    seat=self.seats[i]
                    act,meta=seat.choose(info,legal,action=self.pending.get(i),
                        draw=line.rng.uniform(t,3,actor_i=i), evaluate=evaluate,
                        config=(credentials or {}).get(i,{}))
                    selected[t,i]=act
                    record=dict(rationale='',retry_count=0,fallback=False,latency_ms=0,action_probs={})
                    record.update(meta)
                    metadata[i]=frozen(dict(record,action_probs=frozen(record['action_probs'])))
                    yield dict(event='seat_decided',actor=i,actions=act,**record)
                if self.state!='RUNNING':
                    return
                new=replace(line,bindings=scripted_bindings(line.bindings,selected)).advance(interventions=self.ops)
                rec=replace(new.history[-1],decision_meta=frozen(metadata))
                self.line=replace(new,bindings=line.bindings,history=line.history+(rec,))
                actions=None
                self.pending.clear()
                if new.world_state.terminated or new.t==b.rounds:
                    self.state='FINISHED'
                elif not auto:
                    self.state='PAUSED'
                yield dict(event='step_settled',turn=new.t,state=self.state)
        finally:
            if self.state=='RUNNING':
                self.state='PAUSED'
            self.lock.release()

    def report(self, world_id, config_hash):
        h=self.line.history
        return dict(bundle=export_bundle(h,world_id=world_id,config_hash=config_hash,
                    master_seed=self.seed).to_dict(),telemetry=telemetry_report(h,action_tags=self.tags),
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

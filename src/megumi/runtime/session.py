"""Turn transactions. Only fully settled steps become visible to the next turn."""
import asyncio
from megumi.runtime.dialogue import project, resolve, deliver
from megumi.policies.llm_bridge import CallBudget, checked_utterances
from megumi.replay.bundle import history_fingerprint
from dataclasses import replace
from statistics import mean
from threading import Lock
from types import MappingProxyType as frozen
from megumi.kernel.plans import PlanSpace
from megumi.kernel.kernel import action_menu
from megumi.kernel.kernel import prepare_step, apply_interventions, terminal_preference
from megumi.replay.bundle import scripted_bindings, export_bundle
from megumi.replay.timeline import Timeline
from megumi.kernel.rng import for_world, STAGE_ACTION, STAGE_VERIFY, validate_seed
from megumi.runtime.contracts import assign_goals, execute, score_beliefs
from megumi.policies.seats import ExternalSeat, HumanSeat, SolverSeat, LLMSeat
from megumi.kernel.telemetry import telemetry_report


class Session:
    def __init__(self, bindings, seats, seed, ops=(), tags=None, *, active_actors=None,
                 execution=None, episode=0, streams=None):
        if set(seats)!=set(bindings.actors):
            raise ValueError('seat roster mismatch')
        if active_actors is not None or execution is not None:
            from megumi.kernel.sandbox import effective, SandboxLimitError
            if effective(False):
                raise SandboxLimitError('external_hook','sandbox forbids runtime hooks',status=403)
        if active_actors is not None:
            bindings=bindings.replace(active_actors=active_actors)
        from megumi.replay.initial import initialize
        bindings, self.sampling = initialize(bindings, seed, episode, streams)
        if self.sampling and (active_actors is not None or execution is not None):
            raise ValueError('sampled sessions cannot replay external hooks')
        self.execution=execution
        self.line=Timeline.start(bindings,rng=for_world(bindings,seed,episode))
        self.seat_limits={}
        self.recorded_ops=()
        self.goals=assign_goals(bindings,self.line.rng)
        self.estimates={}
        self._valuation_logs={}
        self.seats,self.seed,self.ops=seats,seed,ops
        if tags is not None and (not isinstance(tags, dict) or tags.keys() - set(bindings.actions)
                                 or any(not isinstance(v, str) or not v.strip() for v in tags.values())):
            raise ValueError('audit tags require known action IDs and nonempty strings')
        self.tags = dict(tags or {})
        self.state='IDLE'
        self.lock=Lock()
        self.transfers=[]
        self.pending={}
        self.delegated=set()
        self.text={}
        self.rows=[]
        self.work=None
        opts=bindings.meta.get('options')
        self.budget=CallBudget(opts.calls,opts.tokens) if opts else CallBudget()
        self.initial=dict(bindings.meta.get('initial_state',{}))
        self.line=replace(self.line,world_state=self.line.world_state.patch(self.initial))

    def valuation_history(self, role, *, authorized=False):
        """Trusted host only. The host must authorize this role before calling."""
        from copy import deepcopy
        if authorized is not True:
            raise PermissionError('explicit seat authorization required')
        i = self.line.bindings.meta['compiler'].names.index(role)
        seat, log = self._valuation_logs.get(i,(None,[]))
        return deepcopy(log) if seat is self.seats[i] else []

    def _seat_info(self, ctx, actor, mask=None):
        info = project(ctx.bindings, ctx, actor, self.rows)
        speech = getattr(ctx.bindings.meta.get('options'),'speech_actions',None)
        if speech:
            info['speech_actions'] = [aid for aid in speech if mask and mask.get(aid)]
        info.update(budget=ctx.budgets[actor].values,
                    resource_names=ctx.bindings.meta.get('resource_names', ()))
        if actor in self.goals:
            info['private_goal'] = self.goals[actor].prompt
        return info

    def _inherit(self, bundle):
        from megumi.interventions import parse_interventions
        from copy import deepcopy
        self.recorded_ops = deepcopy(bundle.interventions)
        self.ops = tuple(self.ops) + tuple(parse_interventions(self.recorded_ops, sandbox=True).ops)

    def _allocate(self, credentials):
        # Partition before requests or retries, independently of private inputs.
        opts = self.line.bindings.meta.get('options')
        actors = [i for i, seat in self.seats.items()
                  if isinstance(seat, LLMSeat) or (opts and opts.parser == 'model' and credentials.get(i))]
        if len(actors) > 1 and not self.seat_limits:
            pool = self.budget
            for i in actors:
                self.seat_limits[i] = CallBudget(pool.calls // len(actors), pool.tokens // len(actors),
                                                parent=pool, meter=pool, limiter=pool.limiter)

    @classmethod
    def resume(cls,replay,at_step,seats,*,bindings=None,ops=(),config_hash=None,**kwargs):
        from megumi.replay.bundle import import_bundle,replay_bundle,ReplayBundle
        bundle=replay if isinstance(replay,ReplayBundle) else import_bundle(replay)
        ext=bundle.extension or {}
        if bindings is None:
            raise ValueError("supply trusted bindings explicitly, never resolve a replay id as a path")
        if config_hash is None:
            raise ValueError('resume requires the source configuration hash')
        account=cls(bindings,seats,bundle.master_seed,ops,episode=bundle.episode_id,
                    streams=ext.get('sampling', {}).get('streams'), **kwargs)
        history=replay_bundle(bundle,account.line.bindings,config_hash=config_hash,interventions=ops)
        if not 0<=at_step<len(history):
            raise ValueError('resume before an existing decision')
        account._inherit(bundle)
        account.initial=dict(ext.get('initial',{}))
        account.delegated={tuple(x) for x in ext.get('delegated',[]) if x[0]<at_step}
        prefix=history[:at_step]
        account.line=replace(account.line,history=prefix,
            world_state=prefix[-1].world_state if prefix else account.line.world_state.patch(account.initial),
            budgets=prefix[-1].budgets if prefix else account.line.budgets)
        if ext.get('transfers'):
            from megumi.schemas.continuation import replay_boundary, Transfer
            account.transfers=[Transfer.model_validate(row) for row in ext['transfers']
                               if row['next_step']<=at_step]
            account.line=replay_boundary(account.line,account.transfers)
        if bindings.meta.get('options') and bindings.meta['options'].dialogue:
            for rec in prefix:
                account.rows.extend(deliver(rec,{},bindings.meta['options'].speech_actions))
        account.state='PAUSED'
        return account

    def checkpoint(self,world_id,config_hash):
        return SessionCheckpoint.capture(self,world_id,config_hash)

    @classmethod
    def from_checkpoint(cls,checkpoint,seats,**kwargs):
        return SessionCheckpoint.model_validate(checkpoint).restore(seats,**kwargs)

    def private_payoff(self,i,history):
        goal=self.goals.get(i)
        if not goal or not goal.payoff_state:
            return None
        state=history[-1].world_state.state if history else self.initial
        return float(state[goal.payoff_state])

    def score(self,i,history):
        private=self.private_payoff(i,history)
        if private is not None or self.line.bindings.preference is None:
            return private
        return terminal_preference(self.line.bindings,history,i)

    def control(self, command):
        if self.state=='SUSPENDED':
            raise ValueError('parent suspended')
        if self.state not in ('FINISHED','ABORTED'):
            self.state={'pause':'PAUSED','abort':'ABORTED'}[command]
            work=self.work
            if work and not work.done():
                work.get_loop().call_soon_threadsafe(work.cancel)
            if command=='abort' or getattr(self.line.bindings.meta.get('options'),'speech_actions',None):
                self.pending.clear()
                self.text.clear()
                self.estimates.clear()

    def events(self, actions=None, credentials=None, auto=False, texts=None, beliefs=None, *, max_steps=None):
        stream=self.stream(actions,credentials,auto,texts,beliefs,max_steps=max_steps)
        with asyncio.Runner() as runner:
            while True:
                try:
                    yield runner.run(anext(stream))
                except StopAsyncIteration:
                    return

    async def stream(self, actions=None, credentials=None, auto=False, texts=None, beliefs=None, *,
                     delegated=None, max_steps=None):
        """Run at most max_steps settled steps. Missing input always takes precedence."""
        from megumi.kernel.sandbox import LIMITS, request_budget
        from time import monotonic
        if max_steps is not None and (type(max_steps) is not int or max_steps<1):
            raise ValueError('max_steps must be a positive integer')
        stream=self._stream(actions,credentials,auto,texts,beliefs,delegated,max_steps)
        remaining=LIMITS.request_timeout_s
        try:
            while True:
                start=monotonic()
                # Never carry this request's context into host UI or another session.
                with request_budget(remaining):
                    row=await anext(stream,None)
                remaining-=monotonic()-start
                if row is None:
                    return
                yield row
        finally:
            await stream.aclose()

    async def _stream(self,actions,credentials,auto,texts,beliefs,delegated,max_steps):
        if texts and getattr(self.line.bindings.meta.get('options'),'speech_actions',None):
            raise ValueError('use indexed utterances on an external seat')
        external = {i for i,seat in self.seats.items() if isinstance(seat,ExternalSeat)}
        if any(external.intersection(row or {}) for row in (credentials,texts,beliefs,delegated)):
            raise ValueError('external decisions require a single structured payload')
        keys=[x.get('api_key') for x in (credentials or {}).values() if x.get('api_key')]
        if any(k in text for text in (texts or {}).values() for k in keys):
            raise ValueError('secret in dialogue')
        if not self.lock.acquire(False):
            raise ValueError('session busy')
        try:
            if self.state in ('FINISHED','ABORTED','SUSPENDED'):
                raise ValueError('session closed')
            for i,submission in tuple(self.pending.items()):
                if submission and isinstance(submission[0],ExternalSeat) and submission[0] is not self.seats[i]:
                    del self.pending[i]
            stop=None if max_steps is None else self.line.t+max_steps
            self._allocate(credentials or {})
            self.state='RUNNING'
            while self.state=='RUNNING':
                from megumi.kernel.sandbox import check_deadline
                check_deadline()
                line=self.line
                t=line.t
                b=apply_interventions(line.bindings,self.ops,line.history,t)
                ctx,active,_=prepare_step(b,line.history,line.budgets,t,line.rng,world_state=line.world_state)
                model=b.meta.get('action_model')
                menus={}
                for i in active:
                    mask,choices=action_menu(ctx,i)
                    if choices is None:
                        legal=[(a,) for a in b.actions if mask.get(a)]
                    else:
                        legal=choices if isinstance(choices,PlanSpace) else [a for a in choices if a]
                    if not legal:
                        raise ValueError('no legal action')
                    menus[i]=(self._seat_info(ctx,i,mask),legal)
                staged = {}
                for i,raw in (actions or {}).items():
                    if external and (type(i) is not int or i not in menus or
                                     (i not in external and isinstance(raw,dict))):
                        raise ValueError('unexpected decision index or payload')
                    if i in external:
                        if type(i) is not int or i not in menus or i in self.pending:
                            raise ValueError('unexpected or duplicate external decision')
                        info, legal = menus[i]
                        picks, meta = self.seats[i].choose(info,legal,action=raw)
                        staged[i]=(self.seats[i],dict(actions=list(picks),**meta))
                for actor,step in (delegated or {}).items():
                    # Host audit marker only. It never chooses an action or changes authority.
                    if (type(actor) is not int or type(step) is not int or step!=t or actor not in menus
                            or actor not in (actions or {}) or actor in self.pending
                            or not isinstance(self.seats[actor],HumanSeat)):
                        raise ValueError('invalid delegation')
                self.pending.update(staged)
                for i,(info,legal) in menus.items():
                    if isinstance(self.seats[i],HumanSeat) and i not in self.pending:
                        if i not in (actions or {}):
                            self.state='WAITING_HUMAN'
                            row=dict(event='waiting',state=self.state,info=info,legal=legal)
                            systems=getattr(b.meta.get('options'),'systems',None)
                            if systems and systems.families:
                                row['families']={k:[x for x in ids if (x,) in legal]
                                                 for k,ids in systems.families.items()
                                                 if any((x,) in legal for x in ids)}
                            if isinstance(legal,PlanSpace):
                                row.update(legal=legal.singles,plan_space=legal.describe())
                            yield row
                            return
                        self.pending[i]=self.seats[i].choose(info,legal,action=actions[i])[0]
                        if i in (delegated or {}):
                            self.delegated.add((t,i))
                        else:
                            self.delegated.discard((t,i))
                        self.estimates[i]=(beliefs or {}).get(i,{})
                        if (texts or {}).get(i):
                            self.text[i]=texts[i]
                selected={}
                metadata={}
                notes={}
                for i in menus:
                    yield dict(event='seat_thinking',actor=i)
                if self.state!='RUNNING':
                    return
                async def choose(i):
                    info,legal=menus[i]
                    def evaluate(a,k):
                        from megumi.runtime.world import local_value
                        return local_value(b,i,a)
                    seat=self.seats[i]
                    allowance=self.seat_limits.get(i)
                    if allowance is None:
                        allowance=CallBudget(0,0) if self.seat_limits else self.budget
                    config=(credentials or {}).get(i,{})
                    opts=b.meta.get('options')
                    from megumi.runtime.world import scripted_choice
                    draw=line.rng.uniform(t,STAGE_ACTION,actor_i=i)
                    def script():
                        # A declared strategy sees only its seat's projection and legal menu.
                        from types import SimpleNamespace
                        from megumi.kernel.protocols import InfoSet
                        from megumi.kernel.rng import STAGE_BUNDLE
                        class Menu(SimpleNamespace):
                            def get(self,k,default=None):
                                return getattr(self,k,default)
                        bundle_policy=model.bundle_policy if model and model.simultaneous else None
                        if bundle_policy or 'policy' in b.meta.get('declared_slots',()):
                            private_info=InfoSet(actor=i,t=t,observations=info['observations'])
                            mask={a:(a,) in legal for a in b.actions}
                            if bundle_policy:
                                dist=bundle_policy(private_info,mask,Menu(t=t,actor=i,legal_bundles=tuple(legal)))
                                action=tuple(line.rng.choice(list(dist),list(dist.values()),t,STAGE_BUNDLE,actor_i=i))
                            else:
                                dist=b.policy(private_info,mask,dict(t=t,actor=i,budget=ctx.budgets[i],info=private_info))
                                action=(line.rng.choice(list(dist),list(dist.values()),t,STAGE_ACTION,actor_i=i),)
                            if action not in legal:
                                raise ValueError('illegal declared policy output')
                            return action
                        return scripted_choice(b.meta['scenario'],i,legal,info,
                                               draw,line.rng.uniform(t,STAGE_VERIFY,actor_i=i))
                    private=dict(info,persona=b.meta.get('personas',{}).get(i,''))
                    previous, log = self._valuation_logs.get(i,(None,[]))
                    if previous is not seat:
                        log = []
                    track = isinstance(seat,(LLMSeat,ExternalSeat)) and bool(seat.valuation_keys)
                    if track:
                        prior = dict(log[-1]['after']) if log else {}
                        private['valuations'] = dict(prior)
                    submission = self.pending.get(i)
                    if isinstance(seat,ExternalSeat):
                        if submission is None or submission[0] is not seat:
                            raise ValueError('external seat changed during decision')
                        submission = submission[1]
                    act,meta=await seat.decide(private,legal,action=submission,
                        draw=draw,evaluate=evaluate if isinstance(seat,SolverSeat) else None,script=script if 'scenario' in b.meta else None,
                        config=dict(config,dialogue=bool(opts and opts.dialogue)),budget=allowance)
                    if track:
                        updates = meta.pop('valuations',{})
                        notes[i] = (seat, log, dict(step=t,before=prior,updates=updates,after=prior|updates))
                    legacy = meta.pop('utterance',None)
                    if opts and opts.speech_actions:
                        if legacy is not None:
                            raise ValueError('indexed dialogue forbids legacy text')
                        payload = dict(actions=list(act),utterances=meta.pop('utterances',[]))
                        words = checked_utterances(payload,info,keys)
                        text = (tuple(act),{r['index']:r['text'] for r in words}) if words else None
                        parsed = {}
                        meta['rationale']=''
                    else:
                        if 'utterances' in meta:
                            raise ValueError('indexed dialogue is disabled')
                        text=self.text.get(i) or legacy
                        if any(k in (text or '') or k in meta.get('rationale','') for k in keys):
                            text=None
                            meta['rationale']=''
                        act,parsed=await resolve(b,info,legal,act,text,config,allowance,getattr(seat,'transport',None))
                    record=dict(rationale='',retry_count=0,fallback=False,latency_ms=0,action_probs={})
                    if (t,i) in self.delegated:
                        record['delegated']=True
                    if opts and opts.availability:
                        record['alternatives']=tuple(a[0] for a in getattr(legal,'singles',legal) if len(a)==1)
                    belief=score_beliefs(opts,meta.pop('belief',self.estimates.get(i)),ctx.world_state.state)
                    intent=act
                    act=execute(intent,legal,info,ctx.budgets[i],line.rng,t,i,
                                opts.execution_noise if opts else 0,self.execution)
                    if act!=intent:
                        text=None
                    if opts and opts.dialogue and not meta.get('fallback'):
                        meta['rationale']=''
                    record.update(meta,**parsed,intent=intent,actual=act,trembled=act!=intent,
                                  belief=belief,logical_round=info.get('logical_round',t),
                                  phase=info.get('phase'))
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
                # Check after parsing AND execution noise, before the physical
                # barrier. A fallback must never create a live future offer.
                systems = getattr(b.meta.get('options'),'systems',None)
                for i,act,record,text in decisions:
                    if systems and (record['fallback'] or record.get('parser_fallback')):
                        name = b.meta['compiler'].names[i]
                        blocked = {r[name] for rule in systems.exchanges.values()
                                   for r in (rule.consent,rule.previous) if name in r}
                        blocked.update(a for r in systems.commitments.values() for a in r.actions())
                        blocked.update(r.action for r in systems.transfers if r.actor in (None,name))
                        if blocked.intersection(act) or blocked.intersection(record['intent']):
                            self.pending.clear()
                            self.text.clear()
                            self.estimates.clear()
                            self.delegated = {item for item in self.delegated if item[0]<t}
                            raise ValueError(f'fallback cannot authorize transfer or exchange at step {t}, actor {i}')
                    selected[t,i]=act
                    metadata[i]=frozen(dict(record,action_probs=frozen(record['action_probs'])))
                new=replace(line,bindings=scripted_bindings(line.bindings,selected)).advance(interventions=self.ops,guard=getattr(self,'guard',None))
                rec=replace(new.history[-1],decision_meta=frozen(metadata))
                opts=b.meta.get('options')
                delivered = deliver(rec,{i:text for i,_,_,text in decisions},opts.speech_actions) if opts and opts.dialogue else ()
                self.line=replace(new,bindings=line.bindings,history=line.history+(rec,))
                for i in menus:
                    if i in notes:
                        seat, log, entry = notes[i]
                        entry['actual'] = [e.action_id for e in rec.events.get(i,())]
                        log.append(entry)
                        self._valuation_logs[i] = (seat,log)
                    else:
                        self._valuation_logs.pop(i,None)
                self.rows.extend(delivered)
                self.text.clear()
                self.estimates.clear()
                actions=delegated=None
                self.pending.clear()
                if new.world_state.terminated or new.t==b.rounds:
                    self.state='FINISHED'
                elif not auto or new.t==stop:
                    self.state='PAUSED'
                for i,act,record,text in decisions:
                    public={k:v for k,v in record.items() if k!='belief'}
                    yield dict(event='seat_decided',actor=i,actions=act,**public)
                yield dict(event='step_settled',turn=new.t,state=self.state)
        finally:
            if self.state=='RUNNING':
                self.state='PAUSED'
                if getattr(self.line.bindings.meta.get('options'),'speech_actions',None):
                    self.pending.clear()
                    self.estimates.clear()
            self.lock.release()

    def report(self, world_id, config_hash):
        h=self.line.history
        from copy import deepcopy
        bundle=export_bundle(h,world_id=world_id,config_hash=config_hash,master_seed=self.seed,episode_id=self.line.rng.episode_id,interventions=deepcopy(self.recorded_ops)).to_dict()
        b=self.line.bindings
        if b.meta.get('compiler'):
            bundle.update(version=2,initial=dict(self.initial),settings={},
                          overrides=dict(b.meta.get('overrides',{})),fingerprint=history_fingerprint(h))
            if self.line.rng.actor_ids:
                bundle['rng_version']=2
            analysis=[[r.t,i,dict(m['belief'])] for r in h for i,m in r.decision_meta.items() if m.get('belief')]
            if self.delegated:
                bundle['delegated']=[list(x) for x in sorted(self.delegated) if x[0]<len(h)]
            if analysis:
                bundle['analysis']=analysis
        if self.transfers:
            from megumi.schemas.continuation import state_hash,chain_hash
            bundle.update(version=3,transfers=[e.model_dump() for e in self.transfers],
                          final_state_hash=state_hash(self.line))
            bundle['chain_hash']=chain_hash(bundle)
        if self.sampling:
            bundle.update(version=4, sampling=deepcopy(self.sampling))
            bundle['integrity'] = digest(bundle)
        decisions=[dict(intent=m['intent'],actual=m['actual'],trembled=m['trembled'],
                        logical_round=m['logical_round'],phase=m['phase'],turn=r.t,actor=i,rationale=m['rationale'],retry_count=m['retry_count'],
                        fallback=m['fallback'],actions=[e.action_id for e in r.events[i]],
                        **({'delegated':True} if m.get('delegated') else {}),
                        **({'alternatives':m['alternatives']} if 'alternatives' in m else {}))
                   for r in h for i,m in r.decision_meta.items()]
        model_rows=[m for r in h for i,m in r.decision_meta.items() if isinstance(self.seats[i],LLMSeat)]
        usage=[m.get('token_usage') for m in model_rows]
        attempts=dict(decisions=len(model_rows),retries=sum(m['retry_count'] for m in model_rows),
                      retry_rate=sum(m['retry_count']>0 for m in model_rows)/max(1,len(model_rows)),
                      fallback_rate=sum(m['fallback'] for m in model_rows)/max(1,len(model_rows)),
                      tokens=sum(usage) if usage and None not in usage else None)
        return dict(bundle=bundle,decisions=decisions,model_usage=attempts,telemetry=telemetry_report(h,action_tags=self.tags),
                    messages=[],state_values=dict(self.line.world_state.state),
                    remaining=[list(self.line.budgets[i].values) for i in self.seats],
                    scores=[self.score(i,h) for i in self.seats])


class BatchRunner:
    def __init__(self, bindings, seats, ops=(), tags=None, *, internal_tags=()):
        if any(isinstance(s,HumanSeat) for s in seats.values()):
            raise ValueError('batch requires automated seats')
        self.args=bindings,seats,ops,tags
        self.internal_tags=tuple(internal_tags)

    def run(self,seeds,credentials=None):
        b,seats,ops,tags=self.args
        if b.preference is None:
            raise ValueError('solver comparison requires an explicit preference')
        seeds = tuple(seeds)
        for seed in seeds:
            validate_seed(seed)
        effort,retries,gaps=[],[],[]
        for seed in seeds:
            game=Session(b,seats,seed,ops,tags)
            baseline=Session(b,{i:SolverSeat(iterations=1) for i in seats},seed,ops,tags)
            for event in game.events(credentials=credentials,auto=True):
                if event['event']=='seat_decided' and isinstance(seats[event['actor']],LLMSeat):
                    retries.append(event['retry_count']>0)
            list(baseline.events(auto=True))
            effort.append(telemetry_report(game.line.history,action_tags=tags,internal_tags=self.internal_tags)['effort']['internal_fraction'])
            gaps.append([terminal_preference(b,game.line.history,i)-terminal_preference(b,baseline.line.history,i)
                         for i in seats])
        return dict(internal_fraction=mean(effort),retry_rate=mean(retries or [0]),
                    solver_delta=list(map(mean,zip(*gaps))),episodes=len(seeds))


def scripted_history(b, *, seed, episode_id=0, interventions=(),guard=None):
    from megumi.policies.seats import ScriptSeat
    game=Session(b,{i:ScriptSeat() for i in b.actors},seed,interventions,episode=episode_id)
    game.guard=guard
    list(game.events(auto=True))
    if game.state!='FINISHED':
        raise ValueError('incomplete simulation')
    return game.line.history


"""A portable, data-only checkpoint of a settled seat session."""
from dataclasses import replace
from pydantic import Field
from megumi.schemas.continuation import Contract, Digest, Transfer, digest, state_hash


class SessionCheckpoint(Contract):
    bundle: dict
    next_step: int = Field(ge=0,strict=True)
    state_hash: Digest
    counters: dict[str,int]
    # Checkpoints are private host data. Only delivered text is necessary.
    delivered: dict[str, str]
    quotas: dict[str, dict[str, int]]
    checksum: Digest

    @classmethod
    def capture(cls,session,world_id,config_hash):
        if not session.lock.acquire(False):
            raise ValueError('decision in flight')
        try:
            if session.state not in ('IDLE','PAUSED','SUSPENDED','FINISHED') or session.pending or session.work:
                raise ValueError('checkpoint requires a settled step')
            counters = ('calls','tokens','requests','usage','reported')
            quotas = {str(i): {k:getattr(q,k) for k in counters}
                      for i,q in session.seat_limits.items()}
            delivered = {str(j):row['text'] for j,row in enumerate(session.rows)
                         if row['text'] is not None}
            data=dict(delivered=delivered, quotas=quotas, bundle=session.report(world_id,config_hash)['bundle'],next_step=session.line.t,
                      state_hash=state_hash(session.line),counters={
                          k:getattr(session.budget,k) for k in ('calls','tokens','requests','usage','reported')})
            return cls(**data,checksum=digest(data))
        finally:
            session.lock.release()

    def restore(self,seats,*,bindings=None,config_hash=None,ops=(),**kwargs):
        from megumi.replay.bundle import import_bundle,replay_line
        from .dialogue import deliver
        if digest(self.model_dump(exclude={'checksum'}))!=self.checksum:
            raise ValueError('checkpoint checksum mismatch')
        bundle=import_bundle(self.bundle)
        ext=bundle.extension or {}
        if bindings is None:
            raise ValueError("supply trusted bindings explicitly, never resolve a replay id as a path")
        if not config_hash or not bundle.verify(config_hash):
            raise ValueError('checkpoint world mismatch')
        game=Session(bindings,seats,bundle.master_seed,ops,episode=bundle.episode_id,
                    streams=ext.get('sampling', {}).get('streams'), **kwargs)
        line=replay_line(bundle,game.line.bindings,config_hash=config_hash,interventions=ops,
                         prefix_steps=self.next_step)
        if line.t!=self.next_step or state_hash(line)!=self.state_hash:
            raise ValueError('checkpoint state mismatch')
        game._inherit(bundle)
        game.line=replace(line,bindings=game.line.bindings)
        game.initial=dict(ext.get('initial',{}))
        game.delegated={tuple(x) for x in ext.get('delegated',[]) if x[0]<line.t}
        game.transfers=[Transfer.model_validate(e) for e in ext.get('transfers',[])]
        opts=bindings.meta.get('options')
        if opts and opts.dialogue:
            for rec in line.history:
                game.rows.extend(deliver(rec,{},opts.speech_actions))
        if set(self.counters)!={'calls','tokens','requests','usage','reported'} or min(self.counters.values())<0:
            raise ValueError('invalid call ledger')
        for key,value in self.counters.items():
            if key in ('calls','tokens') and value>getattr(game.budget,key):
                raise ValueError('checkpoint exceeds model budget')
            setattr(game.budget,key,value)
        for key, text in self.delivered.items():
            index=int(key)
            if (not 0<=index<len(game.rows) or not game.rows[index]['eligible']
                    or len(text)>500):
                raise ValueError('invalid private delivery')
            game.rows[index]['text']=text
        for actor, quota in self.quotas.items():
            if int(actor) not in seats or quota.keys()!=self.counters.keys() or min(quota.values())<0:
                raise ValueError('invalid seat quota')
            game.seat_limits[int(actor)]=CallBudget(**quota,parent=game.budget,meter=game.budget)
        game.state='FINISHED' if line.world_state.terminated or line.t==bindings.rounds else 'PAUSED'
        return game

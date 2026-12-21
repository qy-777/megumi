"""Shared compilation of ordered graph, channel layers, endowments and menus."""
from dataclasses import dataclass
from megumi.kernel.protocols import ABSENT, CONTACT, InfoSet, ActionModel
from megumi.kernel.defaults import MarginalDiscovery
from megumi.schemas import ScenarioTemplate


def require_supported(s):
    from .capabilities import UNSUPPORTED
    unsupported=[f'theory.{key}' for key in UNSUPPORTED
                 if getattr(s.theory,key)]
    if unsupported:
        raise ValueError('unsupported seat runtime options: '+', '.join(unsupported))


def points(y,truth,false_cost,signal_count=2):
    """Signal payoff for scalars and vector batches."""
    return 1.*((y==1)&(truth==1))-false_cost*((y>=0)&(y<signal_count)&(truth!=y))


@dataclass(frozen=True)
class SignalPreference:
    false_cost: float
    signal_count: int

    def __call__(self,history,i):
        scores=[]
        for rec in history:
            edges=[]
            for key,y in rec.event_observations.items():
                if key[0] != i:
                    continue
                trace = rec.channel_trace.get(key)
                edges.append(points(y,trace[0],self.false_cost,self.signal_count)
                             if trace and y not in (ABSENT,CONTACT) else 0.)
            scores.append(sum(edges)/max(1,len(edges)))
        return sum(scores)/max(1,len(scores))


def resource_layout(s):
    """Compile keyed vectors on one deterministic axis set. Missing components are zero."""
    axes=set()
    for a in s.actors.values():
        axes.update(a.budget if isinstance(a.budget,dict) else ('time','attention'))
    for a in s.action_pool():
        if isinstance(a.cost,dict):
            axes.update(a.cost)
        elif any(a.cost):
            axes.update(('time','attention'))
    names=tuple(sorted(axes,key=lambda x:(x not in ('time','attention'),x!='time',x)))
    def vector(x):
        data=x if isinstance(x,dict) else dict(zip(('time','attention'),x))
        return tuple(data.get(n,0) for n in names)
    budgets={i:vector(a.budget if isinstance(a.budget,dict) else
                      (a.budget,a.attention if a.attention is not None else (3*s.rounds if a.budget else 0)))
             for i,a in enumerate(s.actors.values())}
    return names,budgets,{a.id:vector(a.cost) for a in s.action_pool()}


def scripted_choice(s,i,legal,info,draw,verify):
    """Sample a declared conditional row on the legal subset; default to behavioral controls."""
    SYMBOLS=(ABSENT,CONTACT,*map(str,range(s.signal_count)))
    name=list(s.actors)[i]
    actor=s.actors[name]
    t = info['turn']
    window=s.theory.memory_window or 1
    visible = [r for r in info['observations'] if isinstance(r,(tuple,list)) and len(r)==3
               and type(r[0]) is int and r[0]>=t-window and str(r[2]) in SYMBOLS]
    last = [v for when,_,v in visible if when==t-1]
    # A missing record on an expected edge carries no sender activity or event count.
    if t and not (s.runtime and s.runtime.memory_window == 0):
        received={src for when,src,_ in visible if when==t-1}
        if any(e.target==name and list(s.actors).index(e.source) not in received for e in s.edges):
            last.append(ABSENT)
    symbols=[str(v) for _,_,v in visible]+[str(v) for v in last]
    if s.theory.silence_as_neg:
        symbols=['0' if x==ABSENT else x for x in symbols]
    row=actor.policy.get(max(symbols,key=SYMBOLS.index,default=ABSENT),{})
    pool=[a for a in s.action_pool() if (a.id,) in legal]
    if not pool:
        return legal[0]
    idle=next((a for a in pool if a.silent),pool[0])
    # A response can use last turn's perceived symbols and explicitly readable facts only.
    budget = dict(zip(info.get('resource_names',()),info.get('budget',())))
    for rule in actor.reactions:
        if any(budget.get(k,-1)<v for k,v in rule.budget_min.items()):
            continue
        if any(info.get('visible',{}).get(k)!=v for k,v in rule.when.items()):
            continue
        if any(info.get('estimates',{}).get(k,float('-inf'))<v for k,v in rule.estimate_min.items()):
            continue
        if rule.sender and not any(when==t-1 and src==list(s.actors).index(rule.sender)
                                   and str(v) in rule.signals for when,src,v in visible):
            continue
        if any(rule.choose.get(a.id,0)>0 for a in pool):
            row=rule.choose
            break
    if row:
        target=draw*sum(row.get(a.id,0) for a in pool)
        for action in pool:
            target-=row.get(action.id,0)
            if target<0:
                return (action.id,)
        return (idle.id,)
    contact=CONTACT in last
    seen=any(x!=ABSENT for x in last)
    missed=ABSENT in last
    negative=s.theory.silence_as_neg
    check=s.controls.verification*actor.verify_scale
    check+=actor.worry*s.controls.suspicion*(missed and not negative)
    check+=actor.recheck*(0 in last or (missed and negative))
    if draw>=actor.send+actor.react_contact*contact+actor.anticipate*seen:
        return (idle.id,)
    own=[a for a in s.action_pool() if a.id in s.actor_actions(name)]
    direct=next((a for a in own if not a.verify and a.signal is not None),idle)
    chosen=next((a for a in own if a.verify),direct) if verify<check else direct
    return (chosen.id,) if chosen in pool else (idle.id,)


@dataclass(frozen=True)
class WorldCompiler:
    names: tuple
    matrices: dict
    detection: dict
    budgets: dict
    spaces: dict
    scenario: ScenarioTemplate
    modifiers: dict
    initial: dict | None = None
    identity: bool = False

    @classmethod
    def compile(cls,s,controls=None):
        from megumi.schemas.channels import channel, sparse_channel, sparse_eligible, interferes
        names=tuple(s.actors)
        pairs=[(names.index(e.source),names.index(e.target)) for e in s.edges]
        rules = s.runtime.channel_modifiers if s.runtime else ()
        modifiers = {}
        for rule in rules:
            if rule.layer=='out' and s.actors[rule.target].emission=='identity':
                continue
            for i,j in pairs:
                if rule.matches(names[i],names[j]) and not s.actors[names[j]].bypasses(rule.layer):
                    modifiers.setdefault((i,j,rule.layer),[]).append(rule)
        identity = s.signal_count>32 and s.shared_identity(controls)
        sparse = sparse_eligible(s,controls)
        cache = {}
        if identity and not sparse:
            # Keep the dense inspection contract but share every immutable
            # layer, including absorbing contact. The proof also covers all
            # reverse-pair receipt checks below, without rescanning per edge.
            from megumi.schemas.channels import Kernels
            symbols = range(s.signal_count+1)
            unit = tuple(tuple(float(i==j) for j in symbols) for i in symbols)
            matrices = dict.fromkeys(pairs,Kernels(unit,unit,unit))
        else:
            shared = {}
            matrices = {}
            for pair, edge in zip(pairs, s.edges):
                key = edge.channel_key(s.actors)
                if key not in shared:
                    shared[key] = (sparse_channel(s,edge,controls or s.controls,cache)
                                   if sparse else channel(s,edge,controls or s.controls))
                matrices[pair] = shared[key]
            # A family reference promises unambiguous delivery. Discovery and
            # erasure are safe, substitution could enable the wrong reverse ID.
            # Never inspect the actual hidden submission to disambiguate a cue.
            # Keep each protected cue isolated in both directions at every layer.
            # An unrelated block may be noisy even on this same physical edge.
            cues = set(s._pair_signals)
            protected = set(s._pair_receivers)
            if s.runtime and s.runtime.systems:
                sys = s.runtime.systems
                if sys.commitments:
                    pool = {a.id:a for a in s.action_pool()}
                    cues.update(pool[r.request].signal for r in sys.commitments.values())
                protected.update((sys.accounts[r.target].owner,sys.accounts[r.source].owner)
                                 for r in sys.commitments.values())
            for sender,receiver in protected:
                i,j = names.index(sender),names.index(receiver)
                if ((s.actors[sender].distortion and not s.actors[receiver].bypasses("out")) or
                        any(rule.fidelity_scale<1 for layer in ('out','base','in')
                            for rule in modifiers.get((i,j,layer),())) or
                        interferes(matrices[i,j], cues)):
                    if (sender,receiver) not in s._pair_receivers:
                        raise ValueError(f'commitment requests require substitution-free channel {sender}->{receiver}')
                    raise ValueError('pair receipts require substitution-free channels')
        return cls(names,matrices,
            {k:e.detection*s.actors[e.source].presence for k,e in zip(pairs,s.edges)},
            resource_layout(s)[1],
            {i:tuple(s.actor_actions(n)) for i,n in enumerate(names)},s,modifiers,identity=identity)

    def channel_row(self, pair, layer, symbol, history, *, visible=None):
        """Predicates read the last committed snapshot. No session-local mutation."""
        from megumi.schemas.channels import attenuate
        row = self.matrices[pair][('out','base','in').index(layer)][symbol]
        rules = self.modifiers.get((*pair, layer))
        if rules:
            state = (history[-1].world_state.state if history else
                     self.initial if self.initial is not None else self.scenario.runtime.initial_state)
            for rule in rules:
                if visible is not None and not rule.when.keys() <= visible:
                    continue
                if all(state.get(k)==v for k,v in rule.when.items()):
                    row = attenuate(row, symbol, rule.fidelity_scale, rule.weights)
        return row

    def channel(self,u,H,actions,shock,i,j,layer,rng):
        if u in (ABSENT,CONTACT):
            return {u:1.}
        matrices=self.matrices.get((i,j))
        if matrices is None:
            return {CONTACT:1.}
        opts=self.scenario.runtime
        if layer=='in' and opts and self.names[j] in opts.contact_traces.get(actions[i],()):
            return {CONTACT:1.}
        if self.identity:
            if not 0<=int(u)<self.scenario.signal_count:
                raise ValueError('signal outside identity channel')
            return {int(u):1.}
        if layer=='out' and not self.scenario.actors[self.names[j]].bypasses(layer) and self.audit(actions[i],i,len(H),rng)[0]:
            u=0
        from megumi.schemas.channels import SparseLayer
        matrix=matrices[('out','base','in').index(layer)]
        if isinstance(matrix,SparseLayer):
            size=self.scenario.signal_count
            return {k if k!=size else CONTACT:p for k,p in matrix.entries(int(u))}
        row=self.channel_row((i,j),layer,int(u),H)
        return dict(zip((*range(self.scenario.signal_count),CONTACT),row))

    def audit(self, action, actor, turn, rng):
        from megumi.schemas.channels import audit_outcome
        from megumi.kernel.rng import STAGE_DISTORTION, STAGE_AUDIT
        s=self.scenario
        rate=s.actors[self.names[actor]].distortion
        if not rate:
            return False,False
        a=next(x for x in s.action_pool() if x.id==action)
        return audit_outcome(a.signal is not None,a.verify,rate,s.controls.audit,
            rng.uniform(turn,STAGE_DISTORTION,actor_i=actor),rng.uniform(turn,STAGE_AUDIT,actor_i=actor))

    def bind(self,b,s,decl,hooks):
        require_supported(s)
        changes={}
        if 'channel' in decl and any(a.emission!='standard' for a in s.actors.values()):
            raise ValueError('explicit emission requires standard channel')
        if s.runtime and s.runtime.speech_actions and decl:
            raise ValueError('speech_actions require standard compiled bindings')
        if 'channel' in decl and any(a.reception!='standard' for a in s.actors.values()):
            raise ValueError('explicit reception requires standard channel')
        if 'channel' not in decl:
            changes['channel']=self.channel
        if 'discovery' not in decl:
            changes['discovery']=MarginalDiscovery({k:p*s.controls.reach for k,p in self.detection.items()})
        if 'info' not in decl:
            changes['info']=private_filter
        options=s.runtime
        meta=dict(scenario=s,declared_slots=tuple(decl),actor_spaces=self.spaces,compiler=self,options=options,
                  personas={i:a.persona for i,a in enumerate(s.actors.values())})
        if options and options.joint:
            from megumi.kernel.rng import stable_id
            joint=options.joint
            groups={(self.names.index(r.source),self.names.index(r.target),r.layer):
                    stable_id("joint:"+r.group) for r in joint.draws}
            rates={self.names.index(n):r.conflict_erasure for n,r in joint.decoders.items()
                   if r.conflict_erasure}
            if groups or rates:
                if 'channel' in decl:
                    raise ValueError("joint decoding requires native channel")
                meta['joint']=(groups,rates)
        if 'initial_budget' not in decl:
            meta['actor_budgets']=self.budgets
        else:
            import math
            raw=decl['initial_budget']
            vector=raw if isinstance(raw,(list,tuple)) else [raw]*b.resource_dim
            if len(vector)!=b.resource_dim or any(type(v) not in (float,int) or
                    not math.isfinite(v) or v<0 for v in vector):
                raise ValueError('invalid initial resource vector')
        grants = options.systems.commitments if options and options.systems else {}
        if grants and (decl or hooks or b.meta.get('action_model')):
            raise ValueError('commitments require standard compiled bindings')
        if options:
            if options.initial_distribution:
                if decl or hooks:
                    raise ValueError('initial distribution requires standard compiled bindings')
                meta['requires_initialization'] = True
            if options.channel_modifiers and 'channel' in decl:
                raise ValueError('channel_modifiers conflict with a custom channel')
            meta["initial_state"]=dict(options.initial_state)
            if set(options.channels)-set(b.actions) or set(options.rules.values())-set(b.actions):
                raise ValueError('unknown runtime action')
            groups={k:tuple(self.names.index(n) for n in members) for k,members in options.groups.items()}
            if options.social and 'info' in decl:
                raise ValueError('social rules require the standard private filter')
            if 'info' in decl and any(gate.received or gate.condition for gate in options.availability.values()):
                raise ValueError('received gates require the standard private projection')
            if options.availability or options.social or grants or any(p.defer for p in options.phases):
                from .effects import AvailabilityMask
                changes['feasible']=AvailabilityMask(b.feasible,options.availability,options.social)
            if options.systems:
                from .settlement import RoutedVisibility, VectorObjective
                sys=options.systems
                if sys.discovery!='independent':
                    from .settlement import JointDiscovery
                    from megumi.kernel.rng import stable_id
                    if 'discovery' in decl:
                        raise ValueError('joint discovery conflicts with custom discovery')
                    changes['discovery']=JointDiscovery(
                        {k:p*s.controls.reach for k,p in self.detection.items()},
                        sys.discovery=='opposed',
                        tuple(stable_id(a.stable_actor_id or n) for n,a in s.actors.items()))
                if sys.shared_expression:
                    if {'channel','value'} & decl.keys():
                        raise ValueError('shared expression requires standard channel and value')
                    speakers=tuple(self.names.index(x) for x in sys.shared_expression)
                    for i in speakers:
                        if (s.actors[self.names[i]].distortion and
                                len({s.actors[self.names[j]].bypasses('out') for sender,j in self.matrices if sender==i})>1):
                            raise ValueError('shared expression cannot mix distorted and faithful outputs')
                        if (not self.identity and len({m.out for (sender,_),m in self.matrices.items() if sender==i})!=1 or
                                any(r.peer for (sender,_,layer),rules in self.modifiers.items()
                                    if sender==i and layer=='out' for r in rules)):
                            raise ValueError('shared expression requires the same outgoing kernel')
                    meta['shared_expression']=speakers
                if sys.routes:
                    if 'visibility' in decl:
                        raise ValueError('routed visibility conflicts with custom visibility')
                    changes['visibility']=RoutedVisibility(sys)
                if sys.objectives:
                    if 'objective' in decl:
                        raise ValueError('vector objectives conflict with custom objective')
                    changes['objective']=VectorObjective(self.names,sys,b.objective)
                if sys.estimates and 'info' in decl:
                    raise ValueError('estimates require timestamped private filter')
            if options.cycle_renewable and 'initial_budget' in decl:
                raise ValueError('cycle_renewable requires per-actor initial budgets')
            if options.effects or options.renewable or options.cycle_renewable or options.systems:
                from .effects import Ledger
                if 'resolver' in decl or 'gain' in decl:
                    raise ValueError('declarative effects conflict with custom settlement')
                axes=resource_layout(s)[0]
                changes['resolver']=Ledger(tuple(options.effects),
                    frozenset(axes.index(k) for k in options.renewable),
                    frozenset(axes.index(k) for k in options.cycle_renewable))
            if options.payoffs:
                from .effects import Outcomes
                if 'preference' in decl or 'objective' in decl:
                    raise ValueError('payoffs conflict with custom preference')
                changes['preference']=Outcomes(tuple(options.payoffs.get(k) for k in self.names),b.preference)
            if options.observed_routes and 'info' in decl:
                raise ValueError('observation routes require standard private filter')
            if options.contact_traces and ('channel' in decl or 'visibility' in decl):
                raise ValueError('trace routing requires standard channels')
            if options.channels:
                from dataclasses import replace
                model=b.meta.get('action_model') or ActionModel()
                for a,names in options.channels.items():
                    if not names or set(names)-groups.keys():
                        raise ValueError('unknown group')
                    for i,space in list(self.spaces.items()):
                        if not any(i in groups[n] for n in names):
                            self.spaces[i]=tuple(x for x in space if x!=a)
                # Extend only the named action's receiver set after compiling sender masks.
                for action,watchers in options.contact_traces.items():
                    for group in options.channels[action]:
                        if sum(group in g for g in options.channels.values())!=1:
                            raise ValueError('use a dedicated group for contact traces')
                        groups[group]=tuple(dict.fromkeys((*groups[group],*(self.names.index(k) for k in watchers))))
                for allowed in self.spaces.values():
                    if not any(a.id in allowed and a.silent for a in s.action_pool()):
                        raise ValueError('group masks require an unrestricted silent action')
                meta['action_model']=replace(model,groups={**model.groups,**groups},
                    scopes={**model.scopes,**dict.fromkeys(options.channels,'group')})
            if options.parser=='hook':
                parser=getattr(hooks,'parse_dialogue',None)
                if not callable(parser):
                    raise ValueError('missing trusted parse_dialogue')
                meta['parser']=parser
            if hooks and 'objective' in options.observation:
                meta['observe_objective']=getattr(hooks,'observe_objective',None)
        from megumi.kernel.rng import stable_id
        meta['stable_ids']=tuple(stable_id(a.stable_actor_id or n) for n,a in s.actors.items())
        if options and options.phases:
            schedule=tuple(tuple(self.names.index(n) for n in p.active) for p in options.phases)
            changes['active_actors']=lambda ctx:schedule[ctx.t%len(schedule)]
            changes['rounds']=s.rounds*len(schedule)
        from dataclasses import replace
        model=meta.get('action_model',b.meta.get('action_model'))
        named=any(isinstance(a.budget,dict) for a in s.actors.values()) or any(
            isinstance(a.cost,dict) for a in s.action_pool())
        if grants or model or named or any(a.max_per_step for a in s.action_pool()) or (options and (options.mutex or options.compact_plans)):
            if options and options.compact_plans and model and not model.simultaneous:
                raise ValueError('compact plans require simultaneous action model')
            model=model or ActionModel()
            mutex=tuple(tuple(g) for g in options.mutex) if options else ()
            mutex += tuple(r.actions() for r in grants.values())
            if any(set(g)-set(b.actions) for g in mutex):
                raise ValueError('unknown mutex action')
            meta['action_model']=replace(model,mutex=tuple(model.mutex)+mutex)
        meta['action_limits']={a.id:a.max_per_step for a in s.action_pool() if a.max_per_step}
        for r in grants.values():
            meta['action_limits'].update(dict.fromkeys(r.actions(),1))
        meta['required_actors']=tuple(i for i,a in enumerate(s.actors.values()) if a.require_action)
        meta.update(resource_names=resource_layout(s)[0],
                    idle_ids=tuple(a.id for a in s.action_pool() if a.silent),
                    phase_width=(len(options.phases) or 1) if options else 1)
        if s._pair_receivers and {'channel','value','visibility'} & decl.keys():
            raise ValueError('pair receipts require standard delivery')
        if not decl:
            # Keep canonical declaration order, regardless of the order of ownership lists.
            order = {a:j for j,a in enumerate(b.actions)}
            meta['menu_ids'] = {i:tuple(sorted(set(space), key=order.__getitem__))
                                for i,space in self.spaces.items()}
            if options and options.bounded:
                from megumi.kernel.defaults import StaticCost
                from .domains import Domains
                if isinstance(b.cost,StaticCost):
                    meta['domains']={i:Domains.compile(ids,b.cost,options.availability,self.names)
                                     for i,ids in meta['menu_ids'].items()}
                    meta['actor_spaces']={i:frozenset(ids) for i,ids in self.spaces.items()}
            if options and options.social:
                social = options.social
                meta['social_ids'] = {
                    i:tuple(tuple(k for k in mapping if k in space)
                            for mapping in (social.meetings, social.requests))
                    for i,space in self.spaces.items()}
        return b.replace(**changes).replace_meta(**meta)


def private_filter(history,i,t):
    return InfoSet(actor=i,t=t,observations=tuple((rec.t,k[0],v)
        for rec in history for k,v in rec.event_observations.items()
        if k[1]==i and v!=ABSENT))


def local_value(b,i,bundle):
    """One-step public-rules reference. No access to realized states, draws or opponent decisions."""
    compiler=b.meta.get('compiler')
    if not compiler:
        raise ValueError('local solver requires compiled channel rules')
    s=compiler.scenario
    pool={a.id:a for a in s.action_pool()}
    scores=[]
    for action in bundle:
        a=pool[action]
        if a.signal is None:
            continue
        for pair,layers in compiler.matrices.items():
            if pair[0]!=i:
                continue
            v=a.signal
            if compiler.identity:
                scores.append(compiler.detection[pair]*s.controls.reach*points(v,v,s.false_cost,s.signal_count))
                continue
            from megumi.schemas.channels import SparseLayer
            if isinstance(layers.out,SparseLayer):
                mass={v:1.}
                if not a.verify and not s.actors[compiler.names[pair[1]]].bypasses('out'):
                    q=s.actors[compiler.names[i]].distortion*(1-.65*s.controls.audit)
                    mass[v]-=q
                    mass[0]=mass.get(0,0.)+q
                for layer in layers:
                    updated={}
                    for k,x in sorted(mass.items()):
                        for j,p in layer.entries(k):
                            updated[j]=updated.get(j,0.)+x*p
                    mass=updated
                scores.append(compiler.detection[pair]*s.controls.reach*sum(
                    x*points(k,v,s.false_cost,s.signal_count)
                    for k,x in sorted(mass.items()) if k<s.signal_count))
                continue
            p=[float(k==v) for k in range(len(layers[0]))]
            if not a.verify and not s.actors[compiler.names[pair[1]]].bypasses('out'):
                q=s.actors[compiler.names[i]].distortion*(1-.65*s.controls.audit)
                p=[x*(1-q) for x in p]
                p[0]+=q
            for layer in layers:
                p=[sum(q*x for q,x in zip(p,col)) for col in zip(*layer)]
            scores.append(compiler.detection[pair]*s.controls.reach*sum(
                x*points(k,v,s.false_cost,s.signal_count) for k,x in enumerate(p[:-1])))
    return sum(scores)/max(1,len(scores))

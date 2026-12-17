"""Shared compilation of ordered graph, channel layers, endowments and menus."""
from dataclasses import dataclass
from engine.protocols import ABSENT, CONTACT, InfoSet, ActionModel
from engine.defaults import MarginalDiscovery
from schemas import ScenarioTemplate


def points(y,truth,false_cost):
    """Shared Studio payoff for scalars and vector batches."""
    return 1.*((y==1)&(truth==1))-false_cost*((y>=0)&(y<2)&(truth!=y))


@dataclass(frozen=True)
class StudioPreference:
    false_cost: float

    def __call__(self,history,i):
        scores=[]
        for rec in history:
            edges=[]
            for (src,dst),y in rec.observations.items():
                if src!=i:
                    continue
                if y in (ABSENT,CONTACT):
                    edges.append(0.)
                    continue
                trace=next((v for (a,b,_),v in rec.channel_trace.items() if (a,b)==(src,dst)),None)
                edges.append(points(y,trace[0],self.false_cost) if trace else 0.)
            scores.append(sum(edges)/max(1,len(edges)))
        return sum(scores)/max(1,len(scores))


def scripted_choice(s,i,legal,history,draw,verify):
    """Sample a declared conditional row on the legal subset; default to behavioral controls."""
    from schemas.policies import SYMBOLS
    name=list(s.actors)[i]
    actor=s.actors[name]
    observed=[[v for (src,dst),v in rec.observations.items() if dst==i] for rec in history]
    last=observed[-1] if observed else []
    window=s.theory.memory_window or 1
    symbols=[str(x) for row in observed[-window:] for x in row]
    if s.theory.silence_as_neg:
        symbols=['0' if x==ABSENT else x for x in symbols]
    row=actor.policy.get(max(symbols,key=SYMBOLS.index,default=ABSENT),{})
    pool=[a for a in s.action_pool() if (a.id,) in legal]
    if not pool:
        return legal[0]
    idle=next((a for a in pool if a.cost==(0,0) and a.signal is None),pool[0])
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
    direct=next((a for a in pool if not a.verify and a.signal is not None),idle)
    chosen=next((a for a in pool if a.verify),direct) if verify<check else direct
    return (chosen.id,)


@dataclass(frozen=True)
class WorldCompiler:
    names: tuple
    matrices: dict
    detection: dict
    budgets: dict
    spaces: dict

    @classmethod
    def compile(cls,s,controls=None):
        from schemas.world import channel
        names=tuple(s.actors)
        pairs=[(names.index(e.source),names.index(e.target)) for e in s.edges]
        return cls(names,{k:channel(s,e,controls or s.controls) for k,e in zip(pairs,s.edges)},
            {k:e.detection*s.actors[e.source].presence for k,e in zip(pairs,s.edges)},
            {i:(a.budget,a.attention if a.attention is not None else 3*s.rounds)
             for i,a in enumerate(s.actors.values())},
            {i:tuple(s.actor_actions(n)) for i,n in enumerate(names)})

    def channel(self,u,H,actions,shock,i,j,layer,rng):
        if u in (ABSENT,CONTACT):
            return {u:1.}
        matrices=self.matrices.get((i,j))
        if matrices is None:
            return {CONTACT:1.}
        row=matrices[('out','base','in').index(layer)][int(u)]
        return dict(zip((0,1,CONTACT),row))

    def bind(self,b,s,decl,hooks):
        changes={}
        if 'channel' not in decl:
            changes['channel']=self.channel
        if 'discovery' not in decl:
            changes['discovery']=MarginalDiscovery({k:p*s.controls.reach for k,p in self.detection.items()})
        if 'info' not in decl:
            changes['info']=private_filter
        if not decl:
            changes['preference']=StudioPreference(s.false_cost)
        options=s.runtime
        meta=dict(scenario=s,actor_spaces=self.spaces,compiler=self,options=options,
                  personas={i:a.persona for i,a in enumerate(s.actors.values())})
        if 'initial_budget' not in decl:
            meta['actor_budgets']=self.budgets
        if options:
            meta["initial_state"]=dict(options.initial_state)
            if set(options.channels)-set(b.actions) or set(options.rules.values())-set(b.actions):
                raise ValueError('unknown runtime action')
            groups={k:tuple(self.names.index(n) for n in members) for k,members in options.groups.items()}
            if options.channels:
                from dataclasses import replace
                model=b.meta.get('action_model') or ActionModel()
                for a,names in options.channels.items():
                    if not names or set(names)-groups.keys():
                        raise ValueError('unknown group')
                    for i,space in list(self.spaces.items()):
                        if not any(i in groups[n] for n in names):
                            self.spaces[i]=tuple(x for x in space if x!=a)
                for allowed in self.spaces.values():
                    if not any(a.id in allowed and a.cost==(0,0) and a.signal is None for a in s.action_pool()):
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
        return b.replace(**changes).replace_meta(**meta)


def private_filter(history,i,t):
    return InfoSet(actor=i,t=t,observations=tuple((rec.t,k[0],v)
        for rec in history for k,v in rec.event_observations.items()
        if k[1]==i and v!=ABSENT))


def tune(s,u,settings):
    if not settings:
        return s
    if not u.tuning:
        raise ValueError('undeclared tuning')
    from schemas.world import raw_matrices
    doc=s.model_dump(mode='json')
    scales=[]
    for key,value in settings.items():
        d=u.tuning.controls.get(key)
        if not d or not d.min<=value<=d.max:
            raise ValueError('invalid tuning value')
        path=d.path.split('.')
        if 'noise_scale' in path:
            scales.append((int(path[1]),int(path[-1]),value))
            continue
        root=doc
        try:
            for part in path[:-1]:
                root=root[int(part) if isinstance(root,list) else part]
            index=int(path[-1]) if isinstance(root,list) else path[-1]
            if not isinstance(root[index],(bool,int,float)):
                raise ValueError('non-numeric target')
            if d.kind=='switch' and (value not in (0,1) or type(root[index]) is not bool):
                raise ValueError('invalid switch')
            root[index]=bool(value) if d.kind=='switch' else value
        except (KeyError,TypeError,IndexError) as exc:
            raise ValueError('invalid tuning path') from exc
    result=ScenarioTemplate.model_validate(doc)
    for i,k,factor in scales:
        if i>=len(result.edges) or factor<0:
            raise ValueError('invalid noise multiplier')
        e=result.edges[i]
        layers=list(raw_matrices(result,e,result.controls))
        layers[k]=[[1-min(1,factor*row[1]),min(1,factor*row[1])] if j==0 else
                   [min(1,factor*row[0]),1-min(1,factor*row[0])] for j,row in enumerate(layers[k])]
        e.matrices=tuple(layers)
    return result


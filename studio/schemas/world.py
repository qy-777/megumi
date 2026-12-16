"""One simultaneous transition for manual sessions, batched simulation and policy search.

Pure NumPy CPU implementation: forward simulation, best response, CFR+ reference
and counterfactual replay all share this kernel and never import torch/cuda.
"""
from itertools import product
import numpy as np

from core.channel import Kernels,with_contact
from .policies import RulePolicy,SYMBOLS

DISPLAY=('∅',0,1,'⊥')


def symmetric(p):
    return ((p,1-p),(1-p,p))


def raw_matrices(s,e,c):
    """M_out / M_base / M_in before the absorbing contact symbol is appended."""
    sender,receiver=s.actors[e.source],s.actors[e.target]
    out,base,decode=s.noise
    if sender.expression is not None:
        out=sender.expression
    if sender.variable_noise:
        out=1-c.friction
    if receiver.decoding is not None:
        decode=receiver.decoding
    rates=(out,base,decode)
    matrices=list(s.theory.matrices) if s.theory.matrices else [symmetric(p) for p in rates]
    if e.noise is not None:
        matrices=[symmetric(q) if q is not None else m for m,q in zip(matrices,e.noise)]
    if e.matrices is not None:
        matrices=[q if q is not None else m for m,q in zip(matrices,e.matrices)]
    return Kernels(*matrices)


def channel(s,e,c):
    """Fold the three matrices and apply single-edge content visibility."""
    receiver=s.actors[e.target]
    return with_contact(raw_matrices(s,e,c),
                        0 if receiver.contact_only else e.disclosure*c.visibility)


class World:
    def __init__(self,s,seed,paths=1,*,ctrl=None,device='cpu',copies=1):
        self.s=s
        self.c=ctrl or s.controls
        self.names=list(s.actors)
        self.paths=paths
        self.copies=copies
        self.n=paths*copies
        self.rng=np.random.default_rng(seed)
        self.turn=0
        def attr(k):
            return np.array([getattr(a,k) for a in s.actors.values()])
        self.src,self.dst=np.array([(self.names.index(e.source),self.names.index(e.target)) for e in s.edges]).T
        self.detect=np.array([e.detection*s.actors[e.source].presence for e in s.edges])
        self.layers=[channel(s,e,self.c) for e in s.edges]
        # NumPy equivalent of core.trajectory_engine.channel_kernel: compose the
        # three contact-extended row-stochastic layers, renormalise, then take
        # the inverse-CDF cut points used by the sampling kernel.
        matrices=np.asarray(self.layers,dtype=np.float64)
        if (not np.isfinite(matrices).all() or (matrices<0).any()
                or not np.allclose(matrices.sum(-1),np.ones_like(matrices[...,0]))):
            raise ValueError('expected stochastic rows')
        comp=np.einsum('cij,cjk,ckl->cil',
                       matrices[:,0],matrices[:,1],matrices[:,2])
        comp/=np.maximum(comp.sum(-1,keepdims=True),1e-12)
        self.cdf=comp.cumsum(-1)
        self.actions=s.action_pool()
        self.ids=[a.id for a in self.actions]
        self.cost,self.effort=np.array([a.cost for a in self.actions]).T
        self.signals=np.array([-1 if a.signal is None else a.signal for a in self.actions])
        self.verify=np.array([a.verify for a in self.actions])
        self.idle=next(i for i,a in enumerate(self.actions) if a.cost==(0,0) and a.signal is None)
        self.direct=next((i for i,a in enumerate(self.actions) if a.signal is not None and not a.verify),self.idle)
        self.check=next((i for i,a in enumerate(self.actions) if a.verify),self.direct)
        # A_i: a boolean mask over the shared pool, plus per-actor default actions.
        self.allowed=np.ones((len(self.names),len(self.actions)),bool)
        for i,name in enumerate(self.names):
            if s.actors[name].actions is not None:
                own=set(s.actor_actions(name))
                self.allowed[i]=[a.id in own for a in self.actions]
        def first(i,pred,fallback):
            return next((j for j,a in enumerate(self.actions) if self.allowed[i,j] and pred(a)),fallback)
        free=lambda a:a.cost==(0,0) and a.signal is None
        direct=lambda a:a.signal is not None and not a.verify
        verified=lambda a:a.verify
        self.aidle=np.array([first(i,free,self.idle) for i in range(len(self.names))])
        self.adirect=np.array([first(i,direct,self.aidle[i]) for i in range(len(self.names))])
        self.acheck=np.array([first(i,verified,self.adirect[i]) for i in range(len(self.names))])
        self.rules={i:np.array([[a.policy.get(sym,{}).get(k,0.) for k in self.ids] for sym in SYMBOLS])
                    for i,a in enumerate(s.actors.values()) if a.policy}
        self.budget=attr('budget')
        self.initial=np.array([a.attention if a.attention is not None else
                               s.rounds*3 for a in s.actors.values()])
        self.left=np.tile(self.budget,(self.n,1))
        self.energy=np.tile(self.initial,(self.n,1))
        self.contact,self.seen,self.miss,self.retract=np.zeros((4,*self.left.shape),bool)
        self.state=np.zeros_like(self.left)
        self.obs=np.full((self.n,len(s.edges)),-1)
        self.send=attr('send')
        self.react=attr('react_contact')
        self.anticipate=attr('anticipate')
        self.check_rate=attr('verify_scale')*self.c.verification
        self.worry=attr('worry')*self.c.suspicion
        self.recheck=attr('recheck')
        self.dist=attr('distortion')*(1-.65*self.c.audit)
        self.theory=s.theory
        self.memory=(np.zeros((s.theory.memory_window,self.n,len(self.names)),int)
                     if s.theory.memory_window else None)
        self.exited=np.zeros_like(self.left,bool) if s.theory.open_exit else None
        self.alias=None
        self.alt=None
        if s.theory.source_attrition>0:
            m=len(self.src)
            width=max(1,max((self.dst==self.dst[j]).sum() for j in range(m)))
            self.alt=np.tile(np.arange(m),(m,1))
            for j in range(m):
                peers=np.flatnonzero(self.dst==self.dst[j])
                self.alt[j,:len(peers)]=peers
                self.alt[j,len(peers):]=j
            self.alt_n=width

    def draws(self,k,m):
        x=self.rng.random((k,self.paths,m))
        return x if self.copies==1 else np.tile(x,(1,self.copies,1))

    def legal(self,i):
        return ((self.left[:,i,None]>=self.cost)&(self.energy[:,i,None]>=self.effort))&self.allowed[i]

    def inbox(self,i):
        columns=np.flatnonzero(self.dst==i)
        if self.alias is None:
            return {self.names[self.src[j]]:DISPLAY[self.obs[0,j]+1] for j in columns}
        # M_src_attr: the private record may attribute a contact to another source.
        box={}
        for j in columns:
            who=self.names[self.src[self.alias[0,j]]]
            symbol=DISPLAY[self.obs[0,j]+1]
            if who in box and SYMBOLS.index(str(symbol))<=SYMBOLS.index(str(box[who])):
                continue
            box[who]=symbol
        return box

    def decisions(self):
        attempt,verify,self.mislead,self.inspect=self.draws(4,len(self.names))
        checking=verify<(self.check_rate+self.miss*self.worry+self.retract*self.recheck)
        send=attempt<(self.send+self.contact*self.react+self.seen*self.anticipate)
        choice=np.where(send,np.where(checking,self.acheck,self.adirect),self.aidle)
        choice=np.where((self.left>=self.cost[choice])&(self.energy>=self.effort[choice]),choice,self.aidle)
        if self.exited is not None:
            choice=np.where(self.exited,self.aidle,choice)
        for i,table in self.rules.items():
            state=self.state[:,i]
            default=np.where(table.sum(1)[state]>0,self.aidle[i],choice[:,i])
            choice[:,i]=RulePolicy.batch(table,state,self.legal(i),attempt[:,i],default)
        return choice

    def advance(self,choice):
        self.choice=choice
        self.energy-=self.effort[choice]
        self.left-=self.cost[choice]
        self.value=self.signals[choice]
        active=self.value>=0
        if self.exited is not None:
            active&=~self.exited
        self.wrong=active&~self.verify[choice]&(self.mislead<self.dist)
        self.value[self.wrong]=0
        self.alert=self.wrong&(self.inspect<self.c.audit)
        see,draw=self.draws(2,len(self.src))
        t=self.theory
        if t.joint_det_corr>0:
            common=self.draws(1,len(self.names))[0][:,self.src]
            see=t.joint_det_corr*common+(1-t.joint_det_corr)*see
        found=active[:,self.src]&(see<self.c.reach*self.detect)
        if t.meta_fp>0:
            q=self.draws(1,len(self.src))[0]
            false=(~found)&(q<t.meta_fp)
            r2,j2=np.nonzero(false)
            synthetic=(self.rng.random(len(r2))<.5).astype(int)
            self.obs.fill(-1)
            r,j=np.nonzero(found)
            rows=self.cdf[j,self.value[r,self.src[j]]]
            self.obs[r,j]=(draw[r,j,None]>=rows[:,:2]).sum(1)
            if len(r2):
                rows=self.cdf[j2,synthetic]
                self.obs[r2,j2]=(draw[r2,j2,None]>=rows[:,:2]).sum(1)
        else:
            self.obs.fill(-1)
            r,j=np.nonzero(found)
            rows=self.cdf[j,self.value[r,self.src[j]]]
            self.obs[r,j]=(draw[r,j,None]>=rows[:,:2]).sum(1)
        if self.alt is not None:
            q=self.draws(1,len(self.src))[0]
            pick=np.minimum((q*self.alt_n).astype(int),self.alt_n-1)
            chosen=self.alt[np.arange(len(self.src))[None,:],pick]
            self.alias=np.where(q<t.source_attrition,chosen,np.arange(len(self.src)))
        for mask in (self.contact,self.seen,self.miss,self.retract):
            mask.fill(False)
        self.state.fill(0)
        negative=bool(t.silence_as_neg)
        for j,target in enumerate(self.dst):
            y=self.obs[:,j]
            self.contact[:,target]|=y==2
            self.seen[:,target]|=y>=0
            self.retract[:,target]|=y==0
            if negative:
                self.retract[:,target]|=y<0
                self.state[:,target]=np.maximum(self.state[:,target],
                    np.where(y==2,1,np.where(y<0,2,y+2)))
            else:
                self.miss[:,target]|=y<0
                self.state[:,target]=np.maximum(self.state[:,target],
                    np.where(y==2,1,np.where(y<0,0,y+2)))
        if self.memory is not None:
            self.memory[self.turn%self.memory.shape[0]]=self.state
            self.state=self.memory.max(0)
        if self.exited is not None:
            affordable=(self.left[:,:,None]>=self.cost)&(self.energy[:,:,None]>=self.effort)&self.allowed
            useful=np.array([a.cost!=(0,0) or a.signal is not None for a in self.actions])
            self.exited|=~affordable[:,:,useful].any(-1)
        self.turn+=1

    def points(self,edges):
        y=self.obs[:,edges]
        truth=self.value[:,self.src[edges]]
        return ((y==1)&(truth==1)).astype(float)-self.s.false_cost*((y>=0)&(y<2)&(truth!=y))

    def personal(self,i):
        edges=np.flatnonzero(self.src==i)
        return self.points(edges).mean(1) if len(edges) else np.zeros(self.n)

    def record(self,k=0):
        return dict(actions={a:self.ids[self.choice[k,b]] for b,a in enumerate(self.names)},
            remaining=dict(zip(self.names,self.left[k].tolist())),
            attention={a:int(self.energy[k,b]) for b,a in enumerate(self.names)
                       if self.s.actions or self.s.actors[a].attention is not None},
            blocked={a:[x.id for j,x in enumerate(self.actions)
                        if not self.allowed[b,j] or self.left[k,b]<self.cost[j]
                        or self.energy[k,b]<self.effort[j]]
                     for b,a in enumerate(self.names)},
            truth={a:None if v<0 else int(v) for a,v in zip(self.names,self.value[k])},
            observations=[DISPLAY[v+1] for v in self.obs[k]])

    _STATE_KEYS=('left','energy','contact','seen','miss','retract','state','obs','value',
                 'exited','alias','memory')

    def snapshot(self):
        """Serializable full state, including the exact RNG stream position."""
        out={k:(v.tolist() if v is not None else None)
             for k,v in ((k,getattr(self,k,None)) for k in self._STATE_KEYS)}
        out['turn']=self.turn
        rng=self.rng.bit_generator.state
        out['rng']={'bit_generator':rng['bit_generator'],'state':{
            'state':int(rng['state']['state']),'inc':int(rng['state']['inc'])},
            'has_uint32':int(rng.get('has_uint32',0)),'uinteger':int(rng.get('uinteger',0))}
        return out

    def restore(self,snap):
        for k in self._STATE_KEYS:
            current=getattr(self,k,None)
            if current is None or snap.get(k) is None:
                continue
            setattr(self,k,np.array(snap[k],dtype=current.dtype))
        self.turn=int(snap['turn'])
        self.rng.bit_generator.state=snap['rng']
        return self


def evaluate(s,role,seed,n,candidates):
    # Copy 0 is the current profile. Other copies share its chance draws.
    w=World(s,seed,n,copies=len(candidates)+1)
    i=w.names.index(role)
    ids=np.arange(w.n)
    grid=np.repeat(np.array([[w.aidle[i]]*4]+candidates),n,axis=0)
    scores=np.zeros(w.n)
    counts=np.zeros((w.copies,len(w.ids)),int)
    for _ in range(s.rounds):
        choices=w.decisions()
        want=grid[ids,w.state[:,i]]
        allowed=(w.cost[want]<=w.left[:,i])&(w.effort[want]<=w.energy[:,i])
        choices[n:,i]=np.where(allowed,want,w.idle)[n:]
        counts+=np.bincount(ids//n*len(w.ids)+choices[:,i],minlength=counts.size).reshape(counts.shape)
        w.advance(choices)
        scores+=w.personal(i)
    return scores.reshape(w.copies,n)/s.rounds,counts/(s.rounds*n)


def best_response(s,role,seed,paths):
    own=set(s.actor_actions(role))
    pool=s.action_pool()
    ids=[a.id for a in pool]
    choices=[j for j,a in enumerate(pool) if a.id in own]
    m=len(choices)
    # Exhaust the small deterministic memory-one class; bound larger searches.
    if m**4<=256:
        grid=[list(x) for x in product(choices,repeat=4)]
    else:
        grid=[[j]*4 for j in choices]
        grid+=np.array(choices)[np.random.default_rng(seed).integers(m,size=(256-m,4))].tolist()
    train=max(8,min(64,4096//len(grid)))
    values,_=evaluate(s,role,seed^0x9E3779B9,train,grid)
    winner=int(values.mean(1).argmax())
    candidate=grid[winner-1] if winner else None
    scores,freq=evaluate(s,role,seed,paths,[candidate] if candidate else [])
    def describe(x):
        n=len(x)//10
        x=np.sort(x)
        return dict(mean=float(x.mean()),cvar10=float((x[:n].sum()+x[n]*(len(x)%10)/10)/(len(x)/10)))
    current,best=describe(scores[0]),describe(scores[-1])
    return dict(role=role,paths=paths,candidates=len(grid),train_paths=train,
        keep_current=not winner,method='paired_mc_memory_one',current=current,best=best,
        policy={k:{ids[v]:1.} for k,v in zip(SYMBOLS,candidate)} if winner else s.actors[role].policy,
        improvement={k:best[k]-current[k] for k in best},
        changes={a:dict(current=float(freq[0,j]),best=float(freq[-1,j]),
                        delta=float(freq[-1,j]-freq[0,j])) for j,a in enumerate(ids)})

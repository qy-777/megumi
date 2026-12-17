"""Process-local private sessions. API credentials never enter a bundle or replay."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from types import SimpleNamespace
import json
import secrets
import time

from fastapi import HTTPException
from pydantic import Field,SecretStr
from schemas import Model,Key
from . import storage
from schemas.world import World
from schemas.attribution import regret_analysis
from schemas.policies import BestResponsePolicy,LLMPolicy,RulePolicy,condition


class AIConfig(Model):
    base_url: str|None=None
    model: str|None=None
    api_key: SecretStr|None=None


class SessionRef(Model):
    session_id: str


class Step(SessionRef):
    api_key: SecretStr | None = None
    action_id: Key
    round: int|None=None


class Session:
    def __init__(self,s,u,role,seed,ai_roles,config,*,log=None,score=0.,
                 snapshot=None,result_id=None,parent=None,branch_round=0):
        self.w=World(s,seed)
        if snapshot is not None:
            self.w.restore(snapshot)
        self.ui=u
        self.role=role
        self.i=self.w.names.index(role)
        self.seed=seed
        self.log=list(log or [])
        self.ai={}
        self.score=score
        self.lock=Lock()
        self.updated=time.monotonic()
        self.result=None
        self.result_id=result_id
        self.parent=parent
        self.branch_round=branch_round
        self.template=getattr(config,'template','custom') or 'custom'
        for name in ai_roles:
            options=ai_roles[name] if isinstance(ai_roles,dict) else config
            self.ai[name]=LLMPolicy(RulePolicy({}),base_url=options.base_url,
                api_key=None,model=options.model)

    def resources(self,i):
        w=self.w
        return dict(time=int(w.left[0,i]),attention=int(w.energy[0,i]),
                    max_time=int(w.budget[i]),max_attention=int(w.initial[i]))

    def view(self,feedback=None):
        w=self.w
        allowed=w.legal(self.i)[0]
        all_actions=[]
        for j,a in enumerate(w.actions):
            if not w.allowed[self.i,j]:
                continue
            reasons=[]
            if a.cost[0]>w.left[0,self.i]:
                reasons.append('时间不足')
            if a.cost[1]>w.energy[0,self.i]:
                reasons.append('精力不足')
            all_actions.append(dict(**a.model_dump(),
                label=self.ui.role_actions.get(self.role,{}).get(a.id,self.ui.actions[a.id]),
                legal=bool(allowed[j]),reason='、'.join(reasons)))
        done=w.turn>=w.s.rounds
        return dict(round=min(w.s.rounds,w.turn+1),rounds=w.s.rounds,done=done,
            human_role=self.role,resources=self.resources(self.i),
            inbox=w.inbox(self.i) if w.turn else {},feedback=feedback,
            actions=[] if done else all_actions,
            legal_actions=[] if done else [w.ids[j] for j,x in enumerate(allowed) if x],
            session_id=self.result_id,branch_round=self.branch_round,
            lineage=storage.lineage(self.result_id) if self.result_id else [])

    def step(self,req):
        w=self.w
        if w.turn>=w.s.rounds or (req.round is not None and req.round!=w.turn+1):
            raise HTTPException(409,'本轮已结束')
        if req.action_id not in w.ids or not w.legal(self.i)[0,w.ids.index(req.action_id)]:
            raise HTTPException(422,'动作不存在或资源不足')
        choices=w.decisions()
        choices[0,self.i]=w.ids.index(req.action_id)
        def npc(name):
            j=w.names.index(name)
            legal=[k for k,ok in zip(w.ids,w.legal(j)[0]) if ok]
            obs=w.inbox(j) if w.turn else {}
            history=[dict(inbox=x['inboxes'][name],action=x['actions'][name]) for x in self.log]
            state=dict(persona=w.s.actors[name].persona,resources=self.resources(j),
                actions=[dict(**a.model_dump(),label=self.ui.actions[a.id]) for a in w.actions if a.id in legal],
                history=history,round=w.turn+1,default=w.ids[choices[0,j]],values=self.ui.values)
            from copy import copy
            policy=copy(self.ai[name])
            if req.api_key:
                policy.key=req.api_key.get_secret_value()
            action, thought=policy.select_action(obs,legal,state)
            self.ai[name].degraded=policy.degraded
            return action, None if policy.key and policy.key in str(thought) else thought
        thoughts={}
        if self.ai:
            with ThreadPoolExecutor(max_workers=len(self.ai)) as pool:
                for name,(action,thought) in zip(self.ai,pool.map(npc,self.ai)):
                    choices[0,w.names.index(name)]=w.ids.index(action)
                    thoughts[name]=thought
        w.advance(choices)
        self.score+=float(w.personal(self.i)[0])
        record=w.record()
        record['attention']=dict(zip(w.names,w.energy[0].tolist()))
        record.update(round=w.turn,thoughts=thoughts,inboxes={a:w.inbox(j) for j,a in enumerate(w.names)},
                      fallback=[k for k,p in self.ai.items() if p.degraded],forks=[])
        for e,val in zip(w.s.edges,record['observations']):
            truth=record['truth'][e.source]
            if truth is not None and truth!=val:
                record['forks'].append(dict(source=e.source,target=e.target,truth=truth,observed=val,
                    kind='miss' if val=='∅' else 'contact' if val=='⊥' else 'flip'))
        self.log.append(record)
        if self.result_id:
            storage.append_log(self.result_id,record,self.score)
            storage.save_snapshot(self.result_id,w.turn,w.snapshot(),self.score)
        if w.turn==w.s.rounds:
            self.ai.clear()
        return self.view(dict(round=w.turn,action_id=req.action_id))

    def reveal(self):
        if self.w.turn!=self.w.s.rounds:
            raise HTTPException(409,'对局结束后才能复盘')
        if not self.result:
            endings=self.ui.theatre.endings if self.ui.theatre else []
            keys=[e.title for e in endings]
            if self.ui.theatre:
                keys.append(self.ui.theatre.fallback)
            score=self.score/self.w.s.rounds
            hit=[e.title for e in endings
                 if e.metric==self.ui.theatre.highlight and e.stat=='mean' and score<e.below]
            if not hit and self.ui.theatre:
                hit=[self.ui.theatre.fallback]
            storage.unlock(self.template,hit)
            progress=storage.ending_progress(self.template,keys)
            ref=BestResponsePolicy.solve(self.w.s,self.role,self.seed)
            previous={}
            first=self.w.s.actors[self.role]
            blocked=[a.id for a in self.w.actions if a.cost[0]>first.budget or a.cost[1]>self.w.initial[self.i]]
            tips=[]
            for row in self.log:
                action=row['actions'][self.role]
                symbol=condition(previous)
                weights=ref['policy'].get(symbol,{})
                if weights and not ref['keep_current']:
                    proposed=max(weights,key=weights.get)
                    if proposed!=action and proposed not in blocked:
                        tips.append(dict(round=row['round'],actual=action,suggested=proposed,symbol=symbol))
                blocked=row['blocked'][self.role]
                previous=row['inboxes'][self.role]
            self.result=dict(rounds=self.log,player_score=self.score/self.w.s.rounds,
                reference=ref,suggestions=tips,seed=self.seed,
                regret_analysis=regret_analysis(self.w.s,self.role,self.seed,self.log,
                                                self.score/self.w.s.rounds),
                endings=progress,session_id=self.result_id,
                lineage=storage.lineage(self.result_id) if self.result_id else [])
        return self.result


class BranchSession(Session):
    """Restore a parallel branch from a stored round-level snapshot."""
    def __init__(self,s,u,saved):
        super().__init__(s,u,saved['role'],saved['seed'],[],SimpleNamespace(template=saved['template']),
            log=saved['log'],score=saved['score'],snapshot=saved['world'],
            result_id=saved['id'],parent=saved['parent'],branch_round=saved['round'])
        self.scenario_yaml=saved['scenario']
        self.ui_yaml=saved['ui']


def from_storage(id):
    """Cold-start restoration after the desktop app was restarted."""
    row=storage.session(id)
    if row is None:
        return None
    from schemas.simulate import parse
    s,u=parse(row['scenario'],row['ui'])
    round_no,snap=storage.latest_snapshot(id)
    if snap is None:
        return None
    saved=dict(id=id,role=row['role'],seed=row['seed'],template=row['template'],
        scenario=row['scenario'],ui=row['ui'],log=json.loads(row['log']),
        score=row['score'],world=snap['world'],parent=row['parent'],round=round_no)
    return BranchSession(s,u,saved)


sessions={}
registry=Lock()


def register(session):
    with registry:
        now=time.monotonic()
        for key,item in list(sessions.items()):
            if now-item.updated>1800 and not item.lock.locked():
                del sessions[key]
        if len(sessions)>=128:
            raise HTTPException(503,'本地会话已满')
        key=secrets.token_urlsafe(24)
        session.result_id=key
        storage.save_session(key,parent=session.parent,branch_round=session.branch_round,
            template=session.template,role=session.role,seed=session.seed,
            scenario=getattr(session,'scenario_yaml',''),ui=getattr(session,'ui_yaml',''),
            log=session.log,score=session.score)
        if not session.log:
            storage.save_snapshot(key,0,session.w.snapshot(),session.score)
        sessions[key]=session
    out=session.view()
    out['session_id']=key
    return out


def access(req):
    with registry:
        session=sessions.get(req.session_id)
        if session is None:
            session=from_storage(req.session_id)
            if session is not None:
                sessions[req.session_id]=session
        if session is None or time.monotonic()-session.updated>1800:
            sessions.pop(req.session_id,None)
            raise HTTPException(404,'对局不存在或已过期')
        session.updated=time.monotonic()
    with session.lock:
        return session.step(req) if isinstance(req,Step) else session.reveal()

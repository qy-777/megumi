"""Data-only Lab runs. No Studio server, local filesystem Mod lookup or credentials."""
from engine import sandbox
from engine.seats import ScriptSeat, HumanSeat
from engine.session import Session
from engine.replay_bundle import history_fingerprint, import_bundle, replay_bundle
from runtime.files import single_document, decode
from runtime.inspection import projection, inspect_world
from runtime.loader import compile_docs, parse


def prepare(raw, name, controls):
    if len(raw.encode()) > 128000:
        raise ValueError('文件超过 128 KB')
    if controls.keys() - {'reach','visibility','noise_out','noise_base','noise_in'}:
        raise ValueError('未知实验变量')
    if any(type(v) not in (int, float) or not 0 <= v <= 1 for v in controls.values()):
        raise ValueError('实验参数须在 0 到 1 之间')
    source = decode(raw, name+'.yaml')
    if not isinstance(source,dict) or {'hooks','engine'} & source.keys():
        raise ValueError('网页仅支持纯数据 YAML')
    docs = single_document(raw,name)
    s,b,ops,digest = compile_docs(docs, overrides=controls, sandbox=True)
    if s.runtime and (s.runtime.parser in ('hook','model') or s.runtime.dialogue):
        raise ValueError('本实验台仅使用结构化行动')
    _,ui = parse(docs['scenario'],docs['ui'])
    names = list(s.actors)
    sandbox.enforce_limits(sandbox_mode=True,turns=b.rounds)
    if len(names)>12:
        raise ValueError("网页一次最多支持 12 席")
    targets={f'{key}_{target}_{v["id"]}': target
             for key,row in ((source.get('blueprint') or {}).get('actions') or {}).items()
             for target in row.get('targets') or [] for v in row['variants']}
    return s,b,ops,digest,ui,names,targets


async def run(raw, name, seed, controls, random_roles, changes, seat=None, until=None):
    return await play(prepare(raw,name,controls),name,seed,random_roles,changes,seat,until=until)


def inbox(menu):
    """Allowlist the active seat's own single actions and delivered symbols only."""
    if not menu['active']:
        return None
    info = menu['info']
    return dict(legal=[p[0] for p in menu['plans'] if len(p)==1],
                events=[[e['turn'],e['sender'],e['symbol']] for e in info['events']])


async def play(prepared,name,seed,random_roles,changes,seat=None,*,stop_at=None,until=None):
    if type(seed) is not int or not 0 <= seed <= 2**32-1:
        raise ValueError('种子越界')
    s,b,ops,digest,ui,names,targets=prepared
    if set(random_roles)-set(names):
        raise ValueError('策略席位不存在')
    seats = {i: ScriptSeat(random=names[i] in random_roles) for i in b.actors}
    game = Session(b,seats.copy(),seed,ops)
    if seat is not None and (type(seat) is not int or seat not in seats):
        raise ValueError('席位不存在')
    if until is not None and (type(until) is not int or not 0<=until<b.rounds or seat is not None):
        raise ValueError('无效决策时点')
    overrides = {}
    for t,i,plan in changes:
        if (type(t) is not int or not 0<=t<b.rounds or type(i) is not int or i not in seats
                or not isinstance(plan,list) or not plan or i in overrides.get(t,{})):
            raise ValueError('无效干预')
        if seat is not None and i!=seat:
            raise ValueError('只能提交自己的行动')
        overrides.setdefault(t,{})[i]=plan

    frames = []
    while game.state != 'FINISHED':
        step = game.line.t
        if stop_at is not None and step==stop_at[0]:
            return projection(game,stop_at[1])
        if until==step:
            if overrides:
                raise ValueError('决策时点之后不能预填行动')
            return dict(step=step, views=[inbox(projection(game,i)) for i in seats])
        if seat is not None and step not in overrides:
            menu = projection(game,seat)
            if menu['active'] and menu['legal'] and menu['legal']!=['idle']:
                if overrides:
                    raise ValueError('不能跳过未提交的决定')
                # Return only the same private projection as a live seat.
                return dict(decision=menu, rounds=b.rounds)
        menus = [projection(game,i) for i in seats]
        before = inspect_world(game)
        game.seats = seats.copy()
        actions = {}
        for actor, plan in overrides.pop(step,{}).items():
            if not menus[actor]['active']:
                raise ValueError('该席本步不能行动')
            game.seats[actor] = HumanSeat()
            actions[actor]=plan
        async for evt in game.stream(actions=actions):
            if evt['event']=='waiting':
                raise ValueError('缺少行动')
        if game.line.t != step+1:
            raise ValueError('未完成结算')
        after = inspect_world(game)
        frames.append(dict(menus=menus,networks=before['networks'],last=after['last'],
                           state=after['state'], fingerprint=after['fingerprint'],
                           private=[projection(game,i)['info'] for i in seats]))
    if overrides:
        raise ValueError('干预晚于终局')
    bundle=game.report(name,digest)['bundle']
    check=replay_bundle(import_bundle(bundle),b,config_hash=digest,interventions=ops)
    if history_fingerprint(check)!=bundle['fingerprint']:
        raise ValueError('重放指纹不一致')
    systems=s.runtime.systems if s.runtime else None
    return dict(targets=targets,title=ui.title,intro=ui.intro, actors=names,roles=[ui.roles[x] for x in names],
                values=ui.values,labels=ui.actions,signals={a.id:a.signal for a in s.action_pool()},resources=b.meta['resource_names'],
                costs={a:b.cost(a,(),0,0).values for a in b.actions},
                controls=dict(visibility=s.controls.visibility,reach=s.controls.reach,
                              noise_out=s.noise[0],noise_base=s.noise[1],noise_in=s.noise[2]),
                families=systems.families if systems else {},frames=frames,bundle=bundle)

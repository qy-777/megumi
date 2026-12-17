"""Factorial headless runs. Each seed is committed independently."""
import asyncio
import hashlib
import itertools
import json
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import closing
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field

from engine import sandbox
from engine.seats import LLMSeat, ScriptSeat, SolverSeat
from engine.session import Session
from .environment import load, folder_for, world_name
from .metrics import atomic, encode, export, measures


class Model(BaseModel):
    model_config = ConfigDict(extra='forbid')
    kind: Literal['scripted','random_legal','local_best_response','local_cfr_plus',
                  'validated_cfr_plus','llm']
    provider: Literal['openai','ollama','deepseek','openrouter'] = 'ollama'
    model: str = Field(default='',pattern=r'^[a-zA-Z0-9_./:-]*$')

    @property
    def label(self):
        return self.kind if self.kind!='llm' else f'llm:{self.provider}:{self.model or "default"}'


class Plan(BaseModel):
    model_config = ConfigDict(extra='forbid',allow_inf_nan=False)
    worlds: list[str] = Field(min_length=1)
    seeds: list[int] = Field(min_length=1,strict=True)
    noise: list[dict[str,float]] = Field(default_factory=lambda:[{}],min_length=1)
    models: list[Model] = Field(min_length=1)
    workers: int = Field(default=1,ge=1,le=32)
    requests_per_second: float = Field(default=5,gt=0)
    calls: int = Field(default=64,ge=0)
    tokens: int = Field(default=64000,ge=0)
    solver_iters: int = Field(default=4,ge=1)
    role: str | None = None


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(obj):
    return sha(encode(obj).encode())


def compile_plan(source):
    raw = yaml.safe_load(Path(source).read_text('utf8')) if not isinstance(source,dict) else source
    if any(type(seed) is not int for seed in raw.get('seeds',[])):
        raise ValueError('seeds must be integers')
    plan = Plan.model_validate(dict(raw, models=[dict(kind=m) if isinstance(m,str) else m
                                               for m in raw['models']]))
    for axis in (plan.worlds,plan.seeds,list(map(encode,plan.noise)),[m.label for m in plan.models]):
        if len(axis)!=len(set(axis)):
            raise ValueError('duplicate axis')
    if any(seed<0 or seed>=2**64 for seed in plan.seeds):
        raise ValueError('expected unsigned 64-bit seeds')
    if any(m.kind!='llm' and (m.model or m.provider!='ollama') for m in plan.models):
        raise ValueError('provider/model require an llm seat')
    if any(m.kind=='validated_cfr_plus' for m in plan.models):
        raise ValueError('validated_cfr_plus requires external validation evidence')
    count = len(plan.worlds)*len(plan.noise)*len(plan.models)*len(plan.seeds)
    sandbox.enforce_limits(sandbox_mode=False,episodes=count,solver_iters=plan.solver_iters)
    root = Path(__file__).resolve().parents[1]
    sources = {str(p.relative_to(root).as_posix()):sha(p.read_bytes())
               for sub in ('benchmark','engine','runtime','schemas') for p in (root/sub).glob('*.py')}
    worlds = {}
    for world in plan.worlds:
        for noise in plan.noise:
            s,b,_,cfg = load(world,overrides=noise)
            if plan.role and plan.role not in s.actors:
                raise ValueError('unknown focal role')
            if sandbox.effective(False) and any(m.kind=='llm' for m in plan.models):
                raise ValueError('sandbox forbids model network')
            opts = s.runtime
            hooks = folder_for(world)/'hooks.py'
            configs = worlds.get(world,{}).get("configs",{})
            configs[digest(noise)] = cfg
            worlds[world] = dict(configs=configs,config_hash=cfg,hooks=sha(hooks.read_bytes()) if hooks.exists() else None,
                memory_window=opts.memory_window if opts else None,summary=opts.summary if opts else None,
                probes=opts.model_dump()['belief_probe'] if opts else {},
                scoring_roles={k:a.scoring_role for k,a in s.actors.items()},
                stable_ids=dict(zip(s.actors,b.meta['stable_ids'])),physical_steps=b.rounds,
                resource_axes=list(b.meta['resource_names']),
                call_limit=min(plan.calls,opts.calls if opts else 64),
                token_envelope=min(plan.tokens,opts.tokens if opts else 64000))
    manifest = dict(version=2,plan=plan.model_dump(),worlds=worlds,count=count,
                    runtime_sha256=digest(sources),rng_version=2)
    manifest['digest'] = digest(manifest)
    return plan,manifest


class Limiter:
    def __init__(self,rate):
        self.interval = 1/rate
        self.lock = threading.Lock()
        self.next = 0.

    async def acquire(self):
        while True:
            with self.lock:
                now = time.monotonic()
                wait = self.next-now
                if wait<=0:
                    self.next = now+self.interval
                    return
            await asyncio.sleep(wait)


def play(case, plan, manifest, limiter, transport):
    world, seed, noise, model = case
    start = time.perf_counter()
    s,b,ops,cfg = load(world,overrides=noise)
    spec = manifest['worlds'][world]
    hooks=folder_for(world)/'hooks.py'
    if cfg!=spec['configs'][digest(noise)] or (sha(hooks.read_bytes()) if hooks.exists() else None)!=spec['hooks']:
        raise ValueError('world changed while running')
    seats, credentials = {}, {}
    for i,name in enumerate(s.actors):
        if plan.role and plan.role!=name:
            seats[i] = ScriptSeat()
        elif model.kind=='llm':
            seats[i] = LLMSeat(transport)
            key = '' if model.provider=='ollama' else os.environ.get(model.provider.upper()+'_API_KEY','')
            if not key and model.provider!='ollama':
                raise ValueError('missing provider environment key')
            credentials[i] = dict(provider=model.provider,model=model.model,api_key=key)
        elif model.kind.startswith('local_'):
            seats[i] = SolverSeat('cfr' if model.kind=='local_cfr_plus' else 'best_response',
                                  plan.solver_iters)
        else:
            seats[i] = ScriptSeat(random=model.kind=='random_legal')
    game = Session(b,seats,seed,ops)
    game.budget.calls = spec['call_limit']
    game.budget.tokens = spec['token_envelope']
    game.budget.limiter = limiter
    for _ in game.events(auto=True,credentials=credentials):
        sandbox.check_deadline()
    if game.state!='FINISHED':
        raise ValueError('unfinished case')
    report = game.report(world_name(folder_for(world)),cfg)
    metrics = measures(game,s,report)
    metrics['cost.elapsed_s'] = time.perf_counter()-start
    return dict(world=world,seed=seed,noise=json.dumps(noise,sort_keys=True),model=model.label,
                metrics=metrics,bundle=report['bundle'])


def run(source, output, *, mode='run', transport=None, stop_after=None):
    plan,manifest = compile_plan(source)
    folder = Path(output).resolve()
    root = Path(__file__).resolve().parents[2]
    if any(folder.is_relative_to(root/p) for p in
           ('core','solvers','experiments','scenarios','results','reruns','scripts')):
        raise ValueError('protected output path')
    path = folder/'run_manifest.json'
    db = folder/'checkpoint.sqlite'
    if mode=='run':
        if folder.exists() and any(folder.iterdir()):
            raise ValueError('output not empty, use resume')
        folder.mkdir(parents=True,exist_ok=True)
        atomic(path,encode(manifest))
    elif not db.exists() or json.loads(path.read_text('utf8'))!=manifest:
        raise ValueError('checkpoint mismatch')
    cases = {digest([manifest['digest'],w,s,n,m.label]):(w,s,n,m) for w,s,n,m in
             itertools.product(plan.worlds,plan.seeds,plan.noise,plan.models)}
    limiter = Limiter(plan.requests_per_second)
    with closing(sqlite3.connect(db)) as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS cases (id TEXT PRIMARY KEY, hash TEXT, payload TEXT)')
        done = {}
        for key,checksum,payload in conn.execute('SELECT * FROM cases'):
            row = json.loads(payload)
            if key not in cases or row['case_id']!=key or sha(payload.encode())!=checksum:
                raise ValueError('checkpoint integrity failure')
            done[key] = row
        pending = [k for k in cases if k not in done]
        if mode!='report' and pending:
            with ThreadPoolExecutor(max_workers=plan.workers) as pool:
                jobs = {pool.submit(play,cases[k],plan,manifest,limiter,transport):k
                        for k in pending[:stop_after]}
                for job in as_completed(jobs):
                    key = jobs[job]
                    row = dict(case_id=key,**job.result())
                    payload = encode(row)
                    with conn:
                        conn.execute('INSERT INTO cases VALUES (?,?,?)',
                                     (key,sha(payload.encode()),payload))
                    done[key] = row
        rows = [done[k] for k in cases if k in done]
        export(folder,manifest,rows)
        return len(rows)

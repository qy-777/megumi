"""Dimension-wise statistics. Sampling unit is one completed seed per cell."""
import csv
import io
import json
import math
import os
import statistics
import tempfile
from collections import defaultdict
from pathlib import Path

from engine.seats import LLMSeat


def atomic(path, text):
    path = Path(path)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode='w', encoding='utf8',
                                     delete=False, newline='') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)


def stats(values):
    xs = sorted(x for x in values if x is not None)
    n = len(xs)
    if not n:
        return dict(n=0, mean=None, variance=None, cvar10=None)
    k, r = divmod(n,10)
    return dict(n=n, mean=statistics.fmean(xs),
                variance=statistics.variance(xs) if n>1 else None,
                cvar10=(10*math.fsum(xs[:k])+r*xs[k])/n)


def measures(game, scenario, report):
    history = game.line.history
    bindings = game.line.bindings
    telemetry = report['telemetry']
    out = {}
    player_values = defaultdict(list)
    for i,(name,actor) in enumerate(scenario.actors.items()):
        scores = {f'objective_{j}':x for j,x in enumerate(bindings.objective(history,i))}
        scores['preference'] = report['scores'][i]
        for key,value in scores.items():
            out[f'world.{name}.{key}'] = value
            if actor.scoring_role=='player':
                player_values[key].append(value)
        for dim,remaining in zip(bindings.meta['resource_names'],report['remaining'][i]):
            out[f'resource.{name}.{dim}'] = remaining
    for k,v in player_values.items():
        out['world.player_mean.'+k] = statistics.fmean(v)
    effort = telemetry['effort']
    out['resource.internal_fraction'] = (effort['internal_fraction']
                                         if effort['total'] and 'unclassified' not in
                                         {k for k,v in effort['by_tag'].items() if v} else None)
    for k,v in telemetry['label_counts'].items():
        out['information.'+k] = v/telemetry['events'] if telemetry['events'] else None
    probes = defaultdict(list)
    models = []
    for rec in history:
        for i,m in rec.decision_meta.items():
            for name,(metric,_,loss) in m['belief'].items():
                probes[f'information.{name}.{metric}'].append(loss)
            if isinstance(game.seats[i],LLMSeat):
                models.append(m)
    for k,v in probes.items():
        row = stats(v)
        out[k],out[k+'.n'] = row['mean'],row['n']
    out['reliability.first_legal'] = (statistics.fmean(
        not m['fallback'] and not m['retry_count'] for m in models) if models else None)
    for key in ('retry_rate','fallback_rate'):
        out['reliability.'+key] = report['model_usage'][key] if models else None
    out['cost.tokens'] = game.budget.usage if game.budget.known else None
    out['cost.requests'] = game.budget.requests
    out['cost.decision_ms'] = sum(m['latency_ms'] for m in models)
    return out


def export(folder, manifest, rows):
    groups = defaultdict(list)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(['case_id','world','noise','model','seed','metric','value'])
    for row in rows:
        group = (row['world'], row['noise'], row['model'])
        for key,value in row['metrics'].items():
            groups[group+(key,)].append(value)
            writer.writerow([row['case_id'],*group,row['seed'],key,value])
    records = [dict(world=w,noise=n,model=m,metric=k,**stats(values))
               for (w,n,m,k),values in sorted(groups.items())]
    base = {(r['world'],r['noise'],r['metric']):r for r in records if r['model']=='local_cfr_plus'}
    table = ['# Per-dimension estimates', '',
             '|World|Noise|Model|Metric|n|Mean|Sample variance|Lower CVaR10|Δ mean vs local CFR+|',
             '|---|---|---|---|---:|---:|---:|---:|---:|']
    def fmt(x):
        return '—' if x is None else f'{x:.7g}'
    for r in records:
        ref = base.get((r['world'],r['noise'],r['metric']))
        r['delta_local_cfr_plus'] = (r['mean']-ref['mean'] if ref and r['n'] and
                                    ref['n']==r['n']==len(manifest['plan']['seeds']) else None)
        table.append('|'+'|'.join(str(x) if isinstance(x,str) else fmt(x) for x in r.values())+'|')
    atomic(folder/'metrics.csv',buf.getvalue())
    atomic(folder/'summary.json',encode(dict(completed=len(rows),statistics=records)))
    atomic(folder/'leaderboard.md','\n'.join(table)+'\n')
    from hashlib import sha256
    audit = ['# MEGUMI headless audit', '', 'Plan SHA256 '+manifest['digest'],
             f"Completed {len(rows)}/{manifest['count']} unique cases.",
             'Indexed case hashes in checkpoint.sqlite. One observation per seed.',
             'Sample variance uses n−1. Lower CVaR integrates fractional empirical mass.',
             'Player means omit observer/environment. Missing observations stay null.',
             'Local CFR+ uses sampled one-information-set continuations. No validated equilibrium certificate.',
             'Request tokens are provider-reported. Missing usage propagates to null.']
    for name in ['run_manifest.json','metrics.csv','summary.json','leaderboard.md']:
        audit.append(f"- {name} {sha256((folder/name).read_bytes()).hexdigest()}")
    atomic(folder/'audit_pack.md','\n'.join(audit)+'\n')

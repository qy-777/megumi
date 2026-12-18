"""Verify PITCH.md against the locked predictions and measured branches."""
import csv
from score import ROOT, engine, rho, sha, json, st

doc = (ROOT.parents[1] / 'PITCH.md').read_text(encoding='utf8')
folder = ROOT.parent / 'atomic'
assert sha(folder / 'lock.json') in doc
assert sha(folder / 'test.json') == (folder / 'test.sha256').read_text().strip()
cfg = json.loads((folder / 'lock.json').read_bytes())
pred = cfg['forecast']
rows = json.loads((folder / 'test.json').read_bytes())
assert len(rows) == 60 and len(pred) == 89
totals = {k: list(map(sum, zip(*(engine.actual(r['atoms'], k) for r in rows))))
          for k in [*pred, 'full', 'masked']}
for i in (3, 4, 0):
    value = rho([v[i] for v in pred.values()], [totals[k][i] for k in pred])
    assert f'ρ = {value:.3f}' in doc
    print(i, value)
cal = json.loads((folder/'cal.json').read_bytes())
atoms = [a for r in cal for a in r['atoms'].values()]
cost = sum(a['tokens']+3*a['out'] for a in atoms)*.30e-6
assert f"{len(cal)} 题标定共 {len(atoms)} 次单步原子调用（{sum(a['tokens'] for a in atoms):,} Token，按无缓存峰价约 ${cost:.3f}）" in doc
diag = list(csv.DictReader((ROOT/'conditional_scores.csv').open(encoding='utf8')))
assert f"离线 ρ = {rho([float(r['conditional']) for r in diag], [float(r['actual']) for r in diag]):.3f}" in doc
for k in [cfg['choice'], 'full', 'schema/stop/stop', 'masked']:
    ok, err, hold, tokens, calls = totals[k]
    saving = 100*(1-tokens/totals['full'][3])
    change = '0.0%' if saving == 0 else f'{-saving:+.1f}%'
    v = pred.get(k, cfg['rates'].get(k))
    assert (v is None) == (k == 'masked')
    pt, pc = ('—','—') if v is None else (f'{v[3]*len(rows):,.0f}', f'{v[4]:.2f}')
    line = f'| {ok} / {len(rows)} | {err} | {pt} / {tokens:,} | {pc} / {calls/len(rows):.2f} | {change} |'
    assert line.replace('-', '−') in doc.replace('**', ''), k
    print(k, line)
print('PASS')

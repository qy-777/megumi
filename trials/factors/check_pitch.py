"""Verify PITCH.md against the locked predictions and measured branches."""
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
          for k in [*pred, 'full']}
for i in (3, 4, 0):
    value = rho([v[i] for v in pred.values()], [totals[k][i] for k in pred])
    assert f'ρ = {value:.3f}' in doc
    print(i, value)
for k in [cfg['choice'], 'full', 'summary/stop/stop', 'schema/stop/stop',
          'top3/pull/pull', 'summary/pull/pull']:
    ok, err, hold, tokens, calls = totals[k]
    saving = 100*(1-tokens/totals['full'][3])
    change = '0.0%' if saving == 0 else f'{-saving:+.1f}%'
    line = f'| {ok} / {len(rows)} | {err} | {tokens:,} | {calls/len(rows):.2f} | {change} |'
    assert line.replace('-', '−') in doc.replace('**', ''), k
    print(k, line)
print('PASS')

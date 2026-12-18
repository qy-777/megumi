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
import io, sys, math
from collections import Counter
from pathlib import Path
rates=cfg['rates']
top=[r['atoms']['top3'] for r in cal]
prob=st.mean(x['need'] for x in top)
start=st.mean(x['tokens'] for x in top)
scale=(rates['full'][3]-rates['sufficient'][3])/st.mean(r['atoms']['full']['chars']-r['atoms']['sufficient']['chars'] for r in cal)
base=st.mean(r['atoms']['sufficient']['chars'] for r in cal)
fee=st.mean(rates['sufficient'][3]+scale*(x['chars']-base) for x in top if x['need'])
assert abs(start+prob*fee-pred[cfg['choice']][3])<1e-8
assert 1+prob==pred[cfg['choice']][4]
pairs={k:(v[3]*60,totals[k][3],v[4],totals[k][4]/60) for k,v in pred.items()}
buf=io.StringIO()
writer=csv.writer(buf,lineterminator='\n')
writer.writerow(['protocol','predicted_total_tokens','actual_total_tokens','predicted_mean_calls','actual_mean_calls','token_error_pct','calls_error_pct'])
for k,(a,b,c,d) in pairs.items():
    writer.writerow([k,a,b,c,d,100*(a/b-1),100*(c/d-1)])
svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="630" viewBox="0 0 1120 630" font-family="Microsoft YaHei, PingFang SC, sans-serif"><rect width="1120" height="630" rx="18" fill="#f6f8fb"/>']
def label(x,y,t,size=17,color='#41556b',anchor='middle',weight=400):
    svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{t}</text>')
errors=[]
for i,(title,color,low,high,ticks) in enumerate([('总 Token · 60 题','#00786f',0,440000,range(0,400001,100000)),('平均调用轮数 · 每题','#4855b5',.8,3.2,[1,1.5,2,2.5,3])]):
    x=89+550*i
    pts=[v[i*2:i*2+2] for v in pairs.values()]
    mae=st.mean(abs(a-b) for a,b in pts)
    mape=100*st.mean(abs(a/b-1) for a,b in pts)
    errors.append((mae,mape))
    label(x-52,45,title,23,'#122f45','start',700)
    label(x+416,45,f'MAPE  {mape:.2f}%',22,color,'end',700)
    def pos(v):return (v-low)*414/(high-low)
    svg.append(f'<rect x="{x}" y="98" width="414" height="414" fill="white"/>')
    label(x,83,'实测 ↑',16,anchor='start')
    label(x+414,83,'y = x  完全一致',16,anchor='end')
    for t in ticks:
        u=pos(t)
        svg.append(f'<path d="M{x+u} 98v414 M{x} {512-u}h414" stroke="#dce4ec" fill="none"/>')
        txt=f'{t//1000}k' if i==0 and t else str(t)
        label(x+u,538,txt)
        label(x-12,518-u,txt,anchor='end')
    svg.append(f'<path d="M{x} 512l414 -414" stroke="#53687a" stroke-width="2" stroke-dasharray="7 6"/>')
    for (a,b),count in Counter(pts).most_common():
        assert low<=a<=high and low<=b<=high
        svg.append(f'<circle cx="{x+pos(a):.3f}" cy="{512-pos(b):.3f}" r="{5*math.sqrt(count):.3f}" fill="{color}" fill-opacity=".72" stroke="white"><title>{a:.3f} / {b:.3f} × {count}</title></circle>')
    label(x+207,568,'事前预测 →',18)
label(560,607,'89 种协议  ·  圆面积表示重合协议数  ·  虚线上方为低估，下方为高估',17)
svg.append('</svg>')
section=f"""### 多跳问答 · 60 题盲测

36 题、{len(atoms)} 次原子调用（{sum(a['tokens'] for a in atoms):,} Token，约 ${cost:.3f}），不逐一运行 89 种组合，按分支概率加权后[事前锁定](trials/atomic/lock.json)。

1. `top3/stop/pull` 先给目录和三段原文，平均 {start:.2f} Token，{sum(x['need'] for x in top)}/36 题请求核验（{prob:.0%}）。
2. 核验才补四段，按材料长度估计每次追加 {fee:,.2f} Token，平均轮数 1 + {prob:.2f} = **{1+prob:.2f}**。
3. 60 × ({start:.2f} + {prob:.2f} × {fee:,.2f}) ≈ **108,066 Token**，实测 **97,786 Token、1.72 轮**。

![89 种协议的事前预测与实测](trials/atomic/cost_scatter.svg)

| 协议 | 预测 Token | 实测 Token | Token 误差 | 预测轮数 | 实测轮数 |
|---|---:|---:|---:|---:|---:|
"""
for k in ('pointer/stop/stop','pointer/stop/audit','top3/stop/pull','top3/pull/pull','top6/stop/full','summary/stop/stop','schema/stop/pull','schema/full/full'):
    a,b,c,d=pairs[k]
    section+=f'| `{k}` | {a:,.0f} | {b:,} | {100*(a/b-1):+.1f}% | {c:.2f} | {d:.2f} |\n'
section+=f"""
[全部 89 种协议 CSV](trials/atomic/cost_predictions.csv) · MAE / MAPE：总 Token **{errors[0][0]:,.0f} / {errors[0][1]:.2f}%**，平均轮数 **{errors[1][0]:.3f} / {errors[1][1]:.2f}%**。

**结构化交接**　附上游结论、理由和置信度，15 对、21 错。<br>
隐藏三项后，19 对、15 错，**多对 4 题、少错 6 题**。

"""
assert totals['schema/stop/stop'][:2]==[15,21] and totals['masked'][:2]==[19,15]
assert totals[cfg['choice']][3:]==[97786,103]
for name,data in [('cost_predictions.csv',buf.getvalue()),('cost_scatter.svg','\n'.join(svg)+'\n')]:
    path=folder/name
    if '--write' in sys.argv:path.write_bytes(data.encode())
    assert path.read_text(encoding='utf8')==data
if '--write' in sys.argv:
    new=doc[:doc.index('多跳问答 · 60 题盲测')-4].rstrip()+'\n\n'+section+doc[doc.index('## 3. 边界说明'):]
    (ROOT.parents[1]/'PITCH.md').write_bytes(new.encode())
else:assert '\n\n'+section in doc
print(errors,'PASS')

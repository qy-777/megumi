import React, { useMemo, useState } from 'react';
import { runSweep2D, setByDotPath, Sweep2DResult } from './core/sweeper';
import { ScenarioTemplate } from './core/template';
import { ORTHOGONAL_TEMPLATES } from './scenarios/orthogonal_suite';

const POLICY_COLORS: Record<string, string> = {
  W: '#64748b', // Slate (Withdraw)
  P: '#2563eb', // Blue (Probe)
  D: '#dc2626', // Red (Direct)
  S: '#0891b2', // Cyan (Strict / Spread)
  L: '#d97706', // Amber (Lenient)
  B: '#7c3aed', // Violet (Base push)
  I: '#059669', // Emerald (In proof)
  O: '#ea580c', // Orange (Out structured)
  N: '#e11d48', // Rose (Naive)
  R: '#0d9488', // Teal (Robust)
  F: '#2563eb', // Blue (Focus)
  C: '#16a34a', // Green (Cautious)
  '.': '#cbd5e1', // Light slate (Critical Band)
};

function buildAxisValues(min: number, max: number, step: number, preset?: number[]): number[] {
  if (preset && preset.length > 0) return preset;
  const vals: number[] = [];
  for (let v = min; v <= max + 1e-9; v += step) {
    vals.push(Number(v.toFixed(4)));
  }
  return vals;
}

export default function App() {
  const [selectedId, setSelectedId] = useState<string>(ORTHOGONAL_TEMPLATES[0].id);
  const template: ScenarioTemplate = useMemo(
    () => ORTHOGONAL_TEMPLATES.find((t) => t.id === selectedId) ?? ORTHOGONAL_TEMPLATES[0],
    [selectedId]
  );

  const [knobValues, setKnobValues] = useState<Record<string, number>>(() => {
    const init: Record<string, number> = {};
    for (const k of ORTHOGONAL_TEMPLATES[0].knobs) init[k.path] = k.defaultValue;
    return init;
  });
  const [xPath, setXPath] = useState<string>(ORTHOGONAL_TEMPLATES[0].defaultAxes.xPath);
  const [yPath, setYPath] = useState<string>(ORTHOGONAL_TEMPLATES[0].defaultAxes.yPath);
  const [mcRuns, setMcRuns] = useState<number>(200);
  const [zThreshold, setZThreshold] = useState<number>(1.96);
  const [hoveredCell, setHoveredCell] = useState<{ yIdx: number; xIdx: number } | null>(null);

  const handleTemplateChange = (newId: string) => {
    const next = ORTHOGONAL_TEMPLATES.find((t) => t.id === newId)!;
    setSelectedId(newId);
    const init: Record<string, number> = {};
    for (const k of next.knobs) init[k.path] = k.defaultValue;
    setKnobValues(init);
    setXPath(next.defaultAxes.xPath);
    setYPath(next.defaultAxes.yPath);
    setHoveredCell(null);
  };

  const sweepResult: Sweep2DResult = useMemo(() => {
    const scenario = template.buildScenario();
    for (const [p, v] of Object.entries(knobValues)) {
      if (p !== xPath && p !== yPath) {
        setByDotPath(scenario, p, v);
      }
    }
    const xKnob = template.knobs.find((k) => k.path === xPath) ?? template.knobs[0];
    const yKnob = template.knobs.find((k) => k.path === yPath) ?? template.knobs[1] ?? template.knobs[0];
    return runSweep2D(
      scenario,
      {
        path: xKnob.path,
        label: xKnob.label,
        values: buildAxisValues(xKnob.min, xKnob.max, xKnob.step, xKnob.sweepValues),
      },
      {
        path: yKnob.path,
        label: yKnob.label,
        values: buildAxisValues(yKnob.min, yKnob.max, yKnob.step, yKnob.sweepValues),
      },
      { monteCarloRuns: mcRuns, baseSeed: 2026, zThreshold, criticalSymbol: '.' }
    );
  }, [template, knobValues, xPath, yPath, mcRuns, zThreshold]);

  const activeCell =
    hoveredCell &&
    sweepResult.grid[hoveredCell.yIdx] &&
    sweepResult.grid[hoveredCell.yIdx][hoveredCell.xIdx]
      ? sweepResult.grid[hoveredCell.yIdx][hoveredCell.xIdx]
      : null;

  return (
    <div style={{ fontFamily: 'system-ui, -apple-system, sans-serif', background: '#f8fafc', minHeight: '100vh', color: '#0f172a', padding: '20px 24px' }}>
      <header style={{ maxWidth: 1280, margin: '0 auto 20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
        <div>
          <h1 style={{ margin: 0, fontSize: 22, fontWeight: 700 }}>含噪序贯筛选与多主体博弈实验室（统一底座）</h1>
          <div style={{ fontSize: 13, color: '#475569', marginTop: 4 }}>
            能量场 Softmax 三段核 · 分渠道穿透 · 信息集白名单 · 标准误临界带（SE）
          </div>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          {ORTHOGONAL_TEMPLATES.map((t) => (
            <button
              key={t.id}
              onClick={() => handleTemplateChange(t.id)}
              style={{
                padding: '6px 12px',
                borderRadius: 6,
                border: '1px solid #cbd5e1',
                background: t.id === selectedId ? '#0f172a' : '#ffffff',
                color: t.id === selectedId ? '#ffffff' : '#334155',
                fontSize: 12,
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              {t.id.split('_')[0]}
            </button>
          ))}
        </div>
      </header>

      <main style={{ maxWidth: 1280, margin: '0 auto', display: 'grid', gridTemplateColumns: '320px 1fr', gap: 20, alignItems: 'start' }}>
        {/* Left Panel: Only the freedom exposed by the active template */}
        <aside style={{ background: '#ffffff', borderRadius: 10, padding: 16, border: '1px solid #e2e8f0' }}>
          <h2 style={{ margin: '0 0 12px', fontSize: 15, fontWeight: 700 }}>模板开放旋钮与扫描轴</h2>

          <div style={{ marginBottom: 14 }}>
            <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#475569', marginBottom: 4 }}>X 轴扫描变量</label>
            <select value={xPath} onChange={(e) => setXPath(e.target.value)} style={{ width: '100%', padding: '6px 8px', borderRadius: 6, border: '1px solid #cbd5e1', fontSize: 13 }}>
              {template.knobs.map((k) => (
                <option key={k.path} value={k.path}>{k.label}</option>
              ))}
            </select>
          </div>

          <div style={{ marginBottom: 16 }}>
            <label style={{ display: 'block', fontSize: 12, fontWeight: 600, color: '#475569', marginBottom: 4 }}>Y 轴扫描变量</label>
            <select value={yPath} onChange={(e) => setYPath(e.target.value)} style={{ width: '100%', padding: '6px 8px', borderRadius: 6, border: '1px solid #cbd5e1', fontSize: 13 }}>
              {template.knobs.map((k) => (
                <option key={k.path} value={k.path}>{k.label}</option>
              ))}
            </select>
          </div>

          <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 12, marginBottom: 16 }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: '#475569', marginBottom: 8 }}>非扫描旋钮（实时覆写）</div>
            {template.knobs.filter((k) => k.path !== xPath && k.path !== yPath).length === 0 ? (
              <div style={{ fontSize: 12, color: '#94a3b8' }}>当前模板的全部旋钮均已绑定至 X/Y 扫描轴。</div>
            ) : (
              template.knobs
                .filter((k) => k.path !== xPath && k.path !== yPath)
                .map((k) => (
                  <div key={k.path} style={{ marginBottom: 12 }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 4 }}>
                      <span>{k.label}</span>
                      <strong>{knobValues[k.path] ?? k.defaultValue}</strong>
                    </div>
                    <input
                      type="range"
                      min={k.min}
                      max={k.max}
                      step={k.step}
                      value={knobValues[k.path] ?? k.defaultValue}
                      onChange={(e) => setKnobValues((prev) => ({ ...prev, [k.path]: Number(e.target.value) }))}
                      style={{ width: '100%' }}
                    />
                  </div>
                ))
            )}
          </div>

          <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 12 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 4 }}>
              <span>蒙特卡洛次数 / 格点</span>
              <strong>{mcRuns}</strong>
            </div>
            <input type="range" min={50} max={400} step={50} value={mcRuns} onChange={(e) => setMcRuns(Number(e.target.value))} style={{ width: '100%', marginBottom: 10 }} />

            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 4 }}>
              <span>临界带 z 阈值 (SE)</span>
              <strong>{zThreshold.toFixed(2)}</strong>
            </div>
            <input type="range" min={0} max={3} step={0.1} value={zThreshold} onChange={(e) => setZThreshold(Number(e.target.value))} style={{ width: '100%' }} />
          </div>
        </aside>

        {/* Right Panel: Scope Card + 2D Phase Diagram + Hover Inspector */}
        <section style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div style={{ background: '#ffffff', borderRadius: 10, padding: 16, border: '1px solid #e2e8f0' }}>
            <div style={{ fontSize: 16, fontWeight: 700, marginBottom: 6 }}>{template.name}</div>
            <div style={{ fontSize: 13, color: '#334155', marginBottom: 10 }}>
              <strong>适用范围（结论边界）：</strong>{template.applicableScope}
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12, fontSize: 12, background: '#f8fafc', padding: 10, borderRadius: 8 }}>
              <div>
                <strong>数值假设说明：</strong>
                <ul style={{ margin: '4px 0 0', paddingLeft: 16, color: '#475569' }}>
                  {template.assumptions.map((a, idx) => (
                    <li key={idx}><code>{a.parameter}</code>（{a.valueSummary}）：{a.realityMeaning}</li>
                  ))}
                </ul>
              </div>
              <div>
                <strong>反驳直觉与盲区：</strong>
                <div style={{ color: '#475569', marginTop: 4 }}>
                  <div>• 常见误归因：{template.meta.refutedAttribution.wrongAttribution}</div>
                  <div>• 盲区提示：{template.meta.blindSpots.join('；')}</div>
                </div>
              </div>
            </div>
          </div>

          <div style={{ background: '#ffffff', borderRadius: 10, padding: 16, border: '1px solid #e2e8f0' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12, flexWrap: 'wrap', gap: 8 }}>
              <div style={{ fontSize: 15, fontWeight: 700 }}>2D 策略相变图（耗时 {sweepResult.elapsedMs.toFixed(0)} ms）</div>
              <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', fontSize: 12 }}>
                {sweepResult.policyPool.map((p) => (
                  <span key={p.id} style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                    <span style={{ width: 12, height: 12, borderRadius: 3, background: POLICY_COLORS[p.shortCode] ?? '#334155', display: 'inline-block' }} />
                    {p.name}
                  </span>
                ))}
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                  <span style={{ width: 12, height: 12, borderRadius: 3, background: POLICY_COLORS['.'], display: 'inline-block' }} />
                  临界带 (.)
                </span>
              </div>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <table style={{ borderCollapse: 'collapse', width: '100%', textAlign: 'center', fontSize: 12 }}>
                <tbody>
                  {[...sweepResult.yAxis.values].reverse().map((yVal, revIdx) => {
                    const yIdx = sweepResult.yAxis.values.length - 1 - revIdx;
                    return (
                      <tr key={yIdx}>
                        <td style={{ padding: '6px 8px', fontWeight: 600, color: '#475569', textAlign: 'right', whiteSpace: 'nowrap' }}>
                          {yVal}
                        </td>
                        {sweepResult.grid[yIdx].map((cell, xIdx) => {
                          const bg = POLICY_COLORS[cell.dominantShortCode] ?? '#94a3b8';
                          const isHovered = hoveredCell?.yIdx === yIdx && hoveredCell?.xIdx === xIdx;
                          return (
                            <td
                              key={xIdx}
                              onMouseEnter={() => setHoveredCell({ yIdx, xIdx })}
                              style={{
                                padding: '10px 6px',
                                background: bg,
                                color: cell.isCriticalBand ? '#334155' : '#ffffff',
                                fontWeight: 700,
                                border: isHovered ? '2px solid #0f172a' : '1px solid #ffffff',
                                cursor: 'pointer',
                              }}
                            >
                              {cell.dominantShortCode}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                  <tr>
                    <td style={{ padding: '6px 8px', fontSize: 11, color: '#64748b', textAlign: 'right' }}>Y \ X</td>
                    {sweepResult.xAxis.values.map((xVal, xIdx) => (
                      <td key={xIdx} style={{ padding: '6px 4px', fontWeight: 600, color: '#475569' }}>
                        {xVal}
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>

            {activeCell && (
              <div style={{ marginTop: 14, padding: 12, background: '#f8fafc', borderRadius: 8, fontSize: 12 }}>
                <div style={{ fontWeight: 700, marginBottom: 6 }}>
                  格点详情：X = {activeCell.x}，Y = {activeCell.y}（判定：{activeCell.isCriticalBand ? '统计临界带 (.)' : activeCell.dominantPolicyId}）
                </div>
                <div style={{ display: 'flex', gap: 16, flexWrap: 'wrap' }}>
                  {Object.values(activeCell.metrics).map((m) => (
                    <div key={m.policyId} style={{ background: '#ffffff', padding: '6px 10px', borderRadius: 6, border: '1px solid #e2e8f0' }}>
                      <strong>[{m.shortCode}] {m.policyId}</strong>：
                      均值 {m.meanScore.toFixed(2)} ± {m.seScore.toFixed(2)} ｜ 胜率 {(m.winRate * 100).toFixed(1)}% ｜ 翻车率 {(m.ruinRate * 100).toFixed(1)}%
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </section>
      </main>
    </div>
  );
}

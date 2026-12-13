import React, { useMemo, useState } from 'react';
import {
  Radar,
  Sliders,
  Settings2,
  Download,
  Upload,
  ShieldAlert,
  TrendingUp,
  Target,
  CheckCircle2,
  AlertTriangle,
} from 'lucide-react';
import { BUILTIN_TEMPLATES } from './engine/presets';
import {
  materializeStructureWithKnobs,
  scoreMetricsUnderObjective,
  simulateScenarioPolicies,
  simulateSymmetricBilateralMatrix,
} from './engine/mathCore';
import {
  project2DGridUnderObjective,
  runRaw1DSweep,
  runRaw2DSweep,
} from './engine/phaseSweep';
import { ObjectiveConfig, ScenarioTemplate } from './engine/types';
import {
  PhaseRadar2DChart,
  Sensitivity1DChart,
} from './components/ScientificCharts';
import { AdvancedStudioModal } from './components/AdvancedStudioModal';

export function App() {
  const [templates, setTemplates] = useState<ScenarioTemplate[]>(() =>
    BUILTIN_TEMPLATES.map((fn) => fn())
  );
  const [activeIdx, setActiveIdx] = useState<number>(0);
  const activeTpl = templates[activeIdx] || templates[0];

  const [objective, setObjective] = useState<ObjectiveConfig>(
    () => structuredClone(activeTpl.objectiveDefaults)
  );
  const [sweepX, setSweepX] = useState<string>(activeTpl.exposedKnobs.defaultSweepX);
  const [sweepY, setSweepY] = useState<string>(activeTpl.exposedKnobs.defaultSweepY);
  const [studioOpen, setStudioOpen] = useState<boolean>(false);
  const [showBimatrix, setShowBimatrix] = useState<boolean>(false);

  const selectTemplate = (idx: number) => {
    const t = templates[idx];
    setActiveIdx(idx);
    setObjective(structuredClone(t.objectiveDefaults));
    setSweepX(t.exposedKnobs.defaultSweepX);
    setSweepY(t.exposedKnobs.defaultSweepY);
  };

  const updateActiveTemplate = (mutator: (draft: ScenarioTemplate) => void) => {
    setTemplates((prev) => {
      const next = [...prev];
      const copy = structuredClone(next[activeIdx]);
      mutator(copy);
      next[activeIdx] = copy;
      return next;
    });
  };

  // 1. Run current point simulation (independent of Objective Mode \lambda, \alpha!)
  const { currentStruct, currentRawMetrics } = useMemo(() => {
    const s = materializeStructureWithKnobs(activeTpl);
    const metrics = simulateScenarioPolicies(s, activeTpl.policyPool, 5000, 20261213);
    return { currentStruct: s, currentRawMetrics: metrics };
  }, [activeTpl]);

  // 2. Run Raw 1D & 2D sweeps (cached until knobs or structure change; Objective Mode switch does NOT re-run MC!)
  const raw1D = useMemo(() => {
    return runRaw1DSweep(activeTpl, sweepX, 15, 1800);
  }, [activeTpl, sweepX]);

  const raw2D = useMemo(() => {
    return runRaw2DSweep(activeTpl, sweepX, sweepY, 13, 1100);
  }, [activeTpl, sweepX, sweepY]);

  // 3. Instant 0-ms Projection under Active Objective Mode (\lambda, \alpha)
  const projected2D = useMemo(() => {
    return project2DGridUnderObjective(raw2D, objective);
  }, [raw2D, objective]);

  const bimatrix = useMemo(() => {
    if (!showBimatrix) return null;
    return simulateSymmetricBilateralMatrix(currentStruct, activeTpl.policyPool, 1500);
  }, [showBimatrix, currentStruct, activeTpl.policyPool]);

  const rankedCurrent = useMemo(() => {
    return currentRawMetrics
      .map((m) => {
        const { feasible, score } = scoreMetricsUnderObjective(m, objective);
        return { ...m, feasibleUnderAlpha: feasible, scoreUnderObjective: score };
      })
      .sort((a, b) => (b.scoreUnderObjective ?? -1e9) - (a.scoreUnderObjective ?? -1e9));
  }, [currentRawMetrics, objective]);

  const winner = rankedCurrent[0];
  const isDeadZoneNow = !winner || winner.policyId === '__honest_stop';

  // Export / Import JSON Template
  const handleExportJson = () => {
    const blob = new Blob([JSON.stringify(activeTpl, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${activeTpl.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportJson = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      try {
        const parsed = JSON.parse(String(ev.target?.result)) as ScenarioTemplate;
        if (parsed && parsed.templateStructure && parsed.exposedKnobs) {
          setTemplates((prev) => [...prev, parsed]);
          setActiveIdx(templates.length);
          setObjective(structuredClone(parsed.objectiveDefaults));
          setSweepX(parsed.exposedKnobs.defaultSweepX);
          setSweepY(parsed.exposedKnobs.defaultSweepY);
        }
      } catch {
        alert('导入失败：JSON 模板不符合 CostNoiseScreeningScenarioTemplate 规范');
      }
    };
    reader.readAsText(file);
  };

  const currentXKnobVal =
    activeTpl.exposedKnobs.knobs.find((k) => k.key === sweepX)?.value ?? 0;

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* ================= TOP HEADER & SCENARIO TEMPLATE BAR ================= */}
      <header className="border-b border-slate-800/90 bg-slate-900/80 backdrop-blur sticky top-0 z-30">
        <div className="max-w-[1540px] mx-auto px-4 py-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-lg bg-indigo-600/20 border border-indigo-500/40 flex items-center justify-center text-indigo-400">
                <Radar className="w-4 h-4" />
              </div>
              <div>
                <h1 className="text-sm sm:text-base font-bold tracking-tight text-white">
                  成本-噪声序贯筛选相变雷达{' '}
                  <span className="text-xs font-mono font-normal text-indigo-400 ml-1">
                    U_win = 100 无量纲锚定 · (T≥1, N≥1)
                  </span>
                </h1>
                <p className="text-[11px] text-slate-400">{activeTpl.subtitle}</p>
              </div>
            </div>

            {/* Right Utility Buttons: Advanced Studio Modal Trigger + JSON Import/Export */}
            <div className="flex items-center gap-2">
              <button
                onClick={() => setStudioOpen(true)}
                className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs font-semibold text-white flex items-center gap-1.5 shadow shadow-indigo-600/30 transition"
              >
                <Settings2 className="w-3.5 h-3.5" /> 高级模式 / 深度编辑模板 & 策略工厂
              </button>
              <button
                onClick={handleExportJson}
                className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1"
                title="导出当前模板与自定义策略 JSON"
              >
                <Download className="w-3.5 h-3.5" /> 导出
              </button>
              <label className="px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 flex items-center gap-1 cursor-pointer">
                <Upload className="w-3.5 h-3.5" /> 导入
                <input type="file" accept=".json" onChange={handleImportJson} className="hidden" />
              </label>
            </div>
          </div>

          {/* Scenario Template Pills */}
          <div className="flex flex-wrap gap-1.5 pt-0.5">
            {templates.map((tpl, idx) => {
              const active = idx === activeIdx;
              return (
                <button
                  key={tpl.id}
                  onClick={() => selectTemplate(idx)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition flex items-center gap-2 border ${
                    active
                      ? 'bg-slate-800 border-indigo-400 text-white shadow-sm'
                      : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:text-slate-200 hover:bg-slate-900'
                  }`}
                >
                  <span className="px-1.5 py-0.2 rounded bg-indigo-500/15 text-indigo-300 font-mono text-[10px]">
                    {tpl.badge}
                  </span>
                  <span>{tpl.name}</span>
                </button>
              );
            })}
          </div>
        </div>
      </header>

      {/* ================= MAIN FRONTSTAGE: LIGHTWEIGHT EXPLORATION ================= */}
      <main className="max-w-[1540px] w-full mx-auto px-4 py-4 grid grid-cols-1 lg:grid-cols-12 gap-4 flex-1">
        {/* LEFT MINIMALIST CONTROL SIDEBAR (Only exposed_knobs + Objective Switcher + Strategy Checkboxes) */}
        <aside className="lg:col-span-4 xl:col-span-3 space-y-4">
          {/* 1. Objective Mode Switcher (\lambda & \alpha) */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 space-y-3">
            <div className="text-xs font-semibold text-slate-200 flex items-center gap-1.5">
              <Target className="w-3.5 h-3.5 text-indigo-400" />
              胜出判据切换器 (零重算即时相变)
            </div>

            <div className="grid grid-cols-3 gap-1 bg-slate-950 p-1 rounded-lg border border-slate-800 text-[11px]">
              <button
                onClick={() => setObjective((o) => ({ ...o, mode: 'ev', lambda: 1.0 }))}
                className={`py-1.5 px-1 rounded-md font-medium transition flex flex-col items-center ${
                  objective.mode === 'ev'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <span>期望最大</span>
                <span className="text-[9px] font-mono opacity-80">EV (λ=1)</span>
              </button>
              <button
                onClick={() => setObjective((o) => ({ ...o, mode: 'win_rate', lambda: 0.0 }))}
                className={`py-1.5 px-1 rounded-md font-medium transition flex flex-col items-center ${
                  objective.mode === 'win_rate'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <span>成功率最大</span>
                <span className="text-[9px] font-mono opacity-80">Win (λ=0)</span>
              </button>
              <button
                onClick={() => setObjective((o) => ({ ...o, mode: 'safety' }))}
                className={`py-1.5 px-1 rounded-md font-medium transition flex flex-col items-center ${
                  objective.mode === 'safety'
                    ? 'bg-emerald-600 text-white'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <span>保底风控</span>
                <span className="text-[9px] font-mono opacity-80">Ruin ≤ α</span>
              </button>
            </div>

            {objective.mode === 'safety' && (
              <div className="pt-1 space-y-2 text-xs bg-slate-950/60 p-2.5 rounded-lg border border-emerald-500/30">
                <div className="flex justify-between text-[11px]">
                  <span className="text-emerald-300">最大允许翻车率红线 α:</span>
                  <span className="font-mono font-bold text-emerald-400">
                    {(objective.alphaRuinLimit * 100).toFixed(0)}%
                  </span>
                </div>
                <input
                  type="range"
                  min={0.02}
                  max={0.50}
                  step={0.02}
                  value={objective.alphaRuinLimit}
                  onChange={(e) =>
                    setObjective((o) => ({
                      ...o,
                      alphaRuinLimit: parseFloat(e.target.value),
                    }))
                  }
                  className="w-full accent-emerald-500"
                />
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>过筛后择优指标:</span>
                  <select
                    value={objective.safetySecondary}
                    onChange={(e) =>
                      setObjective((o) => ({
                        ...o,
                        safetySecondary: e.target.value as 'ev' | 'win_rate',
                      }))
                    }
                    className="bg-slate-900 border border-slate-700 rounded px-1.5 py-0.5 text-slate-200"
                  >
                    <option value="ev">按期望净值 EV (λ=1)</option>
                    <option value="win_rate">按成功率 Win Rate (λ=0)</option>
                  </select>
                </div>
              </div>
            )}
          </div>

          {/* 2. Exposed Knobs Sliders (3~5 Core Intuitive Scalars) */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 space-y-3.5">
            <div className="text-xs font-semibold text-slate-200 flex items-center gap-1.5">
              <Sliders className="w-3.5 h-3.5 text-indigo-400" />
              核心环境与成本旋钮
            </div>

            {activeTpl.exposedKnobs.knobs.map((knob, kIdx) => (
              <div key={knob.key} className="space-y-1">
                <div className="flex items-center justify-between text-xs">
                  <span className="text-slate-300">{knob.label}</span>
                  <span className="font-mono font-semibold text-indigo-300">
                    {knob.step < 1 ? knob.value.toFixed(2) : knob.value.toFixed(0)}
                    {knob.unit || ''}
                  </span>
                </div>
                <input
                  type="range"
                  min={knob.min}
                  max={knob.max}
                  step={knob.step}
                  value={knob.value}
                  onChange={(e) => {
                    const v = parseFloat(e.target.value);
                    updateActiveTemplate((d) => {
                      d.exposedKnobs.knobs[kIdx].value = v;
                    });
                  }}
                  className="w-full accent-indigo-500"
                />
              </div>
            ))}
          </div>

          {/* 3. Participating Strategy Templates Toggle Pool */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 space-y-2.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-200">
                参与领地竞争的策略模板
              </span>
              <button
                onClick={() => setStudioOpen(true)}
                className="text-[11px] text-indigo-400 hover:text-indigo-300"
              >
                + 编写新策略
              </button>
            </div>

            <div className="space-y-1.5 text-xs">
              {activeTpl.policyPool.map((pol, pIdx) => (
                <label
                  key={pol.id}
                  className="flex items-center justify-between p-2 rounded-lg bg-slate-950/60 border border-slate-800/80 cursor-pointer hover:border-slate-700"
                >
                  <div className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={pol.enabled}
                      onChange={(e) =>
                        updateActiveTemplate((d) => {
                          d.policyPool[pIdx].enabled = e.target.checked;
                        })
                      }
                      className="accent-indigo-500"
                    />
                    <span
                      className="w-2.5 h-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: pol.color }}
                    />
                    <span className="text-slate-200">{pol.name}</span>
                  </div>
                </label>
              ))}
              <div className="flex items-center gap-2 p-2 rounded-lg bg-slate-950/30 border border-slate-800/40 text-slate-400 text-[11px]">
                <span className="w-2.5 h-2.5 rounded-full bg-slate-600 shrink-0" />
                <span>不入局 / 直接放弃 (STOP 诚实死区基准，常驻开启)</span>
              </div>
            </div>
          </div>
        </aside>

        {/* RIGHT MAIN VISUALIZATION AREA */}
        <section className="lg:col-span-8 xl:col-span-9 space-y-4">
          {/* TOP DYNAMIC PLAIN-LANGUAGE RED-LINE DECISION CARD */}
          <div
            className={`rounded-xl p-4 border space-y-3 ${
              isDeadZoneNow
                ? 'bg-slate-900/90 border-slate-600/60'
                : 'bg-gradient-to-r from-slate-900 via-slate-900 to-indigo-950/50 border-indigo-500/40'
            }`}
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  {isDeadZoneNow ? (
                    <AlertTriangle className="w-4 h-4 text-amber-400" />
                  ) : (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                  )}
                  <span className="text-xs uppercase tracking-wider font-semibold text-slate-400">
                    当前参数点决策裁决 ({objective.mode === 'ev' ? '大数期望模式 λ=1' : objective.mode === 'win_rate' ? '预算内成功率模式 λ=0' : `保底风控模式 Ruin ≤ ${(objective.alphaRuinLimit * 100).toFixed(0)}%`})
                  </span>
                </div>
                <h2 className="text-base sm:text-lg font-bold text-white flex items-center gap-2">
                  <span>最优胜出策略：</span>
                  <span
                    className="px-2.5 py-0.5 rounded-md text-sm"
                    style={{
                      backgroundColor: `${winner?.color || '#475569'}25`,
                      color: isDeadZoneNow ? '#cbd5e1' : winner?.color,
                      border: `1px solid ${winner?.color || '#475569'}60`,
                    }}
                  >
                    {winner?.policyName}
                  </span>
                </h2>
                <p className="text-xs text-slate-300 leading-relaxed">
                  {isDeadZoneNow
                    ? `触发【零套利必亏死区】红线：在当前低先验或高底噪/严苛风控下，所有主动试探或重注策略均亏损（或超出翻车红线），唯一理性的选择是直接放弃不入局 (STOP, 锁定净损 0)。`
                    : `在总预算 B_max=${currentStruct.budgetMax}、底噪 ε_base=${currentStruct.epsBase.toFixed(2)} 下，该策略实现期望净值 EV = ${winner.evLambda1 >= 0 ? '+' : ''}${winner.evLambda1.toFixed(1)}，目标锁定成功率 ${(winner.winRate * 100).toFixed(1)}%，平均消耗成本 ${winner.expectedCost.toFixed(1)}，翻车率 ${(winner.ruinRate * 100).toFixed(1)}%。`}
                </p>
              </div>

              {/* Compact Metrics Leaderboard Pills */}
              <div className="flex flex-wrap gap-2">
                {rankedCurrent.map((m) => (
                  <div
                    key={m.policyId}
                    className={`px-3 py-2 rounded-lg border text-xs ${
                      !m.feasibleUnderAlpha
                        ? 'bg-rose-950/20 border-rose-900/40 opacity-60'
                        : m.policyId === winner?.policyId
                        ? 'bg-slate-950/90 border-indigo-500/60'
                        : 'bg-slate-950/50 border-slate-800'
                    }`}
                  >
                    <div className="flex items-center gap-1.5 font-medium text-slate-200">
                      <span
                        className="w-2 h-2 rounded-full"
                        style={{ backgroundColor: m.color }}
                      />
                      <span>{m.shortLabel}</span>
                    </div>
                    <div className="mt-1 font-mono text-[11px] space-x-2">
                      <span className={m.evLambda1 >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                        EV:{m.evLambda1 >= 0 ? '+' : ''}
                        {m.evLambda1.toFixed(1)}
                      </span>
                      <span className="text-sky-300">
                        胜:{(m.winRate * 100).toFixed(0)}%
                      </span>
                      <span className="text-amber-300">
                        翻:{(m.ruinRate * 100).toFixed(0)}%
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {/* SIDE-BY-SIDE 1D SENSITIVITY CURVE & 2D PHASE DIAGRAM */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
            {/* 1D Sensitivity Curve Card */}
            <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200 flex items-center gap-1.5">
                  <TrendingUp className="w-3.5 h-3.5 text-sky-400" />
                  1D 参数敏感性相变曲线
                </h3>
                <div className="flex items-center gap-1.5 text-xs">
                  <span className="text-slate-400 text-[11px]">扫描轴 X:</span>
                  <select
                    value={sweepX}
                    onChange={(e) => setSweepX(e.target.value)}
                    className="bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 text-xs"
                  >
                    {activeTpl.exposedKnobs.knobs.map((k) => (
                      <option key={k.key} value={k.key}>
                        {k.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <Sensitivity1DChart
                knobLabel={raw1D.knob.label}
                currentKnobVal={currentXKnobVal}
                points={raw1D.points}
                objective={objective}
              />
            </div>

            {/* 2D Strategy Dominance Phase Diagram Card */}
            <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200 flex items-center gap-1.5">
                  <ShieldAlert className="w-3.5 h-3.5 text-indigo-400" />
                  2D 策略领地相图 (灰色=必亏死区 STOP)
                </h3>
                <div className="flex items-center gap-1.5 text-xs">
                  <span className="text-slate-400 text-[11px]">纵轴 Y:</span>
                  <select
                    value={sweepY}
                    onChange={(e) => setSweepY(e.target.value)}
                    className="bg-slate-950 border border-slate-800 rounded px-2 py-1 text-slate-200 text-xs"
                  >
                    {activeTpl.exposedKnobs.knobs.map((k) => (
                      <option key={k.key} value={k.key}>
                        {k.label}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <PhaseRadar2DChart diagram={projected2D} />
            </div>
          </div>

          {/* SYMMETRIC BILATERAL FIXED-POLICY MATCHUP BIMATRIX (Guardrail 5) */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-200">
                  对称双边固定策略互打矩阵 (Peer-A π_A × Peer-B π_B → 静态评估映射，非 PBE 演化)
                </h3>
                <p className="text-[11px] text-slate-400">
                  检验两个对等实体各自绑定策略池中的固定策略函数双向交互时，双方各自的期望净收益 (EV_A, EV_B)
                </p>
              </div>
              <button
                onClick={() => setShowBimatrix((v) => !v)}
                className="px-3 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-indigo-300 border border-indigo-500/30 transition"
              >
                {showBimatrix ? '收起双边互打矩阵' : '计算展开双边互打矩阵'}
              </button>
            </div>

            {showBimatrix && bimatrix && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs border-collapse bg-slate-950/60 rounded-lg">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400">
                      <th className="p-2 text-left">实体 A 策略 \ 实体 B 策略</th>
                      {activeTpl.policyPool
                        .filter((p) => p.enabled)
                        .map((p) => (
                          <th key={p.id} className="p-2 text-center">
                            <span style={{ color: p.color }}>{p.shortLabel}</span>
                          </th>
                        ))}
                    </tr>
                  </thead>
                  <tbody>
                    {activeTpl.policyPool
                      .filter((p) => p.enabled)
                      .map((rowPol, rIdx) => (
                        <tr key={rowPol.id} className="border-b border-slate-800/50">
                          <td className="p-2 font-medium" style={{ color: rowPol.color }}>
                            {rowPol.shortLabel}
                          </td>
                          {(bimatrix[rIdx] || []).map((cell, cIdx) => (
                            <td key={cIdx} className="p-2 text-center font-mono text-[11px]">
                              <span className={cell.evA >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                                {cell.evA >= 0 ? '+' : ''}
                                {cell.evA.toFixed(1)}
                              </span>
                              <span className="text-slate-600 mx-1">/</span>
                              <span className={cell.evB >= 0 ? 'text-sky-300' : 'text-rose-400'}>
                                {cell.evB >= 0 ? '+' : ''}
                                {cell.evB.toFixed(1)}
                              </span>
                            </td>
                          ))}
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </section>
      </main>

      {/* ================= BACKSTAGE MODAL: ADVANCED STUDIO & POLICY STUDIO ================= */}
      {studioOpen && (
        <AdvancedStudioModal
          template={activeTpl}
          onApply={(updated) => {
            setTemplates((prev) => {
              const next = [...prev];
              next[activeIdx] = updated;
              return next;
            });
          }}
          onSaveAsNew={(newTpl) => {
            setTemplates((prev) => [...prev, newTpl]);
            setActiveIdx(templates.length);
          }}
          onClose={() => setStudioOpen(false)}
        />
      )}
    </div>
  );
}

export default App;

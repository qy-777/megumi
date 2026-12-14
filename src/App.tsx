import React, { useMemo, useRef, useState } from 'react';
import { DualSolverResult, runDualConstrainedSolver } from './core/solver';
import { evaluateCell, runSweep2D, setByDotPath, Sweep2DResult } from './core/sweeper';
import { ScenarioTemplate } from './core/template';
import {
  createBlankTemplateJSON,
  hydrateJSONToTemplate,
  SerializableTemplateJSON,
  templateToEditableJSON,
} from './core/templateSerialization';
import { MEGUMI_FLAGSHIP_TEMPLATE } from './scenarios/megumi_flagship';
import { MEGUMI_RARE_TRAIT_TEMPLATE } from './scenarios/megumi_rare_trait';
import { V2_TEMPLATES } from './scenarios/v2_orthogonal_suite';
import { MegumiInsightsPanel } from './components/MegumiInsightsPanel';

const ALL_BUILTIN_TEMPLATES: ScenarioTemplate[] = [
  MEGUMI_FLAGSHIP_TEMPLATE,
  MEGUMI_RARE_TRAIT_TEMPLATE,
  ...V2_TEMPLATES,
];

const POLICY_COLORS: Record<string, string> = {
  W: '#64748b', // Slate (Withdraw)
  P: '#2563eb', // Blue (Probe)
  D: '#dc2626', // Red (Direct)
  S: '#0891b2', // Cyan (Strict / Spread)
  L: '#d97706', // Amber (Lenient / Sincere)
  G: '#db2777', // Pink (Grand Confess)
  T: '#9333ea', // Purple (Self-Improve)
  E: '#f97316', // Orange (Early Rush)
  B: '#7c3aed', // Violet (Base push)
  I: '#059669', // Emerald (In proof)
  O: '#ea580c', // Orange (Out structured)
  N: '#e11d48', // Rose (Naive)
  R: '#0d9488', // Teal (Robust)
  F: '#2563eb', // Blue (Focus)
  C: '#16a34a', // Green (Cautious)
  '.': '#e2e8f0', // Light slate (Critical Band)
};

function buildAxisValues(min: number, max: number, step: number, preset?: number[]): number[] {
  if (preset && preset.length > 0) return preset;
  const vals: number[] = [];
  for (let v = min; v <= max + 1e-9; v += step) {
    vals.push(Number(v.toFixed(4)));
  }
  return vals;
}

function formatCost(c: number | Record<string, number>): string {
  if (typeof c === 'number') return String(c);
  return Object.entries(c)
    .map(([k, v]) => `${k}:${v}`)
    .join(' / ');
}

function formatPenetration(p: number | { out?: number; base?: number; in?: number }): string {
  if (typeof p === 'number') return `统一 ${p}`;
  return `out:${p.out ?? 0} / base:${p.base ?? 0} / in:${p.in ?? 0}`;
}

function formatKernel(k?: { enabled?: boolean; beta?: number; gamma?: number; h?: number[] }): string {
  if (!k || !k.enabled) return '关闭（直通 I）';
  const hStr = k.h ? `[${k.h.join(',')}]` : '[0,0,0,0]';
  return `启用 | β=${k.beta ?? 0}, γ=${k.gamma ?? 0}, h=${hStr}`;
}

function knobKey(path: string | string[]): string {
  return Array.isArray(path) ? path.join('|') : path;
}

function applyKnob(scenario: ReturnType<ScenarioTemplate['buildScenario']>, knob: ScenarioTemplate['knobs'][number], value: number): void {
  if (knob.apply) {
    knob.apply(scenario, value);
    return;
  }
  const paths = Array.isArray(knob.path) ? knob.path : [knob.path];
  for (const p of paths) setByDotPath(scenario, p, value);
}

const STORAGE_KEY = 'noisy_screening_custom_templates_v1';
const CACHE_STORAGE_KEY = 'noisy_lab_compute_cache_v10';

const SWEEP_MEM_CACHE = new Map<string, { grid: Sweep2DResult['grid']; elapsedMs: number }>();
const SOLVER_MEM_CACHE = new Map<string, DualSolverResult>();

function readLSJson<T>(key: string): T | null {
  try {
    const raw = localStorage.getItem(`${CACHE_STORAGE_KEY}:${key}`);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

function writeLSJson(key: string, val: unknown): void {
  try {
    localStorage.setItem(`${CACHE_STORAGE_KEY}:${key}`, JSON.stringify(val));
  } catch {
    // Ignore storage quota errors
  }
}

function loadSavedTemplates(): ScenarioTemplate[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const arr = JSON.parse(raw) as SerializableTemplateJSON[];
    return Array.isArray(arr) ? arr.map(hydrateJSONToTemplate) : [];
  } catch {
    return [];
  }
}

export default function App() {
  const [templates, setTemplates] = useState<ScenarioTemplate[]>(() => [
    ...ALL_BUILTIN_TEMPLATES,
    ...loadSavedTemplates(),
  ]);
  const [selectedId, setSelectedId] = useState<string>(ALL_BUILTIN_TEMPLATES[0].id);
  const template: ScenarioTemplate = useMemo(
    () => templates.find((t) => t.id === selectedId) ?? templates[0],
    [templates, selectedId]
  );

  // Template Workbench Modal state (Create / Open / Edit / Import / Export)
  const [editorOpen, setEditorOpen] = useState<boolean>(false);
  const [editorJsonText, setEditorJsonText] = useState<string>('');
  const [editorError, setEditorError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [knobValues, setKnobValues] = useState<Record<string, number>>(() => {
    const init: Record<string, number> = {};
    for (const k of ALL_BUILTIN_TEMPLATES[0].knobs) init[knobKey(k.path)] = k.defaultValue;
    return init;
  });
  const [xPath, setXPath] = useState<string>(ALL_BUILTIN_TEMPLATES[0].defaultAxes.xPath);
  const [yPath, setYPath] = useState<string>(ALL_BUILTIN_TEMPLATES[0].defaultAxes.yPath);
  const [mcRuns, setMcRuns] = useState<number>(150);
  const [zThreshold, setZThreshold] = useState<number>(1.96);
  // Global live utility-function weights (default 1.0 / 1.0 / 0 => exact identity with template utilityFn)
  const [utilWinWeight, setUtilWinWeight] = useState<number>(1.0);
  const [utilCostLambda, setUtilCostLambda] = useState<number>(1.0);
  const [utilExtraRuin, setUtilExtraRuin] = useState<number>(0);
  const [phaseRankBy, setPhaseRankBy] = useState<'score' | 'winRate'>('winRate');
  const [mapLayer, setMapLayer] = useState<'strategy' | 'winRate' | 'preemption'>('strategy');
  const [hoveredCell, setHoveredCell] = useState<{ yIdx: number; xIdx: number } | null>(null);
  const [selectedCell, setSelectedCell] = useState<{ yIdx: number; xIdx: number } | null>(null);

  const persistCustomTemplates = (all: ScenarioTemplate[]) => {
    const builtInIds = new Set(ALL_BUILTIN_TEMPLATES.map((t) => t.id));
    const customs = all.filter((t) => !builtInIds.has(t.id)).map(templateToEditableJSON);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(customs));
    } catch {
      // Ignore storage quota errors
    }
  };

  const selectTemplateObj = (next: ScenarioTemplate) => {
    setSelectedId(next.id);
    const init: Record<string, number> = {};
    for (const k of next.knobs) init[knobKey(k.path)] = k.defaultValue;
    setKnobValues(init);
    setXPath(next.defaultAxes.xPath);
    setYPath(next.defaultAxes.yPath);
    setHoveredCell(null);
    setSelectedCell(null);
  };

  const handleTemplateChange = (newId: string) => {
    const next = templates.find((t) => t.id === newId);
    if (next) selectTemplateObj(next);
  };

  const handleOpenEditorForCurrent = () => {
    setEditorJsonText(JSON.stringify(templateToEditableJSON(template), null, 2));
    setEditorError(null);
    setEditorOpen(true);
  };

  const handleCreateNewTemplate = () => {
    setEditorJsonText(JSON.stringify(createBlankTemplateJSON(), null, 2));
    setEditorError(null);
    setEditorOpen(true);
  };

  const handleSaveEditorTemplate = (asNewCopy = false) => {
    try {
      const parsed = JSON.parse(editorJsonText) as SerializableTemplateJSON;
      if (!parsed.id || !parsed.name || !Array.isArray(parsed.agents) || parsed.agents.length < 2) {
        throw new Error('模板 JSON 必须包含 id、name 以及至少 2 个 agents。');
      }
      if (asNewCopy) {
        parsed.id = `${parsed.id}_${Date.now().toString().slice(-4)}`;
        parsed.shortLabel = `${parsed.shortLabel}(改)`;
      }
      const hydrated = hydrateJSONToTemplate(parsed);
      setTemplates((prev) => {
        const exists = prev.some((t) => t.id === hydrated.id);
        const nextList = exists
          ? prev.map((t) => (t.id === hydrated.id ? hydrated : t))
          : [...prev, hydrated];
        persistCustomTemplates(nextList);
        return nextList;
      });
      selectTemplateObj(hydrated);
      setEditorOpen(false);
    } catch (err) {
      setEditorError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleExportCurrentJSON = () => {
    const json = JSON.stringify(templateToEditableJSON(template), null, 2);
    const blob = new Blob([json], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${template.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result)) as SerializableTemplateJSON;
        const hydrated = hydrateJSONToTemplate(parsed);
        setTemplates((prev) => {
          const exists = prev.some((t) => t.id === hydrated.id);
          const nextList = exists
            ? prev.map((t) => (t.id === hydrated.id ? hydrated : t))
            : [...prev, hydrated];
          persistCustomTemplates(nextList);
          return nextList;
        });
        selectTemplateObj(hydrated);
      } catch (err) {
        alert(`导入模板失败：${err instanceof Error ? err.message : String(err)}`);
      }
    };
    reader.readAsText(file);
    e.target.value = '';
  };

  const currentScenarioSnapshot = useMemo(() => {
    const scenario = template.buildScenario();
    for (const k of template.knobs) {
      const key = knobKey(k.path);
      if (key !== xPath && key !== yPath && knobValues[key] !== undefined) {
        applyKnob(scenario, k, knobValues[key]);
      }
    }
    return scenario;
  }, [template, knobValues, xPath, yPath]);

  const currentPointBenchmark = useMemo(() => {
    const scenario = template.buildScenario();
    for (const k of template.knobs) {
      const key = knobKey(k.path);
      if (knobValues[key] !== undefined) applyKnob(scenario, k, knobValues[key]);
    }
    if (utilWinWeight !== 1.0 || utilCostLambda !== 1.0 || utilExtraRuin !== 0) {
      const fIdx = scenario.focalAgentIndex ?? 0;
      const origObj = scenario.agents[fIdx].objective;
      const origUtil = origObj.utilityFn;
      const origRuin = origObj.ruinCondition;
      scenario.agents[fIdx].objective = {
        ...origObj,
        utilityFn: (h, f) => {
          const base = origUtil(h, f);
          const gross = base + f.budgetSpent;
          const ruined = origRuin ? origRuin(h, f) : false;
          return utilWinWeight * gross - utilCostLambda * f.budgetSpent - (ruined ? utilExtraRuin : 0);
        },
      };
    }
    return evaluateCell(scenario, { monteCarloRuns: mcRuns, baseSeed: 2026, zThreshold });
  }, [template, knobValues, mcRuns, zThreshold, utilWinWeight, utilCostLambda, utilExtraRuin]);

  const sweepResult: Sweep2DResult = useMemo(() => {
    const scenario = template.buildScenario();
    for (const k of template.knobs) {
      const key = knobKey(k.path);
      if (key !== xPath && key !== yPath && knobValues[key] !== undefined) {
        applyKnob(scenario, k, knobValues[key]);
      }
    }
    const xKnob = template.knobs.find((k) => knobKey(k.path) === xPath) ?? template.knobs[0];
    const yKnob = template.knobs.find((k) => knobKey(k.path) === yPath) ?? template.knobs[1] ?? template.knobs[0];

    // Apply live UI utility-function weights cleanly onto the focal agent's objective
    if (utilWinWeight !== 1.0 || utilCostLambda !== 1.0 || utilExtraRuin !== 0) {
      const fIdx = scenario.focalAgentIndex ?? 0;
      const origObj = scenario.agents[fIdx].objective;
      const origUtil = origObj.utilityFn;
      const origRuin = origObj.ruinCondition;
      scenario.agents[fIdx].objective = {
        ...origObj,
        utilityFn: (h, f) => {
          const base = origUtil(h, f);
          const gross = base + f.budgetSpent;
          const ruined = origRuin ? origRuin(h, f) : false;
          return utilWinWeight * gross - utilCostLambda * f.budgetSpent - (ruined ? utilExtraRuin : 0);
        },
      };
    }

    const xAxis = {
      path: xKnob.path,
      label: xKnob.label,
      values: buildAxisValues(xKnob.min, xKnob.max, xKnob.step, xKnob.sweepValues),
      apply: xKnob.apply,
    };
    const yAxis = {
      path: yKnob.path,
      label: yKnob.label,
      values: buildAxisValues(yKnob.min, yKnob.max, yKnob.step, yKnob.sweepValues),
      apply: yKnob.apply,
    };

    const nonAxisSig = template.knobs
      .filter((k) => knobKey(k.path) !== xPath && knobKey(k.path) !== yPath)
      .map((k) => `${knobKey(k.path)}=${knobValues[knobKey(k.path)] ?? k.defaultValue}`)
      .join('&');
    const cacheKey = `sweep:${template.id}|x=${xPath}|y=${yPath}|${nonAxisSig}|mc=${mcRuns}|z=${zThreshold}|r=${phaseRankBy}|u=${utilWinWeight},${utilCostLambda},${utilExtraRuin}`;
    const memHit = SWEEP_MEM_CACHE.get(cacheKey);
    if (memHit) {
      return { xAxis, yAxis, grid: memHit.grid, policyPool: scenario.policyPool, criticalSymbol: '.', zThreshold, elapsedMs: 0 };
    }
    const lsHit = readLSJson<{ grid: Sweep2DResult['grid']; elapsedMs: number }>(cacheKey);
    if (lsHit) {
      SWEEP_MEM_CACHE.set(cacheKey, lsHit);
      return { xAxis, yAxis, grid: lsHit.grid, policyPool: scenario.policyPool, criticalSymbol: '.', zThreshold, elapsedMs: 0 };
    }

    const res = runSweep2D(scenario, xAxis, yAxis, {
      monteCarloRuns: mcRuns,
      baseSeed: 2026,
      zThreshold,
      criticalSymbol: '.',
      rankBy: phaseRankBy,
    });
    SWEEP_MEM_CACHE.set(cacheKey, { grid: res.grid, elapsedMs: res.elapsedMs });
    writeLSJson(cacheKey, { grid: res.grid, elapsedMs: res.elapsedMs });
    return res;
  }, [template, knobValues, xPath, yPath, mcRuns, zThreshold, utilWinWeight, utilCostLambda, utilExtraRuin, phaseRankBy]);

  const selectedGridCell =
    selectedCell &&
    sweepResult.grid[selectedCell.yIdx] &&
    sweepResult.grid[selectedCell.yIdx][selectedCell.xIdx]
      ? sweepResult.grid[selectedCell.yIdx][selectedCell.xIdx]
      : null;

  const solverResult: DualSolverResult = useMemo(() => {
    const scenario = template.buildScenario();
    for (const k of template.knobs) {
      const key = knobKey(k.path);
      if (knobValues[key] !== undefined) applyKnob(scenario, k, knobValues[key]);
    }
    let ptX = knobValues[xPath];
    let ptY = knobValues[yPath];
    if (selectedGridCell) {
      const xK = template.knobs.find((k) => knobKey(k.path) === xPath);
      const yK = template.knobs.find((k) => knobKey(k.path) === yPath);
      if (xK) applyKnob(scenario, xK, selectedGridCell.x);
      if (yK && selectedGridCell.y !== undefined) applyKnob(scenario, yK, selectedGridCell.y);
      ptX = selectedGridCell.x;
      ptY = selectedGridCell.y ?? ptY;
    }
    const sig = template.knobs
      .map((k) => {
        const kk = knobKey(k.path);
        const v = kk === xPath ? ptX : kk === yPath ? ptY : knobValues[kk] ?? k.defaultValue;
        return `${kk}=${v}`;
      })
      .join('&');
    const cacheKey = `solver:${template.id}|${sig}|r=${phaseRankBy}|u=${utilWinWeight},${utilCostLambda},${utilExtraRuin}`;
    const memHit = SOLVER_MEM_CACHE.get(cacheKey);
    if (memHit) return memHit;
    const lsHit = readLSJson<DualSolverResult>(cacheKey);
    if (lsHit) {
      SOLVER_MEM_CACHE.set(cacheKey, lsHit);
      return lsHit;
    }
    const res = runDualConstrainedSolver(scenario, phaseRankBy, 120, 4040);
    SOLVER_MEM_CACHE.set(cacheKey, res);
    writeLSJson(cacheKey, res);
    return res;
  }, [template, knobValues, xPath, yPath, selectedGridCell, phaseRankBy, utilWinWeight, utilCostLambda, utilExtraRuin]);

  const activeCell =
    hoveredCell &&
    sweepResult.grid[hoveredCell.yIdx] &&
    sweepResult.grid[hoveredCell.yIdx][hoveredCell.xIdx]
      ? sweepResult.grid[hoveredCell.yIdx][hoveredCell.xIdx]
      : selectedGridCell;

  const getCellBestWinRate = (cell: Sweep2DResult['grid'][number][number]): number => {
    const vals = Object.values(cell.metrics);
    return vals.length > 0 ? Math.max(...vals.map((m) => m.winRate)) : 0;
  };

  const getCellPreemptionRate = (cell: Sweep2DResult['grid'][number][number]): number => {
    const bestM = Object.values(cell.metrics).sort((a, b) => b.winRate - a.winRate)[0];
    if (!bestM) return 0;
    let sum = 0;
    for (const [k, v] of Object.entries(bestM.ruinReasons)) {
      if (k.includes('截胡')) sum += v;
    }
    return sum;
  };

  const nonAxisKnobs = template.knobs.filter((k) => knobKey(k.path) !== xPath && knobKey(k.path) !== yPath);

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      {/* Top Navigation */}
      <header className="bg-white border-b border-slate-200 sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-6 py-3.5 flex flex-col gap-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <h1 className="text-lg font-bold tracking-tight text-slate-900">
                含噪序贯筛选与多主体博弈实验室
              </h1>
              <p className="text-xs text-slate-500">
                统一底座（能量场 Softmax 三段核 · 分渠道穿透 · 信息集白名单 · SE 临界带）
              </p>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              <button
                onClick={handleCreateNewTemplate}
                className="px-2.5 py-1 rounded-lg text-xs font-medium bg-slate-900 text-white hover:bg-slate-700"
              >
                + 新建模板
              </button>
              <button
                onClick={handleOpenEditorForCurrent}
                className="px-2.5 py-1 rounded-lg text-xs font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-100"
              >
                打开/修改当前模板
              </button>
              <button
                onClick={() => fileInputRef.current?.click()}
                className="px-2.5 py-1 rounded-lg text-xs font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-100"
              >
                加载本地 JSON
              </button>
              <button
                onClick={handleExportCurrentJSON}
                className="px-2.5 py-1 rounded-lg text-xs font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-100"
              >
                导出 JSON
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept=".json,application/json"
                onChange={handleImportFile}
                className="hidden"
              />
              <span className="text-xs text-slate-500 bg-slate-100 px-2.5 py-1 rounded-full">
                耗时 {sweepResult.elapsedMs.toFixed(0)} ms
              </span>
            </div>
          </div>

          {/* Template Tabs */}
          <div className="flex gap-1.5 overflow-x-auto pb-0.5">
            {templates.map((t) => {
              const active = t.id === selectedId;
              return (
                <button
                  key={t.id}
                  onClick={() => handleTemplateChange(t.id)}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-colors ${
                    active
                      ? 'bg-slate-900 text-white shadow-sm'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200 hover:text-slate-900'
                  }`}
                >
                  {t.shortLabel}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-6 py-5 space-y-5">
        {/* Priority 1: Scene Hero Banner + Upfront Core Conclusion & Refuted Attribution */}
        <section className="bg-white rounded-xl border border-slate-200 shadow-sm p-5 space-y-4">
          <div className="space-y-1.5">
            <h2 className="text-base font-bold text-slate-900">{template.name}</h2>
            <p className="text-sm text-slate-700 leading-relaxed">{template.sceneContext}</p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
            <div className="p-3.5 rounded-lg bg-emerald-50/70 border border-emerald-200/80">
              <div className="font-bold text-emerald-900 mb-1">核心结论（适用范围内）</div>
              <p className="text-emerald-900/90 leading-relaxed">{template.coreConclusion}</p>
            </div>
            <div className="p-3.5 rounded-lg bg-amber-50/70 border border-amber-200/80">
              <div className="font-bold text-amber-900 mb-1">日常直觉常见错误归因（陷阱警示）</div>
              <p className="text-amber-900/90 leading-relaxed">
                {template.meta.refutedAttribution.wrongAttribution}。
                <span className="font-semibold"> 陷阱动作：</span>
                {template.meta.refutedAttribution.trapAction}。
              </p>
            </div>
          </div>

          <div className="pt-2.5 border-t border-slate-100 text-xs text-slate-600 flex items-center gap-2">
            <span className="inline-block px-2 py-0.5 rounded bg-blue-50 text-blue-700 font-semibold shrink-0">
              适用范围
            </span>
            <span>{template.applicableScope}</span>
          </div>
        </section>

        {/* Priority 2: Core Workspace (Left Controls + Right 2D Phase Diagram) */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Left Panel: Exposed Knobs Only */}
          <aside className="lg:col-span-3 bg-white rounded-xl border border-slate-200 shadow-sm p-4 space-y-4">
            <h3 className="text-sm font-bold text-slate-800">扫描轴与参数旋钮</h3>

            <div className="space-y-3">
              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">X 轴变量</label>
                <select
                  value={xPath}
                  onChange={(e) => setXPath(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900"
                >
                  {template.knobs.map((k) => (
                    <option key={knobKey(k.path)} value={knobKey(k.path)}>{k.label}</option>
                  ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-500 mb-1">Y 轴变量</label>
                <select
                  value={yPath}
                  onChange={(e) => setYPath(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900"
                >
                  {template.knobs.map((k) => (
                    <option key={knobKey(k.path)} value={knobKey(k.path)}>{k.label}</option>
                  ))}
                </select>
              </div>
            </div>

            {nonAxisKnobs.length > 0 && (
              <div className="pt-3 border-t border-slate-100 space-y-3">
                <div className="text-xs font-medium text-slate-500">其余可调旋钮</div>
                {nonAxisKnobs.map((k) => {
                  const key = knobKey(k.path);
                  return (
                    <div key={key}>
                      <div className="flex justify-between text-xs mb-1">
                        <span className="text-slate-700">{k.label}</span>
                        <span className="font-mono font-semibold text-slate-900">
                          {knobValues[key] ?? k.defaultValue}
                        </span>
                      </div>
                      <input
                        type="range"
                        min={k.min}
                        max={k.max}
                        step={k.step}
                        value={knobValues[key] ?? k.defaultValue}
                        onChange={(e) =>
                          setKnobValues((prev) => ({ ...prev, [key]: Number(e.target.value) }))
                        }
                        className="w-full accent-slate-900"
                      />
                    </div>
                  );
                })}
              </div>
            )}

            {/* Collapsible Technical Simulation Settings */}
            <details className="pt-3 border-t border-slate-100 group">
              <summary className="text-xs font-medium text-slate-500 cursor-pointer select-none hover:text-slate-800">
                仿真精度设置（展开/收起）
              </summary>
              <div className="mt-3 space-y-3">
                <div>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="text-slate-600">蒙特卡洛次数 / 格点</span>
                    <span className="font-mono font-semibold">{mcRuns}</span>
                  </div>
                  <input
                    type="range"
                    min={50}
                    max={400}
                    step={50}
                    value={mcRuns}
                    onChange={(e) => setMcRuns(Number(e.target.value))}
                    className="w-full accent-slate-900"
                  />
                </div>
                <div>
                  <div className="flex justify-between text-xs mb-1">
                    <span className="text-slate-600">临界带 z 阈值 (SE)</span>
                    <span className="font-mono font-semibold">{zThreshold.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={3}
                    step={0.1}
                    value={zThreshold}
                    onChange={(e) => setZThreshold(Number(e.target.value))}
                    className="w-full accent-slate-900"
                  />
                </div>
              </div>
            </details>
          </aside>

          {/* Right Panel: 2D Phase Transition Heatmap */}
          <section className="lg:col-span-9 bg-white rounded-xl border border-slate-200 shadow-sm p-5">
            <div className="flex items-center justify-between flex-wrap gap-3 mb-4">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-bold text-slate-900">2D 策略相变图</h3>
                  <div className="inline-flex rounded-md border border-slate-300 overflow-hidden text-[11px]">
                    <button
                      onClick={() => setMapLayer('strategy')}
                      className={`px-2 py-0.5 font-medium ${mapLayer === 'strategy' ? 'bg-indigo-600 text-white' : 'bg-white text-slate-600'}`}
                    >
                      最优策略图
                    </button>
                    <button
                      onClick={() => setMapLayer('winRate')}
                      className={`px-2 py-0.5 font-medium ${mapLayer === 'winRate' ? 'bg-emerald-600 text-white' : 'bg-white text-slate-600'}`}
                    >
                      纯胜率热力图
                    </button>
                    <button
                      onClick={() => setMapLayer('preemption')}
                      className={`px-2 py-0.5 font-medium ${mapLayer === 'preemption' ? 'bg-rose-600 text-white' : 'bg-white text-slate-600'}`}
                    >
                      被截胡率热力图
                    </button>
                  </div>
                  <div className="inline-flex rounded-md border border-slate-300 overflow-hidden text-[11px]">
                    <button
                      onClick={() => setPhaseRankBy('winRate')}
                      className={`px-2 py-0.5 font-medium ${phaseRankBy === 'winRate' ? 'bg-slate-900 text-white' : 'bg-white text-slate-600'}`}
                    >
                      按纯胜率 (WinRate)
                    </button>
                    <button
                      onClick={() => setPhaseRankBy('score')}
                      className={`px-2 py-0.5 font-medium ${phaseRankBy === 'score' ? 'bg-slate-900 text-white' : 'bg-white text-slate-600'}`}
                    >
                      按期望净值 (EV)
                    </button>
                  </div>
                </div>
                <p className="text-xs text-slate-500 mt-0.5">
                  X：{sweepResult.xAxis.label} ｜ Y：{sweepResult.yAxis.label}（鼠标悬停查看各策略得分与标准误）
                </p>
              </div>
              <div className="flex items-center gap-3 flex-wrap text-xs">
                {sweepResult.policyPool.map((p) => (
                  <span key={p.id} className="inline-flex items-center gap-1.5 text-slate-700">
                    <span
                      className="w-3 h-3 rounded-sm inline-block"
                      style={{ background: POLICY_COLORS[p.shortCode] ?? '#334155' }}
                    />
                    {p.name}
                  </span>
                ))}
                <span className="inline-flex items-center gap-1.5 text-slate-600">
                  <span
                    className="w-3 h-3 rounded-sm inline-block border border-slate-300"
                    style={{ background: POLICY_COLORS['.'] }}
                  />
                  临界过渡带 (.)
                </span>
              </div>
            </div>

            {/* Collapsed Utility-Function Weight Bar (hidden by default in pure winRate mode) */}
            <details className="mb-3 rounded-lg bg-slate-50 border border-slate-200 px-3 py-2 text-xs">
              <summary className="cursor-pointer font-semibold text-slate-600 select-none">
                高级：自定义效用权重（已降维至纯胜率模式，默认折叠）
              </summary>
              <div className="mt-3 pt-2 border-t border-slate-200 grid grid-cols-1 md:grid-cols-3 gap-4 items-center">
              <div>
                <div className="flex justify-between text-xs mb-1">
                  <span className="font-medium text-slate-700">成功收益权重 w_win (可归0)</span>
                  <span className="font-mono font-bold text-indigo-900">{utilWinWeight.toFixed(2)}x</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={3.0}
                  step={0.1}
                  value={utilWinWeight}
                  onChange={(e) => setUtilWinWeight(Number(e.target.value))}
                  className="w-full accent-indigo-600"
                />
              </div>
              <div>
                <div className="flex justify-between text-xs mb-1">
                  <span className="font-medium text-slate-700">成本敏感度 λ (0=只看成功率)</span>
                  <span className="font-mono font-bold text-indigo-900">{utilCostLambda.toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={2.0}
                  step={0.1}
                  value={utilCostLambda}
                  onChange={(e) => setUtilCostLambda(Number(e.target.value))}
                  className="w-full accent-indigo-600"
                />
              </div>
              <div>
                <div className="flex justify-between text-xs mb-1">
                  <span className="font-medium text-slate-700">额外翻车惩罚 L_ruin</span>
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-bold text-indigo-900">-{utilExtraRuin}</span>
                    {(utilWinWeight !== 1 || utilCostLambda !== 1 || utilExtraRuin !== 0) && (
                      <button
                        onClick={() => {
                          setUtilWinWeight(1.0);
                          setUtilCostLambda(1.0);
                          setUtilExtraRuin(0);
                        }}
                        className="text-[11px] text-indigo-600 hover:underline"
                      >
                        重置
                      </button>
                    )}
                  </div>
                </div>
                <input
                  type="range"
                  min={0}
                  max={100}
                  step={10}
                  value={utilExtraRuin}
                  onChange={(e) => setUtilExtraRuin(Number(e.target.value))}
                  className="w-full accent-indigo-600"
                />
              </div>
              </div>
            </details>

            {/* Live Strategy Win-Rate & EV Leaderboard at Current Knob Settings */}
            <div className="mb-4 p-3.5 rounded-lg bg-slate-50 border border-slate-200">
              <div className="flex items-center justify-between mb-2.5 flex-wrap gap-2">
                <span className="text-xs font-bold text-slate-900">
                  {selectedGridCell
                    ? `已选格点 (X=${selectedGridCell.x}, Y=${selectedGridCell.y})：策略胜率排行与翻车归因`
                    : '当前默认参数：策略胜率排行与翻车归因（点击下方任意格点 0ms 切换）'}
                </span>
                <div className="flex items-center gap-2">
                  <span className="text-[11px] px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 font-medium">
                    自动求解 + 本地离线缓存
                  </span>
                  <span className="text-[11px] text-slate-500">({mcRuns} 次 MC)</span>
                </div>
              </div>
              {solverResult && (
                <div className="mb-3 p-2.5 rounded-lg bg-indigo-50/80 border border-indigo-200 text-xs grid grid-cols-1 md:grid-cols-2 gap-2">
                  <div className="bg-white p-2 rounded border border-indigo-100">
                    <div className="font-bold text-indigo-900 mb-0.5">人类可执行最优解</div>
                    <div className="text-slate-800">{solverResult.humanOptimal.label}</div>
                    <div className="font-mono text-[11px] text-slate-600 mt-0.5">
                      胜率 {(solverResult.humanOptimal.winRate * 100).toFixed(1)}% ｜ 净值 {solverResult.humanOptimal.meanScore.toFixed(1)}
                    </div>
                  </div>
                  <div className="bg-white p-2 rounded border border-indigo-100">
                    <div className="font-bold text-purple-900 mb-0.5">受限权限纯粹数学最优解</div>
                    <div className="text-slate-800">{solverResult.pureOptimal.label}</div>
                    <div className="font-mono text-[11px] text-slate-600 mt-0.5">
                      胜率 {(solverResult.pureOptimal.winRate * 100).toFixed(1)}% ｜ 净值 {solverResult.pureOptimal.meanScore.toFixed(1)}（遍历 {solverResult.candidatesEvaluated} 策略，{solverResult.elapsedMs.toFixed(0)} ms）
                    </div>
                  </div>
                </div>
              )}
              <div className="space-y-2">
                {Object.values((selectedGridCell ?? currentPointBenchmark).metrics)
                  .sort((a, b) => b.winRate - a.winRate)
                  .map((m) => {
                    const entry = sweepResult.policyPool.find((p) => p.id === m.policyId);
                    const isOracle = entry?.category === 'oracle' || entry?.category === 'solver';
                    return (
                      <div key={m.policyId} className="grid grid-cols-12 gap-2 items-center text-xs">
                        <div className="col-span-4 font-semibold text-slate-800 flex items-center gap-1.5 truncate">
                          <span
                            className="inline-block w-2.5 h-2.5 rounded-sm shrink-0"
                            style={{ background: POLICY_COLORS[m.shortCode] ?? '#334155' }}
                          />
                          <span className="truncate">{entry?.name ?? m.policyId}</span>
                          <span
                            className={`text-[10px] px-1.5 py-0.5 rounded shrink-0 ${
                              isOracle
                                ? 'bg-purple-100 text-purple-800'
                                : 'bg-slate-200 text-slate-600'
                            }`}
                          >
                            {isOracle ? '理论上限' : '人类可执行'}
                          </span>
                        </div>
                        <div className="col-span-3 flex items-center gap-2">
                          <div className="flex-1 h-2 bg-slate-200 rounded-full overflow-hidden">
                            <div
                              className="h-full rounded-full"
                              style={{
                                width: `${Math.min(100, Math.max(0, m.winRate * 100))}%`,
                                background: POLICY_COLORS[m.shortCode] ?? '#334155',
                              }}
                            />
                          </div>
                          <span className="font-mono font-bold text-slate-800 w-11 text-right">
                            {(m.winRate * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="col-span-5 font-mono text-[11px] text-slate-600 text-right">
                          {Object.entries(m.ruinReasons)
                            .sort((a, b) => b[1] - a[1])
                            .map(([reason, ratio]) => `${reason} ${(ratio * 100).toFixed(0)}%`)
                            .join(' · ') || '零失利'}
                          {' ｜ '}主观效用 <strong className="text-slate-900">{m.meanScore.toFixed(1)}</strong>
                        </div>
                      </div>
                    );
                  })}
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-center text-xs">
                <tbody>
                  {[...sweepResult.yAxis.values].reverse().map((yVal, revIdx) => {
                    const yIdx = sweepResult.yAxis.values.length - 1 - revIdx;
                    return (
                      <tr key={yIdx}>
                        <td className="pr-3 py-1.5 font-mono font-semibold text-slate-500 text-right whitespace-nowrap w-14">
                          {yVal}
                        </td>
                        {sweepResult.grid[yIdx].map((cell, xIdx) => {
                          const bestWin = getCellBestWinRate(cell);
                          const preempt = getCellPreemptionRate(cell);
                          let bg = POLICY_COLORS[cell.dominantShortCode] ?? '#94a3b8';
                          let textColor = cell.isCriticalBand ? '#475569' : '#ffffff';
                          let cellLabel = `${cell.dominantShortCode} (${(bestWin * 100).toFixed(0)}%)`;

                          if (mapLayer === 'winRate') {
                            const alpha = Math.min(1, Math.max(0.12, bestWin / 0.65));
                            bg = `rgba(5, 150, 105, ${alpha.toFixed(2)})`;
                            textColor = alpha > 0.45 ? '#ffffff' : '#064e3b';
                            cellLabel = `${(bestWin * 100).toFixed(1)}%`;
                          } else if (mapLayer === 'preemption') {
                            const alpha = Math.min(1, Math.max(0.1, preempt / 0.55));
                            bg = `rgba(225, 29, 72, ${alpha.toFixed(2)})`;
                            textColor = alpha > 0.45 ? '#ffffff' : '#881337';
                            cellLabel = `${(preempt * 100).toFixed(1)}%`;
                          }

                          const isHovered = hoveredCell?.yIdx === yIdx && hoveredCell?.xIdx === xIdx;
                          const isSelected = selectedCell?.yIdx === yIdx && selectedCell?.xIdx === xIdx;
                          return (
                            <td
                              key={xIdx}
                              onMouseEnter={() => setHoveredCell({ yIdx, xIdx })}
                              onClick={() => {
                                setSelectedCell({ yIdx, xIdx });
                              }}
                              style={{ background: bg, color: textColor }}
                              className={`py-2.5 px-1 font-bold cursor-pointer transition-transform ${
                                isHovered || isSelected
                                  ? 'ring-2 ring-slate-900 ring-inset scale-[1.03]'
                                  : 'border border-white/80'
                              }`}
                            >
                              {cellLabel}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })}
                  <tr>
                    <td className="pr-3 pt-2 text-[11px] text-slate-400 text-right">Y \ X</td>
                    {sweepResult.xAxis.values.map((xVal, xIdx) => (
                      <td key={xIdx} className="pt-2 font-mono font-semibold text-slate-500">
                        {xVal}
                      </td>
                    ))}
                  </tr>
                </tbody>
              </table>
            </div>

            {/* Live Hover Inspector */}
            <div className="mt-4 pt-3 border-t border-slate-100 min-h-[56px]">
              {activeCell ? (
                <div className="space-y-2">
                  <div className="text-xs font-semibold text-slate-700">
                    当前格点：X = {activeCell.x}，Y = {activeCell.y} ｜ 占优判定：
                    <span className="ml-1 text-slate-900">
                      {activeCell.isCriticalBand
                        ? '统计不可区分临界带 (.)'
                        : activeCell.dominantPolicyId}
                    </span>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {Object.values(activeCell.metrics).map((m) => (
                      <div
                        key={m.policyId}
                        className="text-xs bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-slate-700 space-y-1"
                      >
                        <div>
                          <strong className="text-slate-900">[{m.shortCode}]</strong> 个体均值{' '}
                          <span className="font-mono font-semibold">{m.meanScore.toFixed(1)}</span> ±{' '}
                          <span className="font-mono text-slate-500">{m.seScore.toFixed(1)}</span> ｜ 胜率{' '}
                          {(m.winRate * 100).toFixed(0)}% ｜ 翻车 {(m.ruinRate * 100).toFixed(0)}%
                        </div>
                        {template.displayMode === 'group_welfare' && (
                          <div className="text-[11px] text-indigo-700 border-t border-slate-200/70 pt-1">
                            <strong>群体总福利 ΣU：</strong>
                            <span className="font-mono font-semibold">{m.groupWelfare.toFixed(1)}</span>
                            {' ｜ '}
                            {Object.entries(m.agentMeanScores)
                              .map(([aid, sc]) => `${aid}:${sc.toFixed(1)}`)
                              .join(' · ')}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="text-xs text-slate-400 pt-2">
                  将鼠标移至上方任意格点，查看各策略的期望净值、标准误（SE）、胜率与翻车率。
                </div>
              )}
            </div>
          </section>
        </div>

        {/* Priority 3: Collapsible Deep-Dive Panels (Participants/Collapse, Assumptions, Limitations) */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <details className="bg-white rounded-xl border border-slate-200 shadow-sm p-4">
            <summary className="text-sm font-bold text-slate-800 cursor-pointer select-none">
              博弈对象、背景板与理论塌缩说明（点击展开）
            </summary>
            <div className="mt-3 space-y-2.5 text-xs">
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                <div className="font-semibold text-slate-900 mb-1">决策参与者</div>
                <p className="text-slate-600 leading-relaxed">{template.participants.activePlayer}</p>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                <div className="font-semibold text-slate-900 mb-1">博弈对手 / 背景板</div>
                <p className="text-slate-600 leading-relaxed">{template.participants.opponents}</p>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                <div className="font-semibold text-slate-900 mb-1">本模板塌缩/关闭的理论维度</div>
                <ul className="list-disc pl-4 space-y-1 text-slate-600 leading-relaxed">
                  {template.participants.collapsedDimensions.map((dim, idx) => (
                    <li key={idx}>{dim}</li>
                  ))}
                </ul>
              </div>
            </div>
          </details>

          <details className="bg-white rounded-xl border border-slate-200 shadow-sm p-4">
            <summary className="text-sm font-bold text-slate-800 cursor-pointer select-none">
              全部可调参数与现实假设对照表（点击展开）
            </summary>
            <div className="mt-3 space-y-2.5 text-xs">
              {template.assumptions.map((a, idx) => (
                <div key={idx} className="p-2.5 rounded-lg bg-slate-50 border border-slate-100">
                  <div className="flex items-center justify-between gap-2 mb-1">
                    <span className="font-semibold text-slate-900">{a.parameter}</span>
                    <span className="font-mono text-[11px] bg-white px-2 py-0.5 rounded border border-slate-200 text-slate-600">
                      {a.valueSummary}
                    </span>
                  </div>
                  <p className="text-slate-600 leading-relaxed">{a.realityMeaning}</p>
                </div>
              ))}
            </div>
          </details>

          <details className="bg-white rounded-xl border border-slate-200 shadow-sm p-4">
            <summary className="text-sm font-bold text-slate-800 cursor-pointer select-none">
              本模板不适用哪些情况（结论失效边界，点击展开）
            </summary>
            <div className="mt-3 p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs">
              <div className="font-semibold text-slate-900 mb-1.5">
                超出以下现实边界，上方相图结论将失效：
              </div>
              <ul className="list-disc pl-4 space-y-1.5 text-slate-600 leading-relaxed">
                {template.limitations.map((lim, idx) => (
                  <li key={idx}>{lim}</li>
                ))}
              </ul>
            </div>
          </details>
        </div>

        {/* Priority 4: Auto-Generated Full Chapter 2 Parameter Ledger (with Rationale Boxes) */}
        <details className="bg-white rounded-xl border border-slate-200 shadow-sm p-4">
          <summary className="text-sm font-bold text-slate-900 cursor-pointer select-none">
            第 2 章全量变量显式账本（自动生成 · 含每项参数设定原因，点击展开）
          </summary>
          <div className="mt-4 space-y-5 text-xs">
            {/* Table 1: Global Environment */}
            <div>
              <div className="font-bold text-slate-800 mb-2">1. 全局环境与时间窗口</div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 p-3 rounded-lg bg-slate-50 border border-slate-200">
                <div className="space-y-1 font-mono text-slate-700">
                  <div>规划轮次 T = {currentScenarioSnapshot.horizonT}</div>
                  <div>环境底噪核 M_base = {formatKernel(currentScenarioSnapshot.environment.baseKernel)}</div>
                </div>
                <div className="bg-white p-2.5 rounded border border-slate-200 text-slate-600">
                  <span className="font-semibold text-slate-800">设定原因：</span>
                  {template.envRationale ?? template.applicableScope}
                </div>
              </div>
            </div>

            {/* Table 2: Generalized K-Action Space */}
            <div>
              <div className="font-bold text-slate-800 mb-2">
                2. 广义动作空间（共 {currentScenarioSnapshot.agents[0].actionSpace.length} 档，与观测空间同构）
              </div>
              <div className="overflow-x-auto border border-slate-200 rounded-lg">
                <table className="w-full text-left border-collapse">
                  <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                    <tr>
                      <th className="py-2 px-3">档位 / 动作</th>
                      <th className="py-2 px-3">成本 C(a)</th>
                      <th className="py-2 px-3">分渠道穿透 δ(a)</th>
                      <th className="py-2 px-3">终态脱战</th>
                      <th className="py-2 px-3">参数设定原因</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {currentScenarioSnapshot.agents[0].actionSpace.map((act) => (
                      <tr key={act.id}>
                        <td className="py-2 px-3 font-mono font-semibold text-slate-800">
                          [{act.index}] {act.name} ({act.id})
                        </td>
                        <td className="py-2 px-3 font-mono">{formatCost(act.cost)}</td>
                        <td className="py-2 px-3 font-mono">{formatPenetration(act.penetration)}</td>
                        <td className="py-2 px-3">{act.isTerminal ? '是 (isTerminal)' : '否'}</td>
                        <td className="py-2 px-3 text-slate-600">
                          {act.rationale ?? '遵循广义完备动作空间默认定义。'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Table 3: All Agents Profile */}
            <div>
              <div className="font-bold text-slate-800 mb-2">
                3. 全体参与者完整档案（共 N = {currentScenarioSnapshot.agents.length} 个实体）
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {currentScenarioSnapshot.agents.map((ag) => {
                  const pool = ag.populationPool;
                  const totalW = pool ? pool.reduce((acc, v) => acc + Math.max(0, v.weight), 0) : 0;
                  const derivedPrior =
                    pool && totalW > 0
                      ? pool.reduce((acc, v) => {
                          const w = Math.max(0, v.weight) / totalW;
                          const pVal =
                            v.variant.fixedTrueState !== undefined
                              ? v.variant.fixedTrueState
                              : v.variant.priorState1 ?? ag.priorState1;
                          return acc + w * pVal;
                        }, 0)
                      : ag.priorState1;
                  return (
                    <div key={ag.id} className="p-3 rounded-lg bg-slate-50 border border-slate-200 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <div className="font-bold text-slate-900">
                          {ag.name} <span className="font-mono font-normal text-slate-500">({ag.id})</span>
                        </div>
                        <span className="text-[11px] px-2 py-0.5 rounded bg-slate-200 text-slate-700 font-medium">
                          信息权限：{ag.visibility === 'omniscient' ? '上帝视角 (omniscient)' : '受限迷雾 (standard)'}
                        </span>
                      </div>
                      <div className="font-mono text-[11px] text-slate-700 space-y-0.5">
                        <div>
                          {pool && pool.length > 0
                            ? `推导总体先验 P₀(s=1) = ${(derivedPrior * 100).toFixed(1)}%（由下方人群权重自动计算）`
                            : `先验 P₀(s=1) = ${(ag.priorState1 * 100).toFixed(1)}%`}
                          {' ｜ '}总预算 B = {formatCost(ag.budgetMax)}
                        </div>
                        <div>默认输出核 M_out = {formatKernel(ag.outKernel)}</div>
                        <div>默认输入核 M_in = {formatKernel(ag.inKernel)}</div>
                        <div>
                          主观假设核 M_assumed ={' '}
                          {ag.assumedKernel ? formatKernel(ag.assumedKernel) : '未配置（策略未启用内置贝叶斯）'}
                        </div>
                      </div>
                      {pool && pool.length > 0 && (
                        <div className="bg-indigo-50/60 border border-indigo-200/70 rounded p-2 space-y-1">
                          <div className="font-semibold text-indigo-900 text-[11px]">
                            异质人群总体构成（共 {pool.length} 类，每局按比例随机抽样）：
                          </div>
                          {pool.map((item, idx) => {
                            const pct = totalW > 0 ? ((Math.max(0, item.weight) / totalW) * 100).toFixed(1) : '0.0';
                            return (
                              <div key={idx} className="text-[11px] text-indigo-950/90 font-mono">
                                • {item.label ?? `变体 ${idx + 1}`}：占比 {pct}% ｜ 真实状态 s=
                                {item.variant.fixedTrueState ?? item.variant.priorState1 ?? ag.priorState1}
                                {item.variant.outKernel ? ` ｜ M_out: ${formatKernel(item.variant.outKernel)}` : ''}
                                {item.variant.inKernel ? ` ｜ M_in: ${formatKernel(item.variant.inKernel)}` : ''}
                              </div>
                            );
                          })}
                        </div>
                      )}
                      <div className="bg-white p-2 rounded border border-slate-200 text-slate-600 space-y-1">
                        <div>
                          <span className="font-semibold text-slate-800">效用公式：</span>
                          <span className="font-mono text-[11px] text-slate-900">
                            {ag.objective.description ?? 'U_i = V_i(H_T) - ΣC(a_t)'}
                          </span>
                        </div>
                        {ag.objective.rationale && (
                          <div className="text-[11px] bg-slate-50 px-2 py-1 rounded border border-slate-100 text-slate-600">
                            <span className="font-semibold text-slate-700">公式设计原因：</span>
                            {ag.objective.rationale}
                          </div>
                        )}
                        <div>
                          <span className="font-semibold text-slate-800">绑定策略：</span>
                          {ag.policyDescription ?? `策略 ID: ${ag.policyId}`}
                        </div>
                        {ag.rationale && (
                          <div>
                            <span className="font-semibold text-slate-800">设定原因：</span>
                            {ag.rationale}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          </div>
        </details>

        <MegumiInsightsPanel
          buildCurrentScenario={() => template.buildScenario()}
          policyCodes={template.policies.map((p) => ({
            code: p.code,
            name: p.name,
            policyFn: p.policyFn,
          }))}
        />
      </main>

      {/* Template Workbench Modal (Create / Open / Edit Template JSON) */}
      {editorOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 flex items-center justify-center p-4">
          <div className="bg-white rounded-xl shadow-xl border border-slate-200 w-full max-w-4xl max-h-[90vh] flex flex-col">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <div>
                <h3 className="text-sm font-bold text-slate-900">模板工作台（创建 / 打开 / 修改模板）</h3>
                <p className="text-xs text-slate-500">
                  可自由修改轮次 T、环境核、动作成本与分渠道穿透、增删参与者、信息权限（standard/omniscient）及开放旋钮
                </p>
              </div>
              <button
                onClick={() => setEditorOpen(false)}
                className="text-slate-400 hover:text-slate-700 text-sm font-bold px-2 py-1"
              >
                ✕
              </button>
            </div>
            <div className="p-4 flex-1 overflow-auto">
              {editorError && (
                <div className="mb-3 p-2.5 rounded-lg bg-red-50 border border-red-200 text-xs text-red-700">
                  解析错误：{editorError}
                </div>
              )}
              <textarea
                value={editorJsonText}
                onChange={(e) => setEditorJsonText(e.target.value)}
                spellCheck={false}
                className="w-full h-[55vh] font-mono text-xs p-3 rounded-lg border border-slate-300 bg-slate-50 text-slate-800 focus:outline-none focus:ring-2 focus:ring-slate-900"
              />
            </div>
            <div className="px-5 py-3 border-t border-slate-200 flex items-center justify-end gap-2">
              <button
                onClick={() => setEditorOpen(false)}
                className="px-3 py-1.5 rounded-lg text-xs font-medium bg-white border border-slate-300 text-slate-700 hover:bg-slate-100"
              >
                取消
              </button>
              <button
                onClick={() => handleSaveEditorTemplate(true)}
                className="px-3 py-1.5 rounded-lg text-xs font-medium bg-slate-100 border border-slate-300 text-slate-800 hover:bg-slate-200"
              >
                另存为新模板
              </button>
              <button
                onClick={() => handleSaveEditorTemplate(false)}
                className="px-3.5 py-1.5 rounded-lg text-xs font-medium bg-slate-900 text-white hover:bg-slate-700"
              >
                保存并应用到相图
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

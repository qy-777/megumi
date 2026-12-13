/**
 * Generalized 1D / 2D Parameter Sweeper with Statistical Critical-Band Detection
 * (Zero UI Dependencies)
 *
 * Computes mean score AND standard error (SE) for every policy at each (x, y) cell.
 * Uses CRN Paired Difference SE: `meanDiff < zThreshold * SE(diff_r)` across paired seeds
 * (default zThreshold = 1.96) to mark statistically indistinguishable critical-band cells ('.').
 */

import { runEpisode } from './engine.js';
import { NamedPolicyEntry, ScenarioConfig } from './types.js';

export interface SweepAxisConfig {
  /** Dot-path (or array of dot-paths) into ScenarioConfig */
  path: string | string[];
  label: string;
  values: number[];
  /** Optional custom atomic updater (e.g. for complementary populationPool weights across multiple peers) */
  apply?: (scenario: ScenarioConfig, value: number) => void;
}

function applyAxisValue(scenario: ScenarioConfig, axis: SweepAxisConfig, value: number): void {
  if (axis.apply) {
    axis.apply(scenario, value);
    return;
  }
  const paths = Array.isArray(axis.path) ? axis.path : [axis.path];
  for (const p of paths) {
    setByDotPath(scenario, p, value);
  }
}

export interface PolicyMetrics {
  policyId: string;
  shortCode: string;
  /** Subjective utility mean (policy-maker's internal utilityFn) */
  meanScore: number;
  seScore: number;
  /** Objective ground-truth win rate */
  winRate: number;
  ruinRate: number;
  /** Failure reason breakdown ratios summing to (1 - winRate), e.g. { '被情敌截胡': 0.35, '时间/预算耗尽': 0.25 } */
  ruinReasons: Record<string, number>;
  meanBudgetSpent: number;
  /** Mean score of EVERY agent in the system under this policy */
  agentMeanScores: Record<string, number>;
  /** Sum of mean scores across all agents (group social welfare) */
  groupWelfare: number;
}

export interface SweepCellResult {
  x: number;
  y?: number;
  metrics: Record<string, PolicyMetrics>;
  dominantPolicyId: string;
  dominantShortCode: string;
  dominantScore: number;
  isCriticalBand: boolean;
}

export interface SweepOptions {
  monteCarloRuns?: number;
  baseSeed?: number;
  /** Critical-band z-threshold (default 1.96 for 95% confidence) */
  zThreshold?: number;
  /** Symbol emitted in ASCII phase diagram for critical/indistinguishable cells (default '.') */
  criticalSymbol?: string;
  /** Ranking criterion for 2D phase-diagram territory: 'score' (default EV) or 'winRate' (pure success rate) */
  rankBy?: 'score' | 'winRate';
}

export interface Sweep2DResult {
  xAxis: SweepAxisConfig;
  yAxis: SweepAxisConfig;
  /** grid[yIdx][xIdx] */
  grid: SweepCellResult[][];
  policyPool: NamedPolicyEntry[];
  criticalSymbol: string;
  zThreshold: number;
  elapsedMs: number;
}

/**
 * Deep-clone a ScenarioConfig while preserving function references (policyFn, objective fns).
 */
export function cloneScenario(obj: unknown): unknown {
  if (obj === null || typeof obj !== 'object') return obj;
  if (typeof obj === 'function') return obj;
  if (Array.isArray(obj)) return obj.map((item) => cloneScenario(item));
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(obj as Record<string, unknown>)) {
    out[k] = typeof v === 'function' ? v : cloneScenario(v);
  }
  return out;
}

/**
 * Parse a dot-path with optional array indices like "agents[0].actionSpace[1].cost"
 * into segments: ["agents", 0, "actionSpace", 1, "cost"].
 */
function parseDotPath(path: string): Array<string | number> {
  const segments: Array<string | number> = [];
  const regex = /([^.[\]]+)|\[(\d+)\]/g;
  let match: RegExpExecArray | null;
  while ((match = regex.exec(path)) !== null) {
    if (match[1] !== undefined) {
      segments.push(match[1]);
    } else if (match[2] !== undefined) {
      segments.push(Number(match[2]));
    }
  }
  if (segments.length === 0) {
    throw new Error(`Invalid dot-path: "${path}"`);
  }
  return segments;
}

/**
 * Set a numeric value at a dot-path inside an object.
 * Safely expands scalar `penetration` into `{ out: oldVal, base: oldVal, in: oldVal }`
 * when a sweep path targets a sub-property (e.g. `agents[0].actionSpace[1].penetration.in`).
 */
export function setByDotPath(target: unknown, path: string, value: number): void {
  const segments = parseDotPath(path);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  let cur: any = target;
  for (let i = 0; i < segments.length - 1; i++) {
    const seg = segments[i];
    const nextSeg = segments[i + 1];
    if (
      seg === 'penetration' &&
      typeof cur[seg] === 'number' &&
      (nextSeg === 'out' || nextSeg === 'base' || nextSeg === 'in')
    ) {
      const oldVal = cur[seg];
      cur[seg] = { out: oldVal, base: oldVal, in: oldVal };
    } else if (cur[seg] === undefined || cur[seg] === null) {
      cur[seg] = typeof nextSeg === 'number' ? [] : {};
    }
    cur = cur[seg];
  }
  cur[segments[segments.length - 1]] = value;
}

/** Evaluate all policies in policyPool at a single scenario configuration */
export function evaluateCell(
  baseScenario: ScenarioConfig,
  options: SweepOptions = {}
): SweepCellResult {
  const monteCarloRuns = options.monteCarloRuns ?? 200;
  const baseSeed = options.baseSeed ?? 1000;
  const zThreshold = options.zThreshold ?? 1.96;
  const criticalSymbol = options.criticalSymbol ?? '.';
  const rankBy = options.rankBy ?? 'score';

  const focalIdx = baseScenario.focalAgentIndex ?? 0;
  const focalId = baseScenario.agents[focalIdx].id;
  const metrics: Record<string, PolicyMetrics> = {};
  const ranked: PolicyMetrics[] = [];
  const trialScoresByPolicy: Record<string, number[]> = {};
  const trialWinsByPolicy: Record<string, number[]> = {};

  for (let pIdx = 0; pIdx < baseScenario.policyPool.length; pIdx++) {
    const entry = baseScenario.policyPool[pIdx];
    const scenarioForPolicy = cloneScenario(baseScenario) as ScenarioConfig;
    scenarioForPolicy.agents[focalIdx].policyId = entry.id;
    scenarioForPolicy.agents[focalIdx].policyFn = entry.policyFn;
    if (entry.visibility) {
      scenarioForPolicy.agents[focalIdx].visibility = entry.visibility;
    }

    let sumScore = 0;
    let sumScoreSq = 0;
    let sumWins = 0;
    let sumRuins = 0;
    let sumBudget = 0;
    const trialScores = new Array<number>(monteCarloRuns);
    const trialWins = new Array<number>(monteCarloRuns);
    const reasonCounts: Record<string, number> = {};
    const sumAgentScores: Record<string, number> = {};
    for (const ag of scenarioForPolicy.agents) sumAgentScores[ag.id] = 0;

    for (let r = 0; r < monteCarloRuns; r++) {
      const ep = runEpisode(scenarioForPolicy, baseSeed + r * 9973);
      const res = ep.settlements[focalId];
      trialScores[r] = res.score;
      trialWins[r] = res.won ? 1 : 0;
      sumScore += res.score;
      sumScoreSq += res.score * res.score;
      if (res.won) sumWins += 1;
      if (res.ruined) sumRuins += 1;
      if (res.ruinReason) {
        reasonCounts[res.ruinReason] = (reasonCounts[res.ruinReason] ?? 0) + 1;
      }
      sumBudget += res.budgetSpent;
      for (const ag of scenarioForPolicy.agents) {
        sumAgentScores[ag.id] += ep.settlements[ag.id].score;
      }
    }

    const ruinReasons: Record<string, number> = {};
    for (const [k, cnt] of Object.entries(reasonCounts)) {
      ruinReasons[k] = cnt / monteCarloRuns;
    }

    trialScoresByPolicy[entry.id] = trialScores;
    trialWinsByPolicy[entry.id] = trialWins;

    const meanScore = sumScore / monteCarloRuns;
    const variance =
      monteCarloRuns > 1
        ? Math.max(0, (sumScoreSq - monteCarloRuns * meanScore * meanScore) / (monteCarloRuns - 1))
        : 0;
    const seScore = Math.sqrt(variance / monteCarloRuns);

    const agentMeanScores: Record<string, number> = {};
    let groupWelfare = 0;
    for (const ag of scenarioForPolicy.agents) {
      const avg = sumAgentScores[ag.id] / monteCarloRuns;
      agentMeanScores[ag.id] = avg;
      groupWelfare += avg;
    }

    const pm: PolicyMetrics = {
      policyId: entry.id,
      shortCode: entry.shortCode,
      meanScore,
      seScore,
      winRate: sumWins / monteCarloRuns,
      ruinRate: sumRuins / monteCarloRuns,
      ruinReasons,
      meanBudgetSpent: sumBudget / monteCarloRuns,
      agentMeanScores,
      groupWelfare,
    };
    metrics[entry.id] = pm;
    ranked.push(pm);
  }

  // Only executable human/solver policies (NOT omniscient oracle benchmarks) compete for 2D phase-diagram territory!
  const phaseCompetitors = ranked.filter((pm) => {
    const entry = baseScenario.policyPool.find((p) => p.id === pm.policyId);
    return entry?.category !== 'oracle';
  });
  const poolToRank = phaseCompetitors.length > 0 ? phaseCompetitors : ranked;
  poolToRank.sort((a, b) => (rankBy === 'winRate' ? b.winRate - a.winRate : b.meanScore - a.meanScore));
  const best = poolToRank[0];
  const second = poolToRank[1];

  // Paired Difference Standard Error (CRN Paired SE) on either score or winRate
  let isCriticalBand = false;
  if (best && second) {
    const s1 = rankBy === 'winRate' ? trialWinsByPolicy[best.policyId] : trialScoresByPolicy[best.policyId];
    const s2 = rankBy === 'winRate' ? trialWinsByPolicy[second.policyId] : trialScoresByPolicy[second.policyId];
    const meanDiff = rankBy === 'winRate' ? best.winRate - second.winRate : best.meanScore - second.meanScore;
    let sumDiffSq = 0;
    for (let r = 0; r < monteCarloRuns; r++) {
      const d = s1[r] - s2[r] - meanDiff;
      sumDiffSq += d * d;
    }
    const varDiff = monteCarloRuns > 1 ? sumDiffSq / (monteCarloRuns - 1) : 0;
    const seDiff = Math.sqrt(varDiff / monteCarloRuns);
    if (meanDiff <= 1e-12 || meanDiff < zThreshold * seDiff) {
      isCriticalBand = true;
    }
  }

  return {
    x: 0,
    metrics,
    dominantPolicyId: isCriticalBand ? 'CRITICAL_BAND' : best?.policyId ?? '',
    dominantShortCode: isCriticalBand ? criticalSymbol : best?.shortCode ?? '?',
    dominantScore: best?.meanScore ?? 0,
    isCriticalBand,
  };
}

/** Run a 1D parameter sweep along xAxis */
export function runSweep1D(
  scenario: ScenarioConfig,
  xAxis: SweepAxisConfig,
  options: SweepOptions = {}
): SweepCellResult[] {
  const baseSeed = options.baseSeed ?? 2025;
  return xAxis.values.map((xVal, xIdx) => {
    const cloned = cloneScenario(scenario) as ScenarioConfig;
    applyAxisValue(cloned, xAxis, xVal);
    const cell = evaluateCell(cloned, { ...options, baseSeed: baseSeed + xIdx * 101 });
    cell.x = xVal;
    return cell;
  });
}

/** Run a 2D parameter sweep over (xAxis, yAxis) */
export function runSweep2D(
  scenario: ScenarioConfig,
  xAxis: SweepAxisConfig,
  yAxis: SweepAxisConfig,
  options: SweepOptions = {}
): Sweep2DResult {
  const t0 = performance.now();
  const baseSeed = options.baseSeed ?? 2025;
  const zThreshold = options.zThreshold ?? 1.96;
  const criticalSymbol = options.criticalSymbol ?? '.';
  const grid: SweepCellResult[][] = [];

  for (let yIdx = 0; yIdx < yAxis.values.length; yIdx++) {
    const yVal = yAxis.values[yIdx];
    const row: SweepCellResult[] = [];
    for (let xIdx = 0; xIdx < xAxis.values.length; xIdx++) {
      const xVal = xAxis.values[xIdx];
      const cloned = cloneScenario(scenario) as ScenarioConfig;
      applyAxisValue(cloned, xAxis, xVal);
      applyAxisValue(cloned, yAxis, yVal);

      const cell = evaluateCell(cloned, {
        ...options,
        baseSeed: baseSeed + yIdx * 1009 + xIdx * 101,
      });
      cell.x = xVal;
      cell.y = yVal;
      row.push(cell);
    }
    grid.push(row);
  }

  const elapsedMs = performance.now() - t0;
  return {
    xAxis,
    yAxis,
    grid,
    policyPool: scenario.policyPool,
    criticalSymbol,
    zThreshold,
    elapsedMs,
  };
}

/**
 * Generalized 1D / 2D Parameter Sweeper (Zero UI Dependencies)
 *
 * Supports dynamic dot-path overrides (e.g. "environment.baseKernel.tau",
 * "agents[0].actionSpace[2].cost") bound to X/Y axes, running Monte Carlo
 * trials across policyPool at each grid coordinate.
 */

import { runEpisode } from './engine.js';
import { NamedPolicyEntry, ScenarioConfig } from './types.js';

export interface SweepAxisConfig {
  /** Dot-path into ScenarioConfig, e.g. "environment.baseKernel.tau" or "agents[0].actionSpace[2].cost" */
  path: string;
  label: string;
  values: number[];
}

export interface PolicyMetrics {
  policyId: string;
  shortCode: string;
  meanScore: number;
  winRate: number;
  ruinRate: number;
  meanBudgetSpent: number;
}

export interface SweepCellResult {
  x: number;
  y?: number;
  metrics: Record<string, PolicyMetrics>;
  dominantPolicyId: string;
  dominantShortCode: string;
  dominantScore: number;
}

export interface Sweep2DResult {
  xAxis: SweepAxisConfig;
  yAxis: SweepAxisConfig;
  /** grid[yIdx][xIdx] */
  grid: SweepCellResult[][];
  policyPool: NamedPolicyEntry[];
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

/** Set a numeric value at a dot-path inside an object */
export function setByDotPath(target: unknown, path: string, value: number): void {
  const segments = parseDotPath(path);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  let cur: any = target;
  for (let i = 0; i < segments.length - 1; i++) {
    const seg = segments[i];
    if (cur[seg] === undefined || cur[seg] === null) {
      cur[seg] = typeof segments[i + 1] === 'number' ? [] : {};
    }
    cur = cur[seg];
  }
  cur[segments[segments.length - 1]] = value;
}

/** Evaluate all policies in policyPool at a single scenario configuration */
export function evaluateCell(
  baseScenario: ScenarioConfig,
  monteCarloRuns: number,
  baseSeed = 1000
): SweepCellResult {
  const focalIdx = baseScenario.focalAgentIndex ?? 0;
  const focalId = baseScenario.agents[focalIdx].id;
  const metrics: Record<string, PolicyMetrics> = {};

  let bestPolicyId = '';
  let bestShortCode = '?';
  let bestScore = -Infinity;

  for (let pIdx = 0; pIdx < baseScenario.policyPool.length; pIdx++) {
    const entry = baseScenario.policyPool[pIdx];
    const scenarioForPolicy = cloneScenario(baseScenario) as ScenarioConfig;
    scenarioForPolicy.agents[focalIdx].policyId = entry.id;
    scenarioForPolicy.agents[focalIdx].policyFn = entry.policyFn;

    let sumScore = 0;
    let sumWins = 0;
    let sumRuins = 0;
    let sumBudget = 0;

    for (let r = 0; r < monteCarloRuns; r++) {
      // Paired common random numbers across policies for low-variance comparison
      const ep = runEpisode(scenarioForPolicy, baseSeed + r * 9973);
      const res = ep.settlements[focalId];
      sumScore += res.score;
      if (res.won) sumWins += 1;
      if (res.ruined) sumRuins += 1;
      sumBudget += res.budgetSpent;
    }

    const meanScore = sumScore / monteCarloRuns;
    metrics[entry.id] = {
      policyId: entry.id,
      shortCode: entry.shortCode,
      meanScore,
      winRate: sumWins / monteCarloRuns,
      ruinRate: sumRuins / monteCarloRuns,
      meanBudgetSpent: sumBudget / monteCarloRuns,
    };

    if (meanScore > bestScore) {
      bestScore = meanScore;
      bestPolicyId = entry.id;
      bestShortCode = entry.shortCode;
    }
  }

  return {
    x: 0,
    metrics,
    dominantPolicyId: bestPolicyId,
    dominantShortCode: bestShortCode,
    dominantScore: bestScore,
  };
}

/** Run a 1D parameter sweep along xAxis */
export function runSweep1D(
  scenario: ScenarioConfig,
  xAxis: SweepAxisConfig,
  monteCarloRuns = 200,
  baseSeed = 2025
): SweepCellResult[] {
  return xAxis.values.map((xVal, xIdx) => {
    const cloned = cloneScenario(scenario) as ScenarioConfig;
    setByDotPath(cloned, xAxis.path, xVal);
    const cell = evaluateCell(cloned, monteCarloRuns, baseSeed + xIdx * 101);
    cell.x = xVal;
    return cell;
  });
}

/** Run a 2D parameter sweep over (xAxis, yAxis) */
export function runSweep2D(
  scenario: ScenarioConfig,
  xAxis: SweepAxisConfig,
  yAxis: SweepAxisConfig,
  monteCarloRuns = 200,
  baseSeed = 2025
): Sweep2DResult {
  const t0 = performance.now();
  const grid: SweepCellResult[][] = [];

  for (let yIdx = 0; yIdx < yAxis.values.length; yIdx++) {
    const yVal = yAxis.values[yIdx];
    const row: SweepCellResult[] = [];
    for (let xIdx = 0; xIdx < xAxis.values.length; xIdx++) {
      const xVal = xAxis.values[xIdx];
      const cloned = cloneScenario(scenario) as ScenarioConfig;
      setByDotPath(cloned, xAxis.path, xVal);
      setByDotPath(cloned, yAxis.path, yVal);

      const cell = evaluateCell(
        cloned,
        monteCarloRuns,
        baseSeed + yIdx * 1009 + xIdx * 101
      );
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
    elapsedMs,
  };
}

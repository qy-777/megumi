/**
 * Information-Constrained Policy Solvers (Zero UI Dependencies)
 *
 * Strictly operates under `visibility: 'standard'` (NO omniscient peeking!):
 * 1. Human Executable Optimal Solver: searches over an interpretable parameterized
 *    human strategy family (k_improve x mode x pos_threshold) U {withdraw}.
 * 2. Pure Constrained-Optimal Solver: searches a finer belief- & horizon-adaptive
 *    threshold policy space under the exact same fog-of-war constraints.
 */

import { runEpisode } from './engine.js';
import { cloneScenario } from './sweeper.js';
import { PolicyFn, ScenarioConfig } from './types.js';

export interface SolverCandidateResult {
  label: string;
  meanScore: number;
  winRate: number;
  ruinRate: number;
  meanBudgetSpent: number;
}

export interface DualSolverResult {
  humanOptimal: SolverCandidateResult;
  pureOptimal: SolverCandidateResult;
  candidatesEvaluated: number;
  elapsedMs: number;
}

function evalPolicy(
  baseScenario: ScenarioConfig,
  policyFn: PolicyFn,
  label: string,
  monteCarloRuns: number,
  baseSeed: number
): SolverCandidateResult {
  const focalIdx = baseScenario.focalAgentIndex ?? 0;
  const focalId = baseScenario.agents[focalIdx].id;
  const sc = cloneScenario(baseScenario) as ScenarioConfig;
  sc.agents[focalIdx].policyId = label;
  sc.agents[focalIdx].policyFn = policyFn;
  sc.agents[focalIdx].visibility = 'standard'; // Strictly enforce fog-of-war!

  let sumScore = 0;
  let sumWins = 0;
  let sumRuins = 0;
  let sumBudget = 0;

  for (let r = 0; r < monteCarloRuns; r++) {
    const ep = runEpisode(sc, baseSeed + r * 9973);
    const res = ep.settlements[focalId];
    sumScore += res.score;
    if (res.won) sumWins += 1;
    if (res.ruined) sumRuins += 1;
    sumBudget += res.budgetSpent;
  }

  return {
    label,
    meanScore: sumScore / monteCarloRuns,
    winRate: sumWins / monteCarloRuns,
    ruinRate: sumRuins / monteCarloRuns,
    meanBudgetSpent: sumBudget / monteCarloRuns,
  };
}

/**
 * Helper: pick action IDs safely from the scenario's generalized actionSpace.
 */
function resolveActionIds(sc: ScenarioConfig) {
  const acts = sc.agents[sc.focalAgentIndex ?? 0].actionSpace;
  const withdrawId = acts.find((a) => a.isTerminal && (typeof a.cost === 'number' ? a.cost === 0 : Object.values(a.cost).every((v) => v === 0)))?.id ?? acts[0].id;
  const improveId = acts.find((a) => a.selfEffects?.deltaOutBeta)?.id;
  const commitId = acts.find((a) => a.id.includes('commit') || a.id.includes('sincere') || a.id.includes('proof'))?.id ?? acts[acts.length - 1].id;
  const probeId = acts.find((a) => a.id.includes('date') || a.id.includes('probe') || a.id.includes('casual') || a.id.includes('invite'))?.id ?? acts[Math.min(2, acts.length - 1)].id;
  const targetIds = sc.agents.filter((a, idx) => idx !== (sc.focalAgentIndex ?? 0) && !a.id.startsWith('rival') && !a.id.startsWith('bg')).map((a) => a.id);
  return { withdrawId, improveId, commitId, probeId, targetIds: targetIds.length > 0 ? targetIds : [sc.agents[1].id] };
}

/**
 * Run both Human-Executable Optimal Solver and Pure Belief-Adaptive Optimal Solver
 * under strict `visibility: 'standard'`.
 */
export function runDualConstrainedSolver(
  scenario: ScenarioConfig,
  rankBy: 'score' | 'winRate' = 'score',
  monteCarloRuns = 150,
  baseSeed = 4040
): DualSolverResult {
  const t0 = performance.now();
  const { withdrawId, improveId, commitId, probeId, targetIds } = resolveActionIds(scenario);

  const isBetter = (a: SolverCandidateResult, b: SolverCandidateResult) =>
    rankBy === 'winRate' ? a.winRate > b.winRate : a.meanScore > b.meanScore;

  // 1. Human-Executable Space: scenario's own executable policyPool U (kImprove x mode x posThresh) U {withdraw}
  const humanResults: SolverCandidateResult[] = [];
  for (const entry of scenario.policyPool) {
    if (entry.category !== 'oracle') {
      humanResults.push(evalPolicy(scenario, entry.policyFn, entry.name, monteCarloRuns, baseSeed));
    }
  }
  humanResults.push(
    evalPolicy(scenario, () => ({ targetId: targetIds[0], actionId: withdrawId }), '佛系撤退', monteCarloRuns, baseSeed)
  );

  const kOptions = improveId ? [0, 1, 2] : [0];
  const modes: Array<'focus' | 'multi'> = targetIds.length > 1 ? ['focus', 'multi'] : ['focus'];
  const posThresholds = [1, 2, 3];

  for (const kImp of kOptions) {
    for (const mode of modes) {
      for (const mPos of posThresholds) {
        const label = `${kImp > 0 ? `先修炼${kImp}轮 + ` : '直接开局 + '}${mode === 'multi' ? '多线择优' : '单点聚焦'} + ${mPos}次积极后推进`;
        const fn: PolicyFn = (s, h) => {
          if (improveId && s.t < kImp) return { targetId: targetIds[0], actionId: improveId };
          if (mode === 'multi' && s.t === kImp) {
            return targetIds.map((tid) => ({ targetId: tid, actionId: probeId }));
          }
          const scored = (mode === 'multi' ? targetIds : [targetIds[0]]).map((tid) => ({
            tid,
            pos: h.filter((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 2).length,
          }));
          scored.sort((a, b) => b.pos - a.pos);
          const bestTid = scored[0].tid;
          if (scored[0].pos >= mPos || s.t >= Math.min(scenario.horizonT - 1, kImp + mPos + 1)) {
            return { targetId: bestTid, actionId: commitId };
          }
          return { targetId: bestTid, actionId: probeId };
        };
        humanResults.push(evalPolicy(scenario, fn, label, monteCarloRuns, baseSeed));
      }
    }
  }

  let humanOptimal = humanResults[0];
  for (const r of humanResults) {
    if (isBetter(r, humanOptimal)) humanOptimal = r;
  }

  // 2. Pure Constrained-Optimal Space: finer belief-threshold & horizon-adaptive policies (still strictly standard visibility!)
  const pureResults: SolverCandidateResult[] = [...humanResults];
  const commitBeliefs = [0.55, 0.70, 0.85];
  const stopBeliefs = [0.15, 0.30];

  for (const kImp of kOptions) {
    for (const cb of commitBeliefs) {
      for (const sb of stopBeliefs) {
        const label = `纯信念最优(修炼${kImp}轮, 推进阈值${cb}, 止损阈值${sb})`;
        const fn: PolicyFn = (s, _h, ctx) => {
          if (improveId && s.t < kImp) return { targetId: targetIds[0], actionId: improveId };
          const rankedTargets = targetIds
            .map((tid) => ({ tid, b: s.beliefs[tid] ?? 0.5 }))
            .sort((a, b) => b.b - a.b);
          const top = rankedTargets[0];
          if (top.b >= cb || (ctx.horizonT - s.t <= 1 && top.b >= 0.45)) {
            return { targetId: top.tid, actionId: commitId };
          }
          if (top.b <= sb) {
            return { targetId: top.tid, actionId: withdrawId };
          }
          return { targetId: top.tid, actionId: probeId };
        };
        pureResults.push(evalPolicy(scenario, fn, label, monteCarloRuns, baseSeed));
      }
    }
  }

  let pureOptimal = pureResults[0];
  for (const r of pureResults) {
    if (isBetter(r, pureOptimal)) pureOptimal = r;
  }

  return {
    humanOptimal,
    pureOptimal,
    candidatesEvaluated: pureResults.length,
    elapsedMs: performance.now() - t0,
  };
}

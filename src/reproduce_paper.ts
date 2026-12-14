/**
 * One-Command Reproducibility Suite for GitHub + arXiv v1 (`npm run reproduce`)
 *
 * Executes three standardized experimental groups:
 * - Group 0 (Baseline Degeneration): Verifies exact convergence to Proposition 1 analytical closed-form
 *   under noiseless T=1 degeneration, and prior consistency under noiseless Megumi degeneration.
 * - Group 1 (Core Perturbation Phase Diagrams): 2D sweeps with CRN Paired-SE critical bands ('.') on
 *   the Low-SNR / Flat-Affect Benchmark (Flagship 2: xi_A x beta_out and p_rare x N_cand).
 * - Group 2 (Key Increment Ablations): ON vs OFF controlled comparisons for:
 *     (A) Per-layer Face-to-Face Penetration (delta_k ON vs delta_k = 0)
 *     (B) State-Dependent Emotional Fatigue (fatigueDecay = 0.35 vs 0)
 */

import { evaluateCell, runSweep2D } from './core/sweeper.js';
import { ScenarioConfig } from './core/types.js';
import { MEGUMI_RARE_TRAIT_TEMPLATE } from './scenarios/megumi_rare_trait.js';
import { V2_TEMPLATES } from './scenarios/v2_orthogonal_suite.js';

const MC_RUNS = 300;
const BASE_SEED = 2026;

function print2DMap(
  title: string,
  res: ReturnType<typeof runSweep2D>,
  showPreempt = false
) {
  console.log(`\n=== ${title} (MC=${MC_RUNS}, ${res.elapsedMs.toFixed(0)} ms) ===`);
  console.log(`X: ${res.xAxis.label} | Y: ${res.yAxis.label}`);
  console.log(`Y\\X\t${res.xAxis.values.join('\t\t')}`);
  for (let yi = res.yAxis.values.length - 1; yi >= 0; yi--) {
    const row = res.grid[yi].map((cell) => {
      const best = Object.values(cell.metrics).sort((a, b) => b.winRate - a.winRate)[0];
      if (!showPreempt) {
        return `${cell.dominantShortCode} ${(best.winRate * 100).toFixed(0)}%`;
      }
      const pre = Object.entries(best.ruinReasons)
        .filter(([k]) => k.includes('截胡'))
        .reduce((s, [, v]) => s + v, 0);
      return `${cell.dominantShortCode} ${(best.winRate * 100).toFixed(0)}%(截${(pre * 100).toFixed(0)}%)`;
    });
    console.log(`${res.yAxis.values[yi]}\t${row.join('\t')}`);
  }
}

function summarizeGrid(res: ReturnType<typeof runSweep2D>) {
  let sumWin = 0;
  let criticalCount = 0;
  let totalCells = 0;
  const domCounts: Record<string, number> = {};
  for (const row of res.grid) {
    for (const cell of row) {
      totalCells += 1;
      if (cell.isCriticalBand) criticalCount += 1;
      domCounts[cell.dominantShortCode] = (domCounts[cell.dominantShortCode] ?? 0) + 1;
      const best = Object.values(cell.metrics).sort((a, b) => b.winRate - a.winRate)[0];
      sumWin += best.winRate;
    }
  }
  return {
    meanBestWinRate: sumWin / totalCells,
    criticalRatio: criticalCount / totalCells,
    domCounts,
  };
}

// ============================================================================
// GROUP 0: Baseline Degeneration Verification (Noiseless Analytical Check)
// ============================================================================
console.log('======================================================================');
console.log('GROUP 0: BASELINE DEGENERATION VERIFICATION');
console.log('======================================================================');

// 0A: Proposition 1 closed-form check on V2_7_cliff_exploiter_pool (noiseless T=1 degeneration)
const v2Cliff = V2_TEMPLATES.find((t) => t.id === 'V2_7_cliff_exploiter_pool')!;
const sc0A = v2Cliff.buildScenario();
sc0A.horizonT = 1;
sc0A.environment.baseKernel.enabled = false;
sc0A.agents[0].outKernel.enabled = false;
sc0A.agents[1].inKernel.enabled = false;
const cell0A = evaluateCell(sc0A, { monteCarloRuns: 500, baseSeed: BASE_SEED, rankBy: 'score' });
console.log('[0A] Noiseless T=1 Cliff Degeneration (500 MC):');
for (const m of Object.values(cell0A.metrics)) {
  console.log(`  [${m.shortCode}] meanScore=${m.meanScore.toFixed(2)} ± ${m.seScore.toFixed(2)} | winRate=${(m.winRate * 100).toFixed(1)}%`);
}

// 0B: Noiseless Megumi N=3 degeneration (zero noise, zero fatigue)
const tmpl = MEGUMI_RARE_TRAIT_TEMPLATE;
const getK = (p: string) => tmpl.knobs.find((k) => k.path === p)!;
const sc0B = tmpl.buildScenario();
getK('pool_size_N').apply!(sc0B, 3);
sc0B.environment.baseKernel.enabled = false;
for (const ag of sc0B.agents) {
  ag.outKernel.enabled = false;
  ag.inKernel.enabled = false;
  ag.outKernelFn = undefined;
  ag.inKernelFn = undefined;
}
const cell0B = evaluateCell(sc0B, { monteCarloRuns: 400, baseSeed: BASE_SEED, rankBy: 'winRate' });
console.log('\n[0B] Noiseless Low-SNR Benchmark Degeneration (N=3, zero noise/fatigue, 400 MC):');
for (const m of Object.values(cell0B.metrics).sort((a, b) => b.winRate - a.winRate)) {
  console.log(`  [${m.shortCode}] winRate=${(m.winRate * 100).toFixed(1)}% | reasons=${JSON.stringify(m.ruinReasons)}`);
}

// ============================================================================
// GROUP 1: Core Perturbation Field 2D Phase Diagrams
// ============================================================================
console.log('\n======================================================================');
console.log('GROUP 1: CORE PERTURBATION FIELD 2D PHASE DIAGRAMS');
console.log('======================================================================');

const sc1A = tmpl.buildScenario();
const xXi = getK('protagonist_xi_A');
const yBeta = getK('agents[0].outKernel.beta');
const res1A = runSweep2D(
  sc1A,
  { path: xXi.path, label: xXi.label, values: xXi.sweepValues!, apply: xXi.apply },
  { path: yBeta.path, label: yBeta.label, values: yBeta.sweepValues!, apply: yBeta.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);
print2DMap('Group 1A: Low-SNR Benchmark (xi_A x beta_out, N=6, p_rare=0.15, kappa=1.5)', res1A, true);

const sc1B = tmpl.buildScenario();
const xPrare = getK('population_p_rare');
const yN = getK('pool_size_N');
const res1B = runSweep2D(
  sc1B,
  { path: xPrare.path, label: xPrare.label, values: xPrare.sweepValues!, apply: xPrare.apply },
  { path: yN.path, label: yN.label, values: yN.sweepValues!, apply: yN.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);
print2DMap('Group 1B: Waiting Window (p_rare x N_cand, xi_A=0.75, beta_out=2.35, kappa=1.5)', res1B, true);

// ============================================================================
// GROUP 2: Key Increment Ablation Studies (ON vs OFF)
// ============================================================================
console.log('\n======================================================================');
console.log('GROUP 2: KEY INCREMENT ABLATION STUDIES (ON vs OFF)');
console.log('======================================================================');

// Ablation A: Per-layer Face-to-Face Penetration (delta_k ON vs delta_k = 0 symmetrically across ALL agents & populationPool!)
const scAblA = tmpl.buildScenario();
const disablePenetration = (sc: ScenarioConfig) => {
  for (const ag of sc.agents) {
    for (const act of ag.actionSpace) {
      act.penetration = 0;
    }
    if (ag.populationPool) {
      for (const item of ag.populationPool) {
        if (item.variant.actionSpace) {
          for (const act of item.variant.actionSpace) {
            act.penetration = 0;
          }
        }
      }
    }
  }
};
disablePenetration(scAblA);
const resAblA = runSweep2D(
  scAblA,
  {
    path: xXi.path,
    label: xXi.label,
    values: xXi.sweepValues!,
    apply: (s, v) => {
      xXi.apply!(s, v);
      disablePenetration(s);
    },
  },
  { path: yBeta.path, label: yBeta.label, values: yBeta.sweepValues!, apply: yBeta.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);
print2DMap('Group 2A [ABLATION OFF]: Penetration delta_k = 0 (xi_A x beta_out)', resAblA, false);

// Ablation B: State-Dependent Emotional Fatigue (fatigueDecay ON vs OFF)
const scAblB = tmpl.buildScenario();
for (const ag of scAblB.agents) {
  ag.outKernelFn = undefined;
  ag.inKernelFn = undefined;
}
const resAblB = runSweep2D(
  scAblB,
  { path: xXi.path, label: xXi.label, values: xXi.sweepValues!, apply: xXi.apply },
  { path: yBeta.path, label: yBeta.label, values: yBeta.sweepValues!, apply: yBeta.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);
print2DMap('Group 2B [ABLATION OFF]: Emotional Fatigue = 0 (xi_A x beta_out)', resAblB, false);

// Ablation C: Target Flat-Affect / Shyness Potential Bias (ONLY zero h[1] = 0.6 -> 0, preserving all other h entries!)
const scAblC = tmpl.buildScenario();
const clearMegumiBias = (sc: ScenarioConfig) => {
  for (const ag of sc.agents) {
    if (ag.fixedTrueState === 2 && ag.outKernel && ag.outKernel.h) {
      const nextH = [...ag.outKernel.h];
      nextH[1] = 0;
      ag.outKernel = { ...ag.outKernel, h: nextH };
    }
  }
};
clearMegumiBias(scAblC);
const resAblC = runSweep2D(
  scAblC,
  {
    path: xXi.path,
    label: xXi.label,
    values: xXi.sweepValues!,
    apply: (s, v) => {
      xXi.apply!(s, v);
      clearMegumiBias(s);
    },
  },
  { path: yBeta.path, label: yBeta.label, values: yBeta.sweepValues!, apply: yBeta.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);
print2DMap('Group 2C [ABLATION OFF]: Flat-Affect Shyness Bias h = 0 (xi_A x beta_out)', resAblC, false);

// Ablation D: Receiver High-Decoding Clarity (beta_in = 3.76 vs Low-Decoding beta_in = 1.2)
const scAblD = tmpl.buildScenario();
getK('megumi_in_beta').apply!(scAblD, 1.2);
const resAblD = runSweep2D(
  scAblD,
  { path: xXi.path, label: xXi.label, values: xXi.sweepValues!, apply: xXi.apply },
  { path: yBeta.path, label: yBeta.label, values: yBeta.sweepValues!, apply: yBeta.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);
print2DMap('Group 2D [ABLATION LOW]: Low-Decoding Receiver beta_in = 1.2 (xi_A x beta_out)', resAblD, false);

// Ablation E: Environment Base Noise OFF (M_base = I)
const scAblE = tmpl.buildScenario();
scAblE.environment.baseKernel.enabled = false;
const resAblE = runSweep2D(
  scAblE,
  { path: xXi.path, label: xXi.label, values: xXi.sweepValues!, apply: xXi.apply },
  { path: yBeta.path, label: yBeta.label, values: yBeta.sweepValues!, apply: yBeta.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);

// Ablation F: Sender Output Noise OFF (M_out = I for player_A, testing Proposition 2 front-end impact)
const scAblF = tmpl.buildScenario();
scAblF.agents[0].outKernel.enabled = false;
scAblF.agents[0].outKernelFn = undefined;
const resAblF = runSweep2D(
  scAblF,
  { path: xXi.path, label: xXi.label, values: xXi.sweepValues!, apply: xXi.apply },
  { path: yBeta.path, label: yBeta.label, values: yBeta.sweepValues!, apply: yBeta.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);

// Ablation G: Rival Competition OFF (rivals withdraw immediately, isolating pure competition pressure)
const scAblG = tmpl.buildScenario();
for (const ag of scAblG.agents) {
  if (ag.id.startsWith('rival_')) {
    ag.policyFn = () => ({ targetId: 'target_1', actionId: 'withdraw' });
  }
}
const resAblG = runSweep2D(
  scAblG,
  { path: xXi.path, label: xXi.label, values: xXi.sweepValues!, apply: xXi.apply },
  { path: yBeta.path, label: yBeta.label, values: yBeta.sweepValues!, apply: yBeta.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);

// Ablation H: Receiver Bayesian Inversion OFF (preserves casual_social response tier so funnelPolicy S is NOT artificially broken!)
const scAblH = tmpl.buildScenario();
const disableInversion = (sc: ScenarioConfig) => {
  for (const ag of sc.agents) {
    if (ag.fixedTrueState === 2) {
      ag.policyFn = (s, h) => {
        const activeSuitors = ['player_A', 'rival_1', 'rival_2'].filter((sid) =>
          h.some((r) => r.direction === 'incoming' && r.peerId === sid)
        );
        if (activeSuitors.length === 0) return [];
        const scored = activeSuitors.map((sid, idx) => {
          const incoming = h.filter((r) => r.direction === 'incoming' && r.peerId === sid);
          const rawDeep = incoming.filter((r) => (r.observedOpponentActionIdx ?? 0) >= 3).length;
          const lastIdx = incoming[incoming.length - 1]?.observedOpponentActionIdx ?? 1;
          return { sid, score: rawDeep + ((s.t + idx) % activeSuitors.length) * 1e-6, rawDeep, lastIdx };
        });
        scored.sort((a, b) => b.score - a.score);
        if (scored[0].rawDeep >= 2) return { targetId: scored[0].sid, actionId: 'commit_push' };
        return scored.map((it, idx) => ({
          targetId: it.sid,
          actionId: it.lastIdx >= 3 && idx === 0 ? 'focused_date' : it.lastIdx >= 2 ? 'casual_social' : 'idle',
        }));
      };
    }
  }
};
disableInversion(scAblH);
const resAblH = runSweep2D(
  scAblH,
  {
    path: xXi.path,
    label: xXi.label,
    values: xXi.sweepValues!,
    apply: (s, v) => {
      xXi.apply!(s, v);
      disableInversion(s);
    },
  },
  { path: yBeta.path, label: yBeta.label, values: yBeta.sweepValues!, apply: yBeta.apply },
  { monteCarloRuns: MC_RUNS, baseSeed: BASE_SEED, zThreshold: 1.96, rankBy: 'winRate' }
);

// Structured Full 8-Axis Ablation Summary
const sumFull = summarizeGrid(res1A);
const sumNoPen = summarizeGrid(resAblA);
const sumNoFat = summarizeGrid(resAblB);
const sumNoShy = summarizeGrid(resAblC);
const sumLowDec = summarizeGrid(resAblD);
const sumNoBase = summarizeGrid(resAblE);
const sumNoOut = summarizeGrid(resAblF);
const sumNoRiv = summarizeGrid(resAblG);
const sumNoInv = summarizeGrid(resAblH);
console.log('\n=== FULL 8-AXIS ORTHOGONAL ABLATION SUMMARY (xi_A x beta_out, 25 cells, MC=300) ===');
for (const [name, s] of [
  ['FULL MODEL ', sumFull],
  ['NO PENETRAT', sumNoPen],
  ['NO BASE    ', sumNoBase],
  ['NO PLAYER_A OUT', sumNoOut],
  ['LOW DECODER', sumLowDec],
  ['NO SHY BIAS', sumNoShy],
  ['NO BAYESINV', sumNoInv],
  ['NO RIVALS  ', sumNoRiv],
  ['NO FATIGUE ', sumNoFat],
] as const) {
  const deltaPct = sumFull.meanBestWinRate > 0 ? ((s.meanBestWinRate - sumFull.meanBestWinRate) / sumFull.meanBestWinRate) * 100 : 0;
  console.log(
    `[${name}] meanBestWinRate=${(s.meanBestWinRate * 100).toFixed(2)}% (${deltaPct >= 0 ? '+' : ''}${deltaPct.toFixed(1)}%) | critical=${(s.criticalRatio * 100).toFixed(0)}% | dom=${JSON.stringify(s.domCounts)}`
  );
}

// ============================================================================
// GROUP 3: Standard Human Baseline & Key Anchor Sensitivity Checks
// ============================================================================
console.log('\n======================================================================');
console.log('GROUP 3: STANDARD HUMAN BASELINE & ANCHOR SENSITIVITY CHECKS');
console.log('======================================================================');

// 3A: Budget Multiplier kappa sensitivity (1.0 vs 1.5 vs 2.0) at baseline point (MC=1000 for tight SE)
for (const kap of [1.0, 1.5, 2.0]) {
  const scK = tmpl.buildScenario();
  getK('player_kappa').apply!(scK, kap);
  const cK = evaluateCell(scK, { monteCarloRuns: 1000, baseSeed: BASE_SEED, rankBy: 'winRate' });
  const top = Object.values(cK.metrics).sort((a, b) => b.winRate - a.winRate)[0];
  console.log(`[3A] kappa=${kap.toFixed(1)} -> dom=${cK.dominantShortCode} | best=${top.shortCode} (${(top.winRate * 100).toFixed(1)}%)`);
}

// 3B: Similarity Coupling rho0 sensitivity (0.2 vs 0.4 vs 0.6, MC=1000)
import { buildBandedSimilarity } from './core/standardHuman.js';
for (const rho of [0.2, 0.4, 0.6]) {
  const scR = tmpl.buildScenario();
  const sMat = buildBandedSimilarity(6, rho);
  scR.environment.baseKernel.S = sMat;
  for (const ag of scR.agents) {
    if (ag.outKernel) ag.outKernel.S = sMat;
    if (ag.inKernel) ag.inKernel.S = sMat;
  }
  const cR = evaluateCell(scR, { monteCarloRuns: 1000, baseSeed: BASE_SEED, rankBy: 'winRate' });
  const top = Object.values(cR.metrics).sort((a, b) => b.winRate - a.winRate)[0];
  console.log(`[3B] rho0=${rho.toFixed(1)}  -> dom=${cR.dominantShortCode} | best=${top.shortCode} (${(top.winRate * 100).toFixed(1)}%)`);
}

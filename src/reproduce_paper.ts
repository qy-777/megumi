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

// Ablation A: Per-layer Face-to-Face Penetration (delta_k ON vs delta_k = 0)
const scAblA = tmpl.buildScenario();
const disablePenetration = (sc: ScenarioConfig) => {
  for (const ag of sc.agents) {
    for (const act of ag.actionSpace) {
      act.penetration = 0;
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

// Ablation C: Target Flat-Affect / Shyness Potential Bias (h_idle = +0.6 ON vs h = 0 OFF)
const scAblC = tmpl.buildScenario();
const clearMegumiBias = (sc: ScenarioConfig) => {
  for (const ag of sc.agents) {
    if (ag.fixedTrueState === 2 && ag.outKernel) {
      ag.outKernel = { ...ag.outKernel, h: [0, 0, 0, 0, 0, 0] };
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

// Structured Ablation Summary
const sumFull = summarizeGrid(res1A);
const sumNoPen = summarizeGrid(resAblA);
const sumNoFat = summarizeGrid(resAblB);
const sumNoShy = summarizeGrid(resAblC);
const sumLowDec = summarizeGrid(resAblD);
console.log('\n=== 4-AXIS ORTHOGONAL ABLATION SUMMARY (xi_A x beta_out, 25 cells, MC=300) ===');
console.log(
  `[FULL MODEL ] meanBestWinRate=${(sumFull.meanBestWinRate * 100).toFixed(2)}% | critical=${(sumFull.criticalRatio * 100).toFixed(0)}% | dom=${JSON.stringify(sumFull.domCounts)}`
);
console.log(
  `[NO PENETRAT] meanBestWinRate=${(sumNoPen.meanBestWinRate * 100).toFixed(2)}% | critical=${(sumNoPen.criticalRatio * 100).toFixed(0)}% | dom=${JSON.stringify(sumNoPen.domCounts)}`
);
console.log(
  `[NO FATIGUE ] meanBestWinRate=${(sumNoFat.meanBestWinRate * 100).toFixed(2)}% | critical=${(sumNoFat.criticalRatio * 100).toFixed(0)}% | dom=${JSON.stringify(sumNoFat.domCounts)}`
);
console.log(
  `[NO SHY BIAS] meanBestWinRate=${(sumNoShy.meanBestWinRate * 100).toFixed(2)}% | critical=${(sumNoShy.criticalRatio * 100).toFixed(0)}% | dom=${JSON.stringify(sumNoShy.domCounts)}`
);
console.log(
  `[LOW DECODER] meanBestWinRate=${(sumLowDec.meanBestWinRate * 100).toFixed(2)}% | critical=${(sumLowDec.criticalRatio * 100).toFixed(0)}% | dom=${JSON.stringify(sumLowDec.domCounts)}`
);

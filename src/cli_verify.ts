/**
 * Headless CLI Verification & 2D ASCII Phase Transition Diagram Runner
 *
 * 1. Runs strict unit assertions on channel.ts:
 *    - All kernel matrices are non-negative with row sum === 1
 *    - tau = 0 (identity) vs tau = 1 (uniform) boundary behavior
 *    - delta = 0 (full noise) vs delta = 1 (exact identity penetration) boundary behavior
 *    - True probabilistic sampling (strictly NOT argmax)
 * 2. Runs a 2D parameter sweep on base2_penetration (X = baseKernel.tau, Y = commit cost)
 *    and prints a compact 2D ASCII phase transition diagram + elapsed runtime.
 */

import assert from 'node:assert/strict';
import {
  buildKernelMatrix,
  computeEffectiveObservationDist,
  createSeededRng,
  modulateByPenetration,
  sampleDiscrete,
  validateRowStochastic,
} from './core/channel.js';
import { runSweep2D } from './core/sweeper.js';
import { createBase2PenetrationScenario } from './scenarios/base2_penetration.js';

function runUnitChecks(): void {
  const K = 4;

  // 1. Default kernel is Identity I_K, row-stochastic
  const M_id = buildKernelMatrix({}, K);
  validateRowStochastic(M_id);
  for (let i = 0; i < K; i++) {
    for (let j = 0; j < K; j++) {
      assert.ok(Math.abs(M_id[i][j] - (i === j ? 1 : 0)) < 1e-9, 'Default kernel must be Identity');
    }
  }

  // 2. tau = 0 vs tau = 1 boundary behavior
  const M_tau0 = buildKernelMatrix({ tau: 0 }, K);
  validateRowStochastic(M_tau0);
  assert.ok(Math.abs(M_tau0[2][2] - 1.0) < 1e-9, 'tau=0 must preserve Identity');

  const M_tau1 = buildKernelMatrix({ tau: 1 }, K);
  validateRowStochastic(M_tau1);
  for (let i = 0; i < K; i++) {
    for (let j = 0; j < K; j++) {
      assert.ok(Math.abs(M_tau1[i][j] - 1 / K) < 1e-9, 'tau=1 must collapse to exact uniform 1/K');
    }
  }

  // 3. Directional tilt + bluntness row-sum === 1
  const M_tilt = buildKernelMatrix({ tau: 0.3, directionalWeights: [1, 2.5, 0.8, 1.2] }, K);
  validateRowStochastic(M_tilt);

  // 4. Penetration delta = 0 vs delta = 1 boundary behavior
  const M_delta0 = modulateByPenetration(M_tau1, 0);
  validateRowStochastic(M_delta0);
  assert.ok(Math.abs(M_delta0[0][0] - 0.25) < 1e-9, 'delta=0 must retain full noise matrix');

  const M_delta1 = modulateByPenetration(M_tau1, 1);
  validateRowStochastic(M_delta1);
  for (let i = 0; i < K; i++) {
    for (let j = 0; j < K; j++) {
      assert.ok(Math.abs(M_delta1[i][j] - (i === j ? 1 : 0)) < 1e-9, 'delta=1 must yield exact Identity');
    }
  }

  // 5. Three-stage distribution & TRUE probabilistic sampling (strictly NOT argmax)
  const dist = computeEffectiveObservationDist(
    2, // intended action index 2
    0.2,
    { tau: 0.2 },
    { tau: 0.3, directionalWeights: [1, 1.5, 1, 1] },
    { tau: 0.1 },
    K
  );
  const sum = dist.reduce((a, b) => a + b, 0);
  assert.ok(Math.abs(sum - 1) < 1e-9, 'Final 3-stage distribution must sum to 1');

  const rng = createSeededRng(12345);
  const counts = new Array<number>(K).fill(0);
  const N_SAMPLES = 4000;
  for (let s = 0; s < N_SAMPLES; s++) {
    counts[sampleDiscrete(dist, rng)] += 1;
  }
  const argmaxIdx = dist.indexOf(Math.max(...dist));
  const nonArgmaxCount = N_SAMPLES - counts[argmaxIdx];
  assert.ok(
    nonArgmaxCount > 100,
    `Sampling must be genuinely probabilistic (non-argmax count=${nonArgmaxCount}, expected > 100)`
  );
  for (let i = 0; i < K; i++) {
    const emp = counts[i] / N_SAMPLES;
    assert.ok(
      Math.abs(emp - dist[i]) < 0.03,
      `Empirical frequency ${emp.toFixed(3)} should match theoretical prob ${dist[i].toFixed(3)}`
    );
  }

  console.log('[PASS] All channel unit checks passed (row-sum=1, tau/delta boundaries, probabilistic sampling != argmax).');
}

function runBase2AsciiSweep(): void {
  const scenario = createBase2PenetrationScenario();

  const xValues = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0];
  const yValues = [5, 12, 20, 28, 36, 44, 52, 60]; // commit cost C(commit)

  const res = runSweep2D(
    scenario,
    { path: 'environment.baseKernel.tau', label: 'Base Noise tau', values: xValues },
    { path: 'agents[0].actionSpace[3].cost', label: 'Commit Cost C(commit)', values: yValues },
    300,
    2026
  );

  console.log('\n=== 2D Phase Transition Diagram: base2_penetration ===');
  console.log(`X-axis: ${res.xAxis.label} (${res.xAxis.path})`);
  console.log(`Y-axis: ${res.yAxis.label} (${res.yAxis.path})`);
  console.log(
    'Legend: ' +
      res.policyPool.map((p) => `[${p.shortCode}] ${p.name}`).join('  |  ')
  );
  console.log('');

  // Print top-to-bottom (highest Y first)
  for (let yIdx = res.yAxis.values.length - 1; yIdx >= 0; yIdx--) {
    const yLabel = res.yAxis.values[yIdx].toFixed(0).padStart(4, ' ');
    const rowChars = res.grid[yIdx].map((cell) => ` ${cell.dominantShortCode} `).join('');
    console.log(`C=${yLabel} |${rowChars}`);
  }
  console.log('       +' + '---'.repeat(res.xAxis.values.length));
  const xLabels = res.xAxis.values.map((v) => v.toFixed(1).padStart(3, ' ')).join('');
  console.log(`  tau:  ${xLabels}`);
  console.log(`\nTotal 2D Sweep Runtime: ${res.elapsedMs.toFixed(1)} ms (${res.xAxis.values.length}x${res.yAxis.values.length} cells x ${res.policyPool.length} policies x 300 MC runs)`);
}

runUnitChecks();
runBase2AsciiSweep();

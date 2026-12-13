/**
 * Headless CLI Verification & 2D ASCII Phase Transition Diagram Runner
 *
 * Verifies:
 * 1. Identity bypass (enabled: false) === I_K; extreme beta (0, Infinity) & extreme h (+100/-100)
 *    produce zero NaN/Infinity and row-sum === 1.
 * 2. beta=0, h=0 => exact uniform 1/K; beta=0, h!=0 => pure potential-field (attraction & repulsion -> 0).
 * 3. Axiom 3 Fog-of-War: sender runtime history NEVER contains own distorted a_hat_t^(i);
 *    subjectiveBayesianUpdate on zero-likelihood observation NEVER produces NaN.
 * 4. Probabilistic sampling (strictly NOT argmax).
 * 5. 2D parameter sweep on base2_penetration (beta_base vs C(commit)) with SE critical-band '.' output.
 */

import assert from 'node:assert/strict';
import {
  buildEffectiveKernelMatrix,
  computeEffectiveObservationDist,
  createSeededRng,
  sampleDiscrete,
  subjectiveBayesianUpdate,
  validateRowStochastic,
} from './core/channel.js';
import { buildRuntimeHistoryWhitelist } from './core/engine.js';
import { cloneScenario, runSweep2D, setByDotPath } from './core/sweeper.js';
import { FullHistoryRecord } from './core/types.js';
import { createBase2PenetrationScenario } from './scenarios/base2_penetration.js';

function runUnitChecks(): void {
  const K = 4;

  // 1. Identity Bypass when enabled: false (or omitted)
  const M_bypass = buildEffectiveKernelMatrix({ enabled: false, beta: 0, h: [10, -10, 0, 5] }, 0, K);
  validateRowStochastic(M_bypass);
  for (let i = 0; i < K; i++) {
    for (let j = 0; j < K; j++) {
      assert.ok(Math.abs(M_bypass[i][j] - (i === j ? 1 : 0)) < 1e-9, 'enabled:false must bypass to exact I_K');
    }
  }

  // 2. Extreme beta (0 and Infinity) and extreme h (+100 / -100): zero NaN/Infinity, row-sum === 1
  const M_inf = buildEffectiveKernelMatrix({ enabled: true, beta: Infinity, h: [100, -100, 0, 0] }, 0, K);
  validateRowStochastic(M_inf);
  for (let i = 0; i < K; i++) {
    assert.ok(Math.abs(M_inf[i][i] - 1) < 1e-9, 'beta=Infinity must yield exact Identity without NaN');
  }

  const M_infPen = buildEffectiveKernelMatrix({ enabled: true, beta: 1.0, gamma: 1.0, h: [0, 0, 0, 0] }, Infinity, K);
  validateRowStochastic(M_infPen);
  assert.ok(Math.abs(M_infPen[2][2] - 1) < 1e-9, 'gamma>0 & delta=Infinity must yield exact Identity');

  const M_extH = buildEffectiveKernelMatrix({ enabled: true, beta: 2.0, h: [100, -100, 0, -100] }, 0, K);
  validateRowStochastic(M_extH);
  assert.ok(M_extH[0][0] > 0.999999 && M_extH[0][1] < 1e-12, 'Extreme +100/-100 potential field must be overflow-safe');

  // 3. beta=0, h=0 => uniform 1/K; beta=0, h!=0 => pure potential field
  const M_unif = buildEffectiveKernelMatrix({ enabled: true, beta: 0, gamma: 0, h: [0, 0, 0, 0] }, 0, K);
  validateRowStochastic(M_unif);
  for (let i = 0; i < K; i++) {
    for (let j = 0; j < K; j++) {
      assert.ok(Math.abs(M_unif[i][j] - 1 / K) < 1e-9, 'beta=0, h=0 must produce exact uniform 1/K');
    }
  }

  const M_pot = buildEffectiveKernelMatrix({ enabled: true, beta: 0, gamma: 0, h: [-100, 0, 3, 0] }, 0, K);
  validateRowStochastic(M_pot);
  assert.ok(M_pot[0][0] < 1e-12, 'Huge negative h_0=-100 must suppress prob to ~0');
  assert.ok(M_pot[0][2] > M_pot[0][1] && M_pot[0][2] > 0.85, 'Positive h_2=+3 must attract probability mass');

  // 4. Axiom 3 Fog-of-War: sender runtime history whitelist & zero-likelihood Bayesian update
  const mockFullHistory: FullHistoryRecord[] = [
    {
      t: 0,
      fromId: 'focal',
      toId: 'peer',
      intendedActionId: 'probe',
      intendedActionIdx: 2,
      observedActionId: 'idle', // Distorted by channel!
      observedActionIdx: 1,
      costPaidBySender: 5,
    },
  ];
  const senderView = buildRuntimeHistoryWhitelist(mockFullHistory, 'focal');
  assert.equal(senderView.length, 1);
  assert.equal(senderView[0].direction, 'outgoing');
  assert.equal(senderView[0].selfActionId, 'probe');
  assert.equal('observedActionId' in senderView[0], false, 'Sender history MUST NOT contain own distorted a_hat');
  assert.equal(senderView[0].observedOpponentActionId, undefined, 'Outgoing record has no opponent observation');

  // Zero-likelihood observation in subjective Bayesian update (enabled: false => exact I_K => L1=0, L0=0 for idx 0)
  const postZero = subjectiveBayesianUpdate(0.5, 0, 2, 1, { enabled: false }, K);
  assert.ok(Number.isFinite(postZero) && !Number.isNaN(postZero), 'Zero-likelihood Bayesian update must NEVER produce NaN');
  assert.ok(Math.abs(postZero - 0.5) < 1e-6, 'Symmetric 0/0 smoothed with epsilon must preserve prior 0.5');

  // 5. True probabilistic sampling (strictly NOT argmax)
  const dist = computeEffectiveObservationDist(
    2,
    0.5,
    { enabled: true, beta: 1.5, gamma: 0.5 },
    { enabled: true, beta: 1.0, gamma: 1.0, h: [0, 0.4, 0, 0] },
    { enabled: false },
    K
  );
  const rng = createSeededRng(12345);
  const counts = new Array<number>(K).fill(0);
  const N_SAMPLES = 4000;
  for (let s = 0; s < N_SAMPLES; s++) {
    counts[sampleDiscrete(dist, rng)] += 1;
  }
  const argmaxIdx = dist.indexOf(Math.max(...dist));
  assert.ok(N_SAMPLES - counts[argmaxIdx] > 100, 'Sampling must be genuinely probabilistic (not argmax)');

  // 6. Per-Layer Penetration: Backward compatibility (scalar 5 === { out: 5, base: 5, in: 5 })
  const kOut = { enabled: true, beta: 1.0, gamma: 0.5, h: [0, 0.2, 0, 0] };
  const kBase = { enabled: true, beta: 1.0, gamma: 1.0, h: [0, 0, 0.3, 0] };
  const kIn = { enabled: true, beta: 1.0, gamma: 0.4, h: [0.2, 0, 0, -0.5] };
  const dScalar = computeEffectiveObservationDist(2, 5, kOut, kBase, kIn, K);
  const dObj = computeEffectiveObservationDist(2, { out: 5, base: 5, in: 5 }, kOut, kBase, kIn, K);
  for (let i = 0; i < K; i++) {
    assert.ok(
      Math.abs(dScalar[i] - dObj[i]) < 1e-12,
      `Scalar penetration=5 must match {out:5,base:5,in:5} at idx ${i}`
    );
  }

  // 7. Per-Layer Penetration: Independence ({ out: 0, base: 10, in: 0 } only sharpens M_base^eff)
  const dZero = computeEffectiveObservationDist(2, { out: 0, base: 0, in: 0 }, kOut, kBase, kIn, K);
  const dBaseOnly = computeEffectiveObservationDist(2, { out: 0, base: 10, in: 0 }, kOut, kBase, kIn, K);
  const dAll10 = computeEffectiveObservationDist(2, { out: 10, base: 10, in: 10 }, kOut, kBase, kIn, K);
  assert.ok(dBaseOnly[2] > dZero[2], '{base:10} must increase self-preservation over {0,0,0}');
  assert.ok(dAll10[2] > dBaseOnly[2], '{10,10,10} must be sharper than {0,10,0} because out/in remain unpenetrated');

  // 8. Per-Layer Penetration: Single-layer Infinity isolation ({ base: Infinity, in: 0 })
  const dBaseInf = computeEffectiveObservationDist(2, { out: 0, base: Infinity, in: 0 }, { enabled: false }, kBase, kIn, K);
  const dOnlyIn = computeEffectiveObservationDist(2, 0, { enabled: false }, { enabled: false }, kIn, K);
  for (let i = 0; i < K; i++) {
    assert.ok(Number.isFinite(dBaseInf[i]), 'Single-layer Infinity must not produce NaN');
    assert.ok(
      Math.abs(dBaseInf[i] - dOnlyIn[i]) < 1e-12,
      '{base:Infinity, in:0} must reduce ONLY M_base to I while keeping M_in distortion intact'
    );
  }

  // 9. Sweeper dot-path override on penetration.in preserves penetration.base (both object & scalar expansion)
  const scObj = cloneScenario(createBase2PenetrationScenario()) as ReturnType<typeof createBase2PenetrationScenario>;
  scObj.agents[0].actionSpace[3].penetration = { out: 1, base: 8, in: 2 };
  setByDotPath(scObj, 'agents[0].actionSpace[3].penetration.in', 6);
  const pObj = scObj.agents[0].actionSpace[3].penetration as { out?: number; base?: number; in?: number };
  assert.equal(pObj.base, 8, 'Sweeping penetration.in must preserve penetration.base');
  assert.equal(pObj.in, 6, 'Sweeping penetration.in must update in to 6');

  const scScalar = cloneScenario(createBase2PenetrationScenario()) as ReturnType<typeof createBase2PenetrationScenario>;
  scScalar.agents[0].actionSpace[3].penetration = 5;
  setByDotPath(scScalar, 'agents[0].actionSpace[3].penetration.in', 0);
  const pExp = scScalar.agents[0].actionSpace[3].penetration as { out?: number; base?: number; in?: number };
  assert.equal(pExp.out, 5, 'Scalar expansion must preserve out=5');
  assert.equal(pExp.base, 5, 'Scalar expansion must preserve base=5');
  assert.equal(pExp.in, 0, 'Scalar expansion must set in=0');

  console.log('[PASS] All Energy-Field Softmax, Per-Layer Penetration, Fog-of-War, and Bayesian unit checks passed.');
}

function runBase2AsciiSweep(): void {
  const scenario = createBase2PenetrationScenario();

  // Sweep base clarity beta_base from 0.0 (chaos) to 4.0 (sharp) vs commit cost C(commit)
  const xValues = [0.0, 0.4, 0.8, 1.2, 1.6, 2.0, 2.4, 2.8, 3.2, 3.6, 4.0];
  const yValues = [10, 18, 26, 34, 42, 50, 58, 66];

  const res = runSweep2D(
    scenario,
    { path: 'environment.baseKernel.beta', label: 'Base Clarity beta_base', values: xValues },
    { path: 'agents[0].actionSpace[3].cost', label: 'Commit Cost C(commit)', values: yValues },
    { monteCarloRuns: 250, baseSeed: 2026, zThreshold: 1.96, criticalSymbol: '.' }
  );

  let criticalCount = 0;
  console.log('\n=== 2D Phase Transition Diagram (with SE Critical Band): base2_penetration ===');
  console.log(`X-axis: ${res.xAxis.label} (${res.xAxis.path})`);
  console.log(`Y-axis: ${res.yAxis.label} (${res.yAxis.path})`);
  console.log(
    'Legend: ' +
      res.policyPool.map((p) => `[${p.shortCode}] ${p.name}`).join('  |  ') +
      `  |  [${res.criticalSymbol}] Critical Band (diff < ${res.zThreshold}*SE)`
  );
  console.log('');

  for (let yIdx = res.yAxis.values.length - 1; yIdx >= 0; yIdx--) {
    const yLabel = res.yAxis.values[yIdx].toFixed(0).padStart(4, ' ');
    const rowChars = res.grid[yIdx]
      .map((cell) => {
        if (cell.isCriticalBand) criticalCount += 1;
        return ` ${cell.dominantShortCode} `;
      })
      .join('');
    console.log(`C=${yLabel} |${rowChars}`);
  }
  console.log('       +' + '---'.repeat(res.xAxis.values.length));
  const xLabels = res.xAxis.values.map((v) => v.toFixed(1).padStart(3, ' ')).join('');
  console.log(` beta:  ${xLabels}`);
  console.log(
    `\nCritical-band cells detected: ${criticalCount} / ${res.xAxis.values.length * res.yAxis.values.length}`
  );
  console.log(
    `Total 2D Sweep Runtime: ${res.elapsedMs.toFixed(1)} ms (${res.xAxis.values.length}x${res.yAxis.values.length} cells x ${res.policyPool.length} policies x 250 MC runs)`
  );
}

runUnitChecks();
runBase2AsciiSweep();

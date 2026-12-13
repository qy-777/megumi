/**
 * Three-Stage Conditional Probability Kernel Channel (Zero UI Dependencies)
 *
 * P(\hat{a} | a) = e_a * M_out^eff(a) * M_base^eff(a) * M_in^eff(a)
 * where M^eff(a) = delta(a) * I + (1 - delta(a)) * M_noise,  delta(a) in [0, 1].
 *
 * Strictly performs a SINGLE discrete random sampling on the final distribution P(\hat{a} | a).
 * Argmax is strictly forbidden.
 */

import { KernelConfig, Matrix, ProbVector } from './types.js';

/** Deterministic Mulberry32 PRNG */
export function createSeededRng(seed: number): () => number {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Build K x K Identity matrix I_K */
export function identityMatrix(K: number): Matrix {
  const M: Matrix = [];
  for (let i = 0; i < K; i++) {
    const row = new Array<number>(K).fill(0);
    row[i] = 1;
    M.push(row);
  }
  return M;
}

/** Build K x K Uniform matrix where every entry is 1/K */
export function uniformMatrix(K: number): Matrix {
  const val = 1 / K;
  return Array.from({ length: K }, () => new Array<number>(K).fill(val));
}

/** Validate that M is a K x K row-stochastic matrix (entries >= 0, each row sums to 1) */
export function validateRowStochastic(M: Matrix, tol = 1e-6): void {
  const K = M.length;
  if (K === 0) throw new Error('Kernel matrix cannot be empty.');
  for (let i = 0; i < K; i++) {
    const row = M[i];
    if (row.length !== K) {
      throw new Error(`Kernel matrix must be square (${K}x${K}), got row ${i} length ${row.length}.`);
    }
    let sum = 0;
    for (let j = 0; j < K; j++) {
      if (!Number.isFinite(row[j]) || row[j] < -tol) {
        throw new Error(`Kernel matrix entry [${i}][${j}] = ${row[j]} must be non-negative.`);
      }
      sum += row[j];
    }
    if (Math.abs(sum - 1) > tol) {
      throw new Error(`Kernel matrix row ${i} sum = ${sum}, expected 1 (tol=${tol}).`);
    }
  }
}

/** Normalize each row of M to sum to 1 (clamping tiny negative floating noise to 0) */
export function normalizeRows(M: Matrix): Matrix {
  return M.map((row, i) => {
    let sum = 0;
    const cleaned = row.map((v) => {
      if (!Number.isFinite(v) || v < -1e-9) {
        throw new Error(`Cannot normalize negative/invalid entry ${v} in row ${i}.`);
      }
      const c = v < 0 ? 0 : v;
      sum += c;
      return c;
    });
    if (sum <= 0) {
      throw new Error(`Row ${i} has zero sum; cannot normalize.`);
    }
    return cleaned.map((v) => v / sum);
  });
}

/**
 * Directional column weight tilt operator:
 * Multiplies column j by weights[j] (> 0) and renormalizes each row to sum to 1.
 */
export function applyDirectionalTilt(M: Matrix, weights: number[]): Matrix {
  const K = M.length;
  if (weights.length !== K) {
    throw new Error(`directionalWeights length (${weights.length}) must match K (${K}).`);
  }
  const tilted = M.map((row) =>
    row.map((val, j) => {
      if (weights[j] <= 0 || !Number.isFinite(weights[j])) {
        throw new Error(`directionalWeights[${j}] must be positive, got ${weights[j]}.`);
      }
      return val * weights[j];
    })
  );
  return normalizeRows(tilted);
}

/**
 * Bluntness / uniform mixing operator (tau in [0, 1]):
 * P_blunt = (1 - tau) * P + tau * P_unif
 */
export function applyBluntness(M: Matrix, tau: number): Matrix {
  if (!Number.isFinite(tau) || tau < 0 || tau > 1) {
    throw new Error(`Bluntness tau must be in [0, 1], got ${tau}.`);
  }
  const K = M.length;
  const unif = 1 / K;
  const res = M.map((row) => row.map((v) => (1 - tau) * v + tau * unif));
  return normalizeRows(res);
}

/**
 * Build a validated K x K row-stochastic kernel matrix from KernelConfig.
 * Default (empty config) returns Identity I_K (zero distortion).
 */
export function buildKernelMatrix(config: KernelConfig | undefined, K: number): Matrix {
  let M: Matrix = config?.explicitMatrix
    ? config.explicitMatrix.map((r) => [...r])
    : identityMatrix(K);

  M = normalizeRows(M);

  if (config?.directionalWeights && config.directionalWeights.length > 0) {
    M = applyDirectionalTilt(M, config.directionalWeights);
  }
  if (config?.tau !== undefined && config.tau > 0) {
    M = applyBluntness(M, config.tau);
  }

  validateRowStochastic(M);
  return M;
}

/**
 * Penetration modulation (deterministic linear combination, no internal sampling):
 * M^eff(a) = delta(a) * I + (1 - delta(a)) * M_noise,  delta(a) in [0, 1].
 * When delta = 1, M^eff = I (exact ideal penetration).
 */
export function modulateByPenetration(M_noise: Matrix, delta: number): Matrix {
  if (!Number.isFinite(delta) || delta < 0 || delta > 1) {
    throw new Error(`Penetration delta must be in [0, 1], got ${delta}.`);
  }
  const K = M_noise.length;
  const res: Matrix = [];
  for (let i = 0; i < K; i++) {
    const row = new Array<number>(K);
    for (let j = 0; j < K; j++) {
      const idVal = i === j ? 1 : 0;
      row[j] = delta * idVal + (1 - delta) * M_noise[i][j];
    }
    res.push(row);
  }
  return normalizeRows(res);
}

/** Row-vector (length K) times K x K matrix */
export function vecMatMul(vec: ProbVector, M: Matrix): ProbVector {
  const K = M.length;
  const out = new Array<number>(K).fill(0);
  for (let i = 0; i < K; i++) {
    const vi = vec[i];
    if (vi === 0) continue;
    const row = M[i];
    for (let j = 0; j < K; j++) {
      out[j] += vi * row[j];
    }
  }
  return out;
}

/**
 * Compute final observation probability distribution:
 * P(\hat{a} | a) = e_a * M_out^eff(a) * M_base^eff(a) * M_in^eff(a)
 */
export function computeEffectiveObservationDist(
  actionIdx: number,
  delta: number,
  outKernel: KernelConfig | undefined,
  baseKernel: KernelConfig | undefined,
  inKernel: KernelConfig | undefined,
  K: number
): ProbVector {
  if (actionIdx < 0 || actionIdx >= K) {
    throw new Error(`actionIdx ${actionIdx} out of bounds [0, ${K - 1}].`);
  }

  const M_out = modulateByPenetration(buildKernelMatrix(outKernel, K), delta);
  const M_base = modulateByPenetration(buildKernelMatrix(baseKernel, K), delta);
  const M_in = modulateByPenetration(buildKernelMatrix(inKernel, K), delta);

  const e_a = new Array<number>(K).fill(0);
  e_a[actionIdx] = 1;

  const p1 = vecMatMul(e_a, M_out);
  const p2 = vecMatMul(p1, M_base);
  const pFinal = vecMatMul(p2, M_in);

  // Normalize tiny floating drift and verify
  const sum = pFinal.reduce((acc, v) => acc + v, 0);
  if (Math.abs(sum - 1) > 1e-6) {
    throw new Error(`Final observation distribution sum = ${sum}, expected 1.`);
  }
  return pFinal.map((v) => Math.max(0, v) / sum);
}

/**
 * Single discrete random sampling from probability vector P(\hat{a} | a).
 * Strictly probabilistic (NEVER argmax).
 */
export function sampleDiscrete(probs: ProbVector, rng: () => number): number {
  const u = rng();
  let cum = 0;
  for (let i = 0; i < probs.length; i++) {
    cum += probs[i];
    if (u < cum) return i;
  }
  return probs.length - 1;
}

/**
 * Clean Bayesian posterior update helper:
 * P(s = 1 | \hat{a}) = [p * L1(\hat{a})] / [p * L1(\hat{a}) + (1 - p) * L0(\hat{a})]
 */
export function bayesianUpdateBelief(
  priorState1: number,
  likelihoodState1: number,
  likelihoodState0: number
): number {
  const num = priorState1 * likelihoodState1;
  const den = num + (1 - priorState1) * likelihoodState0;
  if (den <= 0) return priorState1;
  return Math.min(1, Math.max(0, num / den));
}

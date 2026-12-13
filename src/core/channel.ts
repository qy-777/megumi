/**
 * Energy-Field Gibbs/Softmax Three-Stage Channel Kernel (Zero UI Dependencies)
 *
 * M_k^eff(i -> j | a) = exp(beta_k^eff(a) * S_k[i][j] + h_k[j]) / sum_m exp(beta_k^eff(a) * S_k[i][m] + h_k[m])
 * beta_k^eff(a) = beta_k + gamma_k * delta(a)
 *
 * Guarantees:
 * - Identity Bypass when `enabled` is false/omitted (exact I_K, zero exp overhead)
 * - Ideal Penetration when beta_k^eff === Infinity (skips exp, returns exact I_K, no NaN)
 * - Overflow-safe rowMax-shifted Softmax with non-negative & row-sum=1 validation
 * - O(K^2) forward pass using e_a row lookup + two vecMatMul calls
 * - Single discrete random sampling on final P(a_hat | a) (strictly NO argmax)
 * - Subjective Bayesian posterior update using agent's own `assumedKernel` + epsilon=1e-12 smoothing
 */

import { ChannelLayer, KernelConfig, Matrix, PenetrationSpec, ProbVector } from './types.js';

/**
 * Resolve per-layer penetration delta_k(a) for layer k in {'out', 'base', 'in'}.
 * - Scalar spec applies uniformly to all 3 layers.
 * - Object spec returns spec[layer] ?? 0.
 */
export function resolvePenetration(spec: PenetrationSpec, layer: ChannelLayer): number {
  if (typeof spec === 'number') {
    return spec;
  }
  return spec[layer] ?? 0;
}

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

/** Validate that M is a K x K row-stochastic matrix (finite, non-negative, row sum === 1) */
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
        throw new Error(`Kernel matrix entry [${i}][${j}] = ${row[j]} must be finite and non-negative.`);
      }
      sum += row[j];
    }
    if (Math.abs(sum - 1) > tol) {
      throw new Error(`Kernel matrix row ${i} sum = ${sum}, expected 1 (tol=${tol}).`);
    }
  }
}

/**
 * Compute effective clarity beta_k^eff(a) = beta_k + gamma_k * delta(a).
 * Handles Infinity safely (if beta_k === Infinity, or gamma_k > 0 and delta === Infinity => Infinity).
 */
export function computeEffectiveBeta(config: KernelConfig, delta: number): number {
  const beta = config.beta ?? 0;
  const gamma = config.gamma ?? 0;
  if (beta < 0 || Number.isNaN(beta)) {
    throw new Error(`Kernel beta must be >= 0, got ${beta}.`);
  }
  if (gamma < 0 || Number.isNaN(gamma)) {
    throw new Error(`Kernel gamma must be >= 0, got ${gamma}.`);
  }
  if (delta < 0 || Number.isNaN(delta)) {
    throw new Error(`Action penetration delta must be >= 0, got ${delta}.`);
  }
  if (beta === Infinity) return Infinity;
  if (delta === Infinity) return gamma > 0 ? Infinity : beta;
  return beta + gamma * delta;
}

/**
 * Overflow-safe Softmax for a single logit row using rowMax subtraction.
 * Handles -Infinity entries cleanly (exp(-Infinity) = 0).
 */
function softmaxRow(logits: number[]): ProbVector {
  let rowMax = -Infinity;
  for (let j = 0; j < logits.length; j++) {
    if (logits[j] > rowMax) rowMax = logits[j];
  }
  if (!Number.isFinite(rowMax)) {
    // Fallback if all logits are -Infinity: uniform distribution
    const unif = 1 / logits.length;
    return new Array<number>(logits.length).fill(unif);
  }
  const exps = new Array<number>(logits.length);
  let sum = 0;
  for (let j = 0; j < logits.length; j++) {
    const val = Math.exp(logits[j] - rowMax);
    exps[j] = Number.isFinite(val) ? val : 0;
    sum += exps[j];
  }
  if (sum <= 0 || !Number.isFinite(sum)) {
    const unif = 1 / logits.length;
    return new Array<number>(logits.length).fill(unif);
  }
  return exps.map((v) => v / sum);
}

/**
 * Build full K x K effective Softmax kernel matrix M_k^eff(a).
 * - If `!config?.enabled`: Identity Bypass (returns exact I_K)
 * - If `betaEff === Infinity`: Ideal Penetration Bypass (returns exact I_K, no NaN)
 */
const KERNEL_MAT_CACHE = new Map<string, Matrix>();
const S_ID_MAP = new WeakMap<Matrix, number>();
let nextSId = 1;
function getSId(S?: Matrix): number {
  if (!S) return 0;
  let id = S_ID_MAP.get(S);
  if (id === undefined) {
    id = nextSId++;
    S_ID_MAP.set(S, id);
  }
  return id;
}

export function buildEffectiveKernelMatrix(
  config: KernelConfig | undefined,
  delta: number,
  K: number
): Matrix {
  if (!config || !config.enabled) {
    return identityMatrix(K);
  }

  const betaEff = computeEffectiveBeta(config, delta);
  if (betaEff === Infinity) {
    return identityMatrix(K);
  }

  const hKey = config.h ? config.h.map((v) => v.toFixed(3)).join(',') : '';
  const cacheKey = `${K}|${betaEff.toFixed(4)}|${getSId(config.S)}|${hKey}`;
  const cached = KERNEL_MAT_CACHE.get(cacheKey);
  if (cached) return cached;

  const S = config.S ?? identityMatrix(K);
  const h = config.h ?? new Array<number>(K).fill(0);
  if (S.length !== K) {
    throw new Error(`Structure matrix S must be ${K}x${K}, got ${S.length}.`);
  }
  if (h.length !== K) {
    throw new Error(`Potential field h length (${h.length}) must match K (${K}).`);
  }

  const M: Matrix = [];
  for (let i = 0; i < K; i++) {
    const logits = new Array<number>(K);
    for (let j = 0; j < K; j++) {
      logits[j] = betaEff * S[i][j] + h[j];
    }
    M.push(softmaxRow(logits));
  }

  validateRowStochastic(M);
  if (KERNEL_MAT_CACHE.size > 512) KERNEL_MAT_CACHE.clear();
  KERNEL_MAT_CACHE.set(cacheKey, M);
  return M;
}

/**
 * Compute just row `rowIdx` of M_k^eff(a) in O(K) time (used for e_a * M_out^eff).
 */
export function computeKernelRow(
  config: KernelConfig | undefined,
  delta: number,
  rowIdx: number,
  K: number
): ProbVector {
  if (!config || !config.enabled) {
    const row = new Array<number>(K).fill(0);
    row[rowIdx] = 1;
    return row;
  }
  const betaEff = computeEffectiveBeta(config, delta);
  if (betaEff === Infinity) {
    const row = new Array<number>(K).fill(0);
    row[rowIdx] = 1;
    return row;
  }

  const S = config.S;
  const h = config.h;
  const logits = new Array<number>(K);
  for (let j = 0; j < K; j++) {
    const sVal = S ? S[rowIdx][j] : rowIdx === j ? 1 : 0;
    const hVal = h ? h[j] : 0;
    logits[j] = betaEff * sVal + hVal;
  }
  return softmaxRow(logits);
}

/** Row-vector (length K) times K x K matrix in O(K^2) */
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
 * Compute final observation probability distribution in O(K^2):
 *   P(a_hat | a) = e_a * M_out^eff(a) * M_base^eff(a) * M_in^eff(a)
 * Uses direct row lookup for e_a * M_out^eff followed by at most two vecMatMuls
 * (skipping disabled/identity layers).
 */
export function computeEffectiveObservationDist(
  actionIdx: number,
  penetration: PenetrationSpec,
  outKernel: KernelConfig | undefined,
  baseKernel: KernelConfig | undefined,
  inKernel: KernelConfig | undefined,
  K: number
): ProbVector {
  if (actionIdx < 0 || actionIdx >= K) {
    throw new Error(`actionIdx ${actionIdx} out of bounds [0, ${K - 1}].`);
  }

  const deltaOut = resolvePenetration(penetration, 'out');
  const deltaBase = resolvePenetration(penetration, 'base');
  const deltaIn = resolvePenetration(penetration, 'in');

  // Step 1: p1 = e_a * M_out^eff(a) (isolated layer 'out')
  let p = computeKernelRow(outKernel, deltaOut, actionIdx, K);

  // Step 2: p2 = p1 * M_base^eff(a) (isolated layer 'base'; bypass only this layer if disabled or betaEff===Infinity)
  if (baseKernel?.enabled) {
    const M_base = buildEffectiveKernelMatrix(baseKernel, deltaBase, K);
    p = vecMatMul(p, M_base);
  }

  // Step 3: pFinal = p2 * M_in^eff(a) (isolated layer 'in'; bypass only this layer if disabled or betaEff===Infinity)
  if (inKernel?.enabled) {
    const M_in = buildEffectiveKernelMatrix(inKernel, deltaIn, K);
    p = vecMatMul(p, M_in);
  }

  // Final validation & normalization
  let sum = 0;
  for (let j = 0; j < K; j++) {
    if (!Number.isFinite(p[j]) || p[j] < -1e-6) {
      throw new Error(`Invalid probability entry p[${j}] = ${p[j]}`);
    }
    sum += Math.max(0, p[j]);
  }
  if (Math.abs(sum - 1) > 1e-6) {
    throw new Error(`Final observation distribution sum = ${sum}, expected 1.`);
  }
  return p.map((v) => Math.max(0, v) / sum);
}

/**
 * Single discrete random sampling from probability vector P(a_hat | a).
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
 * Subjective Bayesian posterior update (Axiom 3 compliant):
 * Strictly uses ONLY the agent's own `assumedKernel` (NEVER reads true world kernels).
 * Introduces epsilon = 1e-12 smoothing in the denominator to prevent 0/0 = NaN on zero-likelihood events.
 *
 * @param priorState1 Current belief P(peer.trueState = 1)
 * @param observedIdx Observed opponent action index a_hat
 * @param assumedHighActionIdx Subjective action index expected from trueState = 1
 * @param assumedLowActionIdx Subjective action index expected from trueState = 0
 * @param assumedKernel Agent's own subjective assumed channel kernel
 * @param K Number of generalized actions
 * @param epsilon Smoothing term (default 1e-12)
 */
export function subjectiveBayesianUpdate(
  priorState1: number,
  observedIdx: number,
  assumedHighActionIdx: number,
  assumedLowActionIdx: number,
  assumedKernel: KernelConfig | undefined,
  K: number,
  epsilon = 1e-12
): number {
  const rowHigh = computeKernelRow(assumedKernel, 0, assumedHighActionIdx, K);
  const rowLow = computeKernelRow(assumedKernel, 0, assumedLowActionIdx, K);

  const l1 = Math.max(0, rowHigh[observedIdx] ?? 0);
  const l0 = Math.max(0, rowLow[observedIdx] ?? 0);

  const num = priorState1 * (l1 + epsilon);
  const den = num + (1 - priorState1) * (l0 + epsilon);
  if (!Number.isFinite(den) || den <= 0) return priorState1;
  return Math.min(1, Math.max(0, num / den));
}

/**
 * Receiver-Side Bayesian Inversion (High-EQ Restoration Decoder):
 * Given an observed action index `observedIdx` (a_hat) and the receiver's own subjective
 * estimate of the sender & environment distortion kernels (assumedOutKernel, assumedBaseKernel),
 * computes the posterior distribution P_j(a | a_hat) over original intended actions a in {0..K-1}.
 *
 * Strictly zero God-view peeking: NEVER reads the true intended action or true environment kernels.
 */
export function bayesianInvertAction(
  observedIdx: number,
  assumedOutKernel: KernelConfig | undefined,
  assumedBaseKernel: KernelConfig | undefined,
  K: number,
  actionPrior?: ProbVector,
  penetrations?: PenetrationSpec[],
  epsilon = 1e-12
): ProbVector {
  const unnormalized = new Array<number>(K).fill(0);
  let total = 0;
  for (let a = 0; a < K; a++) {
    const priorA = actionPrior ? Math.max(0, actionPrior[a] ?? 0) : 1 / K;
    const pen = penetrations ? penetrations[a] ?? 0 : 0;
    const dist = computeEffectiveObservationDist(a, pen, assumedOutKernel, assumedBaseKernel, undefined, K);
    const likelihood = Math.max(0, dist[observedIdx] ?? 0) + epsilon;
    const post = priorA * likelihood;
    unnormalized[a] = post;
    total += post;
  }
  if (!Number.isFinite(total) || total <= 0) {
    return new Array<number>(K).fill(1 / K);
  }
  return unnormalized.map((v) => v / total);
}

/**
 * Multiplicative Sequential Bayesian Inversion over a multi-round observation sequence:
 *   P_t(a) ∝ P_{t-1}(a) * P(a_hat_t | a; assumedOutKernel, assumedBaseKernel)
 * Properly compounds evidence multiplicatively across rounds (always normalized to sum to 1).
 */
export function sequentialBayesianInvert(
  observedIndices: readonly number[],
  assumedOutKernel: KernelConfig | undefined,
  assumedBaseKernel: KernelConfig | undefined,
  K: number,
  initialPrior?: ProbVector,
  penetrations?: PenetrationSpec[],
  epsilon = 1e-12
): ProbVector {
  const post = initialPrior ? [...initialPrior] : new Array<number>(K).fill(1 / K);
  if (observedIndices.length === 0) return post;

  // Precompute P(a_hat | a) table ONCE (K rows) instead of rebuilding Softmax matrices on every observation!
  // Cuts Math.exp() calls by ~50x-100x in multi-round simulations.
  const likelihoodTable: ProbVector[] = new Array(K);
  if (!penetrations) {
    // Fast path: penetration = 0 for all actions -> build M_out & M_base ONCE each!
    const mOut = buildEffectiveKernelMatrix(assumedOutKernel, 0, K);
    const mBase = buildEffectiveKernelMatrix(assumedBaseKernel, 0, K);
    for (let a = 0; a < K; a++) {
      likelihoodTable[a] = vecMatMul(mOut[a], mBase);
    }
  } else {
    for (let a = 0; a < K; a++) {
      likelihoodTable[a] = computeEffectiveObservationDist(
        a,
        penetrations[a] ?? 0,
        assumedOutKernel,
        assumedBaseKernel,
        undefined,
        K
      );
    }
  }

  for (let t = 0; t < observedIndices.length; t++) {
    const obsIdx = observedIndices[t];
    let total = 0;
    for (let a = 0; a < K; a++) {
      const p = post[a] * (Math.max(0, likelihoodTable[a][obsIdx] ?? 0) + epsilon);
      post[a] = p;
      total += p;
    }
    if (Number.isFinite(total) && total > 0) {
      const inv = 1 / total;
      for (let a = 0; a < K; a++) post[a] *= inv;
    }
  }
  return post;
}

/**
 * Online Dynamic Calibration of Receiver's Assumed Sender Kernel M_hat_out^(t)(i):
 * Strictly uses ONLY the receiver's own observed history of peer i (zero God-view peeking!).
 * - Starts from population prior `priorOutKernel` at t = 0.
 * - As observations accumulate, updates the estimated sender potential bias h_hat and clarity beta_hat
 *   at the receiver's learning rate `learningRate` in [0, 1] (higher = faster high-EQ adaptation).
 */
export function calibrateAssumedOutKernel(
  observedIndices: readonly number[],
  priorOutKernel: KernelConfig,
  K: number,
  learningRate = 0.35
): KernelConfig {
  const n = observedIndices.length;
  if (n === 0 || learningRate <= 0) return priorOutKernel;

  // Empirical frequency of each observed action slot from this specific sender
  const counts = new Array<number>(K).fill(0);
  for (const idx of observedIndices) {
    if (idx >= 0 && idx < K) counts[idx] += 1;
  }

  // Estimate empirical dispersion (variance of observed indices): low dispersion => clearer sender
  const meanIdx = observedIndices.reduce((s, v) => s + v, 0) / n;
  const variance = observedIndices.reduce((s, v) => s + (v - meanIdx) * (v - meanIdx), 0) / n;
  const weight = 1 - Math.pow(1 - Math.min(1, Math.max(0, learningRate)), n);

  const priorBeta = priorOutKernel.beta ?? 2.35;
  const inferredBeta = Math.max(0.8, Math.min(5.0, 3.8 - 0.85 * variance));
  const nextBeta = (1 - weight) * priorBeta + weight * inferredBeta;

  // Update empirical potential bias h_hat toward repeatedly over-represented slots (e.g. polite chatter)
  const priorH = priorOutKernel.h ?? new Array<number>(K).fill(0);
  const nextH = new Array<number>(K);
  for (let j = 0; j < K; j++) {
    const empExcess = counts[j] / n - 1 / K;
    nextH[j] = (1 - weight) * (priorH[j] ?? 0) + weight * (empExcess * 2.0);
  }

  return {
    ...priorOutKernel,
    enabled: true,
    beta: nextBeta,
    h: nextH,
  };
}

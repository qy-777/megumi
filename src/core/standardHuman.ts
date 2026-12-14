/**
 * Standard Human Baseline Profile (Zero-Point Anchor for All Scenarios & Characters)
 *
 * Every parameter is anchored to an explicit dimensionless or physical reference point
 * (zero arbitrary magic numbers). All characters in any scenario template should be
 * expressed strictly as explicit deviations from `STANDARD_HUMAN`.
 */

import { ActionSpec, KernelConfig, Matrix } from './types.js';

export const STANDARD_HUMAN = {
  /** Exact inverse temperature where K=6 banded S(rho=0.4) yields p_acc = 50% single-layer accuracy */
  betaC: 2.35,
  /** Adjacent semantic similarity coupling in tridiagonal banded S */
  rho0: 0.40,
  /** Dimensionless single complete path cost anchor (time & emotion) */
  cPathTime: 8,
  cPathEmo: 11,
  /** Baseline budget multiplier (1.0x single complete path) */
  kappa: 1.0,
  /** Balanced average person's deep interaction objective output */
  deepOutput: { stability: 5, resource: 5 },
  /** Baseline online calibration learning rate (moderate prior regularization) */
  etaLearn: 0.20,
  /** Baseline emotional fatigue clarity decay at 100% emotion depletion */
  fatigueDecay: 0.35,
  /** Baseline emotional withdrawal shift (+h_idle when emotionally depleted: "心累不想聊了") */
  fatigueIdleShift: 0.8,
} as const;

/** Build K x K strictly diagonally dominant tridiagonal similarity matrix S(rho) */
export function buildBandedSimilarity(K: number, rho = STANDARD_HUMAN.rho0): Matrix {
  return Array.from({ length: K }, (_, i) =>
    Array.from({ length: K }, (_, j) => (i === j ? 1 : Math.abs(i - j) === 1 ? rho : 0))
  );
}

export const STANDARD_S_BANDED: Matrix = buildBandedSimilarity(6, STANDARD_HUMAN.rho0);

/**
 * State-dependent emotional fatigue kernel factory:
 * As emotion budget depletes (spentRatio -> 1):
 * 1. Clarity beta decays by up to `decay` (e.g. 35%);
 * 2. Idle withdrawal potential h[1] shifts upward by `idleShift * spentRatio` ("心累不想聊了").
 */
export function createFatigueKernelFn(
  maxEmo: number,
  decay: number = STANDARD_HUMAN.fatigueDecay,
  idleShift: number = STANDARD_HUMAN.fatigueIdleShift
) {
  return (ctx: { budgetVecRem?: Record<string, number>; baseKernel: KernelConfig }): KernelConfig => {
    if (!ctx.baseKernel.enabled || (decay <= 0 && idleShift <= 0) || maxEmo <= 0) {
      return ctx.baseKernel;
    }
    const emoRem = ctx.budgetVecRem?.emotion ?? maxEmo;
    const spentRatio = Math.min(1, Math.max(0, 1 - emoRem / maxEmo));
    const factor = Math.max(0.25, 1 - decay * spentRatio);
    const nextBeta = Number(((ctx.baseKernel.beta ?? STANDARD_HUMAN.betaC) * factor).toFixed(4));
    const baseH = ctx.baseKernel.h ?? [0, 0, 0, 0, 0, 0];
    const nextH = [...baseH];
    if (nextH.length > 1 && idleShift > 0) {
      nextH[1] = Number((nextH[1] + idleShift * spentRatio).toFixed(4));
    }
    return { ...ctx.baseKernel, beta: nextBeta, h: nextH };
  };
}

/** Standard 6-action space parameterized by relative deviations in stability & resource output */
export function createStandardActionSpace(
  stabilityScale = 0.5,
  resourceVal = STANDARD_HUMAN.deepOutput.resource
): ActionSpec[] {
  return [
    {
      id: 'withdraw', index: 0, name: '体面退场',
      cost: { time: 0, emotion: 0 }, penetration: 0,
      outputValue: { stability: 0, resource: 0 },
      isTerminal: true, bypassChannel: true,
      rationale: '零成本终态旁路。',
    },
    {
      id: 'idle', index: 1, name: '观望等待',
      cost: { time: 0.5, emotion: 0 }, penetration: 0,
      outputValue: { stability: 0, resource: 0 },
      isTerminal: false,
      rationale: '仅流逝半单位时间。',
    },
    {
      id: 'casual_social', index: 2, name: '浅层一般社交 (基准1:1)',
      cost: { time: 1, emotion: 1 },
      penetration: { out: 0.3, base: 0.5, in: 0.3 },
      outputValue: { stability: Number((2 * stabilityScale).toFixed(2)), resource: 1 },
      isTerminal: false,
      rationale: '低穿透浅层试探。',
    },
    {
      id: 'focused_date', index: 3, name: '当面一对一深度约会 (高穿透防伪)',
      cost: { time: 2.5, emotion: 2 },
      penetration: { out: 1.2, base: 3.0, in: 2.5 },
      outputValue: { stability: Number((10 * stabilityScale).toFixed(2)), resource: resourceVal },
      isTerminal: false,
      rationale: '当面高带宽穿透：按 S[a][â] 平滑兑现客观产出。',
    },
    {
      id: 'commit_push', index: 4, name: '明确表白/确立关系',
      cost: { time: 1, emotion: 5 },
      penetration: { out: 1.5, base: 3.0, in: 3.0 },
      outputValue: { stability: Number((12 * stabilityScale).toFixed(2)), resource: resourceVal },
      isTerminal: true,
      rationale: '强穿透确立关系（终态动作）。',
    },
    {
      id: 'self_improve', index: 5, name: '修炼自身表达(不改ξ_A)',
      cost: { time: 1.5, emotion: 3.5 }, penetration: 0,
      outputValue: { stability: 0, resource: 0 },
      isTerminal: false, bypassChannel: true,
      selfEffects: { deltaOutBeta: 1.5, diminishingAnchor: STANDARD_HUMAN.betaC },
      rationale: '仅提升表达 β_out（边际递减），无法伪造不可锻造的内生稀缺特质 ξ_A。',
    },
  ];
}

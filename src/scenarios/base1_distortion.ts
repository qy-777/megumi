/**
 * Orthogonal Basis 1: Channel Distortion & Directional Bias Axis (Full Implementation)
 *
 * Tests how asymmetric distortion (false-positive flattery vs false-negative coldness)
 * shifts the optimal policy between low-threshold screening, high-threshold screening,
 * direct commitment, and immediate withdrawal.
 */

import { ActionSpec, ScenarioConfig } from '../core/types.js';
import {
  createDirectCommitPolicy,
  createDummyPassivePolicy,
  createImmediateWithdrawPolicy,
  createThresholdProbePolicy,
} from '../policies/presets.js';
import {
  createExpectedValueObjective,
  createNeutralObjective,
} from '../utilities/presets.js';

export function buildStandardActionSpace(
  probeCost = 5,
  commitCost = 25,
  commitPenetration = 4.5
): ActionSpec[] {
  return [
    { id: 'withdraw', index: 0, name: '撤退止损', cost: 0, penetration: 0.5, isTerminal: true },
    { id: 'idle', index: 1, name: '观望不作为', cost: 0, penetration: 0.0, isTerminal: false },
    { id: 'probe', index: 2, name: '低成本试探', cost: probeCost, penetration: 0.2, isTerminal: false },
    { id: 'commit', index: 3, name: '高成本穿透', cost: commitCost, penetration: commitPenetration, isTerminal: true },
  ];
}

export function createBase1DistortionScenario(): ScenarioConfig {
  const actionSpace = buildStandardActionSpace(5, 25, 4.5);

  return {
    meta: {
      id: 'base1_distortion',
      name: '正交基底 1：信道失真与势场偏向轴',
      orthogonalAxis: '环境底噪逆温度 beta_base 与势场向量 h_base（假阳性引力 vs 假阴性斥力）',
      refutedAttribution: {
        wrongAttribution: '把对方的客套或冷淡归因为“人品虚伪”或“对我没兴趣”',
        trapAction: '在强假阳性势场下轻信低成本信号盲目重注，或在强假阴性势场下过早撤退误杀高价值对象',
        phaseVariable: '环境底噪核 M_base 的逆温度 beta_base 与倾向势场 h_base',
      },
      blindSpots: [
        '假设对手策略在单局内固定，不包含对手主动针对我方阈值进行欺骗升级的博弈演化。',
        '假设单次交互仅涉及双方，未纳入第三方声誉外溢。',
      ],
    },
    horizonT: 6,
    environment: {
      baseKernel: {
        enabled: true,
        beta: 1.5,
        gamma: 1.0,
        h: [0, 0, 0.8, 0], // Positive potential field pulling toward 'probe'
      },
    },
    agents: [
      {
        id: 'focal',
        name: '决策主体 A',
        priorState1: 0.5,
        fixedTrueState: 1,
        budgetMax: 60,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: {},
        inKernel: {},
        policyId: 'probe_std',
        policyFn: createThresholdProbePolicy(0.65, 0.25),
        objective: createExpectedValueObjective(100, 1.0),
      },
      {
        id: 'peer',
        name: '交互对象 B',
        priorState1: 0.45,
        budgetMax: 100,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: {},
        inKernel: {},
        policyId: 'passive_peer',
        policyFn: createDummyPassivePolicy('probe', 'idle'),
        objective: createNeutralObjective(),
      },
    ],
    focalAgentIndex: 0,
    policyPool: [
      { id: 'withdraw', shortCode: 'W', name: '直接撤退 (Withdraw)', policyFn: createImmediateWithdrawPolicy() },
      { id: 'probe_strict', shortCode: 'S', name: '高门槛试探 (Strict Probe)', policyFn: createThresholdProbePolicy(0.75, 0.35) },
      { id: 'probe_lenient', shortCode: 'L', name: '高容忍试探 (Lenient Probe)', policyFn: createThresholdProbePolicy(0.55, 0.15) },
      { id: 'direct_commit', shortCode: 'D', name: '直接重注穿透 (Direct Commit)', policyFn: createDirectCommitPolicy() },
    ],
  };
}

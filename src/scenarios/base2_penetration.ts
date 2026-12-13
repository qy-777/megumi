/**
 * Orthogonal Basis 2: Cost-Penetration Axis (Full Implementation)
 *
 * Tests the phase transition between:
 * - W (Immediate Withdraw): dead zone when base noise is too high & commit cost is too high
 * - P (Sequential Threshold Probe): low-cost screening when base noise is moderate
 * - D (Direct High-Cost Commit): beats probing when base noise is high enough to drown out
 *   low-penetration probes, provided commit cost is still affordable relative to U_win = 100.
 */

import { ScenarioConfig } from '../core/types.js';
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
import { buildStandardActionSpace } from './base1_distortion.js';

export function createBase2PenetrationScenario(): ScenarioConfig {
  const actionSpace = buildStandardActionSpace(6, 25, 5.0);

  return {
    meta: {
      id: 'base2_penetration',
      name: '正交基底 2：成本-穿透轴',
      orthogonalAxis: '环境底噪清晰度 beta_base (X轴) vs 高穿透动作成本 C(commit) (Y轴)',
      refutedAttribution: {
        wrongAttribution: '把高噪声下低成本试探屡屡失败归因为“话术不够好”或“情商低”',
        trapAction: '在信道逆温度 beta 极低时继续反复追加低穿透试探，白白耗尽预算',
        phaseVariable: '环境底噪逆温度 beta_base 与高成本动作的客观穿透力 delta(commit) / 成本 C(commit)',
      },
      blindSpots: [
        '未考虑单次重注失败后对后续其他对象造成的外部声誉连带损失。',
        '假设单次成功收益固定锚定为 U_win = 100。',
      ],
    },
    horizonT: 6,
    environment: {
      baseKernel: {
        enabled: true,
        beta: 1.5,
        gamma: 1.0,
      },
    },
    agents: [
      {
        id: 'focal',
        name: '决策主体 A',
        priorState1: 0.5,
        fixedTrueState: 1,
        budgetMax: 80,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: {},
        inKernel: {},
        policyId: 'probe_std',
        policyFn: createThresholdProbePolicy(0.62, 0.28),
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
      { id: 'probe_std', shortCode: 'P', name: '序贯低成本试探 (Probe)', policyFn: createThresholdProbePolicy(0.62, 0.28) },
      { id: 'direct_commit', shortCode: 'D', name: '高成本直接穿透 (Direct)', policyFn: createDirectCommitPolicy() },
    ],
  };
}

/**
 * Orthogonal Basis 3: Budget Competition Axis (N >= 3 Schema Skeleton)
 *
 * Compares allocating finite budget B_max across multiple peers with different
 * noise kernels (e.g. high-value high-noise peer vs medium-value low-noise peer).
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

export function createBase3CompetitionScenario(): ScenarioConfig {
  const actionSpace = buildStandardActionSpace(5, 25, 0.85);

  return {
    meta: {
      id: 'base3_competition',
      name: '正交基底 3：多主体预算竞争轴 (N>=3 骨架)',
      orthogonalAxis: '有限总预算 B_max 下，高回报高噪声对象与中回报低噪声对象的验证税竞争',
      refutedAttribution: {
        wrongAttribution: '认为“只要目标上限够高，多花点精力磨合一定划算”',
        trapAction: '在总预算受限时将大部分成本耗费在高人噪对象的反复验证上，导致错过低噪声确定性收益',
        phaseVariable: '总预算 B_max 与各对手输入/输出核 M_out / M_in 的噪声差值',
      },
      blindSpots: [
        '当前骨架采用星型交互（外围实体互不直接交互），未引入多方动态结盟。',
      ],
    },
    horizonT: 8,
    environment: {
      baseKernel: { enabled: true, beta: 2.0, gamma: 1.0 },
    },
    agents: [
      {
        id: 'focal',
        name: '决策主体 A',
        priorState1: 0.5,
        fixedTrueState: 1,
        budgetMax: 45,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: { enabled: false },
        inKernel: { enabled: false },
        policyId: 'probe_std',
        policyFn: createThresholdProbePolicy(0.65, 0.25),
        objective: createExpectedValueObjective(100, 1.0),
      },
      {
        id: 'peer_noisy',
        name: '高噪声高回报对象 B1',
        priorState1: 0.5,
        budgetMax: 100,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: { enabled: true, beta: 0.6, gamma: 0.2 },
        inKernel: { enabled: true, beta: 0.8, gamma: 0.1 },
        policyId: 'passive_1',
        policyFn: createDummyPassivePolicy('probe', 'idle'),
        objective: createNeutralObjective(),
      },
      {
        id: 'peer_clean',
        name: '低噪声稳健对象 B2',
        priorState1: 0.5,
        budgetMax: 100,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: { enabled: true, beta: 3.5, gamma: 1.0 },
        inKernel: { enabled: true, beta: 3.5, gamma: 1.0 },
        policyId: 'passive_2',
        policyFn: createDummyPassivePolicy('probe', 'idle'),
        objective: createNeutralObjective(),
      },
    ],
    focalAgentIndex: 0,
    policyPool: [
      { id: 'withdraw', shortCode: 'W', name: '直接撤退', policyFn: createImmediateWithdrawPolicy() },
      { id: 'probe_std', shortCode: 'P', name: '序贯试探', policyFn: createThresholdProbePolicy(0.65, 0.25) },
      { id: 'direct_commit', shortCode: 'D', name: '直接穿透', policyFn: createDirectCommitPolicy() },
    ],
  };
}

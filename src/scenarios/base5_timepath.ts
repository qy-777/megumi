/**
 * Orthogonal Basis 5: Time-Path & Long-Horizon Tolerance Axis (Schema Skeleton)
 *
 * Large horizon T and large budget B_max with LongTermCumulativeObjective,
 * testing how occasional random noise breaks low-tolerance policies in long-term relationships.
 */

import { ScenarioConfig } from '../core/types.js';
import {
  createDirectCommitPolicy,
  createDummyPassivePolicy,
  createImmediateWithdrawPolicy,
  createThresholdProbePolicy,
} from '../policies/presets.js';
import {
  createLongTermCumulativeObjective,
  createNeutralObjective,
} from '../utilities/presets.js';
import { buildStandardActionSpace } from './base1_distortion.js';

export function createBase5TimepathScenario(): ScenarioConfig {
  const actionSpace = buildStandardActionSpace(4, 20, 0.85);

  return {
    meta: {
      id: 'base5_timepath',
      name: '正交基底 5：时间路径与长期容错轴 (极大 T, B 骨架)',
      orthogonalAxis: '长周期 T 与高预算 B 下，偶发随机噪声对低容忍止损策略的误杀效应',
      refutedAttribution: {
        wrongAttribution: '把筛选期的“一次冷淡即止损”直接照搬到长期高价值合作中',
        trapAction: '在长期关系中对单次随机负向观测过度敏感，触发不可逆撤退',
        phaseVariable: '时间跨度 T、单轮累计收益与策略的撤退阈值',
      },
      blindSpots: [
        '当前骨架假设对手隐状态 s 在长周期内恒定，未建模隐状态随时间漂移（背叛/变质）的马尔可夫切换。',
      ],
    },
    horizonT: 20,
    environment: {
      baseKernel: { enabled: true, beta: 2.0, gamma: 1.0 },
    },
    agents: [
      {
        id: 'focal',
        name: '长期维护方 A',
        priorState1: 0.85,
        fixedTrueState: 1,
        budgetMax: 200,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: {},
        inKernel: {},
        policyId: 'probe_lenient',
        policyFn: createThresholdProbePolicy(0.99, 0.1),
        objective: createLongTermCumulativeObjective(20, 1.0),
      },
      {
        id: 'peer',
        name: '长期伙伴 B',
        priorState1: 0.85,
        budgetMax: 200,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: {},
        inKernel: {},
        policyId: 'passive_partner',
        policyFn: createDummyPassivePolicy('probe', 'idle'),
        objective: createNeutralObjective(),
      },
    ],
    focalAgentIndex: 0,
    policyPool: [
      { id: 'withdraw', shortCode: 'W', name: '直接撤退', policyFn: createImmediateWithdrawPolicy() },
      { id: 'probe_strict', shortCode: 'S', name: '低容忍严筛', policyFn: createThresholdProbePolicy(0.99, 0.45) },
      { id: 'probe_lenient', shortCode: 'L', name: '高容忍维系', policyFn: createThresholdProbePolicy(0.99, 0.05) },
      { id: 'direct_commit', shortCode: 'D', name: '直接终结穿透', policyFn: createDirectCommitPolicy() },
    ],
  };
}

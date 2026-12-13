/**
 * Orthogonal Basis 4: Goal Misalignment Axis (Schema Skeleton)
 *
 * Demonstrates independent per-agent successCondition(history) & utilityFn:
 * Agent A seeks commitment/advancement, while Agent B seeks maintaining distance/low cost.
 */

import { ScenarioConfig } from '../core/types.js';
import {
  createDirectCommitPolicy,
  createDummyPassivePolicy,
  createImmediateWithdrawPolicy,
  createThresholdProbePolicy,
} from '../policies/presets.js';
import {
  createCliffRiskAverseObjective,
  createExpectedValueObjective,
} from '../utilities/presets.js';
import { buildStandardActionSpace } from './base1_distortion.js';

export function createBase4MisalignmentScenario(): ScenarioConfig {
  const actionSpace = buildStandardActionSpace(5, 25, 0.85);

  return {
    meta: {
      id: 'base4_misalignment',
      name: '正交基底 4：目标错位轴 (独立 successCondition 骨架)',
      orthogonalAxis: '双边独立目标函数与成功条件错位（推进派 vs 维持距离派）',
      refutedAttribution: {
        wrongAttribution: '默认对方与自己追求同一目标，把对方的回避解读为“考验”或“沟通误会”',
        trapAction: '在目标函数根本错位时盲目提高投入成本，试图用诚意感化对方',
        phaseVariable: '各实体独立的 successCondition 与效用函数结构',
      },
      blindSpots: [
        '不包含长期交互中通过外部契约重构双方效用函数的机制。',
      ],
    },
    horizonT: 6,
    environment: {
      baseKernel: { enabled: true, beta: 2.0, gamma: 1.0 },
    },
    agents: [
      {
        id: 'agent_a',
        name: '推进方 A',
        priorState1: 0.5,
        fixedTrueState: 1,
        budgetMax: 60,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: {},
        inKernel: {},
        policyId: 'probe_std',
        policyFn: createThresholdProbePolicy(0.65, 0.25),
        objective: createCliffRiskAverseObjective(100, 80, 1.0),
      },
      {
        id: 'agent_b',
        name: '边界维持方 B',
        priorState1: 0.3,
        budgetMax: 60,
        actionSpace: actionSpace.map((a) => ({ ...a })),
        outKernel: {},
        inKernel: {},
        policyId: 'passive_b',
        policyFn: createDummyPassivePolicy('probe', 'idle'),
        objective: {
          // Independent successCondition: B succeeds by keeping A from over-committing while spending minimal budget
          successCondition: (history, finalState) =>
            finalState.budgetSpent <= 10 &&
            !history.some((r) => r.toId === finalState.id && r.observedActionId === 'commit'),
          utilityFn: (history, finalState) => {
            const keptDistance = !history.some(
              (r) => r.toId === finalState.id && r.observedActionId === 'commit'
            );
            return (keptDistance ? 80 : -20) - finalState.budgetSpent;
          },
        },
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

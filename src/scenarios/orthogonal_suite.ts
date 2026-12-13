/**
 * 7 Independent-Reviewer Orthogonal Cases (O1 - O7)
 * Faithfully implements every parameter, action space, utilityFn, policyPool,
 * and 2D sweep axis specified by the Independent Reviewer & Auditor.
 */

import { ScenarioTemplate } from '../core/template.js';
import { ActionSpec, FullHistoryRecord, PolicyFn, ScenarioConfig } from '../core/types.js';
import {
  createDirectCommitPolicy,
  createDummyPassivePolicy,
  createImmediateWithdrawPolicy,
} from '../policies/presets.js';
import { createNeutralObjective } from '../utilities/presets.js';

function makeBaseActions(probeCost = 6, commitCost = 30, commitPen: ActionSpec['penetration'] = 6): ActionSpec[] {
  return [
    { id: 'withdraw', index: 0, name: '撤退止损', cost: 0, penetration: 0, isTerminal: true },
    { id: 'idle', index: 1, name: '观望不作为', cost: 0, penetration: 0, isTerminal: false },
    { id: 'probe', index: 2, name: '低成本试探', cost: probeCost, penetration: 0, isTerminal: false },
    { id: 'commit', index: 3, name: '高成本穿透', cost: commitCost, penetration: commitPen, isTerminal: true },
  ];
}

/** O1 Policy P: probe up to 2 rounds; commit if positive signal (idx >= 2) observed, else withdraw */
function createO1ProbePolicy(): PolicyFn {
  return (selfState, history, context) => {
    const targetId = context.peerIds[0];
    const incoming = history.filter((h) => h.direction === 'incoming' && h.peerId === targetId);
    const posCount = incoming.filter((h) => (h.observedOpponentActionIdx ?? 0) >= 2).length;
    if (posCount >= 1) return { targetId, actionId: 'commit' };
    if (selfState.t >= 2) return { targetId, actionId: 'withdraw' };
    return { targetId, actionId: 'probe' };
  };
}

/** O2/O7 Count-based screener: requires `minPos` positive observations (idx >= 2) before commit */
function createCountScreenerPolicy(minPos: number, maxProbeRounds = 3): PolicyFn {
  return (selfState, history, context) => {
    const targetId = context.peerIds[0];
    const incoming = history.filter((h) => h.direction === 'incoming' && h.peerId === targetId);
    const posCount = incoming.filter((h) => (h.observedOpponentActionIdx ?? 0) >= 2).length;
    if (posCount >= minPos) return { targetId, actionId: 'commit' };
    const remainingRounds = context.horizonT - selfState.t;
    // Need at least (minPos - posCount) more observations + 1 round to commit
    if (remainingRounds <= minPos - posCount || selfState.t >= maxProbeRounds) {
      return { targetId, actionId: 'withdraw' };
    }
    return { targetId, actionId: 'probe' };
  };
}

/** O1: Base clarity beta_base vs Commit cost C(commit) */
export const O1_TEMPLATE: ScenarioTemplate = {
  id: 'O1_penetration_cost',
  name: 'O1：基底相变与成本-穿透轴',
  applicableScope: '单边被动对手（定理2推论）、out/in 核关闭、仅环境底噪生效的公开市场筛选场景。',
  assumptions: [
    { parameter: 'U_win = 100', valueSummary: '成功合作基准收益', realityMeaning: '所有成本均按成功收益的百分比无量纲化' },
    { parameter: 'P_0 = 0.45', valueSummary: '对手高价值先验', realityMeaning: '半陌生人/公开市场中不到一半对象具备真实合作价值' },
    { parameter: 'penetration(commit) = 6', valueSummary: '高成本动作穿透力', realityMeaning: '实质重注可将信道逆温度提升 +6' },
  ],
  meta: {
    id: 'O1_penetration_cost',
    name: 'O1：基底相变与极端边界退化',
    orthogonalAxis: '环境底噪清晰度 beta_base vs 高穿透动作成本 C(commit)',
    refutedAttribution: {
      wrongAttribution: '把高噪声下试探失败归咎于话术技巧不足',
      trapAction: '在低清晰度高成本区继续反复低穿透试探',
      phaseVariable: 'environment.baseKernel.beta 与 commit.cost',
    },
    blindSpots: ['未包含多对象并行竞争与双边活跃博弈。'],
  },
  knobs: [
    { path: 'environment.baseKernel.beta', label: '环境底噪清晰度 β_base', min: 0, max: 4, step: 0.4, defaultValue: 1.5, sweepValues: [0.0, 0.4, 0.8, 1.2, 1.6, 2.0, 2.4, 2.8, 3.2, 3.6, 4.0] },
    { path: 'agents[0].actionSpace[3].cost', label: '重注穿透成本 C(commit)', min: 10, max: 66, step: 8, defaultValue: 30, sweepValues: [10, 18, 26, 34, 42, 50, 58, 66] },
    { path: 'agents[1].priorState1', label: '对手高价值先验 P₀', min: 0.1, max: 0.9, step: 0.1, defaultValue: 0.45 },
  ],
  defaultAxes: { xPath: 'environment.baseKernel.beta', yPath: 'agents[0].actionSpace[3].cost' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeBaseActions(6, 30, 6);
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
    return {
      meta: O1_TEMPLATE.meta,
      horizonT: 4,
      environment: { baseKernel: { enabled: true, beta: 1.5, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'P', policyFn: createO1ProbePolicy(),
          objective: {
            successCondition: successFn,
            utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - f.budgetSpent,
          },
        },
        {
          id: 'peer', name: '被动对手 B', priorState1: 0.45, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'passive', policyFn: createDummyPassivePolicy('probe', 'idle'),
          objective: createNeutralObjective(),
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '直接撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'P', shortCode: 'P', name: '序贯试探 (P)', policyFn: createO1ProbePolicy() },
        { id: 'D', shortCode: 'D', name: '直接穿透 (D)', policyFn: createDirectCommitPolicy() },
      ],
    };
  },
};

/** O2: Asymmetric potential h_base[2] vs prior P_0 */
export const O2_TEMPLATE: ScenarioTemplate = {
  id: 'O2_asymmetric_potential',
  name: 'O2：势场非对称偏置（假阳性客套 vs 假阴性冷淡）',
  applicableScope: '固定基础清晰度 β_base=1.5，考察环境势场 h[2]（客套引力 vs 冷淡斥力）对严格/宽松筛选阈值的非对称驱动。',
  assumptions: [
    { parameter: 'h[2] > 0 / < 0', valueSummary: '积极信号势场', realityMeaning: '正值代表客套引力（假阳性），负值代表冷淡斥力（假阴性）' },
    { parameter: '误投惩罚 = -30', valueSummary: '对 s=0 错误 commit 额外扣 30', realityMeaning: '错误重注不仅损失动作成本，还产生额外沉没/机会损失' },
  ],
  meta: {
    id: 'O2_asymmetric_potential',
    name: 'O2：势场非对称偏置',
    orthogonalAxis: '势场 h_base[2] vs 对手先验 P_0(s_1=1)',
    refutedAttribution: {
      wrongAttribution: '把客套环境误判为高意向，或把冷淡环境误判为无意向',
      trapAction: '在强客套低先验区采用宽松筛选，或在强冷淡高先验区死守严格筛选',
      phaseVariable: 'environment.baseKernel.h[2] 与 agents[1].priorState1',
    },
    blindSpots: ['未包含动态调整筛选阈值的自适应策略。'],
  },
  knobs: [
    { path: 'environment.baseKernel.h[2]', label: '积极信号势场 h[2]', min: -4, max: 4, step: 1, defaultValue: 0, sweepValues: [-4, -3, -2, -1, 0, 1, 2, 3, 4] },
    { path: 'agents[1].priorState1', label: '对手高价值先验 P₀', min: 0.15, max: 0.9, step: 0.15, defaultValue: 0.45, sweepValues: [0.15, 0.30, 0.45, 0.60, 0.75, 0.90] },
  ],
  defaultAxes: { xPath: 'environment.baseKernel.h[2]', yPath: 'agents[1].priorState1' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeBaseActions(5, 35, 6);
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
    const ruinFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && f.peerTrueStates[r.toId] === 0);
    return {
      meta: O2_TEMPLATE.meta,
      horizonT: 5,
      environment: { baseKernel: { enabled: true, beta: 1.5, gamma: 0.5, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'S', policyFn: createCountScreenerPolicy(2, 4),
          objective: {
            successCondition: successFn,
            ruinCondition: ruinFn,
            utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - (ruinFn(h, f) ? 30 : 0) - f.budgetSpent,
          },
        },
        {
          id: 'peer', name: '被动对手 B', priorState1: 0.45, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'passive', policyFn: createDummyPassivePolicy('probe', 'idle'),
          objective: createNeutralObjective(),
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'S', shortCode: 'S', name: '严格2次确认 (S)', policyFn: createCountScreenerPolicy(2, 4) },
        { id: 'L', shortCode: 'L', name: '宽松1次确认 (L)', policyFn: createCountScreenerPolicy(1, 4) },
        { id: 'D', shortCode: 'D', name: '直接重注 (D)', policyFn: createDirectCommitPolicy() },
      ],
    };
  },
};

/** O3: Per-layer penetration mismatch (public_push base vs private_proof in) */
export const O3_TEMPLATE: ScenarioTemplate = {
  id: 'O3_layer_penetration',
  name: 'O3：分渠道穿透错配（公开高调 vs 私下破冰）',
  applicableScope: '环境底噪核与接收方认知偏见核同时启用，考察定向分渠道穿透动作在不同瓶颈下的占优翻转。',
  assumptions: [
    { parameter: 'public_push', valueSummary: 'pen={base:10, in:0}', realityMeaning: '公开高调承诺可击穿嘈杂环境，但撼动不了对方内心偏见' },
    { parameter: 'private_proof', valueSummary: 'pen={base:0, in:10}', realityMeaning: '私下精准交付可穿透个人防备，但扛不住公共环境底噪' },
  ],
  meta: {
    id: 'O3_layer_penetration',
    name: 'O3：分渠道穿透错配',
    orthogonalAxis: 'environment.baseKernel.beta vs agents[1].inKernel.beta',
    refutedAttribution: {
      wrongAttribution: '认为只要花钱够多、声势够大就能解决所有沟通障碍',
      trapAction: '在对方存在强认知防备时盲目加大公开声势，或在嘈杂公共环境中仅做私下低声量沟通',
      phaseVariable: 'baseKernel.beta 与 inKernel.beta',
    },
    blindSpots: ['未包含同时具备双层穿透的超高成本复合动作。'],
  },
  knobs: [
    { path: 'environment.baseKernel.beta', label: '环境底噪清晰度 β_base', min: 0, max: 4, step: 0.8, defaultValue: 1.6, sweepValues: [0.0, 0.8, 1.6, 2.4, 3.2, 4.0] },
    { path: 'agents[1].inKernel.beta', label: '对手认知清晰度 β_in', min: 0, max: 4, step: 0.8, defaultValue: 1.6, sweepValues: [0.0, 0.8, 1.6, 2.4, 3.2, 4.0] },
  ],
  defaultAxes: { xPath: 'environment.baseKernel.beta', yPath: 'agents[1].inKernel.beta' },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '撤退', cost: 0, penetration: 0, isTerminal: true },
      { id: 'idle', index: 1, name: '观望', cost: 0, penetration: 0, isTerminal: false },
      { id: 'public_push', index: 2, name: '公开高调', cost: 15, penetration: { out: 0, base: 10, in: 0 }, isTerminal: true },
      { id: 'private_proof', index: 3, name: '私下破冰', cost: 15, penetration: { out: 0, base: 0, in: 10 }, isTerminal: true },
    ];
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.observedActionIdx >= 2 && f.peerTrueStates[r.toId] === 1);
    return {
      meta: O3_TEMPLATE.meta,
      horizonT: 2,
      environment: { baseKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 60,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'B', policyFn: createDirectCommitPolicy('public_push'),
          objective: { successCondition: successFn, utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - f.budgetSpent },
        },
        {
          id: 'peer', name: '有偏见对手 B', priorState1: 0.75, budgetMax: 60,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false },
          inKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 2.0, 0, -2.0] },
          policyId: 'passive', policyFn: createDummyPassivePolicy('public_push', 'idle'),
          objective: createNeutralObjective(),
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'B', shortCode: 'B', name: '公开高调 (B)', policyFn: createDirectCommitPolicy('public_push') },
        { id: 'I', shortCode: 'I', name: '私下破冰 (I)', policyFn: createDirectCommitPolicy('private_proof') },
      ],
    };
  },
};

/** O4: Sender output distortion M_out vs Receiver input bias M_in */
export const O4_TEMPLATE: ScenarioTemplate = {
  id: 'O4_out_vs_in_asymmetry',
  name: 'O4：发送方表达障碍 M_out vs 接收方固有偏见 M_in',
  applicableScope: '无环境底噪干扰，严格隔离自身输出失真与对手接收偏见的对称博弈。',
  assumptions: [
    { parameter: 'h_out = h_in = [0,2.5,0,-2.5]', valueSummary: '双端对称失真势场', realityMeaning: '用于检验主对角线对称性与反直觉归因翻转' },
  ],
  meta: {
    id: 'O4_out_vs_in_asymmetry',
    name: 'O4：发送方表达障碍 vs 接收方固有偏见',
    orthogonalAxis: 'agents[0].outKernel.beta vs agents[1].inKernel.beta',
    refutedAttribution: {
      wrongAttribution: '把一切沟通失真都归咎于对方有偏见',
      trapAction: '在自身表达严重跑偏时继续试图共情说服对方，而非先结构化规范自身输出',
      phaseVariable: 'outKernel.beta 与 inKernel.beta',
    },
    blindSpots: ['假设两层修正成本相同（均为 18）。'],
  },
  knobs: [
    { path: 'agents[0].outKernel.beta', label: '自身表达清晰度 β_out', min: 0, max: 4, step: 0.8, defaultValue: 1.6, sweepValues: [0.0, 0.8, 1.6, 2.4, 3.2, 4.0] },
    { path: 'agents[1].inKernel.beta', label: '对手接收清晰度 β_in', min: 0, max: 4, step: 0.8, defaultValue: 1.6, sweepValues: [0.0, 0.8, 1.6, 2.4, 3.2, 4.0] },
  ],
  defaultAxes: { xPath: 'agents[0].outKernel.beta', yPath: 'agents[1].inKernel.beta' },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '撤退', cost: 0, penetration: 0, isTerminal: true },
      { id: 'idle', index: 1, name: '观望', cost: 0, penetration: 0, isTerminal: false },
      { id: 'structured_out', index: 2, name: '结构化表达', cost: 18, penetration: { out: 10, base: 0, in: 0 }, isTerminal: true },
      { id: 'empathetic_in', index: 3, name: '共情破冰', cost: 18, penetration: { out: 0, base: 0, in: 10 }, isTerminal: true },
    ];
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.observedActionIdx >= 2 && f.peerTrueStates[r.toId] === 1);
    return {
      meta: O4_TEMPLATE.meta,
      horizonT: 3,
      environment: { baseKernel: { enabled: false } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 80,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: 1.0, gamma: 1.0, h: [0, 2.5, 0, -2.5] },
          inKernel: { enabled: false },
          policyId: 'O', policyFn: createDirectCommitPolicy('structured_out'),
          objective: { successCondition: successFn, utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - f.budgetSpent },
        },
        {
          id: 'peer', name: '对手 B', priorState1: 0.70, budgetMax: 80,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false },
          inKernel: { enabled: true, beta: 1.0, gamma: 1.0, h: [0, 2.5, 0, -2.5] },
          policyId: 'passive', policyFn: createDummyPassivePolicy('structured_out', 'idle'),
          objective: createNeutralObjective(),
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'O', shortCode: 'O', name: '结构化输出 (O)', policyFn: createDirectCommitPolicy('structured_out') },
        { id: 'I', shortCode: 'I', name: '共情破冰 (I)', policyFn: createDirectCommitPolicy('empathetic_in') },
      ],
    };
  },
};

/** O5: Cognitive illusion — assumedKernel.beta vs true baseKernel.beta */
export const O5_TEMPLATE: ScenarioTemplate = {
  id: 'O5_cognitive_illusion',
  name: 'O5：主观假设核失配（认知错觉与过度自信灾难）',
  applicableScope: '真实环境存在客套偏置 h=[0,0,1.5,0]，决策者仅能依据自身 assumedKernel 更新贝叶斯信念。',
  assumptions: [
    { parameter: 'P_0 = 0.30, 误投惩罚 = -50', valueSummary: '低先验高误投代价', realityMeaning: '过度自信在单次假阳性下会瞬间过拟合至 >0.75 并提前爆仓' },
  ],
  meta: {
    id: 'O5_cognitive_illusion',
    name: 'O5：主观假设核失配',
    orthogonalAxis: '真实环境清晰度 baseKernel.beta vs 主观假设清晰度 assumedKernel.beta',
    refutedAttribution: {
      wrongAttribution: '认为“直觉很准”，把嘈杂环境里的单次客套当成确定性信号',
      trapAction: '在低清环境中使用高清晰度主观假设核做贝叶斯更新',
      phaseVariable: 'baseKernel.beta 与 assumedKernel.beta',
    },
    blindSpots: ['未包含跨多局经验逐步校准 assumedKernel 的元学习过程。'],
  },
  knobs: [
    { path: 'environment.baseKernel.beta', label: '真实环境清晰度 β_true', min: 0.2, max: 3.6, step: 0.6, defaultValue: 1.4, sweepValues: [0.2, 0.8, 1.4, 2.0, 2.8, 3.6] },
    { path: 'agents[0].assumedKernel.beta', label: '主观假设清晰度 β_assumed', min: 0.5, max: 6.0, step: 1.0, defaultValue: 2.5, sweepValues: [0.5, 1.5, 2.5, 4.0, 6.0] },
  ],
  defaultAxes: { xPath: 'environment.baseKernel.beta', yPath: 'agents[0].assumedKernel.beta' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeBaseActions(5, 30, 8);
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
    const ruinFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && f.peerTrueStates[r.toId] === 0);

    // Naive Bayes: directly trusts engine's auxiliary belief (driven by swept assumedKernel)
    const naivePolicy: PolicyFn = (selfState, _history, context) => {
      const targetId = context.peerIds[0];
      const b = selfState.beliefs[targetId] ?? 0.3;
      if (b >= 0.75) return { targetId, actionId: 'commit' };
      if (b <= 0.15) return { targetId, actionId: 'withdraw' };
      return { targetId, actionId: 'probe' };
    };
    // Robust Bayes: ignores overconfident assumedKernel, counts >=2 positive observations conservatively
    const robustPolicy = createCountScreenerPolicy(2, 3);

    return {
      meta: O5_TEMPLATE.meta,
      horizonT: 5,
      environment: { baseKernel: { enabled: true, beta: 1.4, gamma: 1.0, h: [0, 0, 1.5, 0] } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          assumedKernel: { enabled: true, beta: 2.5, gamma: 0, h: [0, 0, 0, 0] },
          policyId: 'N', policyFn: naivePolicy,
          objective: {
            successCondition: successFn,
            ruinCondition: ruinFn,
            utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - (ruinFn(h, f) ? 50 : 0) - f.budgetSpent,
          },
        },
        {
          id: 'peer', name: '被动对手 B', priorState1: 0.30, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'passive', policyFn: createDummyPassivePolicy('probe', 'idle'),
          objective: createNeutralObjective(),
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'N', shortCode: 'N', name: '朴素贝叶斯 (N)', policyFn: naivePolicy },
        { id: 'R', shortCode: 'R', name: '稳健保守筛选 (R)', policyFn: robustPolicy },
      ],
    };
  },
};

/** O6: Multi-agent N=4 star topology budget competition */
export const O6_TEMPLATE: ScenarioTemplate = {
  id: 'O6_multi_agent_budget',
  name: 'O6：多主体星型拓扑（N=4）有限预算验证税',
  applicableScope: '1 中心 + 3 外围独立候选人（定理 3），外围互不交互，仅通过中心主体共享总预算 B₀ 竞争。',
  assumptions: [
    { parameter: 'N = 4, P_0 = 0.40', valueSummary: '3 个独立外围候选人', realityMeaning: '广撒网轮询首轮即消耗 3×C(probe)，紧预算下无力收官' },
  ],
  meta: {
    id: 'O6_multi_agent_budget',
    name: 'O6：多主体星型拓扑有限预算验证税',
    orthogonalAxis: '中心总预算 agents[0].budgetMax vs 试探验证成本 probe.cost',
    refutedAttribution: {
      wrongAttribution: '认为“同时多线海选一定比单点深挖更稳妥”',
      trapAction: '在预算紧张且验证成本较高时盲目广撒网，导致预算耗尽在验证税上',
      phaseVariable: 'budgetMax 与 probe.cost',
    },
    blindSpots: ['外围候选人之间无横向结盟或声誉传染。'],
  },
  knobs: [
    { path: 'agents[0].budgetMax', label: '中心总预算 B₀', min: 20, max: 140, step: 20, defaultValue: 60, sweepValues: [20, 40, 60, 80, 100, 120, 140] },
    { path: 'agents[0].actionSpace[2].cost', label: '单次试探验证成本 C(probe)', min: 4, max: 24, step: 4, defaultValue: 10, sweepValues: [4, 8, 12, 16, 20, 24] },
  ],
  defaultAxes: { xPath: 'agents[0].budgetMax', yPath: 'agents[0].actionSpace[2].cost' },
  buildScenario: (): ScenarioConfig => {
    // Note: in multi-agent O6, commit should NOT terminate the focal agent so it can commit to multiple peers!
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '撤退', cost: 0, penetration: 0, isTerminal: true },
      { id: 'idle', index: 1, name: '观望', cost: 0, penetration: 0, isTerminal: false },
      { id: 'probe', index: 2, name: '试探验证', cost: 10, penetration: 0, isTerminal: false },
      { id: 'commit', index: 3, name: '签约收官', cost: 30, penetration: 6, isTerminal: false },
    ];

    const countUniqueWins = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) => {
      const wonPeers = new Set<string>();
      for (const r of h) {
        if (r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1) {
          wonPeers.add(r.toId);
        }
      }
      return wonPeers.size;
    };

    // Focus_Seq (F): lock onto one peer at a time; probe -> if positive commit -> move to next peer
    const focusPolicy: PolicyFn = (selfState, history, context) => {
      const commitCost = context.actionSpace[3].cost;
      if (selfState.budgetRem < commitCost) return { targetId: context.peerIds[0], actionId: 'withdraw' };
      for (const pid of context.peerIds) {
        const committed = history.some((h) => h.direction === 'outgoing' && h.peerId === pid && h.selfActionId === 'commit');
        if (committed) continue;
        const probed = history.some((h) => h.direction === 'outgoing' && h.peerId === pid && h.selfActionId === 'probe');
        if (!probed) {
          if (selfState.budgetRem < context.actionSpace[2].cost + commitCost) {
            return { targetId: pid, actionId: 'withdraw' };
          }
          return { targetId: pid, actionId: 'probe' };
        }
        const gotPos = history.some((h) => h.direction === 'incoming' && h.peerId === pid && (h.observedOpponentActionIdx ?? 0) >= 2);
        if (gotPos) return { targetId: pid, actionId: 'commit' };
      }
      return { targetId: context.peerIds[0], actionId: 'withdraw' };
    };

    // Spread_RR (S): probe ALL 3 peers first, then commit to positive ones
    const spreadPolicy: PolicyFn = (selfState, history, context) => {
      const commitCost = context.actionSpace[3].cost;
      for (const pid of context.peerIds) {
        const probed = history.some((h) => h.direction === 'outgoing' && h.peerId === pid && h.selfActionId === 'probe');
        if (!probed) {
          if (selfState.budgetRem < context.actionSpace[2].cost) return { targetId: pid, actionId: 'withdraw' };
          return { targetId: pid, actionId: 'probe' };
        }
      }
      if (selfState.budgetRem < commitCost) return { targetId: context.peerIds[0], actionId: 'withdraw' };
      for (const pid of context.peerIds) {
        const committed = history.some((h) => h.direction === 'outgoing' && h.peerId === pid && h.selfActionId === 'commit');
        if (committed) continue;
        const gotPos = history.some((h) => h.direction === 'incoming' && h.peerId === pid && (h.observedOpponentActionIdx ?? 0) >= 2);
        if (gotPos) return { targetId: pid, actionId: 'commit' };
      }
      return { targetId: context.peerIds[0], actionId: 'withdraw' };
    };

    const makePeer = (id: string, name: string) => ({
      id, name, priorState1: 0.40, budgetMax: 200,
      actionSpace: actions.map((a) => ({ ...a })),
      outKernel: { enabled: false }, inKernel: { enabled: false },
      policyId: 'passive',
      policyFn: ((selfState: { selfTrueState: number }) => ({
        targetId: 'focal',
        actionId: selfState.selfTrueState === 1 ? 'probe' : 'idle',
      })) as PolicyFn,
      objective: createNeutralObjective(),
    });

    return {
      meta: O6_TEMPLATE.meta,
      horizonT: 8,
      environment: { baseKernel: { enabled: true, beta: 2.0, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '中心主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 60,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'F', policyFn: focusPolicy,
          objective: {
            successCondition: (h, f) => countUniqueWins(h, f) >= 1,
            utilityFn: (h, f) => countUniqueWins(h, f) * 100 - f.budgetSpent,
          },
        },
        makePeer('peer_1', '外围候选 1'),
        makePeer('peer_2', '外围候选 2'),
        makePeer('peer_3', '外围候选 3'),
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'F', shortCode: 'F', name: '单点聚焦 (F)', policyFn: focusPolicy },
        { id: 'S', shortCode: 'S', name: '广撒网轮询 (S)', policyFn: spreadPolicy },
      ],
    };
  },
};

/** O7: Horizon T vs Prior P_0 with cliff ruin penalty (-300) and active misaligned peer */
export const O7_TEMPLATE: ScenarioTemplate = {
  id: 'O7_utility_horizon_misalignment',
  name: 'O7：长周期容错、断崖风险厌恶与双边目标错位',
  applicableScope: '断崖破产惩罚（-300）与活跃对手共存，检验定理 1（T=1 静态退化）向长周期序贯筛选的相变。',
  assumptions: [
    { parameter: 'ruinPenalty = -300', valueSummary: '误投断崖惩罚', realityMeaning: 'T=1 时必须 P_0 > 0.8125 才值得直接重注，中先验区必须靠多轮时间窗口消除风险' },
  ],
  meta: {
    id: 'O7_utility_horizon_misalignment',
    name: 'O7：长周期容错与断崖风险厌恶',
    orthogonalAxis: '规划步长 horizonT vs 对手先验 P_0(s_1=1)',
    refutedAttribution: {
      wrongAttribution: '把单步静态下的“不能干”误推为长周期下也“不能干”',
      trapAction: '在断崖风险下缺乏足够时间窗口仍盲目重注',
      phaseVariable: 'horizonT 与 agents[1].priorState1',
    },
    blindSpots: ['未考虑超长周期下对手隐状态发生非平稳变质。'],
  },
  knobs: [
    { path: 'horizonT', label: '规划时间步长 T', min: 1, max: 8, step: 1, defaultValue: 4, sweepValues: [1, 2, 3, 4, 6, 8] },
    { path: 'agents[1].priorState1', label: '对手高价值先验 P₀', min: 0.15, max: 0.9, step: 0.15, defaultValue: 0.45, sweepValues: [0.15, 0.30, 0.45, 0.60, 0.75, 0.90] },
  ],
  defaultAxes: { xPath: 'horizonT', yPath: 'agents[1].priorState1' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeBaseActions(6, 25, 8);
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
    const ruinFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && f.peerTrueStates[r.toId] === 0);

    // Active misaligned peer: if s=1 and focal is idle for 2 consecutive rounds, withdraws; else responds by type
    const activePeerPolicy: PolicyFn = (selfState, history, context) => {
      const targetId = context.peerIds[0];
      if (selfState.selfTrueState === 1) {
        const recent = history.filter((h) => h.direction === 'incoming').slice(-2);
        if (recent.length === 2 && recent.every((r) => (r.observedOpponentActionIdx ?? 0) <= 1)) {
          return { targetId, actionId: 'withdraw' };
        }
        return { targetId, actionId: 'probe' };
      }
      return { targetId, actionId: 'idle' };
    };

    return {
      meta: O7_TEMPLATE.meta,
      horizonT: 4,
      environment: { baseKernel: { enabled: true, beta: 1.8, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'C', policyFn: createCountScreenerPolicy(2, 6),
          objective: {
            successCondition: successFn,
            ruinCondition: ruinFn,
            utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - (ruinFn(h, f) ? 300 : 0) - f.budgetSpent,
          },
        },
        {
          id: 'peer', name: '活跃对手 B', priorState1: 0.45, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'active_peer', policyFn: activePeerPolicy,
          objective: createNeutralObjective(),
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'C', shortCode: 'C', name: '谨慎2次确认 (C)', policyFn: createCountScreenerPolicy(2, 6) },
        { id: 'D', shortCode: 'D', name: '直接重注 (D)', policyFn: createDirectCommitPolicy() },
      ],
    };
  },
};

export const ORTHOGONAL_TEMPLATES: ScenarioTemplate[] = [
  O1_TEMPLATE,
  O2_TEMPLATE,
  O3_TEMPLATE,
  O4_TEMPLATE,
  O5_TEMPLATE,
  O6_TEMPLATE,
  O7_TEMPLATE,
];

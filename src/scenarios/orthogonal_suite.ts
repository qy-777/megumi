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
    { id: 'withdraw', index: 0, name: '撤退止损', cost: 0, penetration: 0, isTerminal: true, rationale: '零后续成本自然脱战（终态动作），用于保底止损。' },
    { id: 'idle', index: 1, name: '观望不作为', cost: 0, penetration: 0, isTerminal: false, rationale: '零成本观望；也是低价值对象默认发出的基线信号档位。' },
    { id: 'probe', index: 2, name: '低成本试探', cost: probeCost, penetration: 0, isTerminal: false, rationale: '付出较小验证成本换取一轮信息观测，无额外穿透力。' },
    { id: 'commit', index: 3, name: '高成本穿透', cost: commitCost, penetration: commitPen, isTerminal: true, rationale: '付出高额实质成本换取强信号穿透，直接推动合作达成。' },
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
  shortLabel: 'O1 成本与穿透',
  name: 'O1：公开市场筛选——低成本试探 vs 高成本直接穿透',
  sceneContext: '【情境】你在公开市场上接触一位陌生潜在合作方，不确定对方是否真有实力。 【冲突】环境非常嘈杂：花小钱试探很容易被杂音淹没，直接砸重金押注又怕遇上不靠谱的对象血本无归。 【问题】到底该先试探、直接重注，还是干脆不入局？',
  coreConclusion: '当环境清晰度足够（β ≥ 2.8）时，低成本试探（P）严格占优；当环境极度混沌但重注成本低（C ≤ 26）时，直接高穿透重注（D）反超试探；当既混沌又昂贵时，唯一正期望解是直接撤退（W）。',
  participants: {
    activePlayer: '主体 A（决策参与者）：在 W / P / D 三种策略中择优，受总预算 B=100 与 T=4 轮约束。',
    opponents: '对手 B（背景板 / 被动响应式）：固定绑定无记忆被动策略，仅按自身真实类型（s=1 积极 / s=0 敷衍）机械回应，不消耗关键预算。',
    collapsedDimensions: [
      '实体规模塌缩为 N=2（单边筛选特例，定理 2 推论）；',
      '发送端表达核 M_out 与接收端偏见核 M_in 均关闭（enabled=false，直通无失真）；',
      '环境势场 h_base 塌缩为 [0,0,0,0]（无方向偏置）；动作穿透力塌缩为标量。',
    ],
  },
  applicableScope: '单边被动对手、仅环境背景噪声生效（双方无个人表达障碍或固有偏见）、单次成功收益锚定为 100 的筛选场景。',
  assumptions: [
    { parameter: '环境底噪清晰度 β_base（可调）', valueSummary: '0.0（完全混沌）→ 4.0（高度清晰）', realityMeaning: '衡量沟通环境的信噪比；β=0 时低成本试探完全沦为随机噪声，β=4 时信号几乎无损传达。' },
    { parameter: '重注穿透成本 C(commit)（可调）', valueSummary: '10 → 66（占成功收益 10%~66%）', realityMeaning: '直接发起实质承诺/重注所需付出的资源代价（如差旅、样机、声誉押注）。' },
    { parameter: '对手高价值先验 P₀（可调）', valueSummary: '0.10 → 0.90（默认 0.45）', realityMeaning: '当前接触池中，真正具备合作价值的优质对象所占的客观比例。' },
    { parameter: '固定基准设定', valueSummary: 'U_win=100, probe成本=6, 穿透力=6, T=4轮', realityMeaning: '所有成本均按成功收益的百分比折算，最多允许 4 轮交互。' },
  ],
  limitations: [
    '本模板假设一次只对接一个对象；如果你同时在多个候选人之间分配有限预算，请切换至 O6 模板。',
    '本模板假设双方没有个人表达跑偏或固有偏见；若存在“自己说不清”或“对方有防备”，请看 O3 / O4 模板。',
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
  shortLabel: 'O2 客套与冷淡',
  name: 'O2：失真方向偏置——假阳性客套 vs 假阴性冷淡',
  sceneContext: '【情境】你正在筛选一批候选合作方，但不同圈子的沟通风格截然相反。 【冲突】在爱讲客套话的圈子里，没兴趣的人也会显得很热情；在偏冷淡的圈子里，真靠谱的人反而话很少。 【问题】筛选门槛该定严一点、松一点，还是直接跳过试探？',
  coreConclusion: '在强冷淡中高先验区（假阴性），严格 2 次确认（S）会严重误杀好对象，应切换为直接重注（D）；在极强客套低先验区（假阳性），连“多看一轮”的 S 也会被连续客套骗过并多交验证税，最优解是直接撤退（W）。',
  participants: {
    activePlayer: '主体 A（决策参与者）：在撤退（W）、严格 2 次确认（S）、宽松 1 次确认（L）与直接重注（D）中择优。',
    opponents: '对手 B（背景板 / 被动响应式）：按真实类型 s ∈ {0, 1} 机械回应，不主动演化欺骗策略。',
    collapsedDimensions: [
      '实体规模塌缩为 N=2；M_out 与 M_in 均关闭；',
      '环境基础清晰度固定为 β_base=1.5，仅放开势场分量 h_base[2] 与对手先验 P₀。',
    ],
  },
  applicableScope: '固定环境清晰度 β_base=1.5，专门观察“误读偏向哪个方向”对筛选门槛的驱动作用。',
  assumptions: [
    { parameter: '积极信号势场 h[2]（可调）', valueSummary: '-4（极度冷淡）→ 0（无偏）→ +4（极度客套）', realityMeaning: '正值代表客套引力（假阳性，坏对象也显得很热情）；负值代表冷淡斥力（假阴性，好对象也显得很平淡）。' },
    { parameter: '对手高价值先验 P₀（可调）', valueSummary: '0.15 → 0.90（默认 0.45）', realityMeaning: '接触池中真正靠谱对象的比例。' },
    { parameter: '固定基准设定', valueSummary: 'U_win=100, 误投惩罚=-30, commit成本=35', realityMeaning: '对不靠谱对象错误重注不仅亏掉 35 成本，还会额外产生 30 的机会/声誉损失。' },
  ],
  limitations: [
    '当假阳性客套极强（h[2] ≥ +3）时，单纯“多看一轮”的严格策略 S 依然会被连续客套骗过，反而多交一轮试探费；此时必须靠外部硬门槛或直接撤退。',
    '本模板假设策略的确认次数在整局内固定，不包含根据前几轮反馈动态提高门槛的自适应策略。',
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
  shortLabel: 'O3 公开vs私下',
  name: 'O3：分渠道穿透——公开高调背书 vs 私下精准破冰',
  sceneContext: '【情境】你需要向一位关键决策者争取支持，手头有一笔固定预算。 【冲突】大张旗鼓公开背书能盖过市场杂音，却打动不了对方内心的防备；私下低调送出诚意能融化偏见，却容易在嘈杂环境里被淹没。 【问题】同样的预算，该押在公开声势还是私下破冰？',
  coreConclusion: '穿透手段必须对准真正的瓶颈层：环境嘈杂而对方开放（左上）选公开高调（B）；环境清晰而对方有偏见（右下）选私下破冰（I）；两层同时极度混沌（左下）则两种单层手段胜率均跌破 50%。',
  participants: {
    activePlayer: '主体 A（决策参与者）：在撤退（W）、公开高调（B）与私下破冰（I）中二选一破冰。',
    opponents: '对手 B（背景板 / 带固有偏见接收器）：先验 P₀=0.75，接收端带有默认防备势场 h_in=[0,2,0,-2]。',
    collapsedDimensions: [
      '实体规模塌缩为 N=2，规划步长塌缩为 T=2（聚焦破冰送达而非长期试探）；',
      '发送端表达核 M_out 关闭，专门隔离 M_base 与 M_in 的分渠道穿透对比。',
    ],
  },
  applicableScope: '环境底噪核与对手个人防备核同时生效，且两种手段成本相同的二选一破冰场景。',
  assumptions: [
    { parameter: '环境底噪清晰度 β_base（可调）', valueSummary: '0.0（极其嘈杂）→ 4.0（清晰透明）', realityMeaning: '公共沟通渠道的清晰度；越低代表信息越容易在传递途中被环境杂音淹没。' },
    { parameter: '对手认知清晰度 β_in（可调）', valueSummary: '0.0（极度防备偏见）→ 4.0（客观开放）', realityMeaning: '对方接收端是否容易产生偏见过滤；越低代表对方越容易把你的示好曲解为敷衍。' },
    { parameter: '固定基准设定', valueSummary: 'B穿透={base:10, in:0}, I穿透={base:0, in:10}, 成本均为15', realityMeaning: '两种手段分别专攻“环境噪声”与“个人偏见”，对手先验 P₀=0.75。' },
  ],
  limitations: [
    '本模板假设两种手段互斥且成本相同；如果现实中你可以花双倍预算同时做公开背书和私下破冰，双低死区（左下角）可以被打破。',
    '本模板假设你自身表达无障碍（outKernel 关闭）；若你自己容易说错话，请切换至 O4 模板。',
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
  shortLabel: 'O4 表达vs偏见',
  name: 'O4：瓶颈诊断——修正自身表达（M_out）vs 破除对方偏见（M_in）',
  sceneContext: '【情境】一次重要的跨部门汇报陷入僵局，对方迟迟没有给出正向推进。 【冲突】问题可能出在“你自己没把方案讲清楚”，也可能出在“对方心里本来就有偏见”，但你的时间只够集中解决其中一头。 【问题】该先花精力把自己的表达理顺，还是先去共情说服对方？',
  coreConclusion: '由于级联信道 M_out · M_in 具有非交换性（前级表达坍缩后不可逆），修正自身表达障碍（O）在绝大多数对称区间严格优于单方面共情迎合对方（I）；只有当自身表达已极清晰而对方偏见极强时，I 才反超。',
  participants: {
    activePlayer: '主体 A（决策参与者，自身携带输出失真核 M_out）：在撤退（W）、结构化表达（O）与共情破冰（I）中择优。',
    opponents: '对手 B（背景板 / 携带输入偏见核 M_in）：先验 P₀=0.70，被动接收并结算破冰是否成功。',
    collapsedDimensions: [
      '实体规模塌缩为 N=2；环境底噪核 M_base 关闭（enabled=false）；',
      '双端势场固定为 h=[0,2.5,0,-2.5]，两种修正手段成本固定为 18。',
    ],
  },
  applicableScope: '无外部环境杂音，纯粹对比“发送端表达跑偏”与“接收端理解偏见”的级联效应。',
  assumptions: [
    { parameter: '自身表达清晰度 β_out（可调）', valueSummary: '0.0（表达严重跑偏）→ 4.0（表达精准）', realityMeaning: '你自己把内心意图准确传达出来的能力；过低时信号在发出瞬间就会先坍缩成敷衍。' },
    { parameter: '对手接收清晰度 β_in（可调）', valueSummary: '0.0（偏见极强）→ 4.0（客观理解）', realityMeaning: '对方准确理解你所发信号的能力。' },
    { parameter: '固定基准设定', valueSummary: '两种修正动作成本均为 18，P₀=0.70', realityMeaning: '由于级联信道前级坍缩不可逆，自身表达不清的破坏力往往大于对方偏见。' },
  ],
  limitations: [
    '本模板假设“规范自身表达”和“共情破除对方偏见”花费的精力成本完全相同（均为 18）；若现实中某一项成本远高于另一项，最优领地边界会发生整体偏移。',
    '本模板仅考察单次破冰送达，未纳入长期多轮互动中逐步建立信任的过程。',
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
  shortLabel: 'O5 认知错觉',
  name: 'O5：认知错觉——盲目自信（高估清晰度）vs 真实嘈杂环境',
  sceneContext: '【情境】你在职场或商务洽谈中，对方随口夸了你几句，让你觉得合作十拿九稳。 【冲突】真实环境其实充满客套水分，你以为对方在释放明确信号，实际上可能只是礼貌寒暄；一旦轻信重注就会踩坑。 【问题】在自己可能过度自信的局面下，盲目跟进、多试探几次，还是直接放弃更划算？',
  coreConclusion: '当真实环境存在未知单边客套偏置（h≠0）且低清时，盲目自信（N）与单纯保守试探（R）都会在客套陷阱中亏损，唯一正期望解是直接撤退（W）；只有当真实环境足够清晰（β_true ≥ 2.8）时，贝叶斯筛选（N）才恢复正收益。',
  participants: {
    activePlayer: '主体 A（决策参与者，持有主观假设核 assumedKernel）：严格遵守信息集白名单，仅靠主观假设核更新信念。',
    opponents: '对手 B（背景板 / 低先验被动对手）：先验 P₀=0.30，不改变自身策略。',
    collapsedDimensions: [
      '实体规模塌缩为 N=2；M_out 与 M_in 关闭；',
      '真实环境固定附带未知客套偏置 h_base=[0,0,1.5,0]，主观假设核 h_assumed=[0,0,0,0]。',
    ],
  },
  applicableScope: '真实环境存在未知的客套偏置 h=[0,0,1.5,0]，决策者只能用自己的主观假设核做判断。',
  assumptions: [
    { parameter: '真实环境清晰度 β_true（可调）', valueSummary: '0.2（极度嘈杂）→ 3.6（真实清晰）', realityMeaning: '外部世界客观的信号清晰度，决策者在执行期无法直接看到。' },
    { parameter: '主观假设清晰度 β_assumed（可调）', valueSummary: '0.5（极度怀疑）→ 6.0（盲目自信）', realityMeaning: '决策者内心认为环境有多清晰；越高越容易因为一次偶然客套就冲动重注。' },
    { parameter: '固定基准设定', valueSummary: 'P₀=0.30, 误投惩罚=-50, commit成本=30', realityMeaning: '低先验高代价场景，放大认知错觉导致的误判损失。' },
  ],
  limitations: [
    '本模板假设真实环境的客套偏置固定为 h=[0,0,1.5,0] 且先验较低（P₀=0.30）；若现实环境本身无单边客套偏置或先验极高，朴素贝叶斯（N）的亏损幅度会显著缩小。',
    '本模板中策略仅对比了固定阈值规则，未纳入通过支付更高硬成本来直接跳过含噪试探的强穿透策略。',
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
  shortLabel: 'O6 多线预算',
  name: 'O6：多对象并行海选（N=4）——单点聚焦 vs 广撒网轮询',
  sceneContext: '【情境】你手头同时有 3 个潜在合作对象，但总精力与预算非常有限。 【冲突】如果 3 个对象雨露均沾都先聊一轮，前期验证成本可能直接把预算耗干，最后谁也签不下来；如果只盯一个深挖，又怕错过更好的。 【问题】预算吃紧时，该广撒网海选还是单点聚焦？',
  coreConclusion: '在紧预算且验证税较高区（B₀ ∈ [40, 60], C_probe ≥ 12），单点聚焦（F）严格碾压广撒网轮询（S）——因为 S 在首轮就会把预算耗干在验证税上，导致无力签约收官。',
  participants: {
    activePlayer: '中心主体 A（唯一资源配置者）：掌管共享总预算 B₀，在撤退（W）、单点聚焦（F）与广撒网轮询（S）中择优。',
    opponents: '3 个外围候选人 B1/B2/B3（独立被动背景板）：各自独立抽样先验 P₀=0.40，彼此之间互不交互，仅通过中心主体的共享预算形成隐性竞争。',
    collapsedDimensions: [
      '采用星型拓扑（定理 3 线性解耦），无外围横向结盟或声誉传染；',
      'M_out 与 M_in 关闭，环境底噪固定为 β_base=2.0, h=[0,0,0,0]。',
    ],
  },
  applicableScope: '1 对 3 星型拓扑（候选人之间互不串通），所有候选人共享你同一份总预算 B₀。',
  assumptions: [
    { parameter: '中心总预算 B₀（可调）', valueSummary: '20 → 140（默认 60）', realityMeaning: '你在本周期内能投入的全部时间/资金上限；低于 30 时连一次签约都负担不起。' },
    { parameter: '单次试探验证成本 C(probe)（可调）', valueSummary: '4 → 24（默认 10）', realityMeaning: '每试探一个候选人需要支付的“验证税”；越高则广撒网越容易提前耗干预算。' },
    { parameter: '固定基准设定', valueSummary: '3 个独立候选人（P₀=0.40），签约成本=30，每成 1 单得 +100', realityMeaning: '允许在预算充足时同时签下多名优质候选人。' },
  ],
  limitations: [
    '本模板假设 3 个候选人之间互不知情、没有横向口碑传染；如果现实中你同时接触多人会引发声誉惩罚或排他冲突，广撒网的真实代价会更高。',
    '本模板假设 3 个候选人的先验质量相同（均为 0.40），未区分“明星高噪组”与“务实低噪组”的异质性对比。',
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
  shortLabel: 'O7 周期与断崖',
  name: 'O7：高风险断崖合作——时间窗口长度 T vs 误判破产风险',
  sceneContext: '【情境】你正在考察一位核心合伙人，一旦选错将面临难以承受的重创。 【冲突】时间太短时根本来不及核实；但拖得太久、反复试探又没有止损底线，不仅可能把真靠谱的合伙人等跑，还可能因为偶然的假信号误判入局。 【问题】面对高额试错代价，不同的时间窗口下该怎么决策？',
  coreConclusion: '单步静态（T=1）下因断崖惩罚极重，中先验区只能撤退（W）；适度拉长窗口（T=3~4）允许谨慎确认（C）胜出；但若窗口过长（T ≥ 6）而策略缺少负向止损，多次抽样会触发假阳性膨胀，导致 C 反而崩盘退回 W。',
  participants: {
    activePlayer: '主体 A（风险厌恶决策者）：带有 -300 断崖破产惩罚，在撤退（W）、谨慎 2 次确认（C）与直接重注（D）中择优。',
    opponents: '对手 B（活跃有限耐心参与者）：非纯被动背景板——若其为好对象（s=1）且连续 2 轮观测到你观望/敷衍，会主动执行 withdraw 离场。',
    collapsedDimensions: [
      '实体规模塌缩为 N=2；M_out 与 M_in 关闭；',
      '环境底噪固定为 β_base=1.8, h=[0,0,0,0]，专门隔离时间窗口 T 与断崖效用的交互。',
    ],
  },
  applicableScope: '存在剧烈非对称破产惩罚（-300）且好对象具备耐心上限的动态合作场景。',
  assumptions: [
    { parameter: '规划时间步长 T（可调）', valueSummary: '1 轮（一锤子买卖）→ 8 轮（长周期考察）', realityMeaning: '允许双方互动的最大轮次；T=1 时无法试探，T 过长时无止损的固定计数策略会撞上假阳性膨胀。' },
    { parameter: '对手高价值先验 P₀（可调）', valueSummary: '0.15 → 0.90（默认 0.45）', realityMeaning: '对手是真正靠谱合伙人的先验概率。' },
    { parameter: '固定基准设定', valueSummary: '成功 +100，误投断崖 -300，β_base=1.8', realityMeaning: 'T=1 时只有 P₀ > 0.8125 直接重注才划算；中先验区必须靠多轮考察换取安全边际。' },
  ],
  limitations: [
    '在长周期（T ≥ 6）下，本模板中的谨慎策略 C 仅做“累计 2 次积极即重注”而未设负向止损，会因多次抽样累计撞出假阳性而失灵；现实长周期合作必须引入负向止损机制。',
    '本模板假设对手的真实品质在考察期内恒定不变，未考虑超长周期中对方中途变质或背叛的情形。',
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

/** O8: True N=3 Symmetric Active Multi-Agent Game (Zero Background Dummies) */
export const O8_TEMPLATE: ScenarioTemplate = {
  id: 'O8_symmetric_multi_agent',
  shortLabel: 'O8 三人对称博弈',
  name: 'O8：三人对称活跃博弈（N=3，个体收益与群体总福利）',
  displayMode: 'group_welfare',
  envRationale: 'T=6 轮给予 3 位对称活跃玩家充足的互相试探与双向奔赴空间；环境底噪 β_base 与重注成本 C(commit) 作为全局可调参数，同时观察个体策略选择与整个群体的总福利演化。',
  sceneContext: '【情境】一个 3 人小圈子（如 3 位潜在合伙人或 3 个平行部门）自由寻找双向靠谱的搭档，每个人都有自己的预算、真实实力和独立筛选策略，没有任何人是静态背景板。 【冲突】每个人都想找到靠谱搭档，但环境噪声让彼此容易误判：太保守大家一起冷场，太激进又怕单方面重注被坑。 【问题】环境清晰度与重注成本变化时，主体 A 选什么策略对自己最有利？整个 3 人群体的总福利又会如何变化？',
  coreConclusion: '在全对称活跃博弈中，当其他活跃玩家无论自身实力高低（s=0/1）都同样主动试探时，单靠试探（P）无法区分对方真实实力；因此相图严格按盈亏平衡线 C = P₀ × 100 = 45 分为上下两半：低于 45 时直接重注（D）占优，高于 45 时直接撤退（W）占优，45 附近为统计临界带（.）。',
  participants: {
    activePlayer: '玩家 A（焦点观察个体）：在撤退（W）、对称试探（P）与直接重注（D）中切换，观察自身收益及对 3 人群体总福利的影响。',
    opponents: '玩家 B 与玩家 C（完全对称的活跃玩家，非背景板）：同样拥有独立预算（B=80）、独立先验（P₀=0.45）、独立效用函数，并各自运行活跃的对称筛选策略（主动试探并向释放积极信号的同伴 commit）。',
    collapsedDimensions: [
      '三名玩家共享同构的 K=4 动作空间与对称效用结构；',
      'M_out 与 M_in 关闭，聚焦环境底噪 β_base 与动作成本 C(commit) 对对称多人格局的影响。',
    ],
  },
  applicableScope: 'N=3 全对称活跃多主体博弈（零被动背景板），同时结算每个个体的独立收益与群体总福利（Σ U_i）。',
  assumptions: [
    { parameter: '环境底噪清晰度 β_base（可调）', valueSummary: '0.0（全员混沌）→ 4.0（高度透明）', realityMeaning: '整个 3 人小圈子的公共沟通透明度。' },
    { parameter: '重注穿透成本 C(commit)（可调）', valueSummary: '15 → 65（默认 35）', realityMeaning: '玩家 A 发起高穿透承诺的成本，用于观察个体成本变化对个体与群体格局的影响。' },
    { parameter: '对称先验与预算（固定）', valueSummary: 'A/B/C 三人预算均为 80，先验 P₀=0.45', realityMeaning: '三人地位完全对称，均需独立承担试探与重注成本，成功向真实靠谱同伴 commit 得 +100。' },
  ],
  limitations: [
    '本模板中玩家 B 与 C 固定运行对称试探策略，不随玩家 A 的策略切换而动态演化（遵循公理 4 固定策略动力学）。',
    '未引入排他性名额限制（允许 3 人两两达成合作）。',
  ],
  meta: {
    id: 'O8_symmetric_multi_agent',
    name: 'O8：三人对称活跃博弈',
    orthogonalAxis: '全对称 N=3 活跃多主体交互下的个体收益与群体总福利',
    refutedAttribution: {
      wrongAttribution: '把多人合作冷场归咎于“别人不主动”，忽视环境信噪比对双向筛选的放大效应',
      trapAction: '在极度混沌环境中盲目单边重注，拉低自身与群体总福利',
      phaseVariable: 'environment.baseKernel.beta 与 commit.cost',
    },
    blindSpots: ['未包含动态策略演化与排他性名额竞争。'],
  },
  knobs: [
    { path: 'environment.baseKernel.beta', label: '群体环境清晰度 β_base', min: 0, max: 4, step: 0.8, defaultValue: 1.6, sweepValues: [0.0, 0.8, 1.6, 2.4, 3.2, 4.0] },
    { path: 'agents[0].actionSpace[3].cost', label: '玩家 A 重注成本 C(commit)', min: 15, max: 65, step: 10, defaultValue: 35, sweepValues: [15, 25, 35, 45, 55, 65] },
  ],
  defaultAxes: { xPath: 'environment.baseKernel.beta', yPath: 'agents[0].actionSpace[3].cost' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeBaseActions(6, 35, 6);

    const makeSymmetricObjective = () => {
      const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
        h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
      return {
        description: '成功向真实靠谱同伴（s=1）送达 commit 得 +100，减去自身累计消耗预算。',
        successCondition: successFn,
        utilityFn: (h: readonly FullHistoryRecord[], f: { id: string; budgetSpent: number; peerTrueStates: Record<string, number> }) =>
          (successFn(h, f) ? 100 : 0) - f.budgetSpent,
      };
    };

    // Active symmetric peer policy: probes peers in round-robin, commits to first peer who sends positive signal (idx >= 2)
    const symmetricProbePolicy: PolicyFn = (selfState, history, context) => {
      for (const pid of context.peerIds) {
        const gotPos = history.some((h) => h.direction === 'incoming' && h.peerId === pid && (h.observedOpponentActionIdx ?? 0) >= 2);
        if (gotPos) return { targetId: pid, actionId: 'commit' };
      }
      if (selfState.t >= 4) return { targetId: context.peerIds[0], actionId: 'withdraw' };
      const targetId = context.peerIds[selfState.t % context.peerIds.length];
      return { targetId, actionId: 'probe' };
    };

    return {
      meta: O8_TEMPLATE.meta,
      horizonT: 6,
      environment: { baseKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'player_A', name: '玩家 A（焦点个体）', priorState1: 0.45, budgetMax: 80,
          rationale: '对称参与者之一，预算 80、先验 0.45，用于对比个体策略对自身与群体福利的影响。',
          policyDescription: '可在 W（撤退）/ P（对称试探）/ D（直接重注）之间切换。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'P', policyFn: symmetricProbePolicy,
          objective: makeSymmetricObjective(),
        },
        {
          id: 'player_B', name: '玩家 B（对称活跃）', priorState1: 0.45, budgetMax: 80,
          rationale: '完全对称的活跃玩家，独立持有预算 80 与先验 0.45。',
          policyDescription: '轮询试探同伴，收到积极信号即发起 commit，第 4 轮无果则撤退。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'P', policyFn: symmetricProbePolicy,
          objective: makeSymmetricObjective(),
        },
        {
          id: 'player_C', name: '玩家 C（对称活跃）', priorState1: 0.45, budgetMax: 80,
          rationale: '完全对称的活跃玩家，独立持有预算 80 与先验 0.45。',
          policyDescription: '轮询试探同伴，收到积极信号即发起 commit，第 4 轮无果则撤退。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'P', policyFn: symmetricProbePolicy,
          objective: makeSymmetricObjective(),
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'P', shortCode: 'P', name: '对称试探 (P)', policyFn: symmetricProbePolicy },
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
  O8_TEMPLATE,
];

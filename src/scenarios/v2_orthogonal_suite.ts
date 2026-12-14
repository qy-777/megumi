/**
 * V2 Core Orthogonal Suite (8 High-Depth Cases: V2-1 to V2-8)
 *
 * Built around the 3 core pillars of the upgraded theory:
 *   1. Heterogeneous Opponent Population Mixture P_0(omega_j) (strictly unknowable at runtime)
 *   2. 3-Stage Energy-Field Softmax Channel (out / base / in) + Per-Layer Penetration
 *   3. Shared-Budget Polymatrix Simultaneous Multi-Agent Games + Independent Pluggable Utilities
 */

import { ScenarioTemplate } from '../core/template.js';
import { ActionSpec, FullHistoryRecord, PolicyFn, ScenarioConfig } from '../core/types.js';
import {
  createDirectCommitPolicy,
  createDummyPassivePolicy,
  createImmediateWithdrawPolicy,
} from '../policies/presets.js';
import { createNeutralObjective } from '../utilities/presets.js';

function makeStdActions(probeCost = 6, commitCost = 30, commitPen: ActionSpec['penetration'] = 6): ActionSpec[] {
  return [
    { id: 'withdraw', index: 0, name: '撤退止损', cost: 0, penetration: 0, isTerminal: true, rationale: '零后续成本自然脱战（终态动作）。' },
    { id: 'idle', index: 1, name: '观望不作为', cost: 0, penetration: 0, isTerminal: false, rationale: '零成本观望；也是低价值对象默认发出的基线信号。' },
    { id: 'probe', index: 2, name: '低成本试探', cost: probeCost, penetration: 0, isTerminal: false, rationale: '低成本买信息，无额外穿透力。' },
    { id: 'commit', index: 3, name: '高成本穿透', cost: commitCost, penetration: commitPen, isTerminal: true, rationale: '高成本强穿透，直接推动实质合作。' },
  ];
}

function createScreener(minPos: number, maxProbes = 3, stopOnNeg = false): PolicyFn {
  return (selfState, history, context) => {
    const targetId = context.peerIds[0];
    const incoming = history.filter((h) => h.direction === 'incoming' && h.peerId === targetId);
    const pos = incoming.filter((h) => (h.observedOpponentActionIdx ?? 0) >= 2).length;
    const neg = incoming.filter((h) => (h.observedOpponentActionIdx ?? 0) <= 1).length;
    if (pos >= minPos) return { targetId, actionId: 'commit' };
    if (stopOnNeg && neg >= 2) return { targetId, actionId: 'withdraw' };
    if (selfState.t >= maxProbes || context.horizonT - selfState.t <= minPos - pos) {
      return { targetId, actionId: 'withdraw' };
    }
    return { targetId, actionId: 'probe' };
  };
}

/** V2-1: 4-Type Heterogeneous Population Pool (Fake-Positive Flatterers vs Silent High-Value) */
export const V2_1_TEMPLATE: ScenarioTemplate = {
  id: 'V2_1_heterogeneous_pool',
  shortLabel: 'V2-1 四类异质人群池',
  name: 'V2-1：四类不可知异质人群池——假阳性客套陷阱 vs 沉默优质者误杀',
  envRationale: '对手槽位每局按权重从 4 类异质人群中随机抽样（直率优质、冷淡防备优质、强客套低质、冷淡低质），决策者在运行期完全不知道眼前抽中了哪一类人。',
  sceneContext: '【情境】你在开放市场中随机对接一位合作方，市场里混杂着四类人：直率靠谱的、慢热冷淡但靠谱的、满嘴客套却没实力的、以及直接敷衍的。 【冲突】你不知道眼前这位属于哪一类；门槛定松了会被客套骗子坑，门槛定严了又会误杀慢热优质者。 【问题】当市场里“客套骗子占比”和“环境清晰度”变化时，该怎么选策略？',
  coreConclusion: '在四类异质人群池中，当强客套低质人群权重较低（w_fake ≤ 0.2）且环境低清时，直接重注（D）占优；当强客套权重升高（w_fake ≥ 0.4）时，盲目重注与宽松试探均转为亏损，及时撤退（W）成为唯一止损防线。',
  participants: {
    activePlayer: '主体 A（决策者）：在撤退（W）、宽松 1 次确认（L）、严格 2 次确认+负向止损（S）与盲目重注（D）中择优。',
    opponents: '对手 B（4 类异质总体分布池）：每局按权重抽样——直率优质(s=1)、冷淡优质(s=1, h_out=[0,2,0,-1])、强客套低质(s=0, h_out=[0,-1,3,0])、冷淡低质(s=0)。',
    collapsedDimensions: ['实体规模 N=2，聚焦异质总体分布 P₀(ω) 与环境底噪 β_base 的交互。'],
  },
  applicableScope: '4 类异质对手混合池（零信念泄露）、单边筛选场景。',
  assumptions: [
    { parameter: '强客套低质人群权重 w_fake（可调）', valueSummary: '0.0 → 0.5', realityMeaning: '市场中满嘴客套但无真实价值对象的相对权重。' },
    { parameter: '环境底噪清晰度 β_base（可调）', valueSummary: '0.4 → 3.6', realityMeaning: '公共沟通环境的信噪比。' },
  ],
  limitations: ['本模板假设四类人群的内部行为参数固定，仅扫描强客套人群权重与环境清晰度。'],
  meta: {
    id: 'V2_1_heterogeneous_pool',
    name: 'V2-1：四类异质人群混合池',
    orthogonalAxis: '强客套低质权重 w_fake vs 环境底噪清晰度 β_base',
    refutedAttribution: {
      wrongAttribution: '把踩坑归咎于“看人不准”，忽视了市场总体分布中假阳性人群占比的结构性影响',
      trapAction: '在强客套人群占比高时仍采用宽松 1 次确认（L）',
      phaseVariable: 'agents[1].populationPool[2].weight 与 environment.baseKernel.beta',
    },
    blindSpots: ['未包含多对象并行竞争。'],
  },
  knobs: [
    {
      path: 'agents[1].populationPool[2].weight',
      label: '强客套低质权重 w_fake (固定总先验 P=0.5)',
      min: 0, max: 0.5, step: 0.1, defaultValue: 0.25, sweepValues: [0.0, 0.1, 0.2, 0.3, 0.4, 0.5],
      apply: (sc, val) => {
        const pool = sc.agents[1].populationPool;
        if (pool && pool.length >= 4) {
          pool[2].weight = val;
          pool[3].weight = Math.max(0, Number((0.5 - val).toFixed(4)));
        }
      },
    },
    { path: 'environment.baseKernel.beta', label: '环境底噪清晰度 β_base', min: 0.4, max: 3.6, step: 0.8, defaultValue: 1.6, sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6] },
  ],
  defaultAxes: { xPath: 'agents[1].populationPool[2].weight', yPath: 'environment.baseKernel.beta' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeStdActions(5, 30, 6);
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
    const ruinFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && f.peerTrueStates[r.toId] === 0);
    return {
      meta: V2_1_TEMPLATE.meta,
      horizonT: 5,
      environment: { baseKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'S', policyFn: createScreener(2, 4, true),
          objective: {
            description: '对 s=1 成功 commit 得 +100，对 s=0 误投额外扣 -35，减去累计成本。',
            successCondition: successFn, ruinCondition: ruinFn,
            utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - (ruinFn(h, f) ? 35 : 0) - f.budgetSpent,
          },
        },
        {
          id: 'peer', name: '四类异质人群池 B', priorState1: 0.5, budgetMax: 100,
          rationale: '每局按权重从 4 类真实人群中抽样，运行期对主体 A 完全不可知。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'passive', policyFn: createDummyPassivePolicy('probe', 'idle'),
          objective: createNeutralObjective(),
          populationPool: [
            { weight: 0.30, label: '直率高价值', variant: { fixedTrueState: 1, outKernel: { enabled: false } } },
            { weight: 0.20, label: '冷淡高价值', variant: { fixedTrueState: 1, outKernel: { enabled: true, beta: 1.2, gamma: 0, h: [0, 2.0, 0, -1.0] } } },
            { weight: 0.25, label: '强客套低价值', variant: { fixedTrueState: 0, outKernel: { enabled: true, beta: 1.0, gamma: 0, h: [0, -1.0, 3.0, 0] } } },
            { weight: 0.25, label: '冷淡低价值', variant: { fixedTrueState: 0, outKernel: { enabled: false } } },
          ],
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'L', shortCode: 'L', name: '宽松1次确认 (L)', policyFn: createScreener(1, 3, false) },
        { id: 'S', shortCode: 'S', name: '严格2次+止损 (S)', policyFn: createScreener(2, 4, true) },
        { id: 'D', shortCode: 'D', name: '盲目重注 (D)', policyFn: createDirectCommitPolicy() },
      ],
    };
  },
};

/** V2-2: Heterogeneous Bias Pool + Per-Layer Penetration (Unknown bottleneck: env vs personal bias) */
export const V2_2_TEMPLATE: ScenarioTemplate = {
  id: 'V2_2_bias_pool_penetration',
  shortLabel: 'V2-2 异质偏见分渠道',
  name: 'V2-2：异质偏见池下的分渠道穿透——公开高调 vs 私下破冰',
  envRationale: '对手池混合“环境受噪型（高内心开放）”与“内心防备型（强个人偏见斥力）”两类优质对象及低质对象，决策者不知眼前属于哪一类。',
  sceneContext: '【情境】你需要向一位关键对象发起破冰，但对方可能是“身处嘈杂环境但内心开放”的人，也可能是“环境安静但内心防备极强”的人。 【冲突】公开高调只能击穿环境噪声，私下破冰只能融化个人防备，你事先不知道瓶颈在哪一层。 【问题】当人群中“内心防备型占比”与“破冰成本”变化时，该押公开高调还是私下破冰？',
  coreConclusion: '在成本 C ∈ [10, 40] 区间内，当人群中内心防备型占比极低（≤ 0.2）时公开高调（B）严格占优；当防备型占比升高（≥ 0.6）时私下破冰（I）全面反超，w_defensive = 0.4 附近为临界过渡带。',
  participants: {
    activePlayer: '主体 A：在撤退（W）、公开高调（B, pen:{base:10,in:0}）与私下破冰（I, pen:{base:0,in:10}）中择优。',
    opponents: '对手 B（3 类异质偏见池）：环境受噪优质型（in 清晰）、内心防备优质型（in 强斥力）、低质对象。',
    collapsedDimensions: ['规划步长 T=2，聚焦首轮破冰送达效率。'],
  },
  applicableScope: '未知瓶颈层的异质偏见人群分渠道穿透决策。',
  assumptions: [
    { parameter: '内心防备型占比 w_defensive（可调）', valueSummary: '0.0 → 0.8', realityMeaning: '优质对象中内心防备偏见极强者所占比例（与环境受噪型互补）。' },
    { parameter: '高穿透动作成本 C（可调）', valueSummary: '10 → 40', realityMeaning: '公开高调与私下破冰的同等成本。' },
  ],
  limitations: ['未包含同时具备双层穿透的复合高价手段。'],
  meta: {
    id: 'V2_2_bias_pool_penetration',
    name: 'V2-2：异质偏见池分渠道穿透',
    orthogonalAxis: '内心防备型占比 w_defensive vs 穿透成本 C',
    refutedAttribution: {
      wrongAttribution: '以为只有一种万能沟通手段，忽视目标人群的瓶颈分布结构',
      trapAction: '面对高防备人群池盲目加大公开声势',
      phaseVariable: 'w_defensive 与 动作成本 C',
    },
    blindSpots: ['未包含多轮试探后再切换渠道的复合策略。'],
  },
  knobs: [
    {
      path: 'w_defensive_complementary',
      label: '内心防备型占比 w_defensive',
      min: 0, max: 0.8, step: 0.2, defaultValue: 0.4,
      sweepValues: [0.0, 0.2, 0.4, 0.6, 0.8],
      apply: (sc, val) => {
        const pool = sc.agents[1].populationPool!;
        pool[0].weight = Math.max(0, 0.8 - val);
        pool[1].weight = val;
      },
    },
    {
      path: ['agents[0].actionSpace[2].cost', 'agents[0].actionSpace[3].cost'],
      label: '双手段同等破冰成本 C',
      min: 10, max: 40, step: 10, defaultValue: 20,
      sweepValues: [10, 20, 30, 40],
    },
  ],
  defaultAxes: {
    xPath: 'w_defensive_complementary',
    yPath: 'agents[0].actionSpace[2].cost|agents[0].actionSpace[3].cost',
  },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '撤退', cost: 0, penetration: 0, isTerminal: true },
      { id: 'idle', index: 1, name: '观望', cost: 0, penetration: 0, isTerminal: false },
      { id: 'public_push', index: 2, name: '公开高调', cost: 20, penetration: { out: 0, base: 10, in: 0 }, isTerminal: true, rationale: '专攻环境底噪。' },
      { id: 'private_proof', index: 3, name: '私下破冰', cost: 20, penetration: { out: 0, base: 0, in: 10 }, isTerminal: true, rationale: '专攻对方内心偏见。' },
    ];
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.observedActionIdx >= 2 && f.peerTrueStates[r.toId] === 1);
    return {
      meta: V2_2_TEMPLATE.meta,
      horizonT: 2,
      environment: { baseKernel: { enabled: true, beta: 1.5, gamma: 1.0, h: [0, 1.0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 60,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'B', policyFn: createDirectCommitPolicy('public_push'),
          objective: { description: '破冰送达且 s=1 得 +100，减成本。', successCondition: successFn, utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - f.budgetSpent },
        },
        {
          id: 'peer', name: '异质偏见池 B', priorState1: 0.8, budgetMax: 60,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'passive', policyFn: createDummyPassivePolicy('public_push', 'idle'),
          objective: createNeutralObjective(),
          populationPool: [
            { weight: 0.4, label: '环境受噪优质型', variant: { fixedTrueState: 1, inKernel: { enabled: false } } },
            { weight: 0.4, label: '内心防备优质型', variant: { fixedTrueState: 1, inKernel: { enabled: true, beta: 0.2, gamma: 1.0, h: [0, 3.0, -2.0, -2.0] } } },
            { weight: 0.2, label: '低价值对象', variant: { fixedTrueState: 0, inKernel: { enabled: false } } },
          ],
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

/** V2-3: Shared-Budget Polymatrix Simultaneous Game (N=4, Active Impatient Peers) */
export const V2_3_TEMPLATE: ScenarioTemplate = {
  id: 'V2_3_polymatrix_concurrent',
  shortLabel: 'V2-3 并发保活vs聚焦',
  name: 'V2-3：共享预算 Polymatrix 多人同时博弈——并发广撒网 vs 串行聚焦',
  displayMode: 'group_welfare',
  envRationale: 'N=4（1 中心 + 3 活跃外围），外围从异质池抽样且具备耐心上限（连续 2 轮未收到中心关注即主动 withdraw 离场）；中心主体可同轮对 3 人并发出手。',
  sceneContext: '【情境】你同时面对 3 位潜在优质搭档，但他们都有耐心上限——如果连续两轮没收到你的信号就会主动离场。 【冲突】串行一个一个聊（F）省预算，但另外两人可能等不及先走了；首轮同时向 3 人并发试探保活（P）能留住人，却可能瞬间抽干紧预算。 【问题】预算充足度与优质占比如何决定“串行聚焦”还是“并发保活”？',
  coreConclusion: '总预算极紧（B₀ = 30）时全线撤退（W）；中等预算（B₀ = 60~90 且保活成本较高）时串行聚焦（F）占优；充裕预算（B₀ ≥ 120）或低保活成本下，并发保活（P）留住多名活跃优质对象，在个体收益与群体总福利上双双反超 F。',
  participants: {
    activePlayer: '中心主体 A：可在同轮返回多目标动作数组，受唯一共享预算 B₀ 约束。',
    opponents: '3 位活跃外围 B1/B2/B3：从异质池抽样，若连续 2 轮未收到 A 的信号则主动 withdraw 离场。',
    collapsedDimensions: ['星型 Polymatrix 结构，外围之间不直接交互。'],
  },
  applicableScope: '共享预算下、外围具备有限耐心的多人并发博弈。',
  assumptions: [
    { parameter: '中心共享总预算 B₀（可调）', valueSummary: '30 → 150', realityMeaning: '决定能否负担同轮并发保活 + 多单签约。' },
    { parameter: '单次试探保活成本 C(probe)（可调）', valueSummary: '6 → 24', realityMeaning: '每保活一名外围对象所需付出的验证成本；越高则并发广撒网越容易抽干预算。' },
  ],
  limitations: ['未包含外围之间的横向排他竞争。'],
  meta: {
    id: 'V2_3_polymatrix_concurrent',
    name: 'V2-3：共享预算 Polymatrix 并发博弈',
    orthogonalAxis: '共享总预算 B₀ vs 单次试探保活成本 C(probe)',
    refutedAttribution: {
      wrongAttribution: '笼统争论“该专一还是该多线并行”，忽视预算阈值与保活验证成本的二维耦合',
      trapAction: '预算紧张或保活成本高时盲目并发广撒网，或预算充裕时死板串行导致优质对象流失',
      phaseVariable: 'agents[0].budgetMax 与 probe.cost',
    },
    blindSpots: ['未包含排他名额限制。'],
  },
  knobs: [
    { path: 'agents[0].budgetMax', label: '中心共享总预算 B₀', min: 30, max: 150, step: 30, defaultValue: 90, sweepValues: [30, 60, 90, 120, 150] },
    { path: 'agents[0].actionSpace[2].cost', label: '单次试探保活成本 C(probe)', min: 6, max: 24, step: 6, defaultValue: 12, sweepValues: [6, 12, 18, 24] },
  ],
  defaultAxes: { xPath: 'agents[0].budgetMax', yPath: 'agents[0].actionSpace[2].cost' },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '撤退', cost: 0, penetration: 0, isTerminal: true },
      { id: 'idle', index: 1, name: '观望', cost: 0, penetration: 0, isTerminal: false },
      { id: 'probe', index: 2, name: '试探保活', cost: 10, penetration: 0, isTerminal: false },
      { id: 'commit', index: 3, name: '签约收官', cost: 30, penetration: 6, isTerminal: false },
    ];
    const countWins = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) => {
      const s = new Set<string>();
      for (const r of h) {
        if (r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1) s.add(r.toId);
      }
      return s.size;
    };

    // Serial Focus (F): one peer at a time
    const focusPolicy: PolicyFn = (selfState, history, context) => {
      if (selfState.budgetRem < 30) return { targetId: context.peerIds[0], actionId: 'withdraw' };
      for (const pid of context.peerIds) {
        if (history.some((h) => h.direction === 'outgoing' && h.peerId === pid && h.selfActionId === 'commit')) continue;
        if (!history.some((h) => h.direction === 'outgoing' && h.peerId === pid && h.selfActionId === 'probe')) {
          const probeCost = typeof context.actionSpace[2].cost === 'number' ? context.actionSpace[2].cost : 12;
          const commitCost = typeof context.actionSpace[3].cost === 'number' ? context.actionSpace[3].cost : 30;
          if (selfState.budgetRem < probeCost + commitCost) return { targetId: pid, actionId: 'withdraw' };
          return { targetId: pid, actionId: 'probe' };
        }
        if (history.some((h) => h.direction === 'incoming' && h.peerId === pid && (h.observedOpponentActionIdx ?? 0) >= 2)) {
          return { targetId: pid, actionId: 'commit' };
        }
      }
      return { targetId: context.peerIds[0], actionId: 'withdraw' };
    };

    // Concurrent Keep-Alive (P): round 0 simultaneously probes ALL 3 peers, then commits to positive ones
    const concurrentPolicy: PolicyFn = (selfState, history, context) => {
      if (selfState.t === 0) {
        return context.peerIds.map((pid) => ({ targetId: pid, actionId: 'probe' }));
      }
      const commits = context.peerIds
        .filter(
          (pid) =>
            !history.some((h) => h.direction === 'outgoing' && h.peerId === pid && h.selfActionId === 'commit') &&
            history.some((h) => h.direction === 'incoming' && h.peerId === pid && (h.observedOpponentActionIdx ?? 0) >= 2)
        )
        .map((pid) => ({ targetId: pid, actionId: 'commit' }));
      if (commits.length > 0 && selfState.budgetRem >= 30) return commits;
      return { targetId: context.peerIds[0], actionId: 'withdraw' };
    };

    // Impatient peer: if t >= 2 and never received >=2 from focal, withdraws!
    const impatientPeerPolicy: PolicyFn = (selfState, history) => {
      const gotAttention = history.some((h) => h.direction === 'incoming' && (h.observedOpponentActionIdx ?? 0) >= 2);
      if (selfState.t >= 2 && !gotAttention) return { targetId: 'focal', actionId: 'withdraw' };
      return { targetId: 'focal', actionId: selfState.selfTrueState === 1 ? 'probe' : 'idle' };
    };

    const makePeer = (id: string, name: string) => ({
      id, name, priorState1: 0.6, budgetMax: 100,
      actionSpace: actions.map((a) => ({ ...a })),
      outKernel: { enabled: false }, inKernel: { enabled: false },
      policyId: 'impatient', policyFn: impatientPeerPolicy,
      objective: {
        description: '被中心成功 commit 且自身为优质型得 +50。',
        successCondition: (h: readonly FullHistoryRecord[], f: { id: string; trueState: number }) =>
          f.trueState === 1 && h.some((r) => r.toId === f.id && r.observedActionId === 'commit'),
        utilityFn: (h: readonly FullHistoryRecord[], f: { id: string; trueState: number; budgetSpent: number }) =>
          (f.trueState === 1 && h.some((r) => r.toId === f.id && r.observedActionId === 'commit') ? 50 : 0) - f.budgetSpent,
      },
      populationPool: [
        { weight: 0.6, label: '优质有耐心上限', variant: { fixedTrueState: 1 } },
        { weight: 0.4, label: '低质敷衍', variant: { fixedTrueState: 0 } },
      ],
    });

    return {
      meta: V2_3_TEMPLATE.meta,
      horizonT: 6,
      environment: { baseKernel: { enabled: true, beta: 2.0, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '中心主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 90,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'P', policyFn: concurrentPolicy,
          objective: {
            description: '每签下 1 名优质外围得 +100，减去共享总预算消耗。',
            successCondition: (h, f) => countWins(h, f) >= 1,
            utilityFn: (h, f) => countWins(h, f) * 100 - f.budgetSpent,
          },
        },
        makePeer('peer_1', '活跃外围 1'),
        makePeer('peer_2', '活跃外围 2'),
        makePeer('peer_3', '活跃外围 3'),
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'F', shortCode: 'F', name: '串行聚焦 (F)', policyFn: focusPolicy },
        { id: 'P', shortCode: 'P', name: '并发保活 (P)', policyFn: concurrentPolicy },
      ],
    };
  },
};

/** V2-4: Symmetric Multi-Agent Competition (Individual Optimum vs Group Welfare Divergence) */
export const V2_4_TEMPLATE: ScenarioTemplate = {
  id: 'V2_4_welfare_divergence',
  shortLabel: 'V2-4 竞争与福利背离',
  name: 'V2-4：对称多人竞争——个体激进抢跑 vs 群体总福利损耗',
  displayMode: 'group_welfare',
  envRationale: 'N=4（2 位对称竞争筛选者 A/B 争夺 2 位异质目标 T1/T2，目标名额先到先得），检验个体最优与群体总福利（groupWelfare）的背离。',
  sceneContext: '【情境】两位实力相当的竞争者（A 与 B）同时争夺两位稀缺合作目标，目标先到先得。 【冲突】如果大家理性试探，群体总浪费最少；但如果一方为了抢跑直接盲目重注，虽然可能先抢下名额，却把全系统的内卷成本拉高了。 【问题】在什么成本与清晰度下，个体抢跑（A）会赢了个人却拖垮群体总福利？',
  coreConclusion: '在排他名额竞争下，当环境清晰度足够（β ≥ 2.0）时，理性试探（P）凭借精准识别优质目标严格占优于激进抢跑（A）；而当环境极度混沌（β = 0.4）时，试探失灵，激进抢跑（A）反超 P。',
  participants: {
    activePlayer: '竞争者 A（焦点个体）：在理性试探（P）、激进抢跑（A）与撤退（W）中择优。',
    opponents: '竞争者 B（对称活跃竞争者）+ 目标 T1/T2（从异质池抽样，名额排他先到先得）。',
    collapsedDimensions: ['M_out / M_in 关闭，聚焦排他竞争下的个体-群体背离。'],
  },
  applicableScope: 'N=4 排他名额竞争与群体总福利对比。',
  assumptions: [
    { parameter: '重注成本 C(commit)（可调）', valueSummary: '10 → 50', realityMeaning: '抢跑重注的直接代价。' },
    { parameter: '环境清晰度 β_base（可调）', valueSummary: '0.4 → 3.6', realityMeaning: '影响理性试探的辨识速度。' },
  ],
  limitations: ['竞争者 B 固定为理性试探策略，未模拟双方同时演化内卷。'],
  meta: {
    id: 'V2_4_welfare_divergence',
    name: 'V2-4：对称竞争与福利背离',
    orthogonalAxis: '重注成本 C(commit) vs 环境清晰度 β_base',
    refutedAttribution: {
      wrongAttribution: '以为每个个体都选对自己最优的策略，群体总福利就一定最大',
      trapAction: '忽视排他竞争下的负外部性与内卷验证税',
      phaseVariable: 'commit.cost 与 environment.baseKernel.beta',
    },
    blindSpots: ['未包含动态策略演化。'],
  },
  knobs: [
    {
      path: ['agents[0].actionSpace[3].cost', 'agents[1].actionSpace[3].cost'],
      label: '双边对称重注成本 C(commit)',
      min: 10, max: 50, step: 10, defaultValue: 25, sweepValues: [10, 20, 30, 40, 50],
    },
    { path: 'environment.baseKernel.beta', label: '环境清晰度 β_base', min: 0.4, max: 3.6, step: 0.8, defaultValue: 1.6, sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6] },
  ],
  defaultAxes: { xPath: 'agents[0].actionSpace[3].cost|agents[1].actionSpace[3].cost', yPath: 'environment.baseKernel.beta' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeStdActions(6, 25, 6);
    // First valid commit to a target wins that target exclusively
    const wonTarget = (h: readonly FullHistoryRecord[], agentId: string, peerStates: Record<string, number>) => {
      const claimed = new Set<string>();
      for (const r of h) {
        if (r.intendedActionId === 'commit' && r.observedActionId === 'commit' && peerStates[r.toId] === 1) {
          if (!claimed.has(r.toId)) {
            claimed.add(r.toId);
            if (r.fromId === agentId) return true;
          }
        }
      }
      return false;
    };
    const makeCompObj = () => ({
      description: '抢先成功 commit 到优质目标得 +100（先到先得排他），减自身成本。',
      successCondition: (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) => wonTarget(h, f.id, f.peerTrueStates),
      utilityFn: (h: readonly FullHistoryRecord[], f: { id: string; budgetSpent: number; peerTrueStates: Record<string, number> }) =>
        (wonTarget(h, f.id, f.peerTrueStates) ? 100 : 0) - f.budgetSpent,
    });

    const probeTargets: PolicyFn = (selfState, history) => {
      const targets = ['target_1', 'target_2'];
      for (const tid of targets) {
        if (history.some((h) => h.direction === 'incoming' && h.peerId === tid && (h.observedOpponentActionIdx ?? 0) >= 2)) {
          return { targetId: tid, actionId: 'commit' };
        }
      }
      if (selfState.t >= 3) return { targetId: 'target_1', actionId: 'withdraw' };
      return { targetId: targets[selfState.t % 2], actionId: 'probe' };
    };
    const rushTargets: PolicyFn = () => ({ targetId: 'target_1', actionId: 'commit' });

    const makeTarget = (id: string, name: string) => ({
      id, name, priorState1: 0.55, budgetMax: 100,
      actionSpace: actions.map((a) => ({ ...a })),
      outKernel: { enabled: false }, inKernel: { enabled: false },
      policyId: 'passive_target',
      policyFn: ((s: { selfTrueState: number }) => [
        { targetId: 'comp_A', actionId: s.selfTrueState === 1 ? 'probe' : 'idle' },
        { targetId: 'comp_B', actionId: s.selfTrueState === 1 ? 'probe' : 'idle' },
      ]) as PolicyFn,
      objective: createNeutralObjective(),
    });

    return {
      meta: V2_4_TEMPLATE.meta,
      horizonT: 5,
      environment: { baseKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'comp_A', name: '竞争者 A（焦点）', priorState1: 0.5, fixedTrueState: 1, budgetMax: 80,
          actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'P', policyFn: probeTargets, objective: makeCompObj(),
        },
        {
          id: 'comp_B', name: '竞争者 B（对称活跃）', priorState1: 0.5, fixedTrueState: 1, budgetMax: 80,
          actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'P', policyFn: probeTargets, objective: makeCompObj(),
        },
        makeTarget('target_1', '稀缺目标 1'),
        makeTarget('target_2', '稀缺目标 2'),
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: () => ({ targetId: 'target_1', actionId: 'withdraw' }) },
        { id: 'P', shortCode: 'P', name: '理性试探 (P)', policyFn: probeTargets },
        { id: 'A', shortCode: 'A', name: '激进抢跑 (A)', policyFn: rushTargets },
      ],
    };
  },
};

/** V2-5: Zero-Overhead Background Agents (N=5) + Cognitive Illusion */
export const V2_5_TEMPLATE: ScenarioTemplate = {
  id: 'V2_5_background_and_illusion',
  shortLabel: 'V2-5 背景板与认知错觉',
  name: 'V2-5：零开销背景板（N=5）与异质池下的主观认知错觉',
  envRationale: 'N=5（1 中心 + 1 真实异质对手 + 3 零预算无策略背景板），验证背景板严格零干扰，同时考察高估清晰度的主观假设核在异质客套池中的失配。',
  sceneContext: '【情境】你身处一个 6 人大群，其中 3 人只是潜水背景板，真正与你有关的是 2 位不知底细的潜在合作者，且群里充满客套。 【冲突】潜水背景板不该干扰你的判断，但如果你盲目高估群里信号的清晰度，极易被客套话误导重注。 【问题】主观自信度与环境真实清晰度错配时，收益如何塌陷？',
  coreConclusion: '3 名零预算背景板对真实博弈结果严格零干扰（误差 0.0）；当主观清晰度过低（β_assumed = 0.5）时，低清区退回撤退（W）、高清区由严格筛选（S）占优；当主观与真实清晰度达到中等以上（β_true ≥ 1.2, β_assumed ≥ 1.75）时，朴素贝叶斯（N）占优。',
  participants: {
    activePlayer: '主体 A（持有主观假设核 assumedKernel）：仅对接真实目标，忽略零效用背景板。',
    opponents: '2 名真实异质对手（含强客套低质变体）+ 3 名零预算无策略背景板（B=0, policyFn=undefined，零算力跳过）。',
    collapsedDimensions: ['背景板零开销跳过，仅扫描真实 β_base 与主观 β_assumed。'],
  },
  applicableScope: '验证大群体背景板零干扰吸收与主观假设核失配。',
  assumptions: [
    { parameter: '真实环境清晰度 β_true（可调）', valueSummary: '0.4 → 3.6', realityMeaning: '外部世界客观信噪比。' },
    { parameter: '主观假设清晰度 β_assumed（可调）', valueSummary: '0.5 → 5.5', realityMeaning: '决策者内心认为的信号清晰度。' },
  ],
  limitations: ['假设决策者已识别出哪 3 人属于零效用背景板。'],
  meta: {
    id: 'V2_5_background_and_illusion',
    name: 'V2-5：背景板吸收与认知错觉',
    orthogonalAxis: '真实 β_true vs 主观 β_assumed（N=6 含 3 背景板）',
    refutedAttribution: {
      wrongAttribution: '以为把大群体背景板塞进系统就会增加计算干扰，或以为自信判断总能跑赢保守',
      trapAction: '在低清客套池中使用极高 β_assumed 盲目自信',
      phaseVariable: 'baseKernel.beta 与 assumedKernel.beta',
    },
    blindSpots: ['未包含背景板突然转为活跃参与者的情形。'],
  },
  knobs: [
    { path: 'environment.baseKernel.beta', label: '真实清晰度 β_true', min: 0.4, max: 3.6, step: 0.8, defaultValue: 1.2, sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6] },
    { path: 'agents[0].assumedKernel.beta', label: '主观清晰度 β_assumed', min: 0.5, max: 5.5, step: 1.25, defaultValue: 3.0, sweepValues: [0.5, 1.75, 3.0, 4.25, 5.5] },
  ],
  defaultAxes: { xPath: 'environment.baseKernel.beta', yPath: 'agents[0].assumedKernel.beta' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeStdActions(5, 30, 8);
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
    const ruinFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && f.peerTrueStates[r.toId] === 0);

    const naivePolicy: PolicyFn = (selfState) => {
      const b = selfState.beliefs['peer_1'] ?? 0.35;
      if (b >= 0.75) return { targetId: 'peer_1', actionId: 'commit' };
      if (b <= 0.15) return { targetId: 'peer_1', actionId: 'withdraw' };
      return { targetId: 'peer_1', actionId: 'probe' };
    };
    const makeBg = (id: string) => ({
      id, name: `背景板 ${id}`, priorState1: 0, fixedTrueState: 0, budgetMax: 0,
      actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
      policyId: 'none', objective: createNeutralObjective(),
    });
    return {
      meta: V2_5_TEMPLATE.meta,
      horizonT: 5,
      environment: { baseKernel: { enabled: true, beta: 1.2, gamma: 1.0, h: [0, 0, 0.8, 0] } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
          assumedKernel: { enabled: true, beta: 3.0, gamma: 0, h: [0, 0, 0, 0] },
          policyId: 'N', policyFn: naivePolicy,
          objective: {
            description: '对 s=1 成功 commit 得 +100，误投扣 -15，减成本。',
            successCondition: successFn, ruinCondition: ruinFn,
            utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - (ruinFn(h, f) ? 15 : 0) - f.budgetSpent,
          },
        },
        {
          id: 'peer_1', name: '异质对手 1', priorState1: 0.45, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'passive', policyFn: () => ({ targetId: 'focal', actionId: 'probe' }),
          objective: createNeutralObjective(),
          populationPool: [
            { weight: 0.45, label: '优质对象', variant: { fixedTrueState: 1, policyFn: createDummyPassivePolicy('probe', 'idle') } },
            { weight: 0.25, label: '客套低质', variant: { fixedTrueState: 0, outKernel: { enabled: true, beta: 1.0, gamma: 0, h: [0, 0, 2.0, 0] }, policyFn: createDummyPassivePolicy('probe', 'idle') } },
            { weight: 0.30, label: '冷淡低质', variant: { fixedTrueState: 0, policyFn: createDummyPassivePolicy('probe', 'idle') } },
          ],
        },
        makeBg('bg_1'),
        makeBg('bg_2'),
        makeBg('bg_3'),
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: () => ({ targetId: 'peer_1', actionId: 'withdraw' }) },
        { id: 'N', shortCode: 'N', name: '朴素贝叶斯 (N)', policyFn: naivePolicy },
        { id: 'S', shortCode: 'S', name: '严格2次+止损 (S)', policyFn: createScreener(2, 4, true) },
      ],
    };
  },
};

/** V2-6: Sender Output Collapse M_out vs Heterogeneous Receiver Pool */
export const V2_6_TEMPLATE: ScenarioTemplate = {
  id: 'V2_6_sender_out_collapse',
  shortLabel: 'V2-6 表达坍缩vs异质池',
  name: 'V2-6：发送端表达坍缩（M_out）在异质接收池中的非交换效应',
  envRationale: '自身携带输出失真核 M_out，面对混合“开放型”与“防备型”的异质接收池，检验修正自身表达（O）与迎合对方（I）的相变。',
  sceneContext: '【情境】你需要向一位不知性格底细的汇报对象争取资源，但你自己最近状态不佳、表达容易跑偏。 【冲突】信号先过你的嘴（M_out）再过对方的耳（M_in）：如果前级自己就说塌了，后级再怎么迎合也救不回来。 【问题】自身表达清晰度不同时，该优先理顺自己表达还是去迎合对方？',
  coreConclusion: '当自身表达清晰度偏低（β_out ≤ 1.6）时，修正自身结构化表达（O）严格碾压迎合对方（I）；只有当自身表达已足够清晰时，迎合防备型对手（I）才具备优势。',
  participants: {
    activePlayer: '主体 A（携带输出核 M_out）：在撤退（W）、结构化表达（O）与共情迎合（I）中择优。',
    opponents: '对手 B（异质接收池）：50% 开放优质型 + 30% 防备优质型 + 20% 低质型。',
    collapsedDimensions: ['M_base 关闭，聚焦 M_out · M_in 级联非交换性。'],
  },
  applicableScope: '自身表达受限 + 异质接收偏见池的破冰诊断。',
  assumptions: [
    { parameter: '自身表达清晰度 β_out（可调）', valueSummary: '0.0 → 4.0', realityMeaning: '自身把意图准确说出来的清晰度。' },
    { parameter: '修正手段成本 C（可调）', valueSummary: '10 → 40', realityMeaning: '结构化表达与共情迎合的同等成本。' },
  ],
  limitations: ['假设两种手段成本相等。'],
  meta: {
    id: 'V2_6_sender_out_collapse',
    name: 'V2-6：发送端表达坍缩',
    orthogonalAxis: '自身清晰度 β_out vs 修正成本 C',
    refutedAttribution: {
      wrongAttribution: '沟通受阻时习惯性责怪对方听不懂或有偏见',
      trapAction: '自身表达未理顺前盲目花精力迎合对方',
      phaseVariable: 'agents[0].outKernel.beta',
    },
    blindSpots: ['未包含多轮迭代澄清。'],
  },
  knobs: [
    { path: 'agents[0].outKernel.beta', label: '自身表达清晰度 β_out', min: 0, max: 4, step: 0.8, defaultValue: 1.6, sweepValues: [0.0, 0.8, 1.6, 2.4, 3.2, 4.0] },
    {
      path: ['agents[0].actionSpace[2].cost', 'agents[0].actionSpace[3].cost'],
      label: '双手段同等修正成本 C',
      min: 10, max: 40, step: 10, defaultValue: 20,
      sweepValues: [10, 20, 30, 40],
    },
  ],
  defaultAxes: {
    xPath: 'agents[0].outKernel.beta',
    yPath: 'agents[0].actionSpace[2].cost|agents[0].actionSpace[3].cost',
  },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '撤退', cost: 0, penetration: 0, isTerminal: true },
      { id: 'idle', index: 1, name: '观望', cost: 0, penetration: 0, isTerminal: false },
      { id: 'structured_out', index: 2, name: '结构化表达', cost: 20, penetration: { out: 10, base: 0, in: 0 }, isTerminal: true },
      { id: 'empathetic_in', index: 3, name: '共情迎合', cost: 20, penetration: { out: 0, base: 0, in: 10 }, isTerminal: true },
    ];
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.observedActionIdx >= 2 && f.peerTrueStates[r.toId] === 1);
    return {
      meta: V2_6_TEMPLATE.meta,
      horizonT: 2,
      environment: { baseKernel: { enabled: false } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 60,
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 2.5, 0, 0] },
          inKernel: { enabled: false },
          policyId: 'O', policyFn: createDirectCommitPolicy('structured_out'),
          objective: { description: '破冰送达且 s=1 得 +100，减成本。', successCondition: successFn, utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - f.budgetSpent },
        },
        {
          id: 'peer', name: '异质接收池 B', priorState1: 0.8, budgetMax: 60,
          actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'passive', policyFn: createDummyPassivePolicy('structured_out', 'idle'),
          objective: createNeutralObjective(),
          populationPool: [
            { weight: 0.5, label: '开放优质型', variant: { fixedTrueState: 1, inKernel: { enabled: false } } },
            { weight: 0.3, label: '防备优质型', variant: { fixedTrueState: 1, inKernel: { enabled: true, beta: 0.5, gamma: 1.0, h: [0, 2.5, 0, 0] } } },
            { weight: 0.2, label: '低质对象', variant: { fixedTrueState: 0, inKernel: { enabled: false } } },
          ],
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'O', shortCode: 'O', name: '结构化表达 (O)', policyFn: createDirectCommitPolicy('structured_out') },
        { id: 'I', shortCode: 'I', name: '共情迎合 (I)', policyFn: createDirectCommitPolicy('empathetic_in') },
      ],
    };
  },
};

/** V2-7: Cliff Ruin Penalty + Exploitative Variant in Population Pool + Horizon T */
export const V2_7_TEMPLATE: ScenarioTemplate = {
  id: 'V2_7_cliff_exploiter_pool',
  shortLabel: 'V2-7 断崖剥削池',
  name: 'V2-7：含致命剥削变体的异质池——时间窗口 T 与断崖止损',
  envRationale: '对手池中混入小概率“致命剥削型低质变体”（误投触发 -300 断崖），对比单步静态（T=1）与多轮带负向止损筛选（S）。',
  sceneContext: '【情境】核心合伙人筛选池里大部分是正常人，但混杂着一小撮极其危险的“剥削型坑货”，一旦误投会遭受 -300 断崖重创。 【冲突】一锤子买卖（T=1）根本来不及防雷；拉长考察期如果没设负向止损，又容易在多次试探里撞出假阳性。 【问题】时间窗口长度 T 与剥削者占比如何决定“放弃、带止损严筛还是直接重注”？',
  coreConclusion: 'T=1 时面对断崖风险只能撤退（W）；拉长窗口（T ≥ 3）配合带负向止损的严格筛选（S）才能在剥削池中安全筛出优质合伙人。',
  participants: {
    activePlayer: '主体 A（断崖风险厌恶）：误投剥削者扣 -300。',
    opponents: '对手 B（含剥削变体的异质池）：优质合伙人 + 普通低质 + 致命剥削低质（带轻微客套伪装）。',
    collapsedDimensions: ['实体规模 N=2，聚焦 horizonT 与剥削变体权重交互。'],
  },
  applicableScope: '存在致命小概率剥削变体的高风险合作筛选。',
  assumptions: [
    { parameter: '规划时间窗口 T（可调）', valueSummary: '1 → 8 轮', realityMeaning: '允许考察的最大轮次。' },
    { parameter: '剥削变体权重 w_exploit（可调）', valueSummary: '0.05 → 0.45', realityMeaning: '池中危险剥削者的相对权重。' },
  ],
  limitations: ['假设剥削者在考察期内行为分布平稳不变。'],
  meta: {
    id: 'V2_7_cliff_exploiter_pool',
    name: 'V2-7：含剥削变体的断崖池',
    orthogonalAxis: '规划步长 T vs 剥削变体权重 w_exploit',
    refutedAttribution: {
      wrongAttribution: '以为小概率黑天鹅事件可以忽略，或以为拖得越久越安全',
      trapAction: '在缺乏负向止损机制或时间窗口不足时盲目重注',
      phaseVariable: 'horizonT 与 w_exploit',
    },
    blindSpots: ['未包含剥削者中途变质的非平稳过程。'],
  },
  knobs: [
    { path: 'horizonT', label: '规划时间步长 T', min: 1, max: 8, step: 1, defaultValue: 4, sweepValues: [1, 2, 3, 4, 6, 8] },
    {
      path: 'agents[1].populationPool[2].weight',
      label: '剥削变体权重 w_exploit (固定总先验)',
      min: 0.05, max: 0.45, step: 0.1, defaultValue: 0.25, sweepValues: [0.05, 0.15, 0.25, 0.35, 0.45],
      apply: (sc, val) => {
        const pool = sc.agents[1].populationPool;
        if (pool && pool.length >= 3) {
          pool[2].weight = val;
          pool[1].weight = Math.max(0, Number((0.45 - val).toFixed(4)));
        }
      },
    },
  ],
  defaultAxes: { xPath: 'horizonT', yPath: 'agents[1].populationPool[2].weight' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeStdActions(6, 25, 8);
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
    const ruinFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && f.peerTrueStates[r.toId] === 0);
    return {
      meta: V2_7_TEMPLATE.meta,
      horizonT: 4,
      environment: { baseKernel: { enabled: true, beta: 2.0, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '主体 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'S', policyFn: createScreener(2, 5, true),
          objective: {
            description: '对 s=1 成功 commit 得 +100，误投 s=0 触发 -300 断崖惩罚。',
            successCondition: successFn, ruinCondition: ruinFn,
            utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - (ruinFn(h, f) ? 300 : 0) - f.budgetSpent,
          },
        },
        {
          id: 'peer', name: '含剥削变体池 B', priorState1: 0.6, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'passive', policyFn: createDummyPassivePolicy('probe', 'idle'),
          objective: createNeutralObjective(),
          populationPool: [
            { weight: 0.60, label: '优质合伙人', variant: { fixedTrueState: 1 } },
            { weight: 0.15, label: '普通低质', variant: { fixedTrueState: 0 } },
            { weight: 0.25, label: '伪装剥削者', variant: { fixedTrueState: 0, outKernel: { enabled: true, beta: 1.5, gamma: 0, h: [0, 0, 1.2, 0] } } },
          ],
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'S', shortCode: 'S', name: '带止损严筛 (S)', policyFn: createScreener(2, 5, true) },
        { id: 'D', shortCode: 'D', name: '直接重注 (D)', policyFn: createDirectCommitPolicy() },
      ],
    };
  },
};

/** V2-8: Goal Misalignment Population Pool (True Collaborator vs Distance-Keeper) */
export const V2_8_TEMPLATE: ScenarioTemplate = {
  id: 'V2_8_goal_misalignment_pool',
  shortLabel: 'V2-8 目标错位人群池',
  name: 'V2-8：双边目标错位池——真想合作者 vs 只想维持礼貌距离者',
  displayMode: 'group_welfare',
  envRationale: '对手池混合“追求共同推进的合作者”与“追求零成本维持礼貌距离的回避者（独立 successCondition）”，考察目标错位占比对双方效用的影响。',
  sceneContext: '【情境】你以为对方也在评估要不要深度合作，但人群中混着一批根本不想推进、只想以最低成本维持礼貌关系的人。 【冲突】面对目标根本错位的人，你越加大投入，对方越回避，双方效用同时受损。 【问题】当人群中“维持距离派占比”与“环境清晰度”变化时，该怎么止损？',
  coreConclusion: '当维持距离派占比低（≤ 0.3）时直接重注（D）占优；当维持距离派占比升高且环境清晰（β ≥ 2.0）时，带止损严筛（S）反超 D；当维持距离派占比极高（≥ 0.9）且环境混沌时，唯一止损防线是撤退（W）。',
  participants: {
    activePlayer: '主体 A（推进派）：追求达成深度 commit。',
    opponents: '对手 B（目标错位池）：合作派（追求达成 commit 得 +100）vs 维持距离派（追求不被 commit 且低消耗得 +60）。',
    collapsedDimensions: ['实体规模 N=2，聚焦独立 successCondition 目标错位。'],
  },
  applicableScope: '双边独立效用函数目标错位的异质人群筛选。',
  assumptions: [
    { parameter: '维持距离派权重 w_avoid（可调）', valueSummary: '0.1 → 0.9', realityMeaning: '人群中目标与你根本错位者的权重。' },
    { parameter: '环境清晰度 β_base（可调）', valueSummary: '0.4 → 3.6', realityMeaning: '决定能否快速识破对方的回避信号。' },
  ],
  limitations: ['未包含通过外部契约重构对方效用函数的机制。'],
  meta: {
    id: 'V2_8_goal_misalignment_pool',
    name: 'V2-8：双边目标错位人群池',
    orthogonalAxis: '维持距离派权重 w_avoid vs 环境清晰度 β_base',
    refutedAttribution: {
      wrongAttribution: '默认对方与自己追求同一目标，把回避解读为“需要更多诚意”',
      trapAction: '在目标根本错位时盲目追加高成本投入',
      phaseVariable: 'w_avoid 与 baseKernel.beta',
    },
    blindSpots: ['未包含长期利益绑定改变目标函数的过程。'],
  },
  knobs: [
    {
      path: 'w_avoid_complementary',
      label: '维持距离派占比 w_avoid',
      min: 0.1, max: 0.9, step: 0.2, defaultValue: 0.5,
      sweepValues: [0.1, 0.3, 0.5, 0.7, 0.9],
      apply: (sc, val) => {
        const pool = sc.agents[1].populationPool!;
        pool[0].weight = Math.max(0, 1 - val);
        pool[1].weight = val;
      },
    },
    { path: 'environment.baseKernel.beta', label: '环境清晰度 β_base', min: 0.4, max: 3.6, step: 0.8, defaultValue: 1.6, sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6] },
  ],
  defaultAxes: { xPath: 'w_avoid_complementary', yPath: 'environment.baseKernel.beta' },
  buildScenario: (): ScenarioConfig => {
    const actions = makeStdActions(6, 30, 6);
    const successFn = (h: readonly FullHistoryRecord[], f: { id: string; peerTrueStates: Record<string, number> }) =>
      h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit' && r.observedActionId === 'commit' && f.peerTrueStates[r.toId] === 1);
    return {
      meta: V2_8_TEMPLATE.meta,
      horizonT: 5,
      environment: { baseKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 0, 0, 0] } },
      agents: [
        {
          id: 'focal', name: '推进方 A', priorState1: 0.5, fixedTrueState: 1, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'S', policyFn: createScreener(2, 4, true),
          objective: { description: '与真合作派达成 commit 得 +100，减成本。', successCondition: successFn, utilityFn: (h, f) => (successFn(h, f) ? 100 : 0) - f.budgetSpent },
        },
        {
          id: 'peer', name: '目标错位池 B', priorState1: 0.5, budgetMax: 100,
          actionSpace: actions.map((a) => ({ ...a })), outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'passive', policyFn: createDummyPassivePolicy('probe', 'idle'),
          objective: createNeutralObjective(),
          populationPool: [
            {
              weight: 0.5, label: '真合作派',
              variant: {
                fixedTrueState: 1,
                objective: {
                  description: '收到 commit 得 +100，减成本。',
                  successCondition: (h, f) => h.some((r) => r.toId === f.id && r.observedActionId === 'commit'),
                  utilityFn: (h, f) => (h.some((r) => r.toId === f.id && r.observedActionId === 'commit') ? 100 : 0) - f.budgetSpent,
                },
              },
            },
            {
              weight: 0.5, label: '维持距离派',
              variant: {
                fixedTrueState: 0,
                objective: {
                  description: '不被 commit 且自身消耗 <= 10 得 +60。',
                  successCondition: (h, f) => !h.some((r) => r.toId === f.id && r.observedActionId === 'commit'),
                  utilityFn: (h, f) => (!h.some((r) => r.toId === f.id && r.observedActionId === 'commit') ? 60 : -20) - f.budgetSpent,
                },
              },
            },
          ],
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '撤退 (W)', policyFn: createImmediateWithdrawPolicy() },
        { id: 'S', shortCode: 'S', name: '带止损严筛 (S)', policyFn: createScreener(2, 4, true) },
        { id: 'D', shortCode: 'D', name: '直接重注 (D)', policyFn: createDirectCommitPolicy() },
      ],
    };
  },
};

export const V2_TEMPLATES: ScenarioTemplate[] = [
  V2_1_TEMPLATE,
  V2_2_TEMPLATE,
  V2_3_TEMPLATE,
  V2_4_TEMPLATE,
  V2_5_TEMPLATE,
  V2_6_TEMPLATE,
  V2_7_TEMPLATE,
  V2_8_TEMPLATE,
];

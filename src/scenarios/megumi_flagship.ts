/**
 * Flagship Template: Pure Win-Rate Multi-Decision Game — Winning Megumi Kato
 *
 * Pure goal: maximize Win Rate of winning Megumi Kato within finite { time, emotion } budget & horizon T.
 * Exercises the FULL depth of the 3-stage noise kernel & Polymatrix concurrent decisions:
 * - Simultaneous multi-target decisions in the same time step (as long as time & emotion budgets allow)
 * - Covert Action Noise Physics:
 *     * Secretly dating/hedging with another target (`secret_date`) has HIGH base noise (hard to spot -> blends into `idle`)
 *     * Clumsy players leak via their own `outKernel` (self-exposure!)
 *     * Sharp observers (Megumi's `inKernel` clarity beta_in) can decode & expose covert hedging, triggering instant rejection!
 */

import { ScenarioTemplate } from '../core/template.js';
import { ActionSpec, FullHistoryRecord, PolicyFn, ScenarioConfig } from '../core/types.js';
import { createNeutralObjective } from '../utilities/presets.js';

function wasExposedToMegumi(h: readonly FullHistoryRecord[], agentId: string): boolean {
  return h.some(
    (r) => r.fromId === agentId && r.toId === 'megumi' && r.observedActionId === 'secret_date'
  );
}

function didWinMegumi(h: readonly FullHistoryRecord[], agentId: string): boolean {
  if (wasExposedToMegumi(h, agentId)) return false;
  for (const r of h) {
    if (
      r.toId === 'megumi' &&
      r.intendedActionId === 'sincere_deep' &&
      r.observedActionId === 'sincere_deep'
    ) {
      return r.fromId === agentId;
    }
  }
  return false;
}

export const MEGUMI_FLAGSHIP_TEMPLATE: ScenarioTemplate = {
  id: 'megumi_flagship',
  shortLabel: '★ 旗舰：追加藤惠',
  name: '★ 旗舰模板：有限时间与情绪预算内追到加藤惠（多决策并发 · 隐蔽噪声暴露博弈）',
  displayMode: 'focal_policy_phase',
  envRationale: '纯胜率目标：在有限 {time, emotion} 预算与 T=10 交互窗口内追到加藤惠。同一时间步可并发多决策，用三段噪声核刻画“瞒着对方约别人”的隐蔽与暴露博弈。',
  sceneContext: '【情境】你在有限的时间与情绪预算内追求心思细腻的加藤惠，同时身边有活跃情敌竞争。只要资源充足，同一时间步你可以同时推进多件事：既对加藤惠表达真心，又修炼自身表达，甚至瞒着她去接触其他备选以保持情绪稳定。 【冲突】隐蔽行为底噪极高（本来很难被发现，大概率混成普通日常），但拙劣的人会在输出端露馅（M_out），而洞察力极强的加藤惠能在接收端解码识破（M_in）——一旦暴露直接出局！ 【问题】在不同的自身表达清晰度、加藤惠洞察力与时间预算下，哪种多决策组合策略的胜率最高？',
  coreConclusion: '（由 500-MC 实测校准）在纯胜率目标下：当时间预算充裕时，先修炼表达再精准私下破冰（D）胜率领先；当自身表达已足够清晰或面临情敌高压截胡时，早切入真诚推进（E）反超；而试图瞒着加藤惠多线约会（H）的收益高度依赖她的解码清晰度——面对高洞察力的加藤惠极易暴露翻车。',
  participants: {
    activePlayer: '你（player_A）：仅有 {time, emotion} 有限预算，同轮可并发多决策，目标是在窗口内最大化追到加藤惠的胜率。',
    opponents: '加藤惠（megumi，高洞察解码核 M_in，一旦解码识破你的隐蔽约会直接出局）+ 活跃情敌 B（rival_B，先到先得排他竞争）+ 备选对象 C（other_C，可用于并发隐蔽接触）。',
    collapsedDimensions: ['聚焦纯胜率目标（建议将相图判优切至「按纯胜率」），成本仅保留时间 time 与情绪 emotion。'],
  },
  applicableScope: '有限时间/情绪预算、同轮多决策并发、三段核隐蔽暴露博弈的纯胜率分析。',
  assumptions: [
    { parameter: '自身表达清晰度 β_out（可调）', valueSummary: '0.4（拙劣易露馅/说不清）→ 3.6（精准可控）', realityMeaning: '决定你真诚破冰的送达率，同时也影响行为的可控性。' },
    { parameter: '加藤惠解码洞察力 β_in（可调）', valueSummary: '0.4（钝感难察觉）→ 3.6（极度敏锐）', realityMeaning: '加藤惠的接收端解码清晰度；越高越容易识破你的隐蔽多线约会。' },
    { parameter: '自身时间预算 B_time（可调）', valueSummary: '20 → 70', realityMeaning: '决定你是否有足够时间先修炼表达，还是必须直接出手。' },
    { parameter: '情敌竞争预算 B_rival（可调）', valueSummary: '0 → 80', realityMeaning: '情敌预算越高，留给你慢慢发育的时间窗口越短。' },
    { parameter: '交互窗口 T（可调）', valueSummary: '4 → 12 步', realityMeaning: '双方相处的最大轮次上限。' },
  ],
  limitations: ['本模板聚焦追到加藤惠的纯胜率，未将备选对象 C 的独立收益计入主目标。'],
  meta: {
    id: 'megumi_flagship',
    name: '★ 旗舰模板：隐蔽噪声与多决策并发追加藤惠',
    orthogonalAxis: '自身表达清晰度 β_out vs 加藤惠解码洞察力 β_in（可自由切换 B_time / B_rival / T）',
    refutedAttribution: {
      wrongAttribution: '以为隐蔽多线操作只要底噪高就绝对安全，忽视了接收端高解码能力（M_in）的识破效应',
      trapAction: '面对高洞察力对象仍强行并发隐蔽约会，或在时间不足时盲目拉长修炼周期',
      phaseVariable: 'β_out、megumi.inKernel.beta 与 B_time',
    },
    blindSpots: ['未模拟被识破后的二次挽回机制。'],
  },
  knobs: [
    { path: 'agents[0].outKernel.beta', label: '自身表达清晰度 β_out', min: 0.4, max: 3.6, step: 0.8, defaultValue: 1.6, sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6] },
    { path: 'agents[2].inKernel.beta', label: '加藤惠解码洞察力 β_in', min: 0.4, max: 3.6, step: 0.8, defaultValue: 2.0, sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6] },
    { path: 'agents[0].budgetMax.time', label: '自身时间预算 B_time', min: 20, max: 70, step: 10, defaultValue: 45, sweepValues: [20, 30, 40, 50, 60, 70] },
    { path: 'agents[1].budgetMax', label: '情敌竞争预算 B_rival', min: 0, max: 80, step: 20, defaultValue: 40, sweepValues: [0, 20, 40, 60, 80] },
    { path: 'horizonT', label: '交互时间窗口 T', min: 4, max: 12, step: 2, defaultValue: 10, sweepValues: [4, 6, 8, 10, 12] },
  ],
  defaultAxes: { xPath: 'agents[0].outKernel.beta', yPath: 'agents[2].inKernel.beta' },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '体面退场', cost: { time: 0, emotion: 0 }, penetration: 0, isTerminal: true, bypassChannel: true, rationale: '零成本脱战。' },
      { id: 'idle', index: 1, name: '日常观望', cost: { time: 1, emotion: 0 }, penetration: 0, isTerminal: false, rationale: '隐蔽行为被底噪掩盖后默认落入此档位。' },
      { id: 'invite', index: 2, name: '日常约饭', cost: { time: 5, emotion: 3 }, penetration: { out: 0.5, base: 1.5, in: 1.0 }, isTerminal: false, rationale: '温和推进关系。' },
      { id: 'secret_date', index: 3, name: '隐蔽约会他人(高底噪)', cost: { time: 4, emotion: 1 }, penetration: { out: 0, base: 0, in: 0.5 }, isTerminal: false, rationale: '底噪极高难被发现（大概率混成 idle），但高洞察力对象可通过 M_in 解码识破！' },
      { id: 'sincere_deep', index: 4, name: '私下真诚破冰', cost: { time: 12, emotion: 10 }, penetration: { out: 2.0, base: 1.5, in: 6.0 }, isTerminal: true, rationale: '核心致胜动作，依赖时间与情绪预算。' },
      { id: 'self_improve', index: 5, name: '修炼自身表达', cost: { time: 10, emotion: 4 }, penetration: 0, isTerminal: false, bypassChannel: true, selfEffects: { deltaOutBeta: 1.8 }, rationale: '提升自身 β_out (+1.8)，提高后续破冰送达率，但消耗时间窗口。' },
    ];

    // Omniscient Oracle (strictly upper bound: matches best training depth + zero covert exposure)
    const oraclePolicy: PolicyFn = (s) => {
      const remTime = s.budgetVecRem?.time ?? s.budgetRem;
      if (s.t <= 1 && remTime >= 22) return { targetId: 'megumi', actionId: 'self_improve' };
      return { targetId: 'megumi', actionId: 'sincere_deep' };
    };

    return {
      meta: MEGUMI_FLAGSHIP_TEMPLATE.meta,
      horizonT: 10,
      environment: { baseKernel: { enabled: true, beta: 1.5, gamma: 1.0, h: [0, 1.8, 0, -2.0, 0, 0] } },
      agents: [
        {
          id: 'player_A', name: '你（主角）', priorState1: 1, fixedTrueState: 1,
          budgetMax: { time: 45, emotion: 45 },
          rationale: '仅有时间与情绪预算，同轮可并发多决策，目标纯粹为追到加藤惠的胜率。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 1.2, 0, 0, -0.5, 0] },
          inKernel: { enabled: false },
          policyId: 'D',
          policyFn: (s) => (s.t <= 1 ? { targetId: 'megumi', actionId: 'self_improve' } : { targetId: 'megumi', actionId: 'sincere_deep' }),
          objective: {
            description: 'WinRate = P(先于情敌送达 sincere_deep ∧ 未被识破 secret_date)',
            rationale: '纯胜率目标：只要在有限时间与情绪预算内先于情敌打动加藤惠且未因隐蔽约会暴露即胜。',
            successCondition: (h, f) => didWinMegumi(h, f.id),
            ruinCondition: (h, f) => wasExposedToMegumi(h, f.id),
            utilityFn: (h, f) => (didWinMegumi(h, f.id) ? 100 : 0) - (wasExposedToMegumi(h, f.id) ? 50 : 0),
          },
        },
        {
          id: 'rival_B', name: '异质情敌池 B', priorState1: 1, fixedTrueState: 1, budgetMax: 40,
          rationale: '活跃情敌与你争夺加藤惠，逼迫你在“修炼表达”和“抢先出手”之间权衡。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: 1.8, gamma: 1.0, h: [0, 0.8, 0, 0, 0, 0] },
          inKernel: { enabled: false },
          policyId: 'rival',
          policyFn: (s) => {
            if (s.budgetRem < 22) return { targetId: 'megumi', actionId: 'idle' };
            return { targetId: 'megumi', actionId: s.t >= 3 ? 'sincere_deep' : 'invite' };
          },
          objective: createNeutralObjective(),
        },
        {
          id: 'megumi', name: '加藤惠（高洞察解码者）', priorState1: 1, fixedTrueState: 1, budgetMax: 100,
          rationale: '接收端解码洞察力 β_in 可调：越高越能从高底噪中解码识破你的隐蔽约会！',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: 0.9, gamma: 0, h: [0, 2.0, -0.5, -2, -2, -2] },
          inKernel: { enabled: true, beta: 2.0, gamma: 1.0, h: [0, 0, 0, 0.5, 0, 0] },
          policyId: 'megumi_filter',
          policyFn: () => [
            { targetId: 'player_A', actionId: 'invite' },
            { targetId: 'rival_B', actionId: 'invite' },
          ],
          objective: createNeutralObjective(),
        },
        {
          id: 'other_C', name: '备选对象 C（隐蔽多线目标）', priorState1: 1, fixedTrueState: 1, budgetMax: 0,
          rationale: '零预算背景对象，供主角同轮并发执行隐蔽约会（secret_date）。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'none',
          objective: createNeutralObjective(),
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        {
          id: 'E', shortCode: 'E', name: '早切入真诚抢跑 (E)', category: 'human',
          policyFn: (s) => (s.t >= 1 ? { targetId: 'megumi', actionId: 'sincere_deep' } : { targetId: 'megumi', actionId: 'invite' }),
        },
        {
          id: 'D', shortCode: 'D', name: '先修炼2轮再破冰 (D)', category: 'human',
          policyFn: (s) => (s.t <= 1 ? { targetId: 'megumi', actionId: 'self_improve' } : { targetId: 'megumi', actionId: 'sincere_deep' }),
        },
        {
          id: 'H', shortCode: 'H', name: '并发隐蔽多线约会 (H)', category: 'human',
          policyFn: (s) => {
            if (s.t === 0) {
              return [
                { targetId: 'megumi', actionId: 'invite' },
                { targetId: 'megumi', actionId: 'secret_date' }, // leaks covert signal into channel toward megumi
              ];
            }
            if (s.t === 1) return { targetId: 'megumi', actionId: 'self_improve' };
            return { targetId: 'megumi', actionId: 'sincere_deep' };
          },
        },
        {
          id: 'R', shortCode: 'R', name: '单轮修炼稳健破冰 (R)', category: 'human',
          policyFn: (s) => (s.t === 0 ? { targetId: 'megumi', actionId: 'self_improve' } : { targetId: 'megumi', actionId: 'sincere_deep' }),
        },
        { id: 'O', shortCode: 'O', name: '信息全知对照 (不参与相图)', category: 'oracle', visibility: 'omniscient', policyFn: oraclePolicy },
      ],
    };
  },
};

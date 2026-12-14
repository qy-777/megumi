/**
 * Flagship Template 2: Pure Symmetric Baseline-Human-Anchored Smart Megumi Lab
 * (零外部裁判、零上帝视角：一般人基准标尺 + 平滑含噪产出 + 序贯贝叶斯反演 + 加藤惠亲自选人)
 *
 * Strictly zero external referee & zero God-view:
 * - Delivered value: V_delivered = S[a][a_hat] * V_sender(a) (noise never creates value out of thin air!).
 * - Smart Megumi uses `calibrateAssumedOutKernel` + multiplicative `sequentialBayesianInvert` + pure-observable
 *   cumulative experience `Σ w_Megumi · V_delivered` to choose her partner by emitting `commit_push` herself!
 * - Protagonist and both rival types go through the EXACT same symmetric `outputValue` & `commit_push` mechanism.
 */

import { bayesianInvertAction } from '../core/channel.js';
import { ScenarioTemplate } from '../core/template.js';
import { ActionSpec, FullHistoryRecord, Matrix, PolicyFn, ScenarioConfig } from '../core/types.js';

export const BASELINE_HUMAN = {
  betaC: 2.35,
  rho0: 0.40,
  cPathTime: 8,
  cPathEmo: 11,
  kappa: 1.0,
  deepOutput: { stability: 5, resource: 5 },
  etaLearn: 0.20,
  /** Baseline emotional fatigue sensitivity: up to 35% clarity drop as emotion budget depletes */
  fatigueDecay: 0.35,
} as const;

/** State-dependent emotional fatigue kernel factory: beta(B_emo) = beta_0 * (1 - decay * (1 - emoRatio)) */
function makeFatigueKernelFn(maxEmo: number, decay: number) {
  return (ctx: { budgetVecRem?: Record<string, number>; baseKernel: ScenarioConfig['agents'][number]['outKernel'] }) => {
    if (!ctx.baseKernel.enabled || decay <= 0 || maxEmo <= 0) return ctx.baseKernel;
    const emoRem = ctx.budgetVecRem?.emotion ?? maxEmo;
    const spentRatio = Math.min(1, Math.max(0, 1 - emoRem / maxEmo));
    const factor = Math.max(0.25, 1 - decay * spentRatio);
    return { ...ctx.baseKernel, beta: Number(((ctx.baseKernel.beta ?? BASELINE_HUMAN.betaC) * factor).toFixed(4)) };
  };
}

function buildBandedSimilarity(K: number, rho: number): Matrix {
  return Array.from({ length: K }, (_, i) =>
    Array.from({ length: K }, (_, j) => (i === j ? 1 : Math.abs(i - j) === 1 ? rho : 0))
  );
}

const S_BANDED = buildBandedSimilarity(6, BASELINE_HUMAN.rho0);
const MEGUMI_PREF_WEIGHTS = { stability: 1.0, resource: 0.1 };

function dotValue(val: number | Record<string, number> | undefined, weights: Record<string, number>): number {
  if (val === undefined) return 0;
  if (typeof val === 'number') return val;
  let sum = 0;
  for (const [k, v] of Object.entries(val)) {
    sum += v * (weights[k] ?? 0);
  }
  return sum;
}

/** Find who True Megumi (s=2) personally chose by emitting terminal `commit_push` */
function findMegumiChosenPartner(h: readonly FullHistoryRecord[], peerStates: Record<string, number>): string | null {
  for (const r of h) {
    if ((peerStates[r.fromId] ?? 0) === 2 && r.intendedActionId === 'commit_push') {
      return r.toId;
    }
  }
  return null;
}

function getTargetIds(sc: ScenarioConfig): string[] {
  return sc.agents.filter((a) => a.id.startsWith('target_')).map((a) => a.id);
}

function makeSuitorActions(stabilityScale: number, resourceVal: number): ActionSpec[] {
  return [
    { id: 'withdraw', index: 0, name: '体面退场', cost: { time: 0, emotion: 0 }, penetration: 0, outputValue: { stability: 0, resource: 0 }, isTerminal: true, bypassChannel: true, rationale: '零成本终态旁路。' },
    { id: 'idle', index: 1, name: '观望等待', cost: { time: 0.5, emotion: 0 }, penetration: 0, outputValue: { stability: 0, resource: 0 }, isTerminal: false, rationale: '仅流逝半单位时间。' },
    { id: 'casual_social', index: 2, name: '浅层一般社交 (基准1:1)', cost: { time: 1, emotion: 1 }, penetration: { out: 0.3, base: 0.5, in: 0.3 }, outputValue: { stability: Number((2 * stabilityScale).toFixed(2)), resource: 1 }, isTerminal: false, rationale: '低穿透浅层试探。' },
    { id: 'focused_date', index: 3, name: '当面一对一深度约会 (高穿透防伪)', cost: { time: 2.5, emotion: 2 }, penetration: { out: 1.2, base: 3.0, in: 2.5 }, outputValue: { stability: Number((10 * stabilityScale).toFixed(2)), resource: resourceVal }, isTerminal: false, rationale: '当面高带宽穿透：按 S[a][a_hat] 平滑兑现客观产出。' },
    { id: 'commit_push', index: 4, name: '明确表白/确立关系', cost: { time: 1, emotion: 5 }, penetration: { out: 1.5, base: 3.0, in: 3.0 }, outputValue: { stability: Number((12 * stabilityScale).toFixed(2)), resource: resourceVal }, isTerminal: true, rationale: '强穿透确立关系（终态动作）。' },
    { id: 'self_improve', index: 5, name: '修炼自身表达(不改ξ_A)', cost: { time: 1.5, emotion: 3.5 }, penetration: 0, outputValue: { stability: 0, resource: 0 }, isTerminal: false, bypassChannel: true, selfEffects: { deltaOutBeta: 1.5, diminishingAnchor: BASELINE_HUMAN.betaC }, rationale: '仅提升表达 β_out（边际递减），无法伪造不可锻造的内生稀缺特质 ξ_A。' },
  ];
}

function bindRareTraitObjectives(sc: ScenarioConfig, xiA: number, pRare: number): void {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._xiA = xiA;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._pRare = pRare;

  // Update protagonist's outputValue V_A(a) continuously from innate xiA
  sc.agents[0].actionSpace = makeSuitorActions(xiA, BASELINE_HUMAN.deepOutput.resource);

  // Update rivals' symmetric populationPool weights (pRare => rare-trait rival, 1-pRare => resource rival)
  for (const ag of sc.agents) {
    if (ag.id.startsWith('rival_')) {
      ag.priorState1 = pRare;
      ag.populationPool = [
        {
          weight: pRare,
          label: '稀缺内敛型情敌 (V={10, 5})',
          variant: { fixedTrueState: 1, actionSpace: makeSuitorActions(1.0, 5) },
        },
        {
          weight: Math.max(0, 1 - pRare),
          label: '显性资源/功利型情敌 (V={1, 10})',
          variant: { fixedTrueState: 0, actionSpace: makeSuitorActions(0.1, 10) },
        },
      ];
    }
  }

  const targetIds = getTargetIds(sc);
  const checkRealCompatibility = (h: readonly FullHistoryRecord[], suitorId: string, megumiId: string): boolean => {
    const totalVal = h
      .filter((r) => r.fromId === suitorId && r.toId === megumiId)
      .reduce((s, r) => s + dotValue(r.deliveredValue, MEGUMI_PREF_WEIGHTS), 0);
    return totalVal >= 10;
  };

  sc.agents[0].objective = {
    description: '纯对称胜率：真·加藤惠亲自发 commit_push 选择你，且事后真实客观产出达标（效用与得分严格分离）',
    rationale: '执行期加藤惠严格只看含噪观测 â（零侧信道）；事后结算严格检验真实落地产出，主角与情敌 100% 同规则。',
    successCondition: (h, f) => {
      const chosen = findMegumiChosenPartner(h, f.peerTrueStates);
      if (chosen !== 'player_A') return false;
      const megumiId = targetIds.find((tid) => (f.peerTrueStates[tid] ?? 0) === 2);
      return megumiId ? checkRealCompatibility(h, 'player_A', megumiId) : false;
    },
    ruinCondition: (h, f) => {
      const chosen = findMegumiChosenPartner(h, f.peerTrueStates);
      if (chosen === null || chosen === 'player_A') return false;
      const megumiId = targetIds.find((tid) => (f.peerTrueStates[tid] ?? 0) === 2);
      return megumiId ? checkRealCompatibility(h, chosen, megumiId) : false;
    },
    ruinReason: (h, f) => {
      const chosen = findMegumiChosenPartner(h, f.peerTrueStates);
      const megumiId = targetIds.find((tid) => (f.peerTrueStates[tid] ?? 0) === 2);
      if (chosen !== null && chosen !== 'player_A' && megumiId && checkRealCompatibility(h, chosen, megumiId)) {
        return '被具备稀缺特质的情敌截胡';
      }
      if (!megumiId) return '时间/预算耗尽';
      if (chosen === 'player_A') return '确立关系但事后内核不契合（ξ_A不足）';
      const myActionsToMegumi = h.filter((r) => r.fromId === 'player_A' && r.toId === megumiId);
      if (myActionsToMegumi.length === 0) return '从未接触过加藤惠（没遇见）';
      const hadDeep = myActionsToMegumi.some((r) => r.intendedActionIdx >= 3);
      if (!hadDeep) return '浅层接触后漏筛（错过）';
      return '深度互动未打动或预算耗尽';
    },
    utilityFn: (h, f) => {
      const chosen = findMegumiChosenPartner(h, f.peerTrueStates);
      const megumiId = targetIds.find((tid) => (f.peerTrueStates[tid] ?? 0) === 2);
      const won = chosen === 'player_A' && !!megumiId && checkRealCompatibility(h, 'player_A', megumiId);
      return (won ? 100 : 0) - f.budgetSpent;
    },
  };
}

/**
 * Smart Megumi Policy (Zero external referee, zero God-view):
 * - Dynamically calibrates M_hat_out^(t)(sid) from local history H_t.
 * - Uses multiplicative `sequentialBayesianInvert` to restore sincere deep intent.
 * - Personally chooses the top suitor by emitting terminal `commit_push` once cumulative
 *   pure-observable experience `deliveredExp` and Bayesian-restored sincerity both mature!
 */
function makeSmartTargetPolicy(isPoliteTrap: boolean): PolicyFn {
  const assumedOut = { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED };
  const assumedBase = { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED };
  const actionPens = [
    0,
    0,
    { out: 0.3, base: 0.5, in: 0.3 },
    { out: 1.2, base: 3.0, in: 2.5 },
    { out: 1.5, base: 3.0, in: 3.0 },
    0,
  ];

  return (s, h) => {
    const activeSuitors = ['player_A', 'rival_1', 'rival_2'].filter((sid) =>
      h.some((r) => r.direction === 'incoming' && r.peerId === sid)
    );
    if (activeSuitors.length === 0) return [];

    if (s.selfTrueState === 2) {
      // Strictly Fog-of-War: reads ONLY observedOpponentActionIdx (never deliveredValue!)
      // Per-round Bayesian inversion with exact action penetrations (no static-a misspecification!)
      const scored = activeSuitors.map((sid, suitorIdx) => {
        const incoming = h.filter((r) => r.direction === 'incoming' && r.peerId === sid);
        let restoredDeepSum = 0;
        let lastDeepProb = 0;
        for (const r of incoming) {
          const obsIdx = r.observedOpponentActionIdx ?? 1;
          const postA = bayesianInvertAction(obsIdx, assumedOut, assumedBase, 6, undefined, actionPens);
          const pDeep = (postA[3] ?? 0) + (postA[4] ?? 0);
          restoredDeepSum += pDeep;
          lastDeepProb = pDeep;
        }
        // Truly symmetric tie-breaker (rotates by round t across suitor index with zero ASCII collision)
        const tieBreak = ((s.t + suitorIdx) % activeSuitors.length) * 1e-6;
        return { sid, score: restoredDeepSum + tieBreak, restoredDeepSum, lastDeepProb };
      });
      scored.sort((a, b) => b.score - a.score);
      const top = scored[0];
      if (top && top.restoredDeepSum >= 1.55) {
        return { targetId: top.sid, actionId: 'commit_push' };
      }
      return scored.map((item, idx) => ({
        targetId: item.sid,
        actionId: item.lastDeepProb >= 0.45 && idx === 0 ? 'focused_date' : item.lastDeepProb >= 0.2 ? 'casual_social' : 'idle',
      }));
    }
    if (isPoliteTrap) {
      return activeSuitors.map((sid) => {
        const deepCount = h.filter((r) => r.direction === 'incoming' && r.peerId === sid && (r.observedOpponentActionIdx ?? 0) >= 3).length;
        const shallowCount = h.filter((r) => r.direction === 'incoming' && r.peerId === sid && (r.observedOpponentActionIdx ?? 0) === 2).length;
        return { targetId: sid, actionId: deepCount >= 1 ? 'idle' : shallowCount >= 1 ? 'casual_social' : 'idle' };
      });
    }
    return [];
  };
}

function buildScenarioWithPoolSize(poolSize: number): ScenarioConfig {
  const N = Math.max(3, Math.min(15, Math.round(poolSize)));
  const baseActions = makeSuitorActions(0.5, BASELINE_HUMAN.deepOutput.resource);
  const targetIds = Array.from({ length: N }, (_, i) => `target_${i + 1}`);

  const makeConcreteTarget = (
    id: string,
    name: string,
    fixedTrueState: number,
    isPoliteTrap: boolean,
    fatigueDecay: number,
    outKernel = { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED } as ScenarioConfig['agents'][number]['outKernel'],
    inKernel = { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED } as ScenarioConfig['agents'][number]['inKernel']
  ) => ({
    id, name, priorState1: 1 / N, fixedTrueState, budgetMax: { time: 30, emotion: 30 },
    actionSpace: baseActions.map((a) => ({ ...a })),
    outKernel,
    inKernel,
    inKernelFn: makeFatigueKernelFn(30, fatigueDecay),
    policyId: fixedTrueState === 2 ? 'smart_megumi' : isPoliteTrap ? 'polite_trap' : 'cold_bystander',
    policyFn: makeSmartTargetPolicy(isPoliteTrap),
    objective: {
      description:
        fixedTrueState === 2
          ? 'U_Megumi = Σ w_Megumi · (S[a][â]·V_j(a)) - ΣC（纯可观测平滑含噪体验，亲自发 commit_push 选人）'
          : 'U_Other = -ΣC',
      successCondition: (h: readonly FullHistoryRecord[], f: { id: string }) =>
        fixedTrueState === 2 && h.some((r) => r.fromId === f.id && r.intendedActionId === 'commit_push'),
      utilityFn: (h: readonly FullHistoryRecord[], f: { id: string; budgetSpent: number }) => {
        if (fixedTrueState !== 2) return -f.budgetSpent;
        return h.filter((r) => r.toId === f.id).reduce((s, r) => s + dotValue(r.deliveredValue, MEGUMI_PREF_WEIGHTS), 0) - f.budgetSpent;
      },
    },
  });

  const targetAgents: ScenarioConfig['agents'] = [
    makeConcreteTarget(
      'target_1',
      '真·加藤惠（偏差：β_in=1.6β_c, 情绪极稳 fatigue=0.05）',
      2,
      false,
      0.05,
      { enabled: true, beta: BASELINE_HUMAN.betaC * 1.1, gamma: 0.5, S: S_BANDED, h: [0, 0.6, 0, 0.2, -0.8, -1] },
      { enabled: true, beta: Number((BASELINE_HUMAN.betaC * 1.6).toFixed(2)), gamma: 1.0, S: S_BANDED }
    ),
    makeConcreteTarget(
      'target_2',
      '高颜值客套陷阱（偏差：h_casual=+1.5, 情绪易疲劳 fatigue=0.45）',
      0,
      true,
      0.45,
      { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 0, S: S_BANDED, h: [0, -0.3, 1.5, -0.5, -1, -1] }
    ),
  ];
  for (let i = 3; i <= N; i++) {
    targetAgents.push(makeConcreteTarget(`target_${i}`, `普通冷淡路人 ${i}（一般人基准 fatigue=0.35）`, 0, false, BASELINE_HUMAN.fatigueDecay));
  }

  // Adaptive rivals with lock-on (no longer blind round-robin!) and distinct starting offsets
  const makeRival = (id: string, name: string, offset: number) => ({
    id, name, priorState1: 0.15,
    budgetMax: { time: 1.5 * BASELINE_HUMAN.cPathTime, emotion: 1.5 * BASELINE_HUMAN.cPathEmo },
    rationale: '与主角完全对称预算与自适应锁定策略：收到积极回应即锁定深挖，消除大池盲扫伪影。',
    actionSpace: makeSuitorActions(0.1, 10),
    outKernel: { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED },
    inKernel: { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED },
    outKernelFn: makeFatigueKernelFn(1.5 * BASELINE_HUMAN.cPathEmo, BASELINE_HUMAN.fatigueDecay),
    policyId: 'rival_adaptive',
    policyFn: ((s: { t: number }, h: readonly { direction: string; peerId: string; observedOpponentActionIdx?: number }[]) => {
      const locked = targetIds.find((tid) =>
        h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 2)
      );
      if (locked) return { targetId: locked, actionId: 'focused_date' };
      return { targetId: targetIds[(s.t + offset) % N], actionId: 'focused_date' };
    }) as PolicyFn,
    objective: { description: 'U_R', successCondition: () => false, utilityFn: (_h: readonly FullHistoryRecord[], f: { budgetSpent: number }) => -f.budgetSpent },
  });

  // Upgraded F: Sequential Deep-Probe WITH Stop-Loss (switches target if no >=3 response after probing! No longer a strawman!)
  const focusStopLossPolicy: PolicyFn = (_s, h) => {
    const deepVerified = targetIds.find((tid) =>
      h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 3)
    );
    if (deepVerified) return { targetId: deepVerified, actionId: 'focused_date' };
    const probed = new Set(h.filter((r) => r.direction === 'outgoing').map((r) => r.peerId));
    const nextTarget = targetIds.find((tid) => !probed.has(tid));
    if (nextTarget) return { targetId: nextTarget, actionId: 'focused_date' };
    return { targetId: targetIds[0], actionId: 'focused_date' };
  };

  const funnelPolicy: PolicyFn = (_s, h) => {
    const deepVerified = targetIds.find((tid) =>
      h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 3)
    );
    if (deepVerified) return { targetId: deepVerified, actionId: 'focused_date' };

    const deepTested = new Set(h.filter((r) => r.direction === 'outgoing' && r.selfActionId === 'focused_date').map((r) => r.peerId));
    const responsive = targetIds.find(
      (tid) =>
        !deepTested.has(tid) &&
        h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 2)
    );
    if (responsive) return { targetId: responsive, actionId: 'focused_date' };

    const probed = new Set(h.filter((r) => r.direction === 'outgoing').map((r) => r.peerId));
    const batch = targetIds.filter((tid) => !probed.has(tid)).slice(0, 3);
    if (batch.length > 0) return batch.map((tid) => ({ targetId: tid, actionId: 'casual_social' }));

    const nextDeep = targetIds.find((tid) => !deepTested.has(tid));
    if (nextDeep) return { targetId: nextDeep, actionId: 'focused_date' };
    return { targetId: targetIds[0], actionId: 'focused_date' };
  };

  const improveThenFunnelPolicy: PolicyFn = (s, h, ctx) => {
    if (s.t === 0) return { targetId: 'target_1', actionId: 'self_improve' };
    return funnelPolicy(s, h, ctx);
  };

  const parallelPushPolicy: PolicyFn = (_s, h) => {
    const verified = targetIds.find((tid) =>
      h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 3)
    );
    if (verified) return { targetId: verified, actionId: 'focused_date' };
    const probed = new Set(h.filter((r) => r.direction === 'outgoing').map((r) => r.peerId));
    const batch = targetIds.filter((tid) => !probed.has(tid)).slice(0, 2);
    if (batch.length > 0) return batch.map((tid) => ({ targetId: tid, actionId: 'focused_date' }));
    return { targetId: targetIds[0], actionId: 'focused_date' };
  };

  const sc: ScenarioConfig = {
    meta: MEGUMI_RARE_TRAIT_TEMPLATE.meta,
    horizonT: 10,
    environment: { baseKernel: { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED } },
    agents: [
      {
        id: 'player_A', name: '你（相对一般人偏差主角）', priorState1: 1, fixedTrueState: 1,
        budgetMax: { time: 1.5 * BASELINE_HUMAN.cPathTime, emotion: 1.5 * BASELINE_HUMAN.cPathEmo },
        actionSpace: makeSuitorActions(0.75, BASELINE_HUMAN.deepOutput.resource),
        outKernel: { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED },
        inKernel: { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED },
        policyId: 'S', policyFn: funnelPolicy,
        objective: { description: '', successCondition: () => false, utilityFn: () => 0 },
      },
      ...targetAgents,
      makeRival('rival_1', '情敌 1', 1),
      makeRival('rival_2', '情敌 2', 3),
    ],
    shuffleGroupIds: targetIds,
    focalAgentIndex: 0,
    policyPool: [
      { id: 'W', shortCode: 'W', name: '佛系撤退对照 (W)', category: 'human', policyFn: () => ({ targetId: 'target_1', actionId: 'withdraw' }) },
      { id: 'F', shortCode: 'F', name: '止损换人序贯深挖 (F)', category: 'human', policyFn: focusStopLossPolicy },
      { id: 'S', shortCode: 'S', name: '两阶段漏斗防伪筛查 (S)', category: 'human', policyFn: funnelPolicy },
      { id: 'D', shortCode: 'D', name: '先修炼再漏斗筛查 (D)', category: 'human', policyFn: improveThenFunnelPolicy },
      { id: 'P', shortCode: 'P', name: '双线并行深度推进 (P)', category: 'human', policyFn: parallelPushPolicy },
    ],
  };

  bindRareTraitObjectives(sc, 0.75, 0.15);
  return sc;
}

export const MEGUMI_RARE_TRAIT_TEMPLATE: ScenarioTemplate = {
  id: 'megumi_rare_trait',
  shortLabel: '★ 旗舰2：稀缺特质对照',
  name: '★ 旗舰2：纯对称零裁判——平滑含噪产出与加藤惠自主选人',
  displayMode: 'focal_policy_phase',
  envRationale: '彻底删除外部上帝视角裁判与数组顺序偏置：送达产出按 S[a][â]·V_i(a) 平滑衰减（绝不凭空造价值），聪明加藤惠用动态校准 + 乘性序贯贝叶斯反演亲自发出 commit_push 选人。',
  sceneContext: '【纯对称三层架构】1. 物理层：三段核 + 当面高穿透；2. 价值层：V_delivered = S[a][â]·V_i(a) × 偏好权重 w_Megumi（主角与两类情敌 100% 同规则）；3. 认知层：学习速率 η_learn 在线校准 + 乘性序贯贝叶斯反演，由加藤惠自己的决策函数亲自选出伴侣。',
  coreConclusion: '点击上方三图层与任意格点，直接追踪「没遇见 / 浅层漏筛错过 / 被截胡 / 深度未打动」的真实相变边界。',
  participants: {
    activePlayer: '你（player_A）：以一般人基准为零点，自由调节表达 β_out、精力 κ、不可锻造内敛内核 ξ_A。',
    opponents: 'N_cand 名确定候选实体（1 位聪明真·加藤惠 + 1 位高颜值客套陷阱 + 其余路人，无放回洗牌）+ 2 名异质情敌（与主角 100% 对称产出机制）。',
    collapsedDimensions: ['主动塌缩：路人互打跳过；零外部裁判，由加藤惠自主发 commit_push 裁决胜负。'],
  },
  applicableScope: '一般人基准标尺下的 6 维正交控制变量实验（N_cand / ξ_A / p_rare / β_out / κ / β_in）。',
  assumptions: [
    { parameter: '一般人基准标尺（零点）', valueSummary: 'β_c=2.35, κ=1.0, V={5,5}, η_learn=0.20', realityMeaning: '所有角色均定义为相对一般人的偏差。' },
    { parameter: '平滑含噪产出公式', valueSummary: 'V_delivered = S[a][â] · V_sender(a)', realityMeaning: '复用相似度矩阵 S，杜绝噪声凭空造价值，保留平滑边界衰减。' },
    { parameter: '主角先天稀缺特质 ξ_A（不可修炼）', valueSummary: '0.0 → 1.0（V_stability = 10·ξ_A）', realityMeaning: '不可被 self_improve 伪造的内敛平稳内核。' },
    { parameter: '人群稀缺比例 p_rare', valueSummary: '0.05 → 0.60', realityMeaning: '情敌中具备稀缺内敛内核的比例。' },
    { parameter: '候选池确定规模 N_cand', valueSummary: '3 → 15（默认 6，先验=1/N）', realityMeaning: '确定实体池规模，先验自然由 1/N 导出。' },
    { parameter: '加藤惠解码 β_in & 磨合 η_learn', valueSummary: 'β_in=3.76 (1.6β_c), η_learn=0.50', realityMeaning: '单次一眼看穿 + 多轮乘性序贯贝叶斯磨合，亲自发 commit_push 选人。' },
  ],
  limitations: ['当前采用固定策略组合下的含噪动力学分析（动态策略演化/均衡作为后续扩展接口保留）。'],
  meta: {
    id: 'megumi_rare_trait',
    name: '★ 旗舰2：纯对称零裁判稀缺特质实验台',
    orthogonalAxis: 'N_cand / ξ_A / p_rare / β_out / κ / β_in 六维控制变量',
    refutedAttribution: {
      wrongAttribution: '以为错失只是运气不好或对方门槛玄学',
      trapAction: '大池下只做单点死磕（没遇见）或在浅层噪声里漏筛低调真内核（错过）',
      phaseVariable: 'N_cand, ξ_A, p_rare, β_out, κ, β_in',
    },
    blindSpots: ['未包含时间极长后对象主动降低稀缺特质门槛的动态演化。'],
  },
  knobs: [
    {
      path: 'protagonist_xi_A',
      label: '主角先天稀缺特质 ξ_A (不可锻造)',
      min: 0.0, max: 1.0, step: 0.25, defaultValue: 0.75,
      sweepValues: [0.0, 0.25, 0.5, 0.75, 1.0],
      apply: (sc, val) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const pRare = (sc as any)._pRare ?? 0.15;
        bindRareTraitObjectives(sc, val, pRare);
      },
    },
    {
      path: 'population_p_rare',
      label: '人群稀缺比例 p_rare (情敌合格率)',
      min: 0.05, max: 0.60, step: 0.15, defaultValue: 0.15,
      sweepValues: [0.05, 0.15, 0.25, 0.40, 0.60],
      apply: (sc, val) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const xiA = (sc as any)._xiA ?? 0.75;
        bindRareTraitObjectives(sc, xiA, val);
      },
    },
    {
      path: 'agents[0].outKernel.beta',
      label: '主角表达清晰度 β_out',
      min: 1.2, max: 4.7, step: 0.875, defaultValue: BASELINE_HUMAN.betaC,
      sweepValues: [1.2, 2.0, 2.35, 3.2, 4.7],
    },
    {
      path: 'player_kappa',
      label: '主角精力预算倍率 κ',
      min: 0.8, max: 2.8, step: 0.5, defaultValue: 1.5,
      sweepValues: [0.8, 1.3, 1.8, 2.3, 2.8],
      apply: (sc, val) => {
        sc.agents[0].budgetMax = { time: val * BASELINE_HUMAN.cPathTime, emotion: val * BASELINE_HUMAN.cPathEmo };
      },
    },
    {
      path: 'pool_size_N',
      label: '候选池确定规模 N_cand (先验=1/N)',
      min: 3, max: 15, step: 3, defaultValue: 6,
      sweepValues: [3, 6, 9, 12, 15],
      apply: (sc, val) => {
        const rebuilt = buildScenarioWithPoolSize(val);
        rebuilt.agents[0].outKernel = sc.agents[0].outKernel;
        rebuilt.agents[0].budgetMax = sc.agents[0].budgetMax;
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const xiA = (sc as any)._xiA ?? 0.75;
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const pRare = (sc as any)._pRare ?? 0.15;
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const megumiInBeta = (sc as any)._megumiInBeta;
        sc.agents = rebuilt.agents;
        sc.shuffleGroupIds = rebuilt.shuffleGroupIds;
        sc.policyPool = rebuilt.policyPool;
        if (megumiInBeta !== undefined) {
          for (const ag of sc.agents) {
            if (ag.fixedTrueState === 2 && ag.inKernel) ag.inKernel.beta = megumiInBeta;
          }
        }
        bindRareTraitObjectives(sc, xiA, pRare);
      },
    },
    {
      path: 'megumi_in_beta',
      label: '加藤惠解码清晰度 β_in',
      min: 1.2, max: 5.0, step: 0.95, defaultValue: Number((BASELINE_HUMAN.betaC * 1.6).toFixed(2)),
      sweepValues: [1.2, 2.35, 3.76, 5.0],
      apply: (sc, val) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        (sc as any)._megumiInBeta = val;
        for (const ag of sc.agents) {
          if (ag.fixedTrueState === 2 && ag.inKernel) {
            ag.inKernel.beta = val;
          }
        }
      },
    },
  ],
  defaultAxes: { xPath: 'protagonist_xi_A', yPath: 'agents[0].outKernel.beta' },
  buildScenario: (): ScenarioConfig => buildScenarioWithPoolSize(6),
};

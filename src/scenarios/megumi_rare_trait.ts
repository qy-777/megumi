/**
 * Flagship Template 2: Baseline-Human-Anchored Rare-Trait & Smart Megumi Lab
 * (基于一般人基准标尺的稀缺特质、高情商反演磨合与等待窗口对照实验台)
 *
 * Strictly constructed from a unified `BASELINE_HUMAN` profile (zero magic numbers):
 * - Every character (Smart Megumi, Polite Trap, Cold Bystander, 2 Rival Types, Protagonist)
 *   is defined explicitly as a deviation from `BASELINE_HUMAN`.
 * - 3-Layer Unified Architecture:
 *   1. Physical Channel Layer: beta_out, beta_base, beta_in + per-layer face-to-face penetration (delta_k, gamma_k)
 *   2. Value Experience Layer: Action outputValue V_i(a_hat) x Receiver preference weights w_j (zero God-view!)
 *   3. Cognitive Adaptation Layer: Dynamic online calibration M_hat_out^(t)(i) at learningRate eta_learn + Bayesian Inversion
 */

import { bayesianInvertAction, calibrateAssumedOutKernel } from '../core/channel.js';
import { ScenarioTemplate } from '../core/template.js';
import { ActionSpec, FullHistoryRecord, Matrix, PolicyFn, ScenarioConfig } from '../core/types.js';

/** Unified Baseline Human Profile (Zero-Point Anchor for all characters) */
export const BASELINE_HUMAN = {
  betaC: 2.35, // K=6 banded S(rho=0.4) exact p_acc = 50% critical clarity
  rho0: 0.40,
  cPathTime: 8,
  cPathEmo: 11,
  kappa: 1.0, // 1.0x single complete path budget
  deepOutput: { stability: 5, resource: 5 }, // Balanced average person
  etaLearn: 0.20, // Moderate prior regularization (prevents small-sample overfitting)
} as const;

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

function deterministicUnitHash(seed1: number, seed2: number, seed3: number): number {
  let x = (seed1 * 374761393 + seed2 * 668265263 + seed3 * 2147483647) | 0;
  x = ((x ^ (x >>> 13)) * 1274126177) | 0;
  x = x ^ (x >>> 16);
  return (x >>> 0) / 4294967296;
}

function findMegumiWinner(
  h: readonly FullHistoryRecord[],
  targetId: string,
  targetTrueState: number,
  protagonistXi: number,
  rivalStates: Record<string, number>,
  budgetSpentKey: number
): string | null {
  if (targetTrueState !== 2) return null;
  for (let idx = 0; idx < h.length; idx++) {
    const r = h[idx];
    if (r.toId === targetId && r.intendedActionId === 'commit_push' && r.observedActionId === 'commit_push') {
      if (r.fromId === 'player_A') {
        if (protagonistXi >= 1) return 'player_A';
        if (protagonistXi <= 0) continue;
        const u = deterministicUnitHash(r.t + 17, idx + 31, budgetSpentKey + h.length * 13);
        if (u < protagonistXi) return 'player_A';
      } else {
        if ((rivalStates[r.fromId] ?? 0) === 1) return r.fromId;
      }
    }
  }
  return null;
}

function getTargetIds(sc: ScenarioConfig): string[] {
  return sc.agents.filter((a) => a.id.startsWith('target_')).map((a) => a.id);
}

function bindRareTraitObjectives(sc: ScenarioConfig, xiA: number, pRare: number): void {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._xiA = xiA;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._pRare = pRare;

  // Protagonist's outputValue V_A(a) = deviation from BASELINE_HUMAN.deepOutput (stability scaled by innate xiA)
  for (const act of sc.agents[0].actionSpace) {
    if (act.id === 'focused_date') act.outputValue = { stability: Number((10 * xiA).toFixed(2)), resource: BASELINE_HUMAN.deepOutput.resource };
    else if (act.id === 'commit_push') act.outputValue = { stability: Number((15 * xiA).toFixed(2)), resource: BASELINE_HUMAN.deepOutput.resource };
    else if (act.id === 'casual_social') act.outputValue = { stability: Number((2 * xiA).toFixed(2)), resource: 1 };
    else act.outputValue = { stability: 0, resource: 0 };
  }

  for (const ag of sc.agents) {
    if (ag.id.startsWith('rival_')) {
      ag.priorState1 = pRare;
      ag.fixedTrueState = undefined;
    }
  }

  const targetIds = getTargetIds(sc);
  const findMyMegumiWin = (h: readonly FullHistoryRecord[], peerStates: Record<string, number>, budgetKey: number) => {
    for (const tid of targetIds) {
      const winner = findMegumiWinner(h, tid, peerStates[tid] ?? 0, xiA, peerStates, budgetKey);
      if (winner === 'player_A') return tid;
    }
    return null;
  };

  sc.agents[0].objective = {
    description: '纯加藤惠胜率：Win = ∃t(s_t=2): 抢先通过聪明加藤惠的防伪筛选与稀缺内核匹配（连续概率 ξ_A）',
    rationale: '严格锁定真·加藤惠（s=2）为唯一目标；主角以一般人基准为锚点，所有属性均为相对一般人的偏差。',
    successCondition: (h, f) => findMyMegumiWin(h, f.peerTrueStates, Math.round(f.budgetSpent * 100)) !== null,
    ruinCondition: (h, f) => {
      const bKey = Math.round(f.budgetSpent * 100);
      if (findMyMegumiWin(h, f.peerTrueStates, bKey) !== null) return false;
      return targetIds.some((tid) => {
        const w = findMegumiWinner(h, tid, f.peerTrueStates[tid] ?? 0, xiA, f.peerTrueStates, bKey);
        return w !== null && w !== 'player_A';
      });
    },
    ruinReason: (h, f) => {
      const bKey = Math.round(f.budgetSpent * 100);
      const preempted = targetIds.some((tid) => {
        const w = findMegumiWinner(h, tid, f.peerTrueStates[tid] ?? 0, xiA, f.peerTrueStates, bKey);
        return w !== null && w !== 'player_A';
      });
      if (preempted) return '被具备稀缺特质的情敌截胡';
      const pushedMegumi = h.some(
        (r) =>
          r.fromId === 'player_A' &&
          r.intendedActionId === 'commit_push' &&
          (f.peerTrueStates[r.toId] ?? 0) === 2
      );
      if (pushedMegumi) return '已触达但未通过特质/噪声筛选';
      return '误投客套陷阱或时间/预算耗尽';
    },
    utilityFn: (h, f) => {
      const wonId = findMyMegumiWin(h, f.peerTrueStates, Math.round(f.budgetSpent * 100));
      if (!wonId) return -f.budgetSpent;
      return 100 - f.budgetSpent;
    },
  };
}

/**
 * Smart Megumi Policy (Deviation from BASELINE_HUMAN: etaLearn = 2.5x baseline = 0.50, beta_in = 1.6x baseline):
 * - Dynamically calibrates M_hat_out^(t)(sid) from local history H_t (zero God-view!).
 * - Runs Bayesian Inversion P(a | a_hat) to restore sincere deep intent even from clumsy-but-sincere suitors.
 * - Polite Trap (deviation: warm shallow h_casual=+1.5, low deep output) drops to idle on focused_date!
 */
function makeSmartTargetPolicy(isPoliteTrap: boolean, etaLearn: number): PolicyFn {
  const priorOut = { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED };
  const assumedBase = { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED };

  return (s, h) => {
    const suitors = ['player_A', 'rival_1', 'rival_2'];
    if (s.selfTrueState === 2) {
      const scored = suitors.map((sid) => {
        const incoming = h.filter((r) => r.direction === 'incoming' && r.peerId === sid);
        const obsSeq = incoming.map((r) => r.observedOpponentActionIdx ?? 1);
        const dynOut = calibrateAssumedOutKernel(obsSeq, priorOut, 6, etaLearn);
        let restoredDeepProb = 0;
        let deliveredExp = 0;
        for (const r of incoming) {
          const obsIdx = r.observedOpponentActionIdx ?? 1;
          const postA = bayesianInvertAction(obsIdx, dynOut, assumedBase, 6);
          restoredDeepProb += (postA[3] ?? 0) + (postA[4] ?? 0);
          deliveredExp += dotValue(r.deliveredValue, MEGUMI_PREF_WEIGHTS);
        }
        return { sid, score: restoredDeepProb * 10 + deliveredExp, restoredDeepProb };
      });
      scored.sort((a, b) => b.score - a.score);
      return scored.map((item, idx) => ({
        targetId: item.sid,
        actionId: item.restoredDeepProb >= 0.45 && idx === 0 ? 'focused_date' : item.restoredDeepProb >= 0.2 ? 'casual_social' : 'idle',
      }));
    }
    if (isPoliteTrap) {
      return suitors.map((sid) => {
        const deepCount = h.filter((r) => r.direction === 'incoming' && r.peerId === sid && (r.observedOpponentActionIdx ?? 0) >= 3).length;
        const shallowCount = h.filter((r) => r.direction === 'incoming' && r.peerId === sid && (r.observedOpponentActionIdx ?? 0) === 2).length;
        return { targetId: sid, actionId: deepCount >= 1 ? 'idle' : shallowCount >= 1 ? 'casual_social' : 'idle' };
      });
    }
    return suitors.map((sid) => ({ targetId: sid, actionId: 'idle' }));
  };
}

function buildScenarioWithPoolSize(poolSize: number): ScenarioConfig {
  const N = Math.max(3, Math.min(15, Math.round(poolSize)));
  const actions: ActionSpec[] = [
    { id: 'withdraw', index: 0, name: '体面退场', cost: { time: 0, emotion: 0 }, penetration: 0, outputValue: { stability: 0, resource: 0 }, isTerminal: true, bypassChannel: true, rationale: '零成本终态旁路。' },
    { id: 'idle', index: 1, name: '观望等待', cost: { time: 0.5, emotion: 0 }, penetration: 0, outputValue: { stability: 0, resource: 0 }, isTerminal: false, rationale: '仅流逝半单位时间。' },
    { id: 'casual_social', index: 2, name: '浅层一般社交 (基准1:1)', cost: { time: 1, emotion: 1 }, penetration: { out: 0.3, base: 0.5, in: 0.3 }, outputValue: { stability: 1, resource: 1 }, isTerminal: false, rationale: '低穿透浅层试探：可快速排除完全冷淡路人，但区分不了真·加藤惠与客套陷阱。' },
    { id: 'focused_date', index: 3, name: '当面一对一深度约会 (高穿透防伪)', cost: { time: 2.5, emotion: 2 }, penetration: { out: 1.2, base: 3.0, in: 2.5 }, outputValue: { ...BASELINE_HUMAN.deepOutput }, isTerminal: false, rationale: '当面高带宽穿透：击穿环境底噪，真·加藤惠稳定回馈，客套陷阱露馅退回 idle。' },
    { id: 'commit_push', index: 4, name: '明确表白推进', cost: { time: 1, emotion: 5 }, penetration: { out: 1.5, base: 3.0, in: 3.0 }, outputValue: { ...BASELINE_HUMAN.deepOutput }, isTerminal: true, rationale: '强穿透确立关系。' },
    { id: 'self_improve', index: 5, name: '修炼自身表达(不改ξ_A)', cost: { time: 1.5, emotion: 3.5 }, penetration: 0, outputValue: { stability: 0, resource: 0 }, isTerminal: false, bypassChannel: true, selfEffects: { deltaOutBeta: 1.5, diminishingAnchor: BASELINE_HUMAN.betaC }, rationale: '仅提升表达 β_out（边际递减），无法伪造不可锻造的内生稀缺特质 ξ_A。' },
  ];

  const targetIds = Array.from({ length: N }, (_, i) => `target_${i + 1}`);
  const makeConcreteTarget = (
    id: string,
    name: string,
    fixedTrueState: number,
    isPoliteTrap: boolean,
    etaLearn: number,
    outKernel = { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED } as ScenarioConfig['agents'][number]['outKernel'],
    inKernel = { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED } as ScenarioConfig['agents'][number]['inKernel']
  ) => ({
    id, name, priorState1: 1 / N, fixedTrueState, budgetMax: { time: 30, emotion: 30 },
    actionSpace: actions.map((a) => ({ ...a })),
    outKernel,
    inKernel,
    policyId: fixedTrueState === 2 ? 'smart_megumi' : isPoliteTrap ? 'polite_trap' : 'cold_bystander',
    policyFn: makeSmartTargetPolicy(isPoliteTrap, etaLearn),
    objective: {
      description:
        fixedTrueState === 2
          ? 'U_Megumi = Σ w_Megumi · V_j(â) - ΣC（纯可观测体验：w_Megumi = {stability: 1.0, resource: 0.1}）'
          : 'U_Other = -ΣC',
      successCondition: (h: readonly FullHistoryRecord[], f: { id: string }) => {
        if (fixedTrueState !== 2) return false;
        return h.filter((r) => r.toId === f.id).reduce((s, r) => s + dotValue(r.deliveredValue, MEGUMI_PREF_WEIGHTS), 0) >= 15;
      },
      utilityFn: (h: readonly FullHistoryRecord[], f: { id: string; budgetSpent: number }) => {
        if (fixedTrueState !== 2) return -f.budgetSpent;
        return h.filter((r) => r.toId === f.id).reduce((s, r) => s + dotValue(r.deliveredValue, MEGUMI_PREF_WEIGHTS), 0) - f.budgetSpent;
      },
    },
  });

  const targetAgents: ScenarioConfig['agents'] = [
    makeConcreteTarget(
      'target_1',
      '真·加藤惠（偏差：β_in=1.6β_c, η_learn=0.50）',
      2,
      false,
      0.50,
      { enabled: true, beta: BASELINE_HUMAN.betaC * 1.1, gamma: 0.5, S: S_BANDED, h: [0, 0.6, 0, 0.2, -0.8, -1] },
      { enabled: true, beta: Number((BASELINE_HUMAN.betaC * 1.6).toFixed(2)), gamma: 1.0, S: S_BANDED }
    ),
    makeConcreteTarget(
      'target_2',
      '高颜值客套陷阱（偏差：h_casual=+1.5, 深度退缩）',
      0,
      true,
      BASELINE_HUMAN.etaLearn,
      { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 0, S: S_BANDED, h: [0, -0.3, 1.5, -0.5, -1, -1] }
    ),
  ];
  for (let i = 3; i <= N; i++) {
    targetAgents.push(
      makeConcreteTarget(`target_${i}`, `普通冷淡路人 ${i}（一般人基准）`, 0, false, BASELINE_HUMAN.etaLearn)
    );
  }

  const makeRival = (id: string, name: string) => ({
    id, name, priorState1: 0.15,
    budgetMax: { time: 1.2 * BASELINE_HUMAN.cPathTime, emotion: 1.5 * BASELINE_HUMAN.cPathEmo },
    rationale: '两类异质情敌：p_rare 比例为稀缺内敛型（V={10,5}），1-p_rare 为显性功利型（V={1,10}）。',
    actionSpace: actions.map((a) => ({ ...a })),
    outKernel: { enabled: true, beta: BASELINE_HUMAN.betaC * 1.1, gamma: 1.0, S: S_BANDED },
    inKernel: { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED },
    policyId: 'rival',
    policyFn: ((s: { t: number }) => ({ targetId: targetIds[s.t % N], actionId: s.t >= 2 ? 'commit_push' : 'casual_social' })) as PolicyFn,
    objective: { description: 'U_R', successCondition: () => false, utilityFn: (_h: readonly FullHistoryRecord[], f: { budgetSpent: number }) => -f.budgetSpent },
  });

  // 4 New Theory-Aligned Policies (No longer fighting with outdated strategies!)
  const focusPolicy: PolicyFn = (s, h) => {
    const deepPos = h.filter((r) => r.direction === 'incoming' && r.peerId === 'target_1' && (r.observedOpponentActionIdx ?? 0) >= 3).length;
    if (deepPos >= 1 || s.t >= 3) return { targetId: 'target_1', actionId: 'commit_push' };
    return { targetId: 'target_1', actionId: 'focused_date' };
  };

  // Two-Stage Funnel Screening (S): Stage 1 cheap casual_social scan (up to 3/turn) -> Stage 2 focused_date anti-forgery verification!
  const funnelPolicy: PolicyFn = (_s, h) => {
    const verified = targetIds.find((tid) =>
      h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 3)
    );
    if (verified) return { targetId: verified, actionId: 'commit_push' };

    // Stage 2: anyone who responded >= casual_social (idx >= 2) and hasn't been deep-tested yet -> focused_date!
    const deepTested = new Set(h.filter((r) => r.direction === 'outgoing' && r.selfActionId === 'focused_date').map((r) => r.peerId));
    const responsive = targetIds.find(
      (tid) =>
        !deepTested.has(tid) &&
        h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 2)
    );
    if (responsive) return { targetId: responsive, actionId: 'focused_date' };

    // Stage 1: cheap parallel casual_social sweep over unprobed candidates (up to 3 at a time!)
    const probed = new Set(h.filter((r) => r.direction === 'outgoing').map((r) => r.peerId));
    const batch = targetIds.filter((tid) => !probed.has(tid)).slice(0, 3);
    if (batch.length > 0) return batch.map((tid) => ({ targetId: tid, actionId: 'casual_social' }));

    // Fallback: deep-test remaining untested
    const nextDeep = targetIds.find((tid) => !deepTested.has(tid));
    if (nextDeep) return { targetId: nextDeep, actionId: 'focused_date' };
    return { targetId: targetIds[0], actionId: 'commit_push' };
  };

  const improveThenFunnelPolicy: PolicyFn = (s, h, ctx) => {
    if (s.t === 0) return { targetId: 'target_1', actionId: 'self_improve' };
    return funnelPolicy(s, h, ctx);
  };

  const parallelPushPolicy: PolicyFn = (_s, h) => {
    const verified = targetIds.find((tid) =>
      h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 3)
    );
    if (verified) return { targetId: verified, actionId: 'commit_push' };
    const probed = new Set(h.filter((r) => r.direction === 'outgoing').map((r) => r.peerId));
    const batch = targetIds.filter((tid) => !probed.has(tid)).slice(0, 2);
    if (batch.length > 0) return batch.map((tid) => ({ targetId: tid, actionId: 'focused_date' }));
    return { targetId: targetIds[0], actionId: 'commit_push' };
  };

  const sc: ScenarioConfig = {
    meta: MEGUMI_RARE_TRAIT_TEMPLATE.meta,
    horizonT: 10,
    environment: { baseKernel: { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED } },
    agents: [
      {
        id: 'player_A', name: '你（相对一般人偏差主角）', priorState1: 1, fixedTrueState: 1,
        budgetMax: { time: 1.5 * BASELINE_HUMAN.cPathTime, emotion: 1.5 * BASELINE_HUMAN.cPathEmo },
        actionSpace: actions.map((a) => ({ ...a })),
        outKernel: { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED },
        inKernel: { enabled: true, beta: BASELINE_HUMAN.betaC, gamma: 1.0, S: S_BANDED },
        policyId: 'S', policyFn: funnelPolicy,
        objective: { description: '', successCondition: () => false, utilityFn: () => 0 },
      },
      ...targetAgents,
      makeRival('rival_1', '情敌 1'),
      makeRival('rival_2', '情敌 2'),
    ],
    shuffleGroupIds: targetIds,
    focalAgentIndex: 0,
    policyPool: [
      { id: 'W', shortCode: 'W', name: '佛系撤退对照 (W)', category: 'human', policyFn: () => ({ targetId: 'target_1', actionId: 'withdraw' }) },
      { id: 'F', shortCode: 'F', name: '单点深挖策略 (F)', category: 'human', policyFn: focusPolicy },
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
  name: '★ 旗舰2：一般人基准标尺下的稀缺特质、高情商反演与等待窗口',
  displayMode: 'focal_policy_phase',
  envRationale: '先锚定统一一般人基准（β_c=2.35, κ=1.0, V_base={5,5}, η_learn=0.20），所有角色严格写成相对一般人的偏差；采用确定实体洗牌池（先验=1/N_cand）+ 主动塌缩 + 两阶段漏斗防伪策略池。',
  sceneContext: '【三层统一架构】1. 物理传递层：β_out·β_base·β_in + 当面高穿透（focused_date）；2. 价值体验层：落地产出 V_i(â) × 偏好权重 w_Megumi = {平稳确定性: 1.0, 显性资源: 0.1}（零上帝视角）；3. 认知磨合层：学习速率 η_learn 在线校准 M_hat_out^(t)(i) + 贝叶斯反演还原。',
  coreConclusion: '请切换上方「最优策略图 / 纯胜率热力图 / 被截胡率热力图」三图层，对比新策略池（F 单点 / S 两阶段漏斗 / D 修炼漏斗 / P 双线并行）在各控制变量下的真实表现。',
  participants: {
    activePlayer: '你（player_A）：以一般人基准为零点，可自由调节表达 β_out、精力 κ、不可锻造内敛内核 ξ_A。',
    opponents: 'N_cand 名确定候选实体（1 位聪明真·加藤惠 + 1 位高颜值客套陷阱 + 其余一般人路人，无放回匿名洗牌）+ 2 名异质情敌（p_rare 比例为稀缺内敛型，1-p_rare 为显性功利型）。',
    collapsedDimensions: ['主动塌缩：路人之间无利害关系的交互跳过不计算；单次洞察力合并由 β_in + 贝叶斯反演承担。'],
  },
  applicableScope: '一般人基准标尺下的 6 维正交控制变量实验（N_cand / ξ_A / p_rare / β_out / κ / β_in）。',
  assumptions: [
    { parameter: '一般人基准标尺（零点）', valueSummary: 'β_c=2.35, κ=1.0, V={5,5}, η_learn=0.20', realityMeaning: '所有角色均定义为相对一般人的偏差，消除任意拍脑袋魔法数字。' },
    { parameter: '主角先天稀缺特质 ξ_A（不可修炼）', valueSummary: '0.0 → 1.0（V_stability = 10·ξ_A）', realityMeaning: '不可被 self_improve 伪造的内敛平稳内核。' },
    { parameter: '人群稀缺比例 p_rare', valueSummary: '0.05 → 0.60', realityMeaning: '情敌中真正具备稀缺内敛内核的比例。' },
    { parameter: '候选池确定规模 N_cand', valueSummary: '3 → 15（默认 6，先验=1/N）', realityMeaning: '确定实体池规模，先验自然由 1/N 导出。' },
    { parameter: '主角表达清晰度 β_out / 精力 κ', valueSummary: 'β_out: 1.2→4.7 ｜ κ: 0.8→2.8', realityMeaning: '主角相对一般人的表达与精力偏差。' },
    { parameter: '加藤惠解码清晰度 β_in', valueSummary: '1.2 → 5.0（默认 1.6β_c = 3.76）', realityMeaning: '单次一眼看穿能力（叠加 η_learn=0.50 多轮磨合）。' },
  ],
  limitations: ['当前采用固定策略组合下的含噪动力学分析（动态策略演化/均衡作为后续扩展接口保留）。'],
  meta: {
    id: 'megumi_rare_trait',
    name: '★ 旗舰2：一般人基准下的稀缺特质与等待窗口',
    orthogonalAxis: 'N_cand / ξ_A / p_rare / β_out / κ / β_in 六维控制变量',
    refutedAttribution: {
      wrongAttribution: '未经基准标尺与防伪漏斗设计便直接归因于运气或单维特质',
      trapAction: '大候选池下只做单点死磕，或在浅层客套阶段被假阳性误导',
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
        sc.agents = rebuilt.agents;
        sc.shuffleGroupIds = rebuilt.shuffleGroupIds;
        sc.policyPool = rebuilt.policyPool;
        bindRareTraitObjectives(sc, xiA, pRare);
      },
    },
    {
      path: 'megumi_in_beta',
      label: '加藤惠解码清晰度 β_in',
      min: 1.2, max: 5.0, step: 0.95, defaultValue: Number((BASELINE_HUMAN.betaC * 1.6).toFixed(2)),
      sweepValues: [1.2, 2.35, 3.76, 5.0],
      apply: (sc, val) => {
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

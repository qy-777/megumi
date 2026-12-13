/**
 * Flagship Template 2: Controlled-Variable Rare-Trait & Smart Megumi Lab
 * (稀缺内生特质、聪明加藤惠的防伪筛选与等待窗口对照实验台)
 *
 * Key upgrades:
 * 1. Smart Megumi Policy (Anti-Counterfeiting):
 *    - Under shallow casual_social: Megumi stays understated (casual_social / idle), while polite traps look warm.
 *    - Under high-cost focused_date: Megumi decodes clearly and consistently reciprocates focused_date (anti-forgery!),
 *      whereas polite traps refuse to pay high cost and drop back to idle (exposed!).
 * 2. Scalable Concrete Entity Pool (N_cand = 3..15) with Active Collapse:
 *    - Exactly 1 concrete True Megumi (s=2) exists in the N_cand pool (prior = 1/N_cand, naturally rare!).
 *    - Non-essential background bystander interactions are actively collapsed (zero O(N^2) blowup).
 * 3. Pure Megumi Win Condition & Continuous Rare-Trait Response xi_A in [0, 1].
 */

import { bayesianInvertAction, calibrateAssumedOutKernel } from '../core/channel.js';
import { ScenarioTemplate } from '../core/template.js';
import { ActionSpec, FullHistoryRecord, Matrix, PolicyFn, ScenarioConfig } from '../core/types.js';

const BETA_C = 2.35;
const RHO_0 = 0.40;
const C_PATH_TIME = 8;
const C_PATH_EMO = 11;

function buildBandedSimilarity(K: number, rho: number): Matrix {
  return Array.from({ length: K }, (_, i) =>
    Array.from({ length: K }, (_, j) => (i === j ? 1 : Math.abs(i - j) === 1 ? rho : 0))
  );
}

const S_BANDED = buildBandedSimilarity(6, RHO_0);

function countPositiveReciprocation(h: readonly FullHistoryRecord[], agentId: string, targetId: string): number {
  let count = 0;
  for (const r of h) {
    if (r.fromId === targetId && r.toId === agentId && r.intendedActionIdx >= 3) count += 1;
  }
  return count;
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

function dotValue(val: number | Record<string, number> | undefined, weights: Record<string, number>): number {
  if (val === undefined) return 0;
  if (typeof val === 'number') return val;
  let sum = 0;
  for (const [k, v] of Object.entries(val)) {
    sum += v * (weights[k] ?? 0);
  }
  return sum;
}

const MEGUMI_PREF_WEIGHTS = { stability: 1.0, resource: 0.1 };

function bindRareTraitObjectives(sc: ScenarioConfig, xiA: number, pRare: number): void {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._xiA = xiA;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._pRare = pRare;

  // Update player_A's actionSpace outputValue (V_i(a)) continuously from innate rare trait xiA
  for (const act of sc.agents[0].actionSpace) {
    if (act.id === 'focused_date') act.outputValue = { stability: Number((10 * xiA).toFixed(2)), resource: 3 };
    else if (act.id === 'commit_push') act.outputValue = { stability: Number((15 * xiA).toFixed(2)), resource: 4 };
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
    description: '纯加藤惠胜率：Win = ∃t(s_t=2): 抢先通过聪明加藤惠的深度防伪筛选与稀缺特质匹配（连续概率 ξ_A）',
    rationale: '严格锁定真·加藤惠（s=2）为唯一目标；低成本试探难辨真伪，唯有高成本深度互动（focused_date）能验出真·加藤惠与客套陷阱的本质差异。',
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
      const recip = countPositiveReciprocation(h, f.id, wonId);
      return 100 + 15 * recip - f.budgetSpent;
    },
  };
}

/**
 * Smart Megumi & Anti-Counterfeiting Target Policy:
 * - True Megumi (s=2): understated on shallow casual_social, but when she observes a high-cost focused_date (idx >= 3),
 *   she reliably reciprocates focused_date to the suitor with the strongest sincere signal (true anti-forgery!).
 * - Polite Trap (s=0, polite): warm on shallow casual_social, but refuses to pay high cost on focused_date -> drops to idle!
 * - Cold Bystander (s=0): always idle.
 */
function makeSmartTargetPolicy(isPoliteTrap: boolean): PolicyFn {
  // Megumi's initial population prior M_hat_out^(0) and static environment cognitive model M_hat_base
  const megumiPriorOut = { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED };
  const megumiAssumedBase = { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED };

  return (s, h) => {
    const suitors = ['player_A', 'rival_1', 'rival_2'];
    if (s.selfTrueState === 2) {
      // Smart Megumi: dynamically calibrates M_hat_out^(t)(sid) from local history H_t, then runs Bayesian Inversion!
      const scored = suitors.map((sid) => {
        const incoming = h.filter((r) => r.direction === 'incoming' && r.peerId === sid);
        const obsSeq = incoming.map((r) => r.observedOpponentActionIdx ?? 1);
        const dynamicOutKernel = calibrateAssumedOutKernel(obsSeq, megumiPriorOut, 6, 0.4);
        let restoredDeepProb = 0;
        let deliveredExp = 0;
        for (const r of incoming) {
          const obsIdx = r.observedOpponentActionIdx ?? 1;
          const postA = bayesianInvertAction(obsIdx, dynamicOutKernel, megumiAssumedBase, 6);
          restoredDeepProb += (postA[3] ?? 0) + (postA[4] ?? 0);
          deliveredExp += dotValue(r.deliveredValue, MEGUMI_PREF_WEIGHTS);
        }
        return { sid, score: restoredDeepProb * 10 + deliveredExp, restoredDeepProb };
      });
      scored.sort((a, b) => b.score - a.score);
      return scored.map((item, idx) => ({
        targetId: item.sid,
        // High-EQ restoration: reciprocates focused_date once Bayesian-restored sincere intent crosses threshold
        actionId: item.restoredDeepProb >= 0.45 && idx === 0 ? 'focused_date' : item.restoredDeepProb >= 0.2 ? 'casual_social' : 'idle',
      }));
    }
    if (isPoliteTrap) {
      // Polite Trap: warm on shallow casual_social, EXPOSED (drops to idle) when pushed to high-cost focused_date!
      return suitors.map((sid) => {
        const deepCount = h.filter(
          (r) => r.direction === 'incoming' && r.peerId === sid && (r.observedOpponentActionIdx ?? 0) >= 3
        ).length;
        const shallowCount = h.filter(
          (r) => r.direction === 'incoming' && r.peerId === sid && (r.observedOpponentActionIdx ?? 0) === 2
        ).length;
        return {
          targetId: sid,
          actionId: deepCount >= 1 ? 'idle' : shallowCount >= 1 ? 'casual_social' : 'idle',
        };
      });
    }
    return suitors.map((sid) => ({ targetId: sid, actionId: 'idle' }));
  };
}

function buildScenarioWithPoolSize(poolSize: number): ScenarioConfig {
  const N = Math.max(3, Math.min(15, Math.round(poolSize)));
  const actions: ActionSpec[] = [
    { id: 'withdraw', index: 0, name: '体面退场', cost: { time: 0, emotion: 0 }, penetration: 0, isTerminal: true, bypassChannel: true, rationale: '零成本终态旁路。' },
    { id: 'idle', index: 1, name: '观望等待', cost: { time: 0.5, emotion: 0 }, penetration: 0, isTerminal: false, rationale: '仅流逝半单位时间。' },
    { id: 'casual_social', index: 2, name: '一般社交 (基准1:1)', cost: { time: 1, emotion: 1 }, penetration: { out: 0.3, base: 0.5, in: 0.3 }, isTerminal: false, rationale: '浅层试探：客套陷阱在此阶段假阳性高，真假难辨。' },
    { id: 'focused_date', index: 3, name: '一对一真诚约会 (防伪验真)', cost: { time: 2.5, emotion: 2 }, penetration: { out: 0.8, base: 1.5, in: 1.2 }, isTerminal: false, rationale: '深度防伪动作：真·加藤惠会稳定回馈 focused_date，客套陷阱会因不愿付高成本而退回 idle 露馅。' },
    { id: 'commit_push', index: 4, name: '明确表白推进', cost: { time: 1, emotion: 5 }, penetration: { out: 1.5, base: 3.0, in: 3.0 }, isTerminal: true, rationale: '强穿透确立关系。' },
    { id: 'self_improve', index: 5, name: '修炼自身表达(不改ξ_A)', cost: { time: 1.5, emotion: 3.5 }, penetration: 0, isTerminal: false, bypassChannel: true, selfEffects: { deltaOutBeta: 1.5, diminishingAnchor: BETA_C }, rationale: '仅能提升表达 β_out（边际递减），无法伪造不可锻造的内生特质 ξ_A。' },
  ];

  const targetIds = Array.from({ length: N }, (_, i) => `target_${i + 1}`);
  const makeConcreteTarget = (
    id: string,
    name: string,
    fixedTrueState: number,
    isPoliteTrap: boolean,
    outKernel = { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED } as ScenarioConfig['agents'][number]['outKernel'],
    inKernel = { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED } as ScenarioConfig['agents'][number]['inKernel']
  ) => ({
    id, name, priorState1: 1 / N, fixedTrueState, budgetMax: { time: 30, emotion: 30 },
    actionSpace: actions.map((a) => ({ ...a })),
    outKernel,
    inKernel,
    policyId: fixedTrueState === 2 ? 'smart_megumi' : isPoliteTrap ? 'polite_trap' : 'cold_bystander',
    policyFn: makeSmartTargetPolicy(isPoliteTrap),
    objective: {
      description:
        fixedTrueState === 2
          ? 'U_Megumi = Σ w_Megumi · V_j(â) - ΣC（纯可观测含噪产出体验：w_Megumi = {平稳确定性: 1.0, 显性资源: 0.1}，零上帝视角）'
          : 'U_Other = Σ w_Other · V_j(â) - ΣC（普通/客套对象不愿为高成本深度互动付费）',
      rationale:
        fixedTrueState === 2
          ? '彻底剥离不可观测的 ξ_partner：加藤惠只根据经过三段噪声信道后的落地产出 V_j(â) 与自身偏好权重 w_Megumi 结算效用。'
          : '客套陷阱与路人缺乏长期深度互馈激励，面对高成本 focused_date 时选择退回 idle。',
      successCondition: (h, f) => {
        if (fixedTrueState !== 2) return false;
        const totalExp = h
          .filter((r) => r.toId === f.id)
          .reduce((s, r) => s + dotValue(r.deliveredValue, MEGUMI_PREF_WEIGHTS), 0);
        return totalExp >= 15;
      },
      utilityFn: (h: readonly FullHistoryRecord[], f: { id: string; budgetSpent: number }) => {
        if (fixedTrueState !== 2) return -f.budgetSpent;
        const totalExp = h
          .filter((r) => r.toId === f.id)
          .reduce((s, r) => s + dotValue(r.deliveredValue, MEGUMI_PREF_WEIGHTS), 0);
        return totalExp - f.budgetSpent;
      },
    },
  });

  const targetAgents: ScenarioConfig['agents'] = [
    makeConcreteTarget(
      'target_1',
      '候选人 1（确定实体洗牌池：聪明真·加藤惠）',
      2,
      false,
      { enabled: true, beta: BETA_C * 1.1, gamma: 0.5, S: S_BANDED, h: [0, 0.6, 0, 0.2, -0.8, -1] },
      { enabled: true, beta: Number((BETA_C * 1.6).toFixed(2)), gamma: 1.0, S: S_BANDED }
    ),
    makeConcreteTarget(
      'target_2',
      '候选人 2（确定实体洗牌池：高颜值客套陷阱）',
      0,
      true,
      { enabled: true, beta: BETA_C, gamma: 0, S: S_BANDED, h: [0, -0.3, 1.5, -0.5, -1, -1] }
    ),
  ];
  for (let i = 3; i <= N; i++) {
    targetAgents.push(
      makeConcreteTarget(`target_${i}`, `候选人 ${i}（确定实体洗牌池：普通冷淡对象）`, 0, false)
    );
  }

  // Active Collapse: rivals focus their limited budget on candidate slots (zero bystander-to-bystander O(N^2) overhead)
  const makeRival = (id: string, name: string) => ({
    id, name, priorState1: 0.15, budgetMax: { time: 1.2 * C_PATH_TIME, emotion: 1.5 * C_PATH_EMO },
    rationale: '情敌按人群稀缺比例 p_rare 抽样是否具备不可锻造特质；与主角/加藤惠无利害关系的路人互打已主动塌缩跳过。',
    actionSpace: actions.map((a) => ({ ...a })),
    outKernel: { enabled: true, beta: BETA_C * 1.1, gamma: 1.0, S: S_BANDED },
    inKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
    policyId: 'rival',
    policyFn: ((s: { t: number }) => ({ targetId: targetIds[s.t % N], actionId: s.t >= 2 ? 'commit_push' : 'casual_social' })) as PolicyFn,
    objective: { description: 'U_R', successCondition: () => false, utilityFn: (_h: readonly FullHistoryRecord[], f: { budgetSpent: number }) => -f.budgetSpent },
  });

  const focusPolicy: PolicyFn = (s, h) => {
    const deepPos = h.filter((r) => r.direction === 'incoming' && r.peerId === 'target_1' && (r.observedOpponentActionIdx ?? 0) >= 3).length;
    if (deepPos >= 1 || s.t >= 3) return { targetId: 'target_1', actionId: 'commit_push' };
    return { targetId: 'target_1', actionId: 'focused_date' };
  };

  // Multi-probe with active window (up to 3 at a time) + anti-forgery verification via focused_date!
  const multiVerifyPolicy: PolicyFn = (s, h) => {
    const probed = new Set(h.filter((r) => r.direction === 'outgoing').map((r) => r.peerId));
    // Check if anyone already reciprocated focused_date (anti-forgery verified!)
    const verified = targetIds.find((tid) =>
      h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 3)
    );
    if (verified) return { targetId: verified, actionId: 'commit_push' };
    // Otherwise pick next unprobed candidate and test with anti-forgery focused_date
    const nextUnprobed = targetIds.find((tid) => !probed.has(tid));
    if (nextUnprobed) return { targetId: nextUnprobed, actionId: 'focused_date' };
    return { targetId: targetIds[0], actionId: 'commit_push' };
  };

  const parallelVerifyPolicy: PolicyFn = (_s, h) => {
    const probed = new Set(h.filter((r) => r.direction === 'outgoing').map((r) => r.peerId));
    const verified = targetIds.find((tid) =>
      h.some((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 3)
    );
    if (verified) return { targetId: verified, actionId: 'commit_push' };
    // Parallel anti-forgery screening: probe up to 2 unprobed candidates simultaneously per turn!
    const batch = targetIds.filter((tid) => !probed.has(tid)).slice(0, 2);
    if (batch.length > 0) return batch.map((tid) => ({ targetId: tid, actionId: 'focused_date' }));
    return { targetId: targetIds[0], actionId: 'commit_push' };
  };

  const improveThenVerifyPolicy: PolicyFn = (s, h) => {
    if (s.t === 0) return { targetId: 'target_1', actionId: 'self_improve' };
    return multiVerifyPolicy(s, h, { horizonT: 10, actionSpace: actions, peerIds: targetIds });
  };

  const sc: ScenarioConfig = {
    meta: MEGUMI_RARE_TRAIT_TEMPLATE.meta,
    horizonT: 10,
    environment: { baseKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED } },
    agents: [
      {
        id: 'player_A', name: '你（稀缺特质主角）', priorState1: 1, fixedTrueState: 1,
        budgetMax: { time: 1.5 * C_PATH_TIME, emotion: 1.5 * C_PATH_EMO },
        actionSpace: actions.map((a) => ({ ...a })),
        outKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
        inKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
        policyId: 'M', policyFn: multiVerifyPolicy,
        objective: { description: '', successCondition: () => false, utilityFn: () => 0 },
      },
      ...targetAgents,
      makeRival('rival_1', '情敌 1'),
      makeRival('rival_2', '情敌 2'),
    ],
    shuffleGroupIds: targetIds,
    focalAgentIndex: 0,
    policyPool: [
      { id: 'W', shortCode: 'W', name: '佛系撤退策略 (W)', category: 'human', policyFn: () => ({ targetId: 'target_1', actionId: 'withdraw' }) },
      { id: 'F', shortCode: 'F', name: '单点深挖策略 (F)', category: 'human', policyFn: focusPolicy },
      { id: 'M', shortCode: 'M', name: '单线序贯筛查 (M)', category: 'human', policyFn: multiVerifyPolicy },
      { id: 'P', shortCode: 'P', name: '双线并行防伪筛查 (P)', category: 'human', policyFn: parallelVerifyPolicy },
      { id: 'D', shortCode: 'D', name: '先修炼再防伪筛查 (D)', category: 'human', policyFn: improveThenVerifyPolicy },
    ],
  };

  bindRareTraitObjectives(sc, 0.75, 0.15);
  return sc;
}

export const MEGUMI_RARE_TRAIT_TEMPLATE: ScenarioTemplate = {
  id: 'megumi_rare_trait',
  shortLabel: '★ 旗舰2：稀缺特质对照',
  name: '★ 旗舰2：稀缺内生特质、聪明加藤惠防伪筛选与等待窗口',
  displayMode: 'focal_policy_phase',
  envRationale: '采用“确定实体集合 + 无放回匿名洗牌 + 主动塌缩”：圈子里确定存在 N_cand 名候选人（仅 1 位聪明真·加藤惠，先验自然为 1/N_cand），路人之间无利害关系的交互主动塌缩跳过，避免多人博弈算力爆炸。',
  sceneContext: '【含噪产出与纯可观测效用】每个主体的动作均为三元组 (C_i, δ_i, V_i)：发出动作经三段噪声信道落地为 â，对方实际体验到的产出为 V_i(â)。加藤惠的效用函数完全基于纯可观测体验：U_Megumi = Σ w_Megumi · V_j(â) − ΣC，其中偏好权重 w_Megumi = {平稳确定性: 1.0, 显性资源: 0.1}，零上帝视角。 【防伪机制】浅层社交（casual_social）中客套陷阱显得更热情；升级到高成本真诚约会（focused_date）时，客套陷阱不愿付高成本而退回 idle 露馅，聪明加藤惠则会稳定回馈 focused_date。',
  coreConclusion: '请切换上方「最优策略图 / 纯胜率热力图 / 被截胡率热力图」三图层，调节候选规模 N_cand、特质 ξ_A、稀缺度 p_rare、表达 β_out 与精力 κ，直接点击任意格点查看 0ms 策略排行与翻车归因。',
  participants: {
    activePlayer: '你（player_A）：携带不可被 self_improve 伪造的内生稀缺特质 ξ_A ∈ [0, 1]（连续匹配概率）。',
    opponents: 'N_cand 名确定候选实体（含 1 位聪明真·加藤惠 + 1 位高颜值客套陷阱 + 其余冷淡路人，开局无放回匿名洗牌）+ 2 名情敌（具备稀缺特质的概率为 p_rare）。',
    collapsedDimensions: ['主动塌缩：与主角/加藤惠无直接利害关系的路人互打跳过不计算，在保留对称框架泛化能力的同时将大池复杂度锁死。'],
  },
  applicableScope: '大候选池稀缺先验（1/N_cand）+ 聪明对象防伪筛选 + 不可锻造特质下的控制变量对照实验。',
  assumptions: [
    { parameter: '候选池规模 N_cand（确定实体数）', valueSummary: '3 → 15（默认 6，先验自然为 1/N_cand）', realityMeaning: '决定真·加藤惠在圈子里的真实稀缺先验，同时通过主动塌缩避免 O(N^2) 算力爆炸。' },
    { parameter: '主角先天稀缺特质 ξ_A（不可修炼）', valueSummary: '0.0 → 1.0（连续匹配概率）', realityMeaning: '对应情绪平稳、不功利、能接住平淡日常的内敛内核；不可被 self_improve 伪造。' },
    { parameter: '人群稀缺比例 p_rare', valueSummary: '0.05 → 0.60', realityMeaning: '每名情敌天生具备该特质的概率，直接决定有效竞争者密度。' },
    { parameter: '主角表达清晰度 β_out', valueSummary: '1.2 → 4.7（基准 β_c=2.35）', realityMeaning: '外生表达清晰度，可通过 self_improve 边际递减提升。' },
    { parameter: '主角精力预算倍率 κ = B / C_path', valueSummary: '0.8 → 2.8（默认 1.5）', realityMeaning: '以单条完整推进路径为基准的无量纲时间/情绪精力倍率。' },
    { parameter: '加藤惠解码清晰度 β_in', valueSummary: '1.2 → 5.0（默认 3.76）', realityMeaning: '控制加藤惠识别真诚互动与噪声的能力，用于反事实对照。' },
  ],
  limitations: ['当前采用固定策略组合下的含噪动力学分析（动态策略演化/均衡作为后续扩展接口保留）。'],
  meta: {
    id: 'megumi_rare_trait',
    name: '★ 旗舰2：稀缺特质与聪明加藤惠防伪实验台',
    orthogonalAxis: 'N_cand / ξ_A / p_rare / β_out / κ / β_in 六维控制变量',
    refutedAttribution: {
      wrongAttribution: '以为浅层热情就是真心，或以为先天特质可以靠短期话术伪造',
      trapAction: '只在低成本浅层社交里打转，被客套陷阱的假阳性误导',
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
      min: 1.2, max: 4.7, step: 0.875, defaultValue: BETA_C,
      sweepValues: [1.2, 2.0, 2.35, 3.2, 4.7],
    },
    {
      path: 'player_kappa',
      label: '主角精力预算倍率 κ',
      min: 0.8, max: 2.8, step: 0.5, defaultValue: 1.5,
      sweepValues: [0.8, 1.3, 1.8, 2.3, 2.8],
      apply: (sc, val) => {
        sc.agents[0].budgetMax = { time: val * C_PATH_TIME, emotion: val * C_PATH_EMO };
      },
    },
    {
      path: 'pool_size_N',
      label: '候选池确定规模 N_cand (先验=1/N)',
      min: 3, max: 15, step: 3, defaultValue: 6,
      sweepValues: [3, 6, 9, 12, 15],
      apply: (sc, val) => {
        const rebuilt = buildScenarioWithPoolSize(val);
        // Preserve current player_A settings and xiA/pRare/megumi_in_beta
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
      min: 1.2, max: 5.0, step: 0.95, defaultValue: Number((BETA_C * 1.6).toFixed(2)),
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

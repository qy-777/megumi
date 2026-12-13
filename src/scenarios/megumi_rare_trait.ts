/**
 * Flagship Template 2: Rare Innate Trait & "She Was Waiting For You" (稀缺内生特质与低截胡红利)
 *
 * Cloned from the zero-magic-number symmetric Megumi base (beta_c=2.35, kappa, banded S, N=6),
 * replacing X/Y axes with:
 * - X-axis: Protagonist's innate rare-trait alignment xi_A in [0.0 .. 1.0] (cannot be trained via self_improve!)
 * - Y-axis: Population prevalence of that rare trait p_rare in [0.05 .. 0.60] (determines rival qualification!)
 *
 * Core Discovery:
 * Because Megumi has sharp decoding (1.6 * beta_c) AND a highly selective preference for a rare innate trait,
 * rivals lacking that trait get filtered out — so when p_rare is low and xi_A is high, preemption collapses
 * and she is objectively "still waiting for you"!
 */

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

/**
 * Exclusive winner check with Megumi's rare-trait selectivity:
 * - For normal reliable targets (s=1): first commit_push wins.
 * - For Megumi (s=2): only suitors who possess the rare innate trait (trueState === 1 for rivals,
 *   or protagonist's xi_A >= 0.5) can pass her selective filter and win!
 */
function findQualifiedWinner(
  h: readonly FullHistoryRecord[],
  targetId: string,
  targetTrueState: number,
  protagonistXi: number,
  rivalStates: Record<string, number>
): string | null {
  for (const r of h) {
    if (r.toId === targetId && r.intendedActionId === 'commit_push' && r.observedActionId === 'commit_push') {
      if (targetTrueState === 2) {
        // Megumi selectively filters for the rare innate trait!
        if (r.fromId === 'player_A') {
          if (protagonistXi >= 0.5) return 'player_A';
        } else {
          if ((rivalStates[r.fromId] ?? 0) === 1) return r.fromId;
        }
      } else if (targetTrueState === 1) {
        return r.fromId;
      }
    }
  }
  return null;
}

function bindRareTraitObjectives(sc: ScenarioConfig, xiA: number, pRare: number): void {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._xiA = xiA;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._pRare = pRare;

  // Update rivals' probability of possessing the rare innate trait (= pRare)
  for (const ag of sc.agents) {
    if (ag.id.startsWith('rival_')) {
      ag.priorState1 = pRare;
      ag.fixedTrueState = undefined;
    }
  }

  const targetIds = ['target_1', 'target_2', 'target_3'];
  const findMyWin = (h: readonly FullHistoryRecord[], peerStates: Record<string, number>) => {
    for (const tid of targetIds) {
      const tState = peerStates[tid] ?? 0;
      const winner = findQualifiedWinner(h, tid, tState, xiA, peerStates);
      if (winner === 'player_A') return tid;
    }
    return null;
  };

  sc.agents[0].objective = {
    description: 'Win = ∃t: 胜出目标 t（对加藤惠须满足稀缺特质 ξ_A ≥ 0.5）; U_A = v_t + 15·N_recip - ΣC',
    rationale: '加藤惠高解码且只对稀缺内生特质心动：不具备该特质的情敌无法截胡她，因此当 p_rare 极低且你具备高 ξ_A 时，她客观上一直在等你！',
    successCondition: (h, f) => findMyWin(h, f.peerTrueStates) !== null,
    ruinCondition: (h, f) => {
      if (findMyWin(h, f.peerTrueStates) !== null) return false;
      return targetIds.some((tid) => {
        const w = findQualifiedWinner(h, tid, f.peerTrueStates[tid] ?? 0, xiA, f.peerTrueStates);
        return w !== null && w !== 'player_A';
      });
    },
    ruinReason: (h, f) => {
      const preempted = targetIds.some((tid) => {
        const w = findQualifiedWinner(h, tid, f.peerTrueStates[tid] ?? 0, xiA, f.peerTrueStates);
        return w !== null && w !== 'player_A';
      });
      if (preempted) return '被具备稀缺特质的情敌截胡';
      if (xiA < 0.5) return '自身稀缺特质不匹配';
      return '时间/预算耗尽';
    },
    utilityFn: (h, f) => {
      const wonId = findMyWin(h, f.peerTrueStates);
      if (!wonId) return -f.budgetSpent;
      const st = f.peerTrueStates[wonId] ?? 0;
      const vPart = st === 2 ? 60 * xiA : st === 1 ? 25 : 0;
      const recip = st >= 1 ? countPositiveReciprocation(h, f.id, wonId) : 0;
      return vPart + 15 * recip - f.budgetSpent;
    },
  };
}

export const MEGUMI_RARE_TRAIT_TEMPLATE: ScenarioTemplate = {
  id: 'megumi_rare_trait',
  shortLabel: '★ 旗舰2：稀缺特质与等待',
  name: '★ 旗舰2：不可锻造的稀缺特质——为什么高筛选力的加藤惠“一直在等你”',
  displayMode: 'focal_policy_phase',
  envRationale: '复制旗舰 1 的零魔法数字对称底座（β_c=2.35, κ=1.5, N=6），将 X/Y 轴切换为：主角不可锻造的稀缺特质正偏差 ξ_A × 一般人群中该特质的稀缺比例 p_rare。',
  sceneContext: '【情境】加藤惠拥有极高的解码筛选力，且她真正心动的是一种“无法靠短期修炼伪装、在一般人群中极其稀缺的内生特质 ξ”（如某种独特的内敛气质或精神内核）。 【冲突】她身边依然围着情敌，但如果该特质在人群中占比 p_rare 极低，绝大多数情敌根本过不了她的筛选。 【问题】当你自身恰好具备高正偏差 ξ_A、且人群中 p_rare 极低时，被情敌截胡率会如何崩塌？你的最优策略又会如何改变？',
  coreConclusion: '当你的稀缺特质契合度低（ξ_A < 0.5）时，你无法打动挑剔的加藤惠；一旦你具备高正偏差（ξ_A ≥ 0.75）且该特质在人群中足够稀缺（p_rare ≤ 0.15），绝大多数情敌都会被她的筛选机制直接淘汰（被截胡率骤降），她客观上“一直在等你”，多线海选聚焦（M）与先修炼再推进（D）的胜率大幅飙升！',
  participants: {
    activePlayer: '你（player_A）：携带不可被 self_improve 改变的内生稀缺特质正偏差 ξ_A ∈ [0, 1]。',
    opponents: '3 名候选目标（含高挑剔、高解码的真·加藤惠）+ 2 名情敌（每名情敌拥有该稀缺特质的概率为 p_rare）。',
    collapsedDimensions: ['稀缺特质 ξ 为外生不可锻造静态变量，专门隔离“小众偏好筛选带来的低截胡红利”。'],
  },
  applicableScope: '高筛选力对象 + 不可锻造稀缺特质偏好下的竞争截胡率与胜率相变模型。',
  assumptions: [
    { parameter: '主角稀缺特质正偏差 ξ_A（X 轴，不可修炼）', valueSummary: '0.0（不具备）→ 1.0（高度契合）', realityMeaning: '衡量你天生/长期沉淀的内敛稀缺特质与加藤惠偏好的契合度。' },
    { parameter: '人群中该特质比例 p_rare（Y 轴）', valueSummary: '0.05（极度稀缺）→ 0.60（烂大街）', realityMeaning: '越低代表情敌越难满足加藤惠的筛选门槛，你被截胡的概率越低。' },
    { parameter: '自身表达清晰度 β_out（可调）', valueSummary: '1.2 → 4.7（默认 β_c=2.35）', realityMeaning: '外生表达清晰度，仍可通过 self_improve 边际递减提升。' },
  ],
  limitations: ['假设加藤惠对稀缺特质的筛选门槛为硬阈值 ξ ≥ 0.5。'],
  meta: {
    id: 'megumi_rare_trait',
    name: '★ 旗舰2：稀缺特质与“她一直在等你”',
    orthogonalAxis: '主角稀缺特质正偏差 ξ_A vs 人群中该特质比例 p_rare',
    refutedAttribution: {
      wrongAttribution: '以为高颜值高价值对象一定会被情敌秒抢走，普通人毫无机会',
      trapAction: '忽视“高筛选力 + 稀缺偏好”天然帮你过滤掉了 90% 的无效竞争者',
      phaseVariable: 'ξ_A 与 p_rare',
    },
    blindSpots: ['未包含时间极长后对象主动降低稀缺特质门槛的动态演化。'],
  },
  knobs: [
    {
      path: 'protagonist_xi_A',
      label: '主角稀缺特质正偏差 ξ_A (不可锻造)',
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
      label: '人群中该稀缺特质比例 p_rare',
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
      label: '自身表达清晰度 β_out',
      min: 1.2, max: 4.7, step: 0.875, defaultValue: BETA_C,
      sweepValues: [1.2, 2.35, 3.5, 4.7],
    },
  ],
  defaultAxes: { xPath: 'protagonist_xi_A', yPath: 'population_p_rare' },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '体面退场', cost: { time: 0, emotion: 0 }, penetration: 0, isTerminal: true, bypassChannel: true, rationale: '零成本终态旁路。' },
      { id: 'idle', index: 1, name: '观望等待', cost: { time: 0.5, emotion: 0 }, penetration: 0, isTerminal: false, rationale: '仅流逝半单位时间。' },
      { id: 'casual_social', index: 2, name: '一般社交 (基准1:1)', cost: { time: 1, emotion: 1 }, penetration: { out: 0.3, base: 0.5, in: 0.3 }, isTerminal: false, rationale: '无量纲成本基准 1:1。' },
      { id: 'focused_date', index: 3, name: '一对一真诚约会', cost: { time: 2.5, emotion: 2 }, penetration: { out: 0.8, base: 1.5, in: 1.2 }, isTerminal: false, rationale: '高清晰度深度互动。' },
      { id: 'commit_push', index: 4, name: '明确表白推进', cost: { time: 1, emotion: 5 }, penetration: { out: 1.5, base: 3.0, in: 3.0 }, isTerminal: true, rationale: '强穿透确立关系。' },
      { id: 'self_improve', index: 5, name: '修炼自身表达(不改ξ_A)', cost: { time: 1.5, emotion: 3.5 }, penetration: 0, isTerminal: false, bypassChannel: true, selfEffects: { deltaOutBeta: 1.5, diminishingAnchor: BETA_C }, rationale: '仅能提升表达 β_out（边际递减），无法伪造不可锻造的稀缺特质 ξ_A。' },
    ];

    const targetIds = ['target_1', 'target_2', 'target_3'];
    const makeTarget = (id: string, name: string) => ({
      id, name, priorState1: 0.5, budgetMax: { time: 30, emotion: 30 },
      actionSpace: actions.map((a) => ({ ...a })),
      outKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
      inKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
      policyId: 'target_rare',
      policyFn: ((s: { selfTrueState: number }) =>
        ['player_A', 'rival_1', 'rival_2'].map((sid) => ({
          targetId: sid,
          actionId: s.selfTrueState >= 1 ? 'focused_date' : 'idle',
        }))) as PolicyFn,
      objective: {
        description: 'U_T = w_sync·N_recip - ΣC',
        successCondition: () => false,
        utilityFn: (_h: readonly FullHistoryRecord[], f: { budgetSpent: number }) => -f.budgetSpent,
      },
      populationPool: [
        {
          weight: 0.25, label: '高颜值 + 高筛选力加藤惠 (只认稀缺特质, s=2)',
          variant: {
            fixedTrueState: 2,
            outKernel: { enabled: true, beta: BETA_C, gamma: 0, S: S_BANDED, h: [0, 1.5, 0, -0.5, -1, -1] },
            inKernel: { enabled: true, beta: BETA_C * 1.6, gamma: 1.0, S: S_BANDED },
          },
        },
        { weight: 0.25, label: '普通靠谱对象 (s=1)', variant: { fixedTrueState: 1 } },
        { weight: 0.25, label: '高颜值客套陷阱 (s=0)', variant: { fixedTrueState: 0, outKernel: { enabled: true, beta: BETA_C, gamma: 0, S: S_BANDED, h: [0, -0.5, 1.8, 0.5, 0, -1] } } },
        { weight: 0.25, label: '普通冷淡无感 (s=0)', variant: { fixedTrueState: 0 } },
      ],
    });

    const makeRival = (id: string, name: string) => ({
      id, name, priorState1: 0.15, budgetMax: { time: 1.2 * C_PATH_TIME, emotion: 1.5 * C_PATH_EMO },
      rationale: '情敌是否具备稀缺特质按人群比例 p_rare 独立抽样；不具备则过不了加藤惠的筛选！',
      actionSpace: actions.map((a) => ({ ...a })),
      outKernel: { enabled: true, beta: BETA_C * 1.1, gamma: 1.0, S: S_BANDED },
      inKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
      policyId: 'rival',
      policyFn: ((s: { t: number }) => ({ targetId: targetIds[s.t % 3], actionId: s.t >= 2 ? 'commit_push' : 'casual_social' })) as PolicyFn,
      objective: { description: 'U_R', successCondition: () => false, utilityFn: (_h: readonly FullHistoryRecord[], f: { budgetSpent: number }) => -f.budgetSpent },
    });

    const focusPolicy: PolicyFn = (s, h) => {
      const pos = h.filter((r) => r.direction === 'incoming' && r.peerId === 'target_1' && (r.observedOpponentActionIdx ?? 0) >= 3).length;
      if (pos >= 2 || s.t >= 3) return { targetId: 'target_1', actionId: 'commit_push' };
      return { targetId: 'target_1', actionId: s.t === 0 ? 'casual_social' : 'focused_date' };
    };
    const multiPolicy: PolicyFn = (s, h) => {
      if (s.t === 0) return targetIds.map((tid) => ({ targetId: tid, actionId: 'casual_social' }));
      const scored = targetIds.map((tid) => ({
        tid,
        pos: h.filter((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 3).length,
      }));
      scored.sort((a, b) => b.pos - a.pos);
      if (scored[0].pos >= 2 || s.t >= 3) return { targetId: scored[0].tid, actionId: 'commit_push' };
      return { targetId: scored[0].tid, actionId: 'focused_date' };
    };
    const improvePolicy: PolicyFn = (s) => {
      if (s.t === 0) return { targetId: 'target_1', actionId: 'self_improve' };
      if (s.t <= 2) return { targetId: 'target_1', actionId: 'focused_date' };
      return { targetId: 'target_1', actionId: 'commit_push' };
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
          policyId: 'M', policyFn: multiPolicy,
          objective: { description: '', successCondition: () => false, utilityFn: () => 0 },
        },
        makeTarget('target_1', '候选人 1'),
        makeTarget('target_2', '候选人 2'),
        makeTarget('target_3', '候选人 3'),
        makeRival('rival_1', '情敌 1'),
        makeRival('rival_2', '情敌 2'),
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '佛系撤退策略 (W)', category: 'human', policyFn: () => ({ targetId: 'target_1', actionId: 'withdraw' }) },
        { id: 'F', shortCode: 'F', name: '单点聚焦策略 (F)', category: 'human', policyFn: focusPolicy },
        { id: 'M', shortCode: 'M', name: '多线海选聚焦策略 (M)', category: 'human', policyFn: multiPolicy },
        { id: 'D', shortCode: 'D', name: '先修炼再推进策略 (D)', category: 'human', policyFn: improvePolicy },
      ],
    };

    bindRareTraitObjectives(sc, 0.75, 0.15);
    return sc;
  },
};

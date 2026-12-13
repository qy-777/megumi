/**
 * Flagship Template 2: Controlled-Variable Rare-Trait & Waiting-Window Lab
 * (稀缺内生特质、高解码筛选与等待窗口对照实验)
 *
 * Strictly purified experimental design:
 * 1. Pure Megumi Win Condition: successCondition ONLY counts winning true Megumi (s = 2),
 *    eliminating pollution from ordinary targets (s = 1).
 * 2. Continuous Rare-Trait Response: xi_A in [0, 1] continuously governs Megumi's acceptance
 *    probability on commit_push (no artificial hard step function at 0.5).
 * 3. Full 5-Knob Control Panel: xi_A, p_rare, beta_out, kappa, and Megumi's decoding beta_in
 *    can all be frozen as control variables or bound to X/Y axes for Experiments A / B / C.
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

/** Deterministic uniform [0, 1) hash from episode trajectory for pure-function continuous acceptance */
function deterministicUnitHash(seed1: number, seed2: number, seed3: number): number {
  let x = (seed1 * 374761393 + seed2 * 668265263 + seed3 * 2147483647) | 0;
  x = ((x ^ (x >>> 13)) * 1274126177) | 0;
  x = x ^ (x >>> 16);
  return (x >>> 0) / 4294967296;
}

/**
 * Pure Megumi (s = 2) exclusive winner check with continuous rare-trait acceptance:
 * - For player_A: passes Megumi's selective filter with continuous probability xi_A in [0, 1].
 * - For rivals: passes Megumi's selective filter iff the rival possesses the rare trait (state === 1,
 *   drawn independently with population prevalence p_rare).
 */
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

function bindRareTraitObjectives(sc: ScenarioConfig, xiA: number, pRare: number): void {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._xiA = xiA;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._pRare = pRare;

  for (const ag of sc.agents) {
    if (ag.id.startsWith('rival_')) {
      ag.priorState1 = pRare;
      ag.fixedTrueState = undefined;
    }
  }

  const targetIds = ['target_1', 'target_2', 'target_3'];
  const findMyMegumiWin = (h: readonly FullHistoryRecord[], peerStates: Record<string, number>, budgetKey: number) => {
    for (const tid of targetIds) {
      const winner = findMegumiWinner(h, tid, peerStates[tid] ?? 0, xiA, peerStates, budgetKey);
      if (winner === 'player_A') return tid;
    }
    return null;
  };

  sc.agents[0].objective = {
    description: '纯加藤惠胜率：Win = ∃t(s_t=2): 抢先通过加藤惠稀缺特质连续筛选（概率 ξ_A）',
    rationale: '严格剥离普通对象（s=1）的胜率污染，且将 ξ_A 改为连续匹配概率，确保控制变量实验无硬阶跃伪影。',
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
      const hasMegumi = targetIds.some((tid) => (f.peerTrueStates[tid] ?? 0) === 2);
      if (!hasMegumi) return '本局候选池无加藤惠';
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
      return '误投他人或时间/预算耗尽';
    },
    utilityFn: (h, f) => {
      const wonId = findMyMegumiWin(h, f.peerTrueStates, Math.round(f.budgetSpent * 100));
      if (!wonId) return -f.budgetSpent;
      const recip = countPositiveReciprocation(h, f.id, wonId);
      return 100 + 15 * recip - f.budgetSpent;
    },
  };
}

export const MEGUMI_RARE_TRAIT_TEMPLATE: ScenarioTemplate = {
  id: 'megumi_rare_trait',
  shortLabel: '★ 旗舰2：稀缺特质对照',
  name: '★ 旗舰2：稀缺内生特质、高解码筛选与等待窗口（控制变量实验台）',
  displayMode: 'focal_policy_phase',
  envRationale: '严格纯化胜率口径（仅计成功打动真·加藤惠 s=2），并将主角稀缺特质 ξ_A 连续化（去除硬阶跃），提供 5 个正交控制变量旋钮，支持自由切换 X/Y 轴执行实验 A（等待窗口）、实验 B（特质 vs 表达/精力瓶颈）与实验 C（高解码反事实对照）。',
  sceneContext: '【实验设计】本模板不预设结论，而是提供干净的控制变量对照环境：3 名候选人按 25% 比例随机出现高解码加藤惠（s=2），2 名情敌按人群稀缺比例 p_rare 独立抽样是否具备该不可锻造特质。你可以通过切换 X/Y 轴与冻结其余旋钮，直接观察纯胜率热力图、被截胡率热力图与求解器最优策略的真实数据。',
  coreConclusion: '请切换上方「数学最优策略 / 纯胜率热力图 / 被截胡率热力图」三图层，并点击任意格点查看该控制变量组合下的真实策略排行与翻车原因占比。',
  participants: {
    activePlayer: '你（player_A）：携带不可被 self_improve 改变的内生稀缺特质 ξ_A ∈ [0, 1]（连续匹配概率）。',
    opponents: '3 名候选目标（25% 概率出现真·加藤惠 s=2）+ 2 名情敌（每名情敌具备稀缺特质的概率为 p_rare）。',
    collapsedDimensions: ['严格纯化胜率口径（仅计 s=2），排除普通对象 s=1 对胜率的稀释污染。'],
  },
  applicableScope: '高筛选力对象 + 不可锻造稀缺特质偏好下的控制变量对照实验（等待窗口 / 瓶颈归因 / 高解码反事实）。',
  assumptions: [
    { parameter: '主角稀缺特质正偏差 ξ_A（不可修炼）', valueSummary: '0.0 → 1.0（连续接受概率）', realityMeaning: '不可通过 self_improve 伪造；连续决定表白触达加藤惠时的特质匹配通过率。' },
    { parameter: '人群稀缺比例 p_rare', valueSummary: '0.05 → 0.60', realityMeaning: '每名情敌天生具备该特质的概率，直接决定有效竞争者密度。' },
    { parameter: '自身表达清晰度 β_out', valueSummary: '1.2 → 4.7（基准 β_c=2.35）', realityMeaning: '外生表达清晰度，可通过 self_improve 边际递减提升。' },
    { parameter: '精力预算倍率 κ = B / C_path', valueSummary: '0.8 → 2.8（默认 1.5）', realityMeaning: '以单条完整推进路径为基准的无量纲时间/情绪精力倍率。' },
    { parameter: '加藤惠解码清晰度 β_in', valueSummary: '1.2 → 5.0（默认 3.76）', realityMeaning: '控制对象识别信号噪声的能力，用于反事实对照实验。' },
  ],
  limitations: ['本局候选池有 (0.75)^3 ≈ 42.2% 概率不含加藤惠，因此无条件纯胜率上限约为 57.8%。'],
  meta: {
    id: 'megumi_rare_trait',
    name: '★ 旗舰2：稀缺特质与等待窗口对照实验台',
    orthogonalAxis: 'ξ_A / p_rare / β_out / κ / β_in 五维控制变量',
    refutedAttribution: {
      wrongAttribution: '未经控制变量便直接归因于“运气”或“先天特质决定一切”',
      trapAction: '将普通对象胜率与核心目标胜率混在一起，或用硬阶跃掩盖真实边际斜率',
      phaseVariable: 'ξ_A, p_rare, β_out, κ, β_in',
    },
    blindSpots: ['未包含时间极长后对象主动降低稀缺特质门槛的动态演化。'],
  },
  knobs: [
    {
      path: 'protagonist_xi_A',
      label: '主角先天稀缺特质 ξ_A (连续/不可锻造)',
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
      path: 'megumi_in_beta',
      label: '加藤惠解码清晰度 β_in',
      min: 1.2, max: 5.0, step: 0.95, defaultValue: Number((BETA_C * 1.6).toFixed(2)),
      sweepValues: [1.2, 2.35, 3.76, 5.0],
      apply: (sc, val) => {
        for (const ag of sc.agents) {
          if (ag.populationPool) {
            for (const entry of ag.populationPool) {
              if (entry.variant.fixedTrueState === 2 && entry.variant.inKernel) {
                entry.variant.inKernel.beta = val;
              }
            }
          }
        }
      },
    },
  ],
  defaultAxes: { xPath: 'protagonist_xi_A', yPath: 'agents[0].outKernel.beta' },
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
            inKernel: { enabled: true, beta: Number((BETA_C * 1.6).toFixed(2)), gamma: 1.0, S: S_BANDED },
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

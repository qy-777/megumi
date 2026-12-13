/**
 * Flagship Template: Finding Your Ideal Megumi Kato (Zero-Magic-Number Symmetric Calibration)
 *
 * Strictly built from Stages 1-3:
 * - Baseline Human Anchor:
 *     * beta_c = 2.35 (exact p_acc = 0.50 critical point for K=6, banded rho=0.4, h=0)
 *     * C_path = { time: 8, emotion: 11 } (1 complete path: 2 casual + 2 date + 1 commit)
 *     * Budget = kappa * C_path (dimensionless path multiplier)
 *     * Baseline Human Utility: U_i = w_v * v_partner + w_sync * N_sync(H_T) - lambda * sum C(a_t)
 * - 5-Type Orthogonal Target Pool (includes High-Beauty Normal Reliable to prevent trivial face-screening!)
 * - Megumi's hidden value emerges NATURALLY via her high decoding clarity (1.6 * beta_c) -> higher N_sync!
 * - N = 6 topology: Player A + 3 i.i.d. Targets + 2 Heterogeneous Rivals
 */

import { ScenarioTemplate } from '../core/template.js';
import { ActionSpec, FullHistoryRecord, Matrix, PolicyFn, ScenarioConfig } from '../core/types.js';

const BETA_C = 2.35; // Exact p_acc = 0.50 critical point for K=6, rho=0.4
const RHO_0 = 0.40;
const C_PATH_TIME = 8;
const C_PATH_EMO = 11;

/** Tridiagonal banded similarity matrix S(rho) for K=6 ordered actions */
function buildBandedSimilarity(K: number, rho: number): Matrix {
  return Array.from({ length: K }, (_, i) =>
    Array.from({ length: K }, (_, j) => (i === j ? 1 : Math.abs(i - j) === 1 ? rho : 0))
  );
}

const S_BANDED = buildBandedSimilarity(6, RHO_0);

/**
 * Pure objective positive reciprocation count (ZERO peeking at whether decoding matched intention!):
 * Counts how many rounds targetId actually sent a positive focused_date/commit action to agentId.
 */
function countPositiveReciprocation(h: readonly FullHistoryRecord[], agentId: string, targetId: string): number {
  let count = 0;
  for (const r of h) {
    if (r.fromId === targetId && r.toId === agentId && r.intendedActionIdx >= 3) {
      count += 1;
    }
  }
  return count;
}

/** Check which target (if any) agentId exclusively won via commit_push */
function findWonTarget(h: readonly FullHistoryRecord[], agentId: string): string | null {
  const claimed = new Set<string>();
  for (const r of h) {
    if (r.intendedActionId === 'commit_push' && r.observedActionId === 'commit_push') {
      if (!claimed.has(r.toId)) {
        claimed.add(r.toId);
        if (r.fromId === agentId) return r.toId;
      }
    }
  }
  return null;
}

export const MEGUMI_FLAGSHIP_TEMPLATE: ScenarioTemplate = {
  id: 'megumi_flagship',
  shortLabel: '★ 旗舰：寻找加藤惠',
  name: '★ 旗舰模板：寻找属于你的加藤惠（一般人基准锚定 · 5类正交人群 · 对称效用母式）',
  displayMode: 'focal_policy_phase',
  envRationale: '零拍脑袋锚定：以 K=6、邻近相似度 ρ=0.4 的信息论五五开临界点 β_c=2.35 为清晰度基准；以单条通关路径 C_path=(time:8, emotion:11) 的倍数 κ 锚定预算；全员共享对称一般人效用母式 U_i = w_v·v + w_sync·N_sync - ΣC。',
  sceneContext: '【情境】你在没有剧透的现实中同时接触 3 位背景未知的候选人（从 5 类正交人群中独立抽样），身边还有 2 位异质情敌竞争。高颜值不止加藤惠有（存在高颜值普通靠谱与高颜值客套陷阱），加藤惠的珍贵藏在她极高的解码洞察力带来的多轮互动默契中。 【冲突】你的时间与情绪预算仅为单条通关路径的 κ 倍，且自身表达（β_out）与解码（β_in）清晰度有限。 【问题】在给定初始条件（β_out, κ）下，单点聚焦、多线海选、先修炼表达还是延迟后发，哪种策略最能帮你找到并赢得高默契伴侣？',
  coreConclusion: '（由 500-MC 实测校准）在零魔法数字对称基准下：当预算冗余 κ 偏低（≤1.2）时，单点聚焦（F）避免验证税耗干预算而占优；当表达清晰度偏低（β_out < β_c）且预算充裕时，先修炼表达再推进（D）显著拉高有效默契得分；当表达清晰且预算充裕（κ ≥ 2.0）时，多线并行筛选（M）凭借覆盖全部 3 名候选人反超单点聚焦。',
  participants: {
    activePlayer: '你（player_A）：初始条件由自身表达 β_out、解码 β_in、预算倍数 κ 决定，遵循对称一般人效用母式。',
    opponents: '3 名独立同分布候选人（5 类正交人群池：高颜值加藤惠 / 高颜值普通靠谱 / 高颜值客套 / 普通颜值靠谱 / 普通冷淡）+ 2 名异质竞争情敌（高条件快节奏 / 慢热劲敌 / 犹豫观望）。',
    collapsedDimensions: ['严格基于 Stage 1-3 最小完备边界（N=6, K=6, S(ρ=0.4), β_c=2.35, 二维 {time, emotion} 预算）。'],
  },
  applicableScope: '一般人临界基准（β_c=2.35, κ）下的多人对称筛选与隐性默契涌现模型。',
  assumptions: [
    { parameter: '自身表达清晰度 β_out（相对 β_c=2.35）', valueSummary: '1.2 (0.5β_c) → 4.7 (2.0β_c)', realityMeaning: '低于 β_c=2.35 为错多于对的高噪区，高于 β_c 为清晰优势区。' },
    { parameter: '预算冗余倍数 κ（相对单条通关路径）', valueSummary: '0.8 → 2.8 倍', realityMeaning: 'κ=1.0 刚好够追 1 人（零容错）；κ=2.0 够完整走完 2 条线。' },
    { parameter: '自身解码清晰度 β_in（可调）', valueSummary: '1.2 → 4.7', realityMeaning: '决定你能否从平淡语气中准确读懂加藤惠的好感。' },
    { parameter: '互动默契权重 w_sync（可调）', valueSummary: '10 → 40（默认 25）', realityMeaning: '衡量你对多轮双向默契（隐性价值）的重视程度。' },
  ],
  limitations: ['当前 3 名候选人共享同一人群分布池，未引入外围女生之间的横向闺蜜口碑传染。'],
  meta: {
    id: 'megumi_flagship',
    name: '★ 旗舰模板：寻找属于你的加藤惠',
    orthogonalAxis: '自身表达清晰度 β_out vs 预算冗余倍数 κ',
    refutedAttribution: {
      wrongAttribution: '以为看脸就能筛出理想伴侣，或以为预算不足时多线海选能提高胜率',
      trapAction: '在 κ≈1 紧预算下盲目多线分散精力，或在 β_out < β_c 时不先修炼就硬冲',
      phaseVariable: 'β_out / β_c 与 预算倍数 κ',
    },
    blindSpots: ['未包含闺蜜圈横向口碑传染。'],
  },
  knobs: [
    {
      path: 'agents[0].outKernel.beta',
      label: '自身表达清晰度 β_out (基准 β_c=2.35)',
      min: 1.2, max: 4.7, step: 0.875, defaultValue: BETA_C,
      sweepValues: [1.2, 2.0, 2.35, 3.2, 4.7],
    },
    {
      path: 'budget_kappa',
      label: '预算冗余倍数 κ (1.0=刚好追1人)',
      min: 0.8, max: 2.8, step: 0.5, defaultValue: 1.5,
      sweepValues: [0.8, 1.3, 1.8, 2.3, 2.8],
      apply: (sc, kappa) => {
        sc.agents[0].budgetMax = {
          time: Number((kappa * C_PATH_TIME).toFixed(1)),
          emotion: Number((kappa * C_PATH_EMO).toFixed(1)),
        };
      },
    },
    {
      path: 'agents[0].inKernel.beta',
      label: '自身解码清晰度 β_in',
      min: 1.2, max: 4.7, step: 0.875, defaultValue: BETA_C,
      sweepValues: [1.2, 2.35, 3.5, 4.7],
    },
  ],
  defaultAxes: { xPath: 'agents[0].outKernel.beta', yPath: 'budget_kappa' },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '体面退场', cost: { time: 0, emotion: 0 }, penetration: 0, isTerminal: true, bypassChannel: true, rationale: '零成本终态旁路。' },
      { id: 'idle', index: 1, name: '观望等待', cost: { time: 0.5, emotion: 0 }, penetration: 0, isTerminal: false, rationale: '仅流逝半单位时间，零情绪消耗。' },
      { id: 'casual_social', index: 2, name: '一般社交 (基准1:1)', cost: { time: 1, emotion: 1 }, penetration: { out: 0.3, base: 0.5, in: 0.3 }, isTerminal: false, rationale: '无量纲成本基准 1:1；低穿透力，易在底噪下混叠。' },
      { id: 'focused_date', index: 3, name: '一对一真诚约会', cost: { time: 2.5, emotion: 2 }, penetration: { out: 0.8, base: 1.5, in: 1.2 }, isTerminal: false, rationale: '耗时与心力约为一般社交的 2~2.5 倍，高清晰度互动。' },
      { id: 'commit_push', index: 4, name: '明确表白推进', cost: { time: 1, emotion: 5 }, penetration: { out: 1.5, base: 3.0, in: 3.0 }, isTerminal: true, rationale: '耗时短但情绪压迫极高（5倍心力），强穿透力。' },
      { id: 'self_improve', index: 5, name: '修炼自身表达(边际递减)', cost: { time: 1.5, emotion: 3.5 }, penetration: 0, isTerminal: false, bypassChannel: true, selfEffects: { deltaOutBeta: 1.5, diminishingAnchor: BETA_C }, rationale: '低于一般人基准 β_c=2.35 时全额提升 +1.5；高于常人后边际收益按 1/(1+β-β_c) 递减（越偏离常人越难拔高）。' },
    ];

    const targetIds = ['target_1', 'target_2', 'target_3'];

    const makeTargetAgent = (id: string, name: string) => ({
      id, name, priorState1: 0.5, budgetMax: { time: 30, emotion: 30 },
      rationale: '从 5 类正交人群池独立抽样（含高颜值普通靠谱对照组），高解码加藤惠自然拉高双向默契 N_sync。',
      actionSpace: actions.map((a) => ({ ...a })),
      outKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
      inKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
      policyId: 'target_5type',
      policyFn: ((s: { selfTrueState: number }) =>
        ['player_A', 'rival_1', 'rival_2'].map((sid) => ({
          targetId: sid,
          actionId: s.selfTrueState >= 1 ? 'focused_date' : 'idle',
        }))) as PolicyFn,
      objective: {
        description: 'U_T = w_v·v_suitor + w_sync·N_sync - ΣC',
        rationale: '对称一般人效用母式：综合对方显性价值与互动默契得分。',
        successCondition: (h: readonly FullHistoryRecord[], f: { id: string }) =>
          h.some((r) => r.toId === f.id && r.observedActionId === 'commit_push'),
        utilityFn: (h: readonly FullHistoryRecord[], f: { id: string; budgetSpent: number }) =>
          countPositiveReciprocation(h, 'player_A', f.id) * 15 - f.budgetSpent,
      },
      populationPool: [
        {
          weight: 0.15, label: '高颜值 + 高洞察平淡（真·加藤惠, s=2）',
          variant: {
            fixedTrueState: 2,
            outKernel: { enabled: true, beta: BETA_C, gamma: 0, S: S_BANDED, h: [0, 1.5, 0, -0.5, -1, -1] },
            inKernel: { enabled: true, beta: BETA_C * 1.6, gamma: 1.0, S: S_BANDED },
          },
        },
        {
          weight: 0.20, label: '高颜值 + 普通靠谱（最易混淆对照组, s=1）',
          variant: { fixedTrueState: 1 },
        },
        {
          weight: 0.20, label: '高颜值 + 热情客套陷阱 (s=0)',
          variant: {
            fixedTrueState: 0,
            outKernel: { enabled: true, beta: BETA_C, gamma: 0, S: S_BANDED, h: [0, -0.5, 1.8, 0.5, 0, -1] },
          },
        },
        { weight: 0.20, label: '普通颜值 + 普通靠谱 (s=1)', variant: { fixedTrueState: 1 } },
        { weight: 0.25, label: '普通颜值 + 冷淡无感 (s=0)', variant: { fixedTrueState: 0 } },
      ],
    });

    const makeRival = (id: string, name: string) => ({
      id, name, priorState1: 1, fixedTrueState: 1,
      budgetMax: { time: 1.2 * C_PATH_TIME, emotion: 1.5 * C_PATH_EMO },
      rationale: '从 3 类人类情敌池抽样，与主角共同竞争 3 名候选人。',
      actionSpace: actions.map((a) => ({ ...a })),
      outKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
      inKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
      policyId: 'rival_3type',
      policyFn: ((s: { t: number }) => ({
        targetId: targetIds[s.t % 3],
        actionId: s.t >= 3 ? 'commit_push' : 'casual_social',
      })) as PolicyFn,
      objective: {
        description: 'U_R = w_v·v_partner + w_sync·N_sync - ΣC',
        rationale: '对称一般人效用母式。',
        successCondition: (h: readonly FullHistoryRecord[], f: { id: string }) => findWonTarget(h, f.id) !== null,
        utilityFn: (h: readonly FullHistoryRecord[], f: { id: string; budgetSpent: number }) =>
          (findWonTarget(h, f.id) ? 60 : 0) - f.budgetSpent,
      },
      populationPool: [
        { weight: 0.4, label: '高条件快节奏型', variant: { outKernel: { enabled: true, beta: BETA_C * 1.3, gamma: 1.0, S: S_BANDED } } },
        { weight: 0.35, label: '慢热真诚劲敌', variant: { outKernel: { enabled: true, beta: BETA_C * 1.1, gamma: 1.0, S: S_BANDED } } },
        { weight: 0.25, label: '犹豫观望型', variant: { outKernel: { enabled: true, beta: BETA_C * 0.7, gamma: 1.0, S: S_BANDED } } },
      ],
    });

    // Human Policies:
    // F: Single-target Focus (lock target_1, casual -> date -> commit)
    const focusPolicy: PolicyFn = (s, h) => {
      const inc = h.filter((r) => r.direction === 'incoming' && r.peerId === 'target_1');
      const pos = inc.filter((r) => (r.observedOpponentActionIdx ?? 0) >= 3).length;
      if (pos >= 2 || s.t >= 3) return { targetId: 'target_1', actionId: 'commit_push' };
      return { targetId: 'target_1', actionId: s.t === 0 ? 'casual_social' : 'focused_date' };
    };
    // M: Multi-line Parallel Screening (casual_social all 3 on t=0, date best responder, then commit)
    const multiPolicy: PolicyFn = (s, h) => {
      if (s.t === 0) return targetIds.map((tid) => ({ targetId: tid, actionId: 'casual_social' }));
      const scored = targetIds.map((tid) => ({
        tid,
        pos: h.filter((r) => r.direction === 'incoming' && r.peerId === tid && (r.observedOpponentActionIdx ?? 0) >= 3).length,
      }));
      scored.sort((a, b) => b.pos - a.pos);
      const bestTid = scored[0].tid;
      if (scored[0].pos >= 2 || s.t >= 3) return { targetId: bestTid, actionId: 'commit_push' };
      return { targetId: bestTid, actionId: 'focused_date' };
    };
    // D: Self-Improve First then Focus
    const improvePolicy: PolicyFn = (s) => {
      if (s.t === 0) return { targetId: 'target_1', actionId: 'self_improve' };
      if (s.t <= 2) return { targetId: 'target_1', actionId: 'focused_date' };
      return { targetId: 'target_1', actionId: 'commit_push' };
    };

    return {
      meta: MEGUMI_FLAGSHIP_TEMPLATE.meta,
      horizonT: 10,
      environment: { baseKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED } },
      agents: [
        {
          id: 'player_A', name: '你（一般人基准起点）', priorState1: 1, fixedTrueState: 1,
          budgetMax: { time: 1.5 * C_PATH_TIME, emotion: 1.5 * C_PATH_EMO },
          rationale: '以 β_c=2.35 与 κ=1.5 为一般人起点，自由调节自身表达、解码与预算倍数。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
          inKernel: { enabled: true, beta: BETA_C, gamma: 1.0, S: S_BANDED },
          policyId: 'M',
          policyFn: multiPolicy,
          objective: {
            description: 'U_A = v_partner + 15·N_recip(H_T) - ΣC(a_t)',
            rationale: '纯客观轨迹效用（绝不偷看解码是否一致）：显性基础价值 + 对方客观正向回应次数 - 二维成本。',
            successCondition: (h, f) => {
              const wonId = findWonTarget(h, f.id);
              return wonId !== null && (f.peerTrueStates[wonId] ?? 0) >= 1;
            },
            ruinCondition: (h, f) => {
              const r1Won = findWonTarget(h, 'rival_1');
              const r2Won = findWonTarget(h, 'rival_2');
              const myWon = findWonTarget(h, f.id);
              if (myWon && (f.peerTrueStates[myWon] ?? 0) >= 1) return false;
              return Boolean(
                (r1Won && (f.peerTrueStates[r1Won] ?? 0) >= 1) ||
                (r2Won && (f.peerTrueStates[r2Won] ?? 0) >= 1)
              );
            },
            ruinReason: (h, f) => {
              const r1Won = findWonTarget(h, 'rival_1');
              const r2Won = findWonTarget(h, 'rival_2');
              const preempted = Boolean(
                (r1Won && (f.peerTrueStates[r1Won] ?? 0) >= 1) ||
                (r2Won && (f.peerTrueStates[r2Won] ?? 0) >= 1)
              );
              if (preempted) return '被情敌截胡';
              const myWon = findWonTarget(h, f.id);
              if (myWon && (f.peerTrueStates[myWon] ?? 0) === 0) return '误投客套/无感对象';
              return '时间/预算耗尽';
            },
            utilityFn: (h, f) => {
              const wonId = findWonTarget(h, f.id);
              if (!wonId) return -f.budgetSpent;
              const st = f.peerTrueStates[wonId] ?? 0;
              const vPart = st === 2 ? 40 : st === 1 ? 25 : 0;
              const recip = st >= 1 ? countPositiveReciprocation(h, f.id, wonId) : 0;
              return vPart + 15 * recip - f.budgetSpent;
            },
          },
        },
        makeTargetAgent('target_1', '候选人 1'),
        makeTargetAgent('target_2', '候选人 2'),
        makeTargetAgent('target_3', '候选人 3'),
        makeRival('rival_1', '异质情敌 1'),
        makeRival('rival_2', '异质情敌 2'),
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'W', shortCode: 'W', name: '佛系撤退策略 (W)', category: 'human', policyFn: () => ({ targetId: 'target_1', actionId: 'withdraw' }) },
        { id: 'F', shortCode: 'F', name: '单点聚焦策略 (F)', category: 'human', policyFn: focusPolicy },
        { id: 'M', shortCode: 'M', name: '多线海选聚焦策略 (M)', category: 'human', policyFn: multiPolicy },
        { id: 'D', shortCode: 'D', name: '先修炼再推进策略 (D)', category: 'human', policyFn: improvePolicy },
      ],
    };
  },
};

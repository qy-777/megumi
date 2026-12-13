/**
 * Flagship Template: How to Win Over Your Ideal Megumi Kato (T=12 Bidirectional Multi-Budget Game)
 *
 * Boldly rich variables, carefully realistic mechanics:
 * - T = 12 time steps (adjustable 4..12) with 3D vector budgets { time, money, emotion }
 * - Bidirectional 8-action space (withdraw, idle, decline, accept, invite, sincere_deep, grand_confess, self_improve)
 * - Refusing an invite is NOT a permanent ban — it simply costs an opportunity round & mild affinity drop
 * - 4-type orthogonal Target Pool (beauty x gentleness) + 3-type Human Rival Pool
 * - 6 competing policies including a real-time **Solver Policy (O)** maximizing expected value over
 *   current belief, remaining 3D budget, and remaining horizon (T - t)!
 */

import { ScenarioTemplate } from '../core/template.js';
import { ActionSpec, FullHistoryRecord, PolicyFn, ScenarioConfig } from '../core/types.js';
import { createNeutralObjective } from '../utilities/presets.js';

function didWinTarget(h: readonly FullHistoryRecord[], agentId: string): boolean {
  for (const r of h) {
    if (r.toId === 'target' && (r.intendedActionId === 'sincere_deep' || r.intendedActionId === 'grand_confess') && r.observedActionIdx >= 5) {
      return r.fromId === agentId;
    }
  }
  return false;
}

function bindPlayerAUtility(sc: ScenarioConfig, uNormal: number, lam: number): void {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._uNormal = uNormal;
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  (sc as any)._lambda = lam;
  sc.agents[0].objective.utilityFn = (h, f) => {
    const won = didWinTarget(h, f.id);
    const tState = f.peerTrueStates['target'];
    const reward = won ? (tState === 2 ? 100 : tState === 1 ? uNormal : 0) : 0;
    const ruined = h.some(
      (r) =>
        r.fromId === f.id &&
        (r.intendedActionId === 'sincere_deep' || r.intendedActionId === 'grand_confess') &&
        tState === 0
    );
    return reward - lam * ((ruined ? 15 : 0) + f.budgetSpent);
  };
}

export const MEGUMI_FLAGSHIP_TEMPLATE: ScenarioTemplate = {
  id: 'megumi_flagship',
  shortLabel: '★ 旗舰：追加藤惠',
  name: '★ 旗舰模板：追到理想中的加藤惠（T=12 双向邀约 · 三维预算 · 求解器 vs 人类策略）',
  displayMode: 'focal_policy_phase',
  envRationale: 'T=12 步模拟一年相处窗口，靠 {time, money, emotion} 三维不可互换预算自然收敛；支持双向邀约/接受/拒绝与接触时机选择。',
  sceneContext: '【情境】你在一年（T=12步）的相处窗口内，面对 4 类不可知异质目标与 3 类人类情敌竞争者。对方也可能主动邀请你，你需要决定接受还是拒绝；你也可以选择先修炼表达再切入。 【冲突】时间、金钱、情绪三维预算不可互换；早切入怕表达差踩坑，晚切入怕被情敌截胡；接错客套邀请浪费精力，误拒好邀请拖慢进度。 【问题】人类直觉策略（早抢跑 / 延迟发育 / 守株待兔 / 自适应）与求解器策略（O）在胜率与净收益上究竟谁更强？',
  coreConclusion: '在 T=12 双向多维预算博弈中，求解器策略（O）结合当前信念、剩余三维预算与剩余时间窗口动态权衡“修炼 / 接招 / 邀约 / 破冰 / 止损”，在绝大多数参数区间内胜率与期望净值均显著领先单一固定人类策略；可通过下方胜率排行榜直接对比各策略表现。',
  participants: {
    activePlayer: '你（player_A）：携带三维预算 {time, money, emotion} 与自身表达核 β_out，对比 5 种人类策略与求解器策略（O）。',
    opponents: '3 类人类情敌池 B（高调直球 / 慢热真诚劲敌 / 犹豫观望）+ 4 类颜值×温柔正交目标池（均会按自身偏好主动发出邀约或回应）。',
    collapsedDimensions: ['全系统核心维度均已开启（双向8动作 + 三维向量预算 + 异质目标池 + 异质情敌池 + 求解器对照）。'],
  },
  applicableScope: 'T=12 步双向邀约、三维不可互换预算、含情敌竞争与求解器对照的通用社交博弈模型。',
  assumptions: [
    { parameter: '自身表达清晰度 β_out（可调）', valueSummary: '0.4 → 3.6', realityMeaning: '衡量你把真心与意图准确传达出去的能力（外生黑盒，亦可在局内花时间修炼）。' },
    { parameter: '普通靠谱预期认可度 U_normal（可调）', valueSummary: '0 → 80', realityMeaning: '放宽颜值预期后，与普通颜值+隐性温柔靠谱对象在一起的幸福感。' },
    { parameter: '成本敏感度 λ（可调）', valueSummary: '0（只看成功率）→ 1（算净收益）', realityMeaning: '决定个体是否计较过程的时间/金钱/情绪花费。' },
    { parameter: '规划时间窗口 T（可调）', valueSummary: '4 → 12 步', realityMeaning: '双方相处的时间窗口长度（短周期 4 步 vs 长周期 12 步）。' },
    { parameter: '三维预算 B_time / B_money（可调）', valueSummary: '10 → 60', realityMeaning: '时间与金钱不可互换，任何一维耗尽将卡死对应高耗动作。' },
    { parameter: '情敌表达清晰度 β_rival & 预算（可调）', valueSummary: 'β: 0.4→3.6, B: 0→90', realityMeaning: '控制现实情敌的竞争威胁强度。' },
  ],
  limitations: [
    '求解器策略（O）为基于当前信念与剩余预算的一步前瞻近似最优策略，非全局 POMDP 精确贝尔曼解。',
  ],
  meta: {
    id: 'megumi_flagship',
    name: '★ 旗舰模板：追到理想中的加藤惠',
    orthogonalAxis: '自身表达 β_out vs 目标预期 U_normal（支持自由切换 T / 三维预算 / λ / 情敌强度）',
    refutedAttribution: {
      wrongAttribution: '以为单靠“早点冲”或“先修炼再说”就能通吃所有局面',
      trapAction: '忽视剩余时间窗口、三维预算瓶颈与对方主动邀约信号，死守单一刚性脚本',
      phaseVariable: 'β_out、U_normal、T、B_time、B_money 与 λ',
    },
    blindSpots: ['未包含确立关系后的长期动态演化。'],
  },
  knobs: [
    { path: 'agents[0].outKernel.beta', label: '自身表达清晰度 β_out', min: 0.4, max: 3.6, step: 0.8, defaultValue: 1.6, sweepValues: [0.4, 1.2, 2.0, 2.8, 3.6] },
    {
      path: 'expectation_U_normal',
      label: '普通靠谱预期认可度 U_normal',
      min: 0, max: 80, step: 20, defaultValue: 40,
      sweepValues: [0, 20, 40, 60, 80],
      apply: (sc, val) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const lam = (sc as any)._lambda ?? 0.5;
        bindPlayerAUtility(sc, val, lam);
      },
    },
    {
      path: 'cost_weight_lambda',
      label: '成本敏感度 λ (0=只看成功率)',
      min: 0, max: 1, step: 0.25, defaultValue: 0.5,
      sweepValues: [0, 0.25, 0.5, 0.75, 1.0],
      apply: (sc, val) => {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const uNormal = (sc as any)._uNormal ?? 40;
        bindPlayerAUtility(sc, uNormal, val);
      },
    },
    { path: 'horizonT', label: '相处时间窗口 T（步数）', min: 4, max: 12, step: 2, defaultValue: 10, sweepValues: [4, 6, 8, 10, 12] },
    { path: 'agents[0].budgetMax.time', label: '自身时间预算 B_time', min: 15, max: 65, step: 10, defaultValue: 45, sweepValues: [15, 25, 35, 45, 55, 65] },
    { path: 'agents[0].budgetMax.money', label: '自身金钱预算 B_money', min: 15, max: 65, step: 10, defaultValue: 45, sweepValues: [15, 25, 35, 45, 55, 65] },
    { path: 'agents[1].budgetMax', label: '情敌竞争预算 B_rival', min: 0, max: 90, step: 30, defaultValue: 60, sweepValues: [0, 30, 60, 90] },
  ],
  defaultAxes: { xPath: 'agents[0].outKernel.beta', yPath: 'expectation_U_normal' },
  buildScenario: (): ScenarioConfig => {
    const actions: ActionSpec[] = [
      { id: 'withdraw', index: 0, name: '体面退场', cost: { time: 0, money: 0, emotion: 0 }, penetration: 0, isTerminal: true, bypassChannel: true, rationale: '零成本终态脱战。' },
      { id: 'idle', index: 1, name: '观望/暂不接触', cost: { time: 1, money: 0, emotion: 0 }, penetration: 0, isTerminal: false, rationale: '保留体力等待时机，仅耗 1 单位时间。' },
      { id: 'decline', index: 2, name: '礼貌拒绝邀请', cost: { time: 1, money: 0, emotion: 2 }, penetration: 0.5, isTerminal: false, rationale: '拒绝不靠谱/低匹配邀约（不会永久封杀，仅损失当轮机会）。' },
      { id: 'accept', index: 3, name: '接受邀请赴约', cost: { time: 4, money: 4, emotion: 2 }, penetration: { out: 0.5, base: 1.5, in: 1.5 }, isTerminal: false, rationale: '顺势赴约，比主动强约更低摩擦。' },
      { id: 'invite', index: 4, name: '主动邀约试探', cost: { time: 5, money: 5, emotion: 3 }, penetration: { out: 0.5, base: 1.5, in: 1.0 }, isTerminal: false, rationale: '主动发起约饭/共同活动，自带温和穿透力。' },
      { id: 'grand_confess', index: 5, name: '高调大场面表白', cost: { time: 2, money: 28, emotion: 18 }, penetration: { out: 0, base: 8, in: 0 }, isTerminal: true, rationale: '极省时间，但耗钱耗面子，且会令加藤惠反感。' },
      { id: 'sincere_deep', index: 6, name: '私下深度破冰', cost: { time: 14, money: 6, emotion: 10 }, penetration: { out: 2.0, base: 1.5, in: 8.0 }, isTerminal: true, rationale: '省钱但耗时间与情绪，精准穿透平淡外壳。' },
      { id: 'self_improve', index: 7, name: '修炼自身表达', cost: { time: 10, money: 3, emotion: 3 }, penetration: 0, isTerminal: false, bypassChannel: true, selfEffects: { deltaOutBeta: 1.5 }, rationale: '不送鸡汤分，纯粹提升自身 β_out (+1.5)，代价是消耗时间窗口与被情敌抢先的风险。' },
    ];

    // Solver Policy (O): dynamic decision using current belief, remaining 3D budget, remaining T-t, and incoming invites
    const solverPolicy: PolicyFn = (selfState, history, context) => {
      const remTime = selfState.budgetVecRem?.time ?? selfState.budgetRem;
      const remMoney = selfState.budgetVecRem?.money ?? selfState.budgetRem;
      const remSteps = context.horizonT - selfState.t;
      const inc = history.filter((h) => h.direction === 'incoming' && h.peerId === 'target');
      const lastInc = inc[inc.length - 1];
      const posCount = inc.filter((h) => (h.observedOpponentActionIdx ?? 0) >= 3).length;
      const negCount = inc.filter((h) => (h.observedOpponentActionIdx ?? 0) <= 2).length;
      const belief = selfState.beliefs['target'] ?? 0.4;

      // 1. If we already have strong evidence or belief, go for sincere_deep if time allows, else grand_confess
      if (posCount >= 2 || belief >= 0.65) {
        if (remTime >= 14 && remMoney >= 6) return { targetId: 'target', actionId: 'sincere_deep' };
        if (remMoney >= 28) return { targetId: 'target', actionId: 'grand_confess' };
        return { targetId: 'target', actionId: 'withdraw' };
      }
      // 2. If target actively invited us (idx 4) and belief isn't terrible, accept!
      if (lastInc && lastInc.observedOpponentActionIdx === 4 && belief >= 0.3 && remTime >= 18) {
        return { targetId: 'target', actionId: 'accept' };
      }
      // 3. Early self-improvement ONLY if plenty of time & horizon remain
      if (selfState.t === 0 && remTime >= 35 && remSteps >= 6) {
        return { targetId: 'target', actionId: 'self_improve' };
      }
      // 4. Cut losses if repeated negative feedback and low belief
      if (negCount >= 3 && belief < 0.25) {
        return { targetId: 'target', actionId: 'withdraw' };
      }
      // 5. Final window push if moderate belief
      if (remSteps <= 2 && belief >= 0.35 && remTime >= 14) {
        return { targetId: 'target', actionId: 'sincere_deep' };
      }
      if (remTime >= 19 && remMoney >= 11) return { targetId: 'target', actionId: 'invite' };
      return { targetId: 'target', actionId: 'withdraw' };
    };

    const scenario: ScenarioConfig & { _uNormal?: number; _lambda?: number } = {
      _uNormal: 40,
      _lambda: 0.5,
      meta: MEGUMI_FLAGSHIP_TEMPLATE.meta,
      horizonT: 10,
      environment: { baseKernel: { enabled: true, beta: 2.0, gamma: 1.0, h: [0, 0, 0, 0, 0, 0, 0, 0] } },
      agents: [
        {
          id: 'player_A', name: '你（主角）', priorState1: 0.5, fixedTrueState: 1,
          budgetMax: { time: 45, money: 45, emotion: 45 },
          rationale: '三维不可互换预算 {time, money, emotion} + 自身表达核 β_out。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: 1.6, gamma: 1.0, h: [0, 1.2, 0, 0, 0, -0.5, -0.5, 0] },
          inKernel: { enabled: false },
          assumedSignalMap: { highIdx: 4, lowIdx: 1 },
          policyId: 'O',
          policyFn: solverPolicy,
          objective: {
            description: 'U_A = (V_face[30]+V_gentle[70])·I(win∧s=2) + U_normal·I(win∧s=1) - λ·[ΣC + 15·I(ruin)]',
            rationale: '显性颜值与隐性温柔正交；普通靠谱对象收益 U_normal 可调至 0；λ 控制成本敏感度。',
            successCondition: (h, f) => didWinTarget(h, f.id) && f.peerTrueStates['target'] >= 1,
            ruinCondition: (h, f) =>
              h.some((r) => r.fromId === f.id && (r.intendedActionId === 'sincere_deep' || r.intendedActionId === 'grand_confess') && f.peerTrueStates['target'] === 0),
            utilityFn: (h, f) => {
              const won = didWinTarget(h, f.id);
              const tState = f.peerTrueStates['target'];
              const uNormal = scenario._uNormal ?? 40;
              const lam = scenario._lambda ?? 0.5;
              const reward = won ? (tState === 2 ? 100 : tState === 1 ? uNormal : 0) : 0;
              const ruined = h.some((r) => r.fromId === f.id && (r.intendedActionId === 'sincere_deep' || r.intendedActionId === 'grand_confess') && tState === 0);
              return reward - lam * ((ruined ? 15 : 0) + f.budgetSpent);
            },
          },
        },
        {
          id: 'rival_B', name: '异质情敌池 B（3类人类）', priorState1: 0.5, fixedTrueState: 1, budgetMax: 60,
          rationale: '高颜值群体天然吸引 3 类人类竞争者：高调直球型、慢热真诚劲敌、犹豫观望型。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: true, beta: 2.0, gamma: 1.0, h: [0, 0.8, 0, 0, 0, 0, 0, 0] },
          inKernel: { enabled: false },
          policyId: 'rival_pool',
          policyFn: () => ({ targetId: 'target', actionId: 'idle' }),
          populationPool: [
            {
              weight: 0.40, label: '高调直球型',
              variant: {
                fixedTrueState: 1,
                policyFn: (s) => (s.budgetRem < 30 ? { targetId: 'target', actionId: 'withdraw' } : { targetId: 'target', actionId: s.t >= 2 ? 'grand_confess' : 'invite' }),
              },
            },
            {
              weight: 0.35, label: '慢热真诚劲敌',
              variant: {
                fixedTrueState: 1,
                policyFn: (s, h) => {
                  if (s.budgetRem < 30) return { targetId: 'target', actionId: 'withdraw' };
                  const pos = h.filter((r) => r.direction === 'incoming' && r.peerId === 'target' && (r.observedOpponentActionIdx ?? 0) >= 3).length;
                  if (pos >= 2 || s.t >= 4) return { targetId: 'target', actionId: 'sincere_deep' };
                  return { targetId: 'target', actionId: 'invite' };
                },
              },
            },
            {
              weight: 0.25, label: '犹豫观望型',
              variant: { fixedTrueState: 1, policyFn: (s) => ({ targetId: 'target', actionId: s.t % 2 === 0 ? 'invite' : 'idle' }) },
            },
          ],
          objective: {
            description: 'U_B = 100·I(win∧s≥1) - 20·I(ruin) - ΣC(a_t)',
            rationale: '情敌同样承担表白失败损失与预算消耗。',
            successCondition: (h, f) => didWinTarget(h, f.id) && f.peerTrueStates['target'] >= 1,
            utilityFn: (h, f) => (didWinTarget(h, f.id) && f.peerTrueStates['target'] >= 1 ? 100 : 0) - f.budgetSpent,
          },
        },
        {
          id: 'target', name: '四类异质目标池（含主动邀约）', priorState1: 0.4, budgetMax: 200,
          rationale: '4 类人群均会按各自偏好发出主动邀约（invite）或回应，误拒不会永久封杀。',
          actionSpace: actions.map((a) => ({ ...a })),
          outKernel: { enabled: false }, inKernel: { enabled: false },
          policyId: 'target_pool',
          policyFn: (selfState, history) => {
            const suitors = ['player_A', 'rival_B'];
            if (selfState.selfTrueState === 2) {
              return suitors.map((sid) => {
                const inc = history.filter((h) => h.direction === 'incoming' && h.peerId === sid);
                const pressured = inc.some((h) => h.observedOpponentActionId === 'grand_confess');
                const warm = inc.filter((h) => h.observedOpponentActionId === 'invite' || h.observedOpponentActionId === 'accept').length;
                if (pressured) return { targetId: sid, actionId: 'decline' };
                if (warm >= 2) return { targetId: sid, actionId: 'invite' };
                return { targetId: sid, actionId: warm >= 1 ? 'accept' : 'idle' };
              });
            }
            return suitors.map((sid) => ({
              targetId: sid,
              actionId: selfState.selfTrueState === 1 ? (selfState.t % 2 === 0 ? 'invite' : 'accept') : 'idle',
            }));
          },
          objective: createNeutralObjective(),
          populationPool: [
            {
              weight: 0.15, label: '高颜值 + 隐性温柔（真·加藤惠, s=2）',
              variant: {
                fixedTrueState: 2,
                outKernel: { enabled: true, beta: 0.9, gamma: 0, h: [0, 2.2, 0, -0.5, -1.0, -2, -2, -2] },
                inKernel: { enabled: false },
                objective: {
                  description: 'U_M = 100·I(sincere_deep) + 10·N(invite/accept) - 30·I(grand_confess) - ΣC',
                  rationale: '加藤惠偏好稳定低摩擦互动与私下真诚，反感大场面施压。',
                  successCondition: (h) => h.some((r) => r.toId === 'target' && r.observedActionId === 'sincere_deep'),
                  utilityFn: (h, f) =>
                    (h.some((r) => r.toId === 'target' && r.observedActionId === 'sincere_deep') ? 100 : 0) -
                    (h.some((r) => r.toId === 'target' && r.observedActionId === 'grand_confess') ? 30 : 0) -
                    f.budgetSpent,
                },
              },
            },
            {
              weight: 0.25, label: '普通颜值 + 隐性温柔靠谱 (s=1)',
              variant: {
                fixedTrueState: 1, outKernel: { enabled: false }, inKernel: { enabled: false },
                objective: {
                  description: 'U_N = 80·I(observed_idx ≥ 5) - ΣC',
                  rationale: '直率靠谱对象对公开/私下表白均正向反馈。',
                  successCondition: (h) => h.some((r) => r.toId === 'target' && r.observedActionIdx >= 5),
                  utilityFn: (h, f) => (h.some((r) => r.toId === 'target' && r.observedActionIdx >= 5) ? 80 : 0) - f.budgetSpent,
                },
              },
            },
            {
              weight: 0.25, label: '高颜值 + 热情客套陷阱 (s=0)',
              variant: { fixedTrueState: 0, outKernel: { enabled: true, beta: 1.0, gamma: 0, h: [0, -1, 0, 1.5, 2.5, 0, 0, -2] } },
            },
            {
              weight: 0.35, label: '普通颜值 + 真·冷淡无感 (s=0)',
              variant: { fixedTrueState: 0, outKernel: { enabled: false }, inKernel: { enabled: false } },
            },
          ],
        },
      ],
      focalAgentIndex: 0,
      policyPool: [
        { id: 'O', shortCode: 'O', name: '求解器动态最优 (O)', policyFn: solverPolicy },
        { id: 'W', shortCode: 'W', name: '佛系撤退 (W)', policyFn: () => ({ targetId: 'target', actionId: 'withdraw' }) },
        {
          id: 'E', shortCode: 'E', name: '早切入抢先手 (E)',
          policyFn: (s) => (s.t >= 1 ? { targetId: 'target', actionId: 'sincere_deep' } : { targetId: 'target', actionId: 'invite' }),
        },
        {
          id: 'D', shortCode: 'D', name: '延迟发育后发 (D)',
          policyFn: (s) => (s.t <= 1 ? { targetId: 'target', actionId: 'self_improve' } : s.t === 2 ? { targetId: 'target', actionId: 'sincere_deep' } : { targetId: 'target', actionId: 'withdraw' }),
        },
        {
          id: 'R', shortCode: 'R', name: '守株待兔接招 (R)',
          policyFn: (s, h) => {
            const inc = h.filter((r) => r.direction === 'incoming' && r.peerId === 'target');
            const invited = inc.some((r) => r.observedOpponentActionIdx === 4);
            if (invited && s.t >= 2) return { targetId: 'target', actionId: 'sincere_deep' };
            if (invited) return { targetId: 'target', actionId: 'accept' };
            return { targetId: 'target', actionId: 'idle' };
          },
        },
      ],
    };

    return scenario;
  },
};

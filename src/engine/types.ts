/**
 * Minimalist Cost-Noise Sequential Screening Decision Model (U_win = 100 Anchor)
 * Core Schema:
 * - Strictly separates `exposed_knobs`, `template_structure`, and `policy_pool`
 * - Supports (T >= 1, N >= 1) star-topology entities with O(N) belief decoupling & group priors E_g
 * - Unified effective noise: eps_eff = clip(eps_base + eta_human - delta(C(a)), eps_min, eps_max)
 * - Unified objective mode: EV (lambda=1), Win Rate (lambda=0), Safety filter (P(Ruin) <= alpha)
 * - Policy-as-Template & Policy-as-Function: unified `policyFn(state, context) => { targetId, actionId }`
 */

export type ObjectiveMode = 'ev' | 'win_rate' | 'safety';

export interface ObjectiveConfig {
  mode: ObjectiveMode;
  lambda: number;             // 1.0 for EV mode, 0.0 for Win Rate mode (or custom [0, 1])
  alphaRuinLimit: number;     // P(Ruin) <= alpha constraint in [0, 1]
  safetySecondary: 'ev' | 'win_rate'; // In safety mode, optimize EV or Win Rate after filtering Ruin <= alpha
}

export interface ExposedKnobDef {
  key: string;
  label: string;
  unit?: string;
  bindPath: string; // e.g., 'eps_base', 'budget_max', 'entities[0].prior_p0', 'distortion_bias', 'eta_gap', 'actions.bold.cost'
  min: number;
  max: number;
  step: number;
  value: number;
}

export interface BudgetPoolDef {
  key: string;
  name: string;
  limit: number;
  shadowWeight: number;
}

export interface MultiBudgetConfig {
  enabled: boolean;
  pools: BudgetPoolDef[];
}

export interface GroupFactionDef {
  groupId: string;
  name: string;
  sharedPriorGood: number;   // P_0(E_g = 1): 派系整体靠谱的共享先验
  condProbS1GivenGood: number; // P(s_i=1 | E_g=1)
  condProbS1GivenBad: number;  // P(s_i=1 | E_g=0)
  rivalryPenaltyZ: number;   // 对竞争派系重仓锁定后触发的溢出惩罚
}

export interface EntityDef {
  id: string;
  name: string;
  groupId?: string;
  priorP0: number;           // P_0(s^(i) = s_1) in [0, 1]
  etaHuman: number;          // 有符号个体人噪 \eta^(i) in [-0.8, +0.8] (<0 主动降噪, >0 增噪画饼)
  rewardU: number;           // 达成匹配价值 (无量纲锚定 U_win = 100, 次优可为 75 等)
  falseCommitLoss: number;   // 对真实为 s_0 的该实体错误执行重仓锁定时的额外回撤损失 (>=0)
}

export type DiscreteActionKind = 'probe' | 'commit' | 'stop';

export interface DiscreteActionDef {
  id: string;
  name: string;
  kind: DiscreteActionKind;
  cost: number;                        // 无量纲综合客观成本 C(a) >= 0
  poolCosts?: Record<string, number>;  // 可选多维成本池分项消耗 (金钱/工时/精力等)
  deltaPenetration: number;            // 客观成本穿透量 \delta(C(a)) in [0, 1]
}

export interface UtilityRulesConfig {
  maxWinners: number;          // 最多可成功锁定的目标名额 (默认 1 = 强排他单名额)
  ruinNetThreshold: number;    // 净值低于等于该负值(如 -32)或错误锁定 s_0 触发额外重创时记为 Ruin
  ruinOnFalseCommit: boolean;  // 对 s_0 错误执行 commit 是否直接计为一次翻车(Ruin)
  exclusivityBonus: number;    // 排他锁定额外红利
  spilloverPenalty: number;    // 跨派系摇摆或冲突惩罚系数 (由公开状态 z_t 触发)
}

export interface TemplateStructure {
  uWinAnchor: number;          // 恒锚定 100
  horizonT: number;            // T >= 1
  budgetMax: number;           // 中心实体预算 B_0 (B_max)
  selfEta?: number;            // 中心实体自身有符号人噪 \eta_0 (对称定向信道: \epsilon_eff = clip(\epsilon_base + \eta_0 + \eta_i - \delta(C(a))))
  multiBudgets?: MultiBudgetConfig;
  epsBase: number;             // 环境固有底噪 \epsilon_base
  epsBounds: [number, number]; // [\epsilon_min, \epsilon_max], 默认 [0.02, 0.95]
  obsBuckets: [string, string, string]; // ['0: 推进', '1: 模糊', '2: 拒绝']
  /**
   * 3x3 归一化失真结构矩阵 D (行 0: 真推进 s_1 失真分布; 行 1: 中性基准; 行 2: 真拒绝 s_0 失真分布)
   * M_eff^(i)(a) = (1 - eps_eff) * I_3 + eps_eff * D
   */
  distortionD: number[][];
  distortionBiasParam?: number; // 可选参数化失真方向 b in [-1(强假阴性), +1(强假阳性)]
  groups?: GroupFactionDef[];
  entities: EntityDef[];
  actions: DiscreteActionDef[];
  utilityRules: UtilityRulesConfig;
}

/**
 * 标准纯函数策略签名: policyFn(state, context) => { targetId, actionId }
 */
export interface PolicyRuntimeState {
  t: number;                       // 当前轮次 (1..T)
  beliefs: number[];               // 各实体当前边缘信念 P_t(s^(i) = 1), length = N
  budgetRem: number;               // 剩余综合预算
  poolRem?: Record<string, number>;// 剩余多维分类预算
  lockedIds: string[];             // 已执行 commit 的实体 ID
  probedCounts: number[];          // 对各实体已探测次数
  posCounts: number[];             // 各实体累计收到 '0:推进' 次数
  negOrAmbStreaks: number[];       // 各实体连续收到 '1:模糊 / 2:拒绝' 次数
  lastObsByEntity: (number | null)[]; // 各实体最近一次观测桶 (0, 1, 2 or null)
  zFactionCommitted?: string | null;  // 全局公开状态 z_t: 已站队的派系 ID
}

export interface PolicyRuntimeContext {
  T: number;
  uWin: number;
  epsBase: number;
  entities: { id: string; name: string; eta: number; rewardU: number; priorP0: number; groupId?: string }[];
  actions: { id: string; name: string; kind: DiscreteActionKind; cost: number; delta: number }[];
}

export interface PolicyDecisionOutput {
  targetId: string;   // 目标实体 ID (若 actionId === 'STOP' 可为空或任意)
  actionId: string;   // 离散动作 ID 或 'STOP'
}

export type CompiledPolicyFn = (
  state: PolicyRuntimeState,
  context: PolicyRuntimeContext
) => PolicyDecisionOutput;

export type BuiltinPolicyTemplateKey =
  | 'low_cost_tau'         // 低成本阈值试探(τ): 达 tau_high 锁定, 跌破 tau_low 或连败 k 次退/换人
  | 'high_cost_penetrate'  // 高成本强穿透直球: 前置用高 delta 动作一步消歧, 见推进即锁定
  | 'tolerant_recheck'     // 高容忍防误杀复核: 允许吸收 k 次假阴性冷淡/模糊信号继续复核
  | 'direct_commit'        // 跳过试探早早重注冲刺 (一锤子局激进模板)
  | 'low_eta_first'        // 低人噪优先筛选 (N>1 专杀验证税: 优先验明 \eta 最低的透明实体)
  | 'star_reward_first'    // 名义高回报优先 (N>1 对照组: 优先死磕静态 P0*U 最高的明星实体)
  | 'fence_sit_then_pick'; // 派系骑墙观望至 t_switch 轮再择优站队

export interface RuleConditionRow {
  id: string;
  metric: 'max_belief' | 'min_eta_unprobed' | 'step_t' | 'budget_rem' | 'fail_streak';
  operator: '>=' | '<=' | '==' | '>' | '<';
  threshold: number;
  targetSelector: 'highest_belief' | 'lowest_eta' | 'highest_ev_static' | 'entity_0' | 'entity_1';
  actionId: string;
}

export interface PolicyDefinition {
  id: string;
  name: string;
  shortLabel: string;
  color: string;
  enabled: boolean;
  sourceType: 'template' | 'rule_chain' | 'js_function';
  templateKey?: BuiltinPolicyTemplateKey;
  params?: {
    tauHigh?: number;       // 锁定信念门槛 (如 0.55)
    tauLow?: number;        // 放弃该实体的信念下限 (如 0.14)
    maxFailStreak?: number; // 允许连续非推进信号次数
    probeActionId?: string; // 选用的探测动作 ID
    commitActionId?: string;// 选用的锁定动作 ID
    tSwitch?: number;       // 骑墙切换轮次
  };
  rules?: RuleConditionRow[];
  jsCode?: string;
}

export interface ScenarioTemplate {
  id: string;
  name: string;
  subtitle: string;
  badge: string;
  objectiveDefaults: ObjectiveConfig;
  exposedKnobs: {
    defaultSweepX: string;
    defaultSweepY: string;
    knobs: ExposedKnobDef[];
  };
  templateStructure: TemplateStructure;
  policyPool: PolicyDefinition[];
}

/**
 * 单次蒙特卡洛运行产出的原始策略统计量（与目标模式 \lambda, \alpha 解耦，支持前端零重算即时切换判据！）
 */
export interface RawPolicySimMetrics {
  policyId: string;
  policyName: string;
  shortLabel: string;
  color: string;
  winRate: number;           // P(Success | \pi) in [0, 1]
  expectedGrossU: number;    // E[U_realized | \pi] (支持不同实体 U=100 或 U=75 的精确产出)
  expectedCost: number;      // E[\sum C(a_t) | \pi]
  evLambda1: number;         // E[U] - 1.0 * E[Cost]
  ruinRate: number;          // P(Ruin | \pi) in [0, 1]
  avgSteps: number;          // E[T_stop]
  scoreUnderObjective?: number; // 根据当前 (\lambda, \alpha) 实时派生的得分 (不可行则为 -Infinity)
  feasibleUnderAlpha?: boolean;
}

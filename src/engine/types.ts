/**
 * Symmetric Fixed-Policy Multi-Agent Noisy Interaction Engine Types
 * Strictly enforces the 5 System Guardrails:
 * 1. ONLY 4 orthogonal atomic components:
 *    - Symmetric Peer Agents (s_i, eta_i, B_i, U_win=100)
 *    - Noisy Cost-Penetration Channel (eps_base, asymmetric D, delta(C(a)))
 *    - Free Fixed Policy Functions (policyFn with full interaction history)
 *    - Unified Objective Function (lambda_i, alpha_i)
 * 2. Global public state z_t is NEVER hardcoded in core axioms/loop; mounted ONLY via optional template extensions.
 * 3. Independent signed human noise eta_i is strictly preserved; arbitrary entity interaction topology supported.
 * 4. Naive Bayesian belief is purely an optional auxiliary field; full interaction history is exposed to policyFn.
 * 5. Static fixed-policy execution only (DummyPassivePolicy provides exact downward compatibility for 1-to-N screening).
 */

export type ObjectiveMode = 'ev' | 'win_rate' | 'safety';

export interface ObjectiveConfig {
  mode: ObjectiveMode;
  lambda: number;             // 1.0 = EV mode, 0.0 = Win Rate mode
  alphaRuinLimit: number;     // P(Ruin) <= alpha in [0, 1]
  safetySecondary: 'ev' | 'win_rate';
}

export interface ExposedKnobDef {
  key: string;
  label: string;
  unit?: string;
  bindPath: string;
  min: number;
  max: number;
  step: number;
  value: number;
}

/**
 * Symmetric Peer Agent Definition (实体完全对称)
 * 当 boundPolicyId === 'DummyPassivePolicy' 时，向下兼容作为被动受测实体；
 * 当绑定任意主动策略时，在通用多实体总线上对称发起交互、扣减自身预算 B_i 并更新自身历史与信念！
 */
export interface EntityDef {
  id: string;
  name: string;
  priorP0: number;           // P_0(s_i = s_1) in [0, 1]
  etaHuman: number;          // 独立有符号个体人噪 \eta_i in [-0.8, +0.8]
  budgetB?: number;          // 实体独立预算上限 B_i (默认继承场景基准预算)
  rewardU: number;           // 达成实质匹配的基准价值 (锚定 U_win = 100)
  falseCommitLoss: number;   // 错误重仓锁定 s_0 时的额外回撤损失
  boundPolicyId?: string;    // 对称绑定的固定策略 ID (默认 'DummyPassivePolicy')
  allowedActionIds?: string[]; // 实体专属可用动作子集 \mathcal{A}_i (留空默认可用全局动作集 \mathcal{A})
  groupId?: string;          // 仅在挂载可选模板扩展时使用的分组标签
}

export type DiscreteActionKind = 'probe' | 'commit' | 'stop';

export interface DiscreteActionDef {
  id: string;
  name: string;
  kind: DiscreteActionKind;
  cost: number;              // 独立客观行动成本 C(a) >= 0
  deltaPenetration: number;  // 独立解耦穿透力 \delta(a) >= 0 (允许配置低成本高穿透的高技巧动作)
}

export interface CoreSettlementConfig {
  maxWinners: number;
  ruinNetThreshold: number;
  ruinOnFalseCommit: boolean;
}

/**
 * 可选模板扩展包 (严格与核心层隔离，按需挂载，绝不污染核心步进循环)
 */
export interface OptionalScenarioExtensions {
  groups?: {
    groupId: string;
    name: string;
    sharedPriorGood: number;
    condProbS1GivenGood: number;
    condProbS1GivenBad: number;
  }[];
  spilloverZ?: {
    enabled: boolean;
    factionSwitchPenalty: number;
  };
}

export interface TemplateStructure {
  uWinAnchor: number;          // 恒锚定 100
  horizonT: number;            // T >= 1
  budgetMax: number;           // 焦点评估实体预算上限 B_0 (B_max)
  focalSelfEta?: number;       // 焦点评估实体自身人噪 \eta_0 (对称信道: \eta_i + \eta_j)
  epsBase: number;             // 环境固有底噪 \epsilon_base
  epsBounds: [number, number]; // [\epsilon_min, \epsilon_max]
  obsBuckets: [string, string, string]; // ['0: 推进', '1: 模糊', '2: 拒绝']
  distortionD: number[][];     // 3x3 非对称失真结构矩阵 D
  distortionBiasParam?: number;
  entities: EntityDef[];       // 对称同行实体列表 (可任意拓扑互发动作)
  actions: DiscreteActionDef[];
  utilityRules: CoreSettlementConfig;
  optionalExtensions?: OptionalScenarioExtensions;
}

/**
 * 单条总线交互历史事件 (供自定义策略自由回溯完整非马尔可夫历史!)
 */
export interface InteractionHistoryEvent {
  t: number;
  fromId: string;
  toId: string;
  actionId: string;
  actionKind: DiscreteActionKind;
  costPaid: number;
  obsBucket: number | null; // 0:推进, 1:模糊, 2:拒绝 (commit/stop 为 null)
}

/**
 * 标准策略纯函数只读状态输入:
 * - `history`: 完整本地可观测交互历史序列 (允许完全跳过默认朴素贝叶斯自行做高阶推断!)
 * - `beliefs`: 默认单步朴素贝叶斯辅助字段 (仅供便利，非强制约束)
 */
export interface PolicyRuntimeState {
  selfId: string;
  t: number;
  budgetRem: number;
  history: InteractionHistoryEvent[]; // 完整交互历史记录!
  beliefs: number[];                  // 辅助字段: 对 context.entities 各实体的朴素贝叶斯信念
  lockedIds: string[];
  probedCounts: number[];
  posCounts: number[];
  negOrAmbStreaks: number[];
  lastObsByEntity: (number | null)[];
  optionalPublicExt?: Record<string, unknown>; // 仅当模板显式挂载扩展时非空
}

export interface PolicyRuntimeContext {
  T: number;
  uWin: number;
  epsBase: number;
  selfEta: number;
  entities: {
    id: string;
    name: string;
    eta: number;
    rewardU: number;
    priorP0: number;
    groupId?: string;
  }[];
  actions: {
    id: string;
    name: string;
    kind: DiscreteActionKind;
    cost: number;
    delta: number;
  }[];
}

export interface PolicyDecisionOutput {
  targetId: string;
  actionId: string;
}

export type CompiledPolicyFn = (
  state: PolicyRuntimeState,
  context: PolicyRuntimeContext
) => PolicyDecisionOutput;

export type BuiltinPolicyTemplateKey =
  | 'DummyPassivePolicy'   // 无记忆被动策略 (推论 2.1 单边筛选向下兼容基石)
  | 'low_cost_tau'
  | 'high_cost_penetrate'
  | 'tolerant_recheck'
  | 'direct_commit'
  | 'low_eta_first'
  | 'star_reward_first'
  | 'fence_sit_then_pick';

export interface RuleConditionRow {
  id: string;
  metric: 'max_belief' | 'min_eta_unprobed' | 'step_t' | 'budget_rem' | 'fail_streak' | 'history_len';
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
    tauHigh?: number;
    tauLow?: number;
    maxFailStreak?: number;
    probeActionId?: string;
    commitActionId?: string;
    tSwitch?: number;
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

export interface RawPolicySimMetrics {
  policyId: string;
  policyName: string;
  shortLabel: string;
  color: string;
  winRate: number;
  expectedGrossU: number;
  expectedCost: number;
  evLambda1: number;
  ruinRate: number;
  avgSteps: number;
  scoreUnderObjective?: number;
  feasibleUnderAlpha?: boolean;
}

/**
 * 双边对称固定策略互打矩阵结果 (Peer-vs-Peer Symmetric Payoff Bimatrix Cell)
 */
export interface BilateralMatchupCell {
  policyAId: string;
  policyBId: string;
  evA: number;
  evB: number;
  winRateA: number;
  winRateB: number;
}

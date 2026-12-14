/**
 * Headless Core Engine Types & Standard Scenario Schema
 * Zero UI dependencies.
 *
 * Upgraded with:
 * - Energy-Field Gibbs/Softmax Channel Kernel (S_k, beta_k, h_k, gamma_k, enabled)
 * - Strict Runtime Fog-of-War History Whitelist (sender NEVER sees own distorted a_hat_t^(i))
 * - Subjective Assumed Kernel for Bayesian belief updates (never peeks at true world kernels)
 * - Natural `isTerminal` disengage property (zero hardcoded STOP special-casing)
 */

export type Matrix = number[][];
export type ProbVector = number[];

export type ChannelLayer = 'out' | 'base' | 'in';

/** Scalar cost or multi-dimensional vector cost (e.g. { time: 15, money: 5, emotion: 10 }) */
export type CostSpec = number | Record<string, number>;

export type PenetrationSpec =
  | number
  | {
      out?: number;
      base?: number;
      in?: number;
    };

export interface ActionSpec {
  id: string;
  index: number;          // 0..K-1 isomorphic index in the generalized K-action space
  name: string;
  cost: CostSpec;         // Scalar or multi-dimensional objective resource cost C(a) >= 0
  /** Scalar applies uniformly to out/base/in; object specifies per-layer penetration (omitted defaults to 0) */
  penetration: PenetrationSpec;
  isTerminal?: boolean;   // Natural terminal/disengage action rule (default false; no hardcoded STOP)
  /** If true (or if isTerminal && zero cost), bypasses noisy channel sampling so disengage cannot freeload via noise */
  bypassChannel?: boolean;
  /** Optional self-directed effects (defined freely by templates, e.g. improving own outKernel.beta with diminishing returns) */
  selfEffects?: {
    deltaOutBeta?: number;
    /** Optional baseline anchor (e.g. beta_c); above this anchor, deltaOutBeta diminishes as delta / (1 + (beta - anchor)) */
    diminishingAnchor?: number;
    deltaSelfValue?: number;
  };
  /** Objective value/experience output delivered to the target if this action lands cleanly: scalar or vector (e.g. { stability: 10, resource: 2 }) */
  outputValue?: number | Record<string, number>;
  /** Explains WHY this action's cost, penetration & outputValue are set to these values */
  rationale?: string;
}

/**
 * Energy-Field Softmax Kernel Config for layer k in {out, base, in}:
 *   M_k^eff(i -> j | a) = exp(beta_k^eff(a) * S_k[i][j] + h_k[j]) / Z_i
 *   beta_k^eff(a) = beta_k + gamma_k * delta(a)
 */
export interface KernelConfig {
  /** Default false: Identity Bypass (exact I_K, zero distortion, zero exp overhead) */
  enabled?: boolean;
  /** Base clarity / inverse temperature beta_k >= 0 (Infinity => exact Identity I_K) */
  beta?: number;
  /** Kernel-side penetrability gamma_k >= 0 (controls how easily delta(a) penetrates this layer) */
  gamma?: number;
  /** Potential field h_k of length K in (-Inf, +Inf): >0 attraction, <<0 repulsion/blind spot */
  h?: number[];
  /** Base similarity/topology matrix S_k (K x K, defaults to Identity I_K) */
  S?: Matrix;
}

/**
 * Internal full record (used ONLY for post-episode settlement, NEVER passed raw to runtime policies!)
 */
export interface FullHistoryRecord {
  t: number;
  fromId: string;
  toId: string;
  intendedActionId: string;
  intendedActionIdx: number;
  observedActionId: string;
  observedActionIdx: number;
  costPaidBySender: number;
  /** Noisy delivered output value V_sender(a_hat) actually received by toId */
  deliveredValue?: number | Record<string, number>;
}

/**
 * Runtime-visible history record strictly enforcing Axiom 3 Fog-of-War whitelist:
 * - For sender's own outgoing action: ONLY exposes (selfActionId, selfActionIdx, costPaid) — NEVER observedActionId (a_hat_t^(i))!
 * - For incoming action from opponent: ONLY exposes (observedOpponentActionId, observedOpponentActionIdx) — NEVER opponent's intendedActionId!
 */
export interface RuntimeHistoryRecord {
  t: number;
  direction: 'outgoing' | 'incoming';
  peerId: string;
  /** Present ONLY when direction === 'outgoing' */
  selfActionId?: string;
  selfActionIdx?: number;
  costPaid?: number;
  /** Present ONLY when direction === 'incoming' */
  observedOpponentActionId?: string;
  observedOpponentActionIdx?: number;
  /** Present ONLY when direction === 'incoming': noisy delivered value V_opponent(a_hat) experienced by receiver */
  deliveredValue?: number | Record<string, number>;
  /** Populated ONLY when the viewing agent has visibility === 'omniscient' */
  oracleOpponentIntendedActionId?: string;
}

/**
 * Asymmetric Information Visibility Level per agent:
 * - 'standard' (default): Strict Axiom 3 Fog-of-War whitelist (sees only own actions + distorted opponent feedback).
 * - 'omniscient': God-view / Oracle benchmark (additionally sees peers' trueStates & intended actions,
 *   enabling exact quantification of Value of Information (VoI) and asymmetric information advantage).
 */
export type VisibilityLevel = 'standard' | 'omniscient';

export interface AgentRuntimeSelfState {
  id: string;
  /** Agent's own private type (0 or 1); never exposed to other agents unless they are 'omniscient' */
  selfTrueState: number;
  t: number;
  budgetMax: number;
  budgetSpent: number;
  budgetRem: number;
  /** Multi-dimensional remaining budgets (when budgetMax is a vector, e.g. { time, money, emotion }) */
  budgetVecRem?: Record<string, number>;
  /** Auxiliary Bayesian belief map: beliefs[otherAgentId] = P(other.trueState === 1) */
  beliefs: Record<string, number>;
  terminated: boolean;
  /** Populated ONLY when this agent has visibility === 'omniscient' (undefined for 'standard' agents!) */
  oraclePeerTrueStates?: Record<string, number>;
}

export interface RuntimeContext {
  horizonT: number;
  actionSpace: readonly ActionSpec[]; // Generalized K-action space (read-only)
  peerIds: readonly string[];         // Other agent IDs (zero access to their trueState or true noise kernels!)
}

export interface SingleActionOutput {
  targetId: string;
  actionId: string;
}

/**
 * Polymatrix-compatible PolicyOutput:
 * Supports either a single action or an array of simultaneous actions to multiple peers in round t,
 * naturally governed by the shared budget constraint sum C(a) <= B_i.
 */
export type PolicyOutput = SingleActionOutput | SingleActionOutput[];

/**
 * Runtime Policy Signature: strictly isolated from trueStates, true noise kernels, and own distorted a_hat.
 */
export type PolicyFn = (
  selfState: AgentRuntimeSelfState,
  history: readonly RuntimeHistoryRecord[],
  context: RuntimeContext
) => PolicyOutput;

export interface AgentFinalState {
  id: string;
  trueState: number; // 0 or 1 (only visible at post-episode settlement!)
  /** Cumulative self-value investment gained during the episode (default 0) */
  selfValueBonus: number;
  budgetMax: number;
  budgetSpent: number;
  budgetRem: number;
  /** Multi-dimensional spent budgets (when vector costs are used) */
  budgetVecSpent?: Record<string, number>;
  terminated: boolean;
  peerTrueStates: Record<string, number>;
}

export interface AgentObjective {
  /** Exact mathematical formula of this agent's utility & success condition */
  description?: string;
  /** Explains WHY this agent's utility formula is designed this way */
  rationale?: string;
  /** Independent success condition per agent (natively supports goal misalignment!) */
  successCondition: (history: readonly FullHistoryRecord[], finalState: AgentFinalState) => boolean;
  /** Pluggable utility function returning scalar score */
  utilityFn: (history: readonly FullHistoryRecord[], finalState: AgentFinalState) => number;
  /** Optional ruin condition for reporting ruinRate */
  ruinCondition?: (history: readonly FullHistoryRecord[], finalState: AgentFinalState) => boolean;
  /** Optional failure-reason classifier (e.g. '被情敌截胡' | '时间/预算耗尽') for transparent breakdown */
  ruinReason?: (history: readonly FullHistoryRecord[], finalState: AgentFinalState) => string | null;
}

export interface PopulationVariant {
  /** Sampling weight (positive; automatically normalized across the pool) */
  weight: number;
  label?: string;
  /** Overrides applied to the base AgentConfig when this variant is sampled for an episode */
  variant: Partial<Omit<AgentConfig, 'id' | 'populationPool'>>;
}

export interface AgentConfig {
  id: string;
  name: string;
  /** Explains WHY this agent's prior, budget, and kernels are configured this way */
  rationale?: string;
  /** Human-readable description of this agent's bound policy logic */
  policyDescription?: string;
  /** Information visibility level (default 'standard' strict fog-of-war; 'omniscient' for God-view oracle) */
  visibility?: VisibilityLevel;
  /**
   * Optional heterogeneous population mixture pool P_0(omega_j).
   * At episode start, one variant is sampled by weight; marginal prior is derived automatically from pool weights.
   */
  populationPool?: PopulationVariant[];
  /** Prior probability P_0(trueState = 1) when trueState is sampled per trial */
  priorState1: number;
  /** Optional fixed trueState (0 or 1); if omitted, sampled from priorState1 each trial */
  fixedTrueState?: number;
  /** Scalar or multi-dimensional budget limit B_i (e.g. { time: 40, money: 60, emotion: 50 }) */
  budgetMax: CostSpec;
  /** Generalized complete K-action space A_i */
  actionSpace: ActionSpec[];
  /** Output action distortion kernel M_out */
  outKernel: KernelConfig;
  /** Input reception bias kernel M_in */
  inKernel: KernelConfig;
  /**
   * Optional state-dependent dynamic kernel hooks M_out(B_t, t) / M_in(B_t, t).
   * Models emotional fluctuation, fatigue, or heightened alertness across rounds while keeping static kernels 100% compatible.
   */
  outKernelFn?: (ctx: { t: number; budgetRem: number; budgetVecRem?: Record<string, number>; baseKernel: KernelConfig }) => KernelConfig;
  inKernelFn?: (ctx: { t: number; budgetRem: number; budgetVecRem?: Record<string, number>; baseKernel: KernelConfig }) => KernelConfig;
  /**
   * Agent's subjective assumed observation likelihood model for auxiliary Bayesian updates.
   * Strictly decoupled from the true environment/peer kernels (Axiom 3).
   */
  assumedKernel?: KernelConfig;
  /** Optional explicit signal indices for auxiliary Bayesian update (removes hardcoded K-2 / 1 coupling) */
  assumedSignalMap?: { highIdx: number; lowIdx: number };
  /** Policy identifier or direct function */
  policyId: string;
  policyFn?: PolicyFn;
  objective: AgentObjective;
}

export interface RefutedAttribution {
  wrongAttribution: string;
  trapAction: string;
  phaseVariable: string;
}

export interface ScenarioMeta {
  id: string;
  name: string;
  orthogonalAxis: string;
  refutedAttribution: RefutedAttribution;
  blindSpots: string[];
}

export interface NamedPolicyEntry {
  id: string;
  shortCode: string; // Single letter for compact 2D ASCII phase diagram (e.g. 'P', 'D', 'W')
  name: string;
  /** Distinguishes executable human heuristics from theoretical solver / omniscient oracle benchmarks */
  category?: 'human' | 'solver' | 'oracle';
  /** Optional visibility override when evaluating this policy (e.g. 'omniscient' for Oracle benchmark) */
  visibility?: VisibilityLevel;
  policyFn: PolicyFn;
}

export interface ScenarioConfig {
  meta: ScenarioMeta;
  horizonT: number;
  environment: {
    baseKernel: KernelConfig;
  };
  agents: AgentConfig[];
  /**
   * Optional without-replacement anonymous permutation group (e.g. ['target_1', 'target_2', 'target_3']).
   * Guarantees every concrete entity exists in the episode while randomly shuffling their anonymous slot IDs
   * and deriving each slot's prior naturally from the exact group proportion.
   * (Preserves `populationPool` i.i.d. sampling as an orthogonal template-configurable option.)
   */
  shuffleGroupIds?: string[];
  /** Focal agent index whose policy is swapped across policyPool during sweeps (default 0) */
  focalAgentIndex?: number;
  /** Candidate policies evaluated against the scenario */
  policyPool: NamedPolicyEntry[];
}

export interface AgentSettlementResult {
  agentId: string;
  score: number;
  won: boolean;
  ruined: boolean;
  ruinReason: string | null;
  budgetSpent: number;
  stepsActive: number;
}

export interface EpisodeResult {
  roundsPlayed: number;
  settlements: Record<string, AgentSettlementResult>;
  fullHistory: FullHistoryRecord[];
}

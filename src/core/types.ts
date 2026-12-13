/**
 * Headless Core Engine Types & Standard Scenario Schema
 * Zero UI dependencies. Strictly enforces the 4 architectural guardrails:
 * 1. Symmetric Peer Agents with independent budgetMax (B_i), generalized K-level actionSpace (A_i),
 *    beliefs, objective (successCondition + utilityFn), and policyFn. Zero global state z_t.
 * 2. Generalized complete K-action space isomorphic to K-observation space (even if a policy never
 *    intentionally picks certain actions, they exist in A_i so KxK noise matrices remain closed).
 *    Zero hardcoded STOP special-casing; termination arises naturally from horizon T, budget, or terminal actions.
 * 3. Strict separation of Policy Authoring vs Runtime Fog-of-War: policyFn only sees (selfState, history, context).
 * 4. Pluggable per-agent successCondition(history) & utilityFn(history, finalState) => number (no hardcoded alpha_i).
 */

export type Matrix = number[][];
export type ProbVector = number[];

export interface ActionSpec {
  id: string;
  index: number;        // 0..K-1 isomorphic index in the generalized K-action space
  name: string;
  cost: number;         // Objective resource cost C(a) >= 0
  penetration: number;  // Penetration power delta(a) in [0, 1] (no artificial clamping below 1)
  isTerminal?: boolean; // Optional natural terminal action rule (e.g. final commitment / withdrawal)
}

export interface KernelConfig {
  /**
   * Optional explicit KxK row-stochastic matrix. If omitted, starts from Identity I_K
   * and applies directionalBias & bluntnessTau operators.
   */
  explicitMatrix?: Matrix;
  /** Bluntness / uniform mixing operator tau in [0, 1]: P_blunt = (1 - tau) P + tau P_unif */
  tau?: number;
  /** Directional column weight tilt (length K, positive weights; e.g. [1, 2.5, 1, 0.5] biases toward col 1) */
  directionalWeights?: number[];
}

export interface HistoryRecord {
  t: number;
  fromId: string;
  toId: string;
  /** Only visible to the sender itself (never exposed to receiver!) */
  intendedActionId?: string;
  intendedActionIdx?: number;
  /** Observed action after passing through M_out^eff * M_base^eff * M_in^eff and single discrete sampling */
  observedActionId: string;
  observedActionIdx: number;
  costPaidBySender?: number;
}

export interface AgentRuntimeSelfState {
  id: string;
  /** Agent's own private type (0 or 1); never exposed to other agents */
  selfTrueState: number;
  t: number;
  budgetMax: number;
  budgetSpent: number;
  budgetRem: number;
  /** Auxiliary Bayesian belief map: beliefs[otherAgentId] = P(other.trueState === 1) */
  beliefs: Record<string, number>;
  terminated: boolean;
}

export interface RuntimeContext {
  horizonT: number;
  actionSpace: readonly ActionSpec[]; // Generalized K-action space (read-only)
  peerIds: readonly string[];         // Other agent IDs (zero access to their trueState or noise kernels!)
}

export interface PolicyOutput {
  targetId: string;
  actionId: string;
}

/**
 * Runtime Policy Signature: strictly isolated from trueStates, noise kernels, and world rules.
 */
export type PolicyFn = (
  selfState: AgentRuntimeSelfState,
  history: readonly HistoryRecord[],
  context: RuntimeContext
) => PolicyOutput;

export interface AgentFinalState {
  id: string;
  trueState: number; // 0 or 1 (only visible at post-episode settlement!)
  budgetMax: number;
  budgetSpent: number;
  budgetRem: number;
  terminated: boolean;
  peerTrueStates: Record<string, number>; // Post-episode ground truth for objective settlement
}

export interface AgentObjective {
  /** Independent success condition per agent (natively supports goal misalignment!) */
  successCondition: (history: readonly HistoryRecord[], finalState: AgentFinalState) => boolean;
  /** Pluggable utility function returning scalar score (replaces hardcoded lambda/alpha) */
  utilityFn: (history: readonly HistoryRecord[], finalState: AgentFinalState) => number;
  /** Optional ruin condition for reporting ruinRate */
  ruinCondition?: (history: readonly HistoryRecord[], finalState: AgentFinalState) => boolean;
}

export interface AgentConfig {
  id: string;
  name: string;
  /** Prior probability P_0(trueState = 1) when trueState is sampled per trial */
  priorState1: number;
  /** Optional fixed trueState (0 or 1); if omitted, sampled from priorState1 each trial */
  fixedTrueState?: number;
  budgetMax: number;
  /** Generalized complete K-action space A_i */
  actionSpace: ActionSpec[];
  /** Output action distortion kernel M_out */
  outKernel: KernelConfig;
  /** Input reception bias kernel M_in */
  inKernel: KernelConfig;
  /** Policy identifier or direct function */
  policyId: string;
  policyFn?: PolicyFn;
  objective: AgentObjective;
}

export interface RefutedAttribution {
  /** 日常直觉常见的错误归因（如人品、情商、不爱了等） */
  wrongAttribution: string;
  /** 在错误归因下最容易采取的无效或反效果陷阱动作 */
  trapAction: string;
  /** 4 公理视角下的正确归因与真正的相变控制变量 */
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
  shortCode: string; // Single letter for compact 2D ASCII phase diagram (e.g. 'A', 'B', 'C', 'W')
  name: string;
  policyFn: PolicyFn;
}

export interface ScenarioConfig {
  meta: ScenarioMeta;
  horizonT: number;
  environment: {
    baseKernel: KernelConfig;
  };
  agents: AgentConfig[];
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
  budgetSpent: number;
  stepsActive: number;
}

export interface EpisodeResult {
  roundsPlayed: number;
  settlements: Record<string, AgentSettlementResult>;
  fullHistory: HistoryRecord[];
}

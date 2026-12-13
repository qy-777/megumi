/**
 * Headless Symmetric Multi-Agent Episode Simulation Engine
 *
 * Strictly enforces:
 * - Zero UI dependencies, zero global state z_t
 * - Budget hard constraint: budgetSpent <= budgetMax
 * - Generalized K-action space with ZERO hardcoded STOP special-casing
 * - Strict runtime fog-of-war: policies never see receiver/sender trueState, noise kernels, or sender's intendedActionId
 * - Independent per-agent settlement via pluggable successCondition & utilityFn
 */

import {
  bayesianUpdateBelief,
  computeEffectiveObservationDist,
  createSeededRng,
  sampleDiscrete,
} from './channel.js';
import {
  AgentFinalState,
  AgentRuntimeSelfState,
  AgentSettlementResult,
  EpisodeResult,
  HistoryRecord,
  RuntimeContext,
  ScenarioConfig,
} from './types.js';

interface InternalAgentState {
  id: string;
  trueState: number;
  budgetMax: number;
  budgetSpent: number;
  terminated: boolean;
  stepsActive: number;
  beliefs: Record<string, number>;
}

/**
 * Filter history for a specific agent under strict runtime fog-of-war:
 * - If agent is sender: sees own intendedActionId, observedActionId, costPaidBySender.
 * - If agent is receiver: ONLY sees observedActionId & observedActionIdx (intendedActionId stripped).
 * - Unrelated bilateral records between other peers are hidden.
 */
function getVisibleHistoryForAgent(
  fullHistory: readonly HistoryRecord[],
  agentId: string
): HistoryRecord[] {
  const visible: HistoryRecord[] = [];
  for (const rec of fullHistory) {
    if (rec.fromId === agentId) {
      visible.push({ ...rec });
    } else if (rec.toId === agentId) {
      visible.push({
        t: rec.t,
        fromId: rec.fromId,
        toId: rec.toId,
        observedActionId: rec.observedActionId,
        observedActionIdx: rec.observedActionIdx,
      });
    }
  }
  return visible;
}

/**
 * Default auxiliary Bayesian belief update when receiver observes actionIdx in 0..K-1.
 * Higher action index is treated as stronger positive evidence for trueState = 1.
 * Policies are completely free to ignore `selfState.beliefs` and inspect `history` directly.
 */
function updateAuxiliaryBelief(
  prior: number,
  observedIdx: number,
  K: number
): number {
  if (K <= 1) return prior;
  const normPos = observedIdx / (K - 1); // 0.0 (lowest) .. 1.0 (highest)
  const likelihood1 = 0.15 + 0.7 * normPos;
  const likelihood0 = 0.85 - 0.7 * normPos;
  return bayesianUpdateBelief(prior, likelihood1, likelihood0);
}

/**
 * Run a single headless symmetric multi-agent episode.
 */
export function runEpisode(scenario: ScenarioConfig, seed = 42): EpisodeResult {
  const rng = createSeededRng(seed);
  const agents = scenario.agents;
  const n = agents.length;
  if (n < 2) {
    throw new Error('Scenario requires at least 2 agents.');
  }

  const K = agents[0].actionSpace.length;
  for (const ag of agents) {
    if (ag.actionSpace.length !== K) {
      throw new Error(
        `All agents must share isomorphic generalized K-action space size (${K}), got ${ag.actionSpace.length} for ${ag.id}.`
      );
    }
  }

  // Initialize internal states
  const states: InternalAgentState[] = agents.map((ag) => {
    const trueState =
      ag.fixedTrueState !== undefined
        ? ag.fixedTrueState
        : rng() < ag.priorState1
        ? 1
        : 0;
    const beliefs: Record<string, number> = {};
    for (const peer of agents) {
      if (peer.id !== ag.id) {
        beliefs[peer.id] = peer.priorState1;
      }
    }
    return {
      id: ag.id,
      trueState,
      budgetMax: ag.budgetMax,
      budgetSpent: 0,
      terminated: false,
      stepsActive: 0,
      beliefs,
    };
  });

  const agentById = new Map(agents.map((a, idx) => [a.id, { config: a, idx }]));
  const fullHistory: HistoryRecord[] = [];
  let roundsPlayed = 0;

  for (let t = 0; t < scenario.horizonT; t++) {
    if (states.every((s) => s.terminated)) break;
    roundsPlayed = t + 1;

    // Collect actions synchronously for round t (symmetric execution)
    const pendingActions: Array<{
      senderIdx: number;
      targetIdx: number;
      actionIdx: number;
    }> = [];

    for (let i = 0; i < n; i++) {
      const st = states[i];
      if (st.terminated) continue;

      const agCfg = agents[i];
      const policyFn = agCfg.policyFn;
      if (!policyFn) {
        throw new Error(`Agent ${agCfg.id} has no policyFn bound.`);
      }

      const selfState: AgentRuntimeSelfState = {
        id: st.id,
        selfTrueState: st.trueState,
        t,
        budgetMax: st.budgetMax,
        budgetSpent: st.budgetSpent,
        budgetRem: Math.max(0, st.budgetMax - st.budgetSpent),
        beliefs: { ...st.beliefs },
        terminated: st.terminated,
      };

      const context: RuntimeContext = {
        horizonT: scenario.horizonT,
        actionSpace: agCfg.actionSpace,
        peerIds: agents.filter((p) => p.id !== agCfg.id).map((p) => p.id),
      };

      const visibleHistory = getVisibleHistoryForAgent(fullHistory, st.id);
      const decision = policyFn(selfState, visibleHistory, context);

      const targetEntry = agentById.get(decision.targetId);
      if (!targetEntry || targetEntry.idx === i) {
        throw new Error(`Agent ${agCfg.id} returned invalid targetId "${decision.targetId}".`);
      }

      let chosenAction = agCfg.actionSpace.find((a) => a.id === decision.actionId);
      if (!chosenAction) {
        throw new Error(`Agent ${agCfg.id} returned unknown actionId "${decision.actionId}".`);
      }

      // Enforce hard budget constraint: budgetSpent + cost <= budgetMax
      const budgetRem = st.budgetMax - st.budgetSpent;
      if (chosenAction.cost > budgetRem + 1e-9) {
        // Fall back to lowest-cost affordable action (typically cost=0 idle/withdraw)
        const affordable = [...agCfg.actionSpace]
          .filter((a) => a.cost <= budgetRem + 1e-9)
          .sort((a, b) => a.cost - b.cost);
        if (affordable.length === 0) {
          st.terminated = true;
          continue;
        }
        chosenAction = affordable[0];
      }

      pendingActions.push({
        senderIdx: i,
        targetIdx: targetEntry.idx,
        actionIdx: chosenAction.index,
      });
    }

    // Execute all pending actions through the 3-stage noisy channel
    for (const act of pendingActions) {
      const senderCfg = agents[act.senderIdx];
      const receiverCfg = agents[act.targetIdx];
      const senderState = states[act.senderIdx];
      const receiverState = states[act.targetIdx];
      const actionSpec = senderCfg.actionSpace[act.actionIdx];

      const probs = computeEffectiveObservationDist(
        actionSpec.index,
        actionSpec.penetration,
        senderCfg.outKernel,
        scenario.environment.baseKernel,
        receiverCfg.inKernel,
        K
      );

      // Single discrete random sampling (strictly no argmax)
      const observedIdx = sampleDiscrete(probs, rng);
      const observedSpec = receiverCfg.actionSpace[observedIdx];

      senderState.budgetSpent += actionSpec.cost;
      senderState.stepsActive += 1;

      if (actionSpec.isTerminal) {
        senderState.terminated = true;
      }

      // Record in history
      fullHistory.push({
        t,
        fromId: senderCfg.id,
        toId: receiverCfg.id,
        intendedActionId: actionSpec.id,
        intendedActionIdx: actionSpec.index,
        observedActionId: observedSpec.id,
        observedActionIdx: observedIdx,
        costPaidBySender: actionSpec.cost,
      });

      // Update receiver's auxiliary Bayesian belief about sender
      receiverState.beliefs[senderCfg.id] = updateAuxiliaryBelief(
        receiverState.beliefs[senderCfg.id],
        observedIdx,
        K
      );
    }
  }

  // Independent post-episode settlement per agent
  const settlements: Record<string, AgentSettlementResult> = {};
  for (let i = 0; i < n; i++) {
    const agCfg = agents[i];
    const st = states[i];
    const peerTrueStates: Record<string, number> = {};
    for (let j = 0; j < n; j++) {
      if (i !== j) peerTrueStates[states[j].id] = states[j].trueState;
    }

    const finalState: AgentFinalState = {
      id: st.id,
      trueState: st.trueState,
      budgetMax: st.budgetMax,
      budgetSpent: st.budgetSpent,
      budgetRem: Math.max(0, st.budgetMax - st.budgetSpent),
      terminated: st.terminated,
      peerTrueStates,
    };

    const won = agCfg.objective.successCondition(fullHistory, finalState);
    const score = agCfg.objective.utilityFn(fullHistory, finalState);
    const ruined = agCfg.objective.ruinCondition
      ? agCfg.objective.ruinCondition(fullHistory, finalState)
      : false;

    settlements[st.id] = {
      agentId: st.id,
      score,
      won,
      ruined,
      budgetSpent: st.budgetSpent,
      stepsActive: st.stepsActive,
    };
  }

  return {
    roundsPlayed,
    settlements,
    fullHistory,
  };
}

/**
 * Headless Symmetric Multi-Agent Episode Simulation Engine
 *
 * Strictly enforces:
 * - Zero UI dependencies, zero global state z_t
 * - Budget hard constraint: budgetSpent <= budgetMax
 * - Generalized K-action space with ZERO hardcoded STOP special-casing (`isTerminal` natural disengage)
 * - Strict Axiom 3 Runtime Fog-of-War whitelist:
 *     * Outgoing records ONLY expose (selfActionId, selfActionIdx, costPaid) — NEVER a_hat_t^(i)
 *     * Incoming records ONLY expose (observedOpponentActionId, observedOpponentActionIdx)
 * - Subjective Bayesian update using ONLY receiver's `assumedKernel` (NEVER true world kernels)
 * - Independent per-agent settlement via pluggable successCondition & utilityFn
 */

import {
  computeEffectiveObservationDist,
  createSeededRng,
  sampleDiscrete,
  subjectiveBayesianUpdate,
} from './channel.js';
import {
  AgentFinalState,
  AgentRuntimeSelfState,
  AgentSettlementResult,
  CostSpec,
  EpisodeResult,
  FullHistoryRecord,
  KernelConfig,
  RuntimeContext,
  RuntimeHistoryRecord,
  ScenarioConfig,
} from './types.js';

function scalarTotal(c: CostSpec): number {
  if (typeof c === 'number') return c;
  return Object.values(c).reduce((a, b) => a + b, 0);
}

function isZeroCost(c: CostSpec): boolean {
  return scalarTotal(c) <= 1e-9;
}

function canAfford(cost: CostSpec, scalarRem: number, vecRem?: Record<string, number>): boolean {
  if (typeof cost === 'number') {
    return cost <= scalarRem + 1e-9;
  }
  if (!vecRem) return scalarTotal(cost) <= scalarRem + 1e-9;
  for (const [k, v] of Object.entries(cost)) {
    if (v > (vecRem[k] ?? 0) + 1e-9) return false;
  }
  return true;
}

function deductCost(
  cost: CostSpec,
  vecSpent?: Record<string, number>,
  vecRem?: Record<string, number>
): number {
  if (typeof cost === 'number') return cost;
  let total = 0;
  for (const [k, v] of Object.entries(cost)) {
    total += v;
    if (vecSpent) vecSpent[k] = (vecSpent[k] ?? 0) + v;
    if (vecRem) vecRem[k] = Math.max(0, (vecRem[k] ?? 0) - v);
  }
  return total;
}

interface InternalAgentState {
  id: string;
  trueState: number;
  selfValueBonus: number;
  runtimeOutKernel: KernelConfig;
  budgetMax: number;
  budgetSpent: number;
  budgetVecMax?: Record<string, number>;
  budgetVecSpent?: Record<string, number>;
  terminated: boolean;
  stepsActive: number;
  beliefs: Record<string, number>;
}

const DEFAULT_SUBJECTIVE_KERNEL: KernelConfig = {
  enabled: true,
  beta: 1.8,
  gamma: 0,
};

/**
 * Strictly build whitelisted runtime history for `agentId`:
 * - Outgoing (fromId === agentId): ONLY (selfActionId, selfActionIdx, costPaid). NEVER observedActionId!
 * - Incoming (toId === agentId): ONLY (observedOpponentActionId, observedOpponentActionIdx). NEVER intendedActionId!
 */
export function buildRuntimeHistoryWhitelist(
  fullHistory: readonly FullHistoryRecord[],
  agentId: string,
  isOmniscient = false
): RuntimeHistoryRecord[] {
  const visible: RuntimeHistoryRecord[] = [];
  for (const rec of fullHistory) {
    if (rec.fromId === agentId) {
      visible.push({
        t: rec.t,
        direction: 'outgoing',
        peerId: rec.toId,
        selfActionId: rec.intendedActionId,
        selfActionIdx: rec.intendedActionIdx,
        costPaid: rec.costPaidBySender,
      });
    } else if (rec.toId === agentId) {
      visible.push({
        t: rec.t,
        direction: 'incoming',
        peerId: rec.fromId,
        observedOpponentActionId: rec.observedActionId,
        observedOpponentActionIdx: rec.observedActionIdx,
        // Strictly Fog-of-War: deliveredValue is post-episode Ground-Truth ONLY (never leaked to runtime policy!)
        ...(isOmniscient ? { oracleOpponentIntendedActionId: rec.intendedActionId } : {}),
      });
    }
  }
  return visible;
}

function remainingBudgetVec(
  budgetMax: number | Record<string, number>,
  spent: Record<string, number>
): Record<string, number> | undefined {
  if (typeof budgetMax === 'number') return undefined;
  const rem: Record<string, number> = {};
  for (const [k, maxVal] of Object.entries(budgetMax)) {
    rem[k] = Math.max(0, maxVal - (spent[k] ?? 0));
  }
  return rem;
}

/**
 * Run a single headless symmetric multi-agent episode.
 */
export function runEpisode(scenario: ScenarioConfig, seed = 42): EpisodeResult {
  const rng = createSeededRng(seed);
  const rawAgents = scenario.agents;
  const n = rawAgents.length;
  if (n < 2) {
    throw new Error('Scenario requires at least 2 agents.');
  }

  // Compute true population marginal prior P_0(s_j = 1) BEFORE sampling (prevents P0 Axiom 3 belief leak!)
  const marginalPriors: Record<string, number> = {};
  for (const raw of rawAgents) {
    if (!raw.populationPool || raw.populationPool.length === 0) {
      marginalPriors[raw.id] = raw.fixedTrueState !== undefined ? raw.fixedTrueState : raw.priorState1;
    } else {
      const totalWeight = raw.populationPool.reduce((acc, v) => acc + Math.max(0, v.weight), 0);
      if (totalWeight <= 0) {
        marginalPriors[raw.id] = raw.fixedTrueState !== undefined ? raw.fixedTrueState : raw.priorState1;
      } else {
        let weightedPrior = 0;
        for (const item of raw.populationPool) {
          const w = Math.max(0, item.weight) / totalWeight;
          const pVal =
            item.variant.fixedTrueState !== undefined
              ? item.variant.fixedTrueState
              : item.variant.priorState1 !== undefined
              ? item.variant.priorState1
              : raw.fixedTrueState !== undefined
              ? raw.fixedTrueState
              : raw.priorState1;
          weightedPrior += w * pVal;
        }
        marginalPriors[raw.id] = weightedPrior;
      }
    }
  }

  // Resolve heterogeneous population mixture pool P_0(omega_j) per agent slot at episode start
  const agents = rawAgents.map((ag) => {
    if (!ag.populationPool || ag.populationPool.length === 0) return ag;
    const totalWeight = ag.populationPool.reduce((acc, v) => acc + Math.max(0, v.weight), 0);
    if (totalWeight <= 0) return ag;
    const u = rng() * totalWeight;
    let cum = 0;
    let chosen = ag.populationPool[ag.populationPool.length - 1];
    for (const item of ag.populationPool) {
      cum += Math.max(0, item.weight);
      if (u < cum) {
        chosen = item;
        break;
      }
    }
    return {
      ...ag,
      ...chosen.variant,
      id: ag.id,
      outKernel: chosen.variant.outKernel ?? ag.outKernel,
      inKernel: chosen.variant.inKernel ?? ag.inKernel,
      assumedKernel: chosen.variant.assumedKernel ?? ag.assumedKernel,
      actionSpace: chosen.variant.actionSpace ?? ag.actionSpace,
      objective: chosen.variant.objective ?? ag.objective,
      policyFn: chosen.variant.policyFn ?? ag.policyFn,
    };
  });

  // Optional without-replacement anonymous permutation (concrete entities guaranteed to exist; priors derived from exact group composition)
  if (scenario.shuffleGroupIds && scenario.shuffleGroupIds.length > 1) {
    const groupIndices = scenario.shuffleGroupIds
      .map((id) => agents.findIndex((a) => a.id === id))
      .filter((idx) => idx >= 0);
    if (groupIndices.length > 1) {
      let sumPrior = 0;
      for (const idx of groupIndices) {
        const ag = agents[idx];
        sumPrior += ag.fixedTrueState !== undefined ? (ag.fixedTrueState > 0 ? 1 : 0) : ag.priorState1;
      }
      const groupPrior = sumPrior / groupIndices.length;
      for (const idx of groupIndices) {
        marginalPriors[agents[idx].id] = groupPrior;
      }
      const payloads = groupIndices.map((idx) => ({
        fixedTrueState: agents[idx].fixedTrueState,
        priorState1: agents[idx].priorState1,
        outKernel: agents[idx].outKernel,
        inKernel: agents[idx].inKernel,
        policyId: agents[idx].policyId,
        policyFn: agents[idx].policyFn,
        objective: agents[idx].objective,
      }));
      for (let i = payloads.length - 1; i > 0; i--) {
        const j = Math.floor(rng() * (i + 1));
        const tmp = payloads[i];
        payloads[i] = payloads[j];
        payloads[j] = tmp;
      }
      for (let k = 0; k < groupIndices.length; k++) {
        const idx = groupIndices[k];
        agents[idx] = {
          ...agents[idx],
          fixedTrueState: payloads[k].fixedTrueState,
          priorState1: payloads[k].priorState1,
          outKernel: payloads[k].outKernel,
          inKernel: payloads[k].inKernel,
          policyId: payloads[k].policyId,
          policyFn: payloads[k].policyFn,
          objective: payloads[k].objective,
        };
      }
    }
  }

  const K = agents[0].actionSpace.length;
  for (const ag of agents) {
    if (ag.actionSpace.length !== K) {
      throw new Error(
        `All agents must share isomorphic generalized K-action space size (${K}), got ${ag.actionSpace.length} for ${ag.id}.`
      );
    }
  }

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
        // Strictly use pre-sampling population marginal prior (zero leakage of sampled variant!)
        beliefs[peer.id] = marginalPriors[peer.id];
      }
    }
    const isVecBudget = typeof ag.budgetMax !== 'number';
    const vecMax = isVecBudget ? { ...(ag.budgetMax as Record<string, number>) } : undefined;
    const vecSpent = isVecBudget
      ? Object.fromEntries(Object.keys(vecMax!).map((k) => [k, 0]))
      : undefined;
    return {
      id: ag.id,
      trueState,
      selfValueBonus: 0,
      runtimeOutKernel: { ...ag.outKernel },
      budgetMax: scalarTotal(ag.budgetMax),
      budgetSpent: 0,
      budgetVecMax: vecMax,
      budgetVecSpent: vecSpent,
      terminated: false,
      stepsActive: 0,
      beliefs,
    };
  });

  const agentById = new Map(agents.map((a, idx) => [a.id, { config: a, idx }]));
  const fullHistory: FullHistoryRecord[] = [];
  let roundsPlayed = 0;

  // Subjective reference action indices for auxiliary Bayesian update (high vs low signal)
  const assumedHighIdx = Math.min(K - 1, Math.max(0, K - 2)); // e.g. 'probe' (idx 2 for K=4)
  const assumedLowIdx = Math.min(K - 1, 1);                   // e.g. 'idle'  (idx 1 for K=4)

  for (let t = 0; t < scenario.horizonT; t++) {
    // Natural termination: stop if no active decision-makers remain (zero-overhead background bypass)
    const activeDecisionMakers = states.filter(
      (s, idx) => !s.terminated && Boolean(agents[idx].policyFn)
    ).length;
    if (activeDecisionMakers === 0) break;
    roundsPlayed = t + 1;

    const pendingActions: Array<{
      senderIdx: number;
      targetIdx: number;
      actionIdx: number;
    }> = [];

    for (let i = 0; i < n; i++) {
      const st = states[i];
      if (st.terminated) continue;

      const agCfg = agents[i];
      // Zero-overhead background bypass: if an agent has no policyFn or zero budget & no zero-cost action, skip
      const policyFn = agCfg.policyFn;
      if (!policyFn) {
        continue;
      }

      const isOmniscient = agCfg.visibility === 'omniscient';
      const oraclePeerTrueStates: Record<string, number> | undefined = isOmniscient
        ? Object.fromEntries(states.filter((p) => p.id !== st.id).map((p) => [p.id, p.trueState]))
        : undefined;

      const currentVecRem = st.budgetVecMax
        ? Object.fromEntries(
            Object.entries(st.budgetVecMax).map(([k, maxV]) => [
              k,
              Math.max(0, maxV - (st.budgetVecSpent?.[k] ?? 0)),
            ])
          )
        : undefined;

      const selfState: AgentRuntimeSelfState = {
        id: st.id,
        selfTrueState: st.trueState,
        t,
        budgetMax: st.budgetMax,
        budgetSpent: st.budgetSpent,
        budgetRem: Math.max(0, st.budgetMax - st.budgetSpent),
        ...(currentVecRem ? { budgetVecRem: { ...currentVecRem } } : {}),
        beliefs: { ...st.beliefs },
        terminated: st.terminated,
        ...(oraclePeerTrueStates ? { oraclePeerTrueStates } : {}),
      };

      const context: RuntimeContext = {
        horizonT: scenario.horizonT,
        actionSpace: agCfg.actionSpace,
        peerIds: agents.filter((p) => p.id !== agCfg.id).map((p) => p.id),
      };

      const visibleHistory = buildRuntimeHistoryWhitelist(fullHistory, st.id, isOmniscient);
      const rawDecision = policyFn(selfState, visibleHistory, context);
      const decisions = Array.isArray(rawDecision) ? rawDecision : [rawDecision];

      let roundBudgetRem = st.budgetMax - st.budgetSpent;
      const seenTargetsThisRound = new Set<string>();
      for (const decision of decisions) {
        if (seenTargetsThisRound.has(decision.targetId)) {
          continue; // Prevent duplicate actions to the same peer within the same round t
        }
        seenTargetsThisRound.add(decision.targetId);

        const targetEntry = agentById.get(decision.targetId);
        if (!targetEntry || targetEntry.idx === i) {
          throw new Error(`Agent ${agCfg.id} returned invalid targetId "${decision.targetId}".`);
        }

        // If target already disengaged (isTerminal), skip interaction with that disengaged peer
        if (states[targetEntry.idx].terminated) {
          continue;
        }

        let chosenAction = agCfg.actionSpace.find((a) => a.id === decision.actionId);
        if (!chosenAction) {
          throw new Error(`Agent ${agCfg.id} returned unknown actionId "${decision.actionId}".`);
        }

        // Enforce hard shared budget constraint (scalar or per-dimension vector) across all simultaneous actions
        if (!canAfford(chosenAction.cost, roundBudgetRem, currentVecRem)) {
          const affordable = [...agCfg.actionSpace]
            .filter((a) => canAfford(a.cost, roundBudgetRem, currentVecRem))
            .sort((a, b) => scalarTotal(a.cost) - scalarTotal(b.cost));
          if (affordable.length === 0) {
            st.terminated = true;
            break;
          }
          chosenAction = affordable[0];
        }

        roundBudgetRem -= deductCost(chosenAction.cost, undefined, currentVecRem);
        pendingActions.push({
          senderIdx: i,
          targetIdx: targetEntry.idx,
          actionIdx: chosenAction.index,
        });

        if (chosenAction.isTerminal) break;
      }
    }

    // Execute all pending actions through the 3-stage Energy-Field Softmax channel
    for (const act of pendingActions) {
      const senderCfg = agents[act.senderIdx];
      const receiverCfg = agents[act.targetIdx];
      const senderState = states[act.senderIdx];
      const receiverState = states[act.targetIdx];
      const actionSpec = senderCfg.actionSpace[act.actionIdx];

      // P0 Fix: Zero-cost terminal disengage actions (or explicit bypassChannel) bypass noisy channel
      // so `withdraw` cannot freeload into a positive action via random noise.
      let observedIdx: number;
      if (actionSpec.bypassChannel || (actionSpec.isTerminal && isZeroCost(actionSpec.cost))) {
        observedIdx = actionSpec.index;
      } else {
        const effOutKernel = senderCfg.outKernelFn
          ? senderCfg.outKernelFn({
              t,
              budgetRem: Math.max(0, senderState.budgetMaxScalar - senderState.budgetSpent),
              budgetVecRem: remainingBudgetVec(senderCfg.budgetMax, senderState.budgetVecSpent),
              baseKernel: senderState.runtimeOutKernel,
            })
          : senderState.runtimeOutKernel;
        const receiverState = states[receiverIdx];
        const effInKernel = receiverCfg.inKernelFn
          ? receiverCfg.inKernelFn({
              t,
              budgetRem: Math.max(0, receiverState.budgetMaxScalar - receiverState.budgetSpent),
              budgetVecRem: remainingBudgetVec(receiverCfg.budgetMax, receiverState.budgetVecSpent),
              baseKernel: receiverCfg.inKernel,
            })
          : receiverCfg.inKernel;

        const probs = computeEffectiveObservationDist(
          actionSpec.index,
          actionSpec.penetration,
          effOutKernel,
          scenario.environment.baseKernel,
          effInKernel,
          K
        );
        // Single discrete random sampling (strictly no argmax)
        observedIdx = sampleDiscrete(probs, rng);
      }
      const observedSpec = receiverCfg.actionSpace[observedIdx];

      // Apply optional template-defined self-directed effects (with optional diminishing returns above anchor)
      if (actionSpec.selfEffects) {
        if (actionSpec.selfEffects.deltaOutBeta && senderState.runtimeOutKernel.enabled) {
          const curBeta = senderState.runtimeOutKernel.beta ?? 0;
          const anchor = actionSpec.selfEffects.diminishingAnchor;
          const effDelta =
            anchor !== undefined && curBeta > anchor
              ? actionSpec.selfEffects.deltaOutBeta / (1 + (curBeta - anchor))
              : actionSpec.selfEffects.deltaOutBeta;
          senderState.runtimeOutKernel = {
            ...senderState.runtimeOutKernel,
            beta: curBeta + effDelta,
          };
        }
        if (actionSpec.selfEffects.deltaSelfValue) {
          senderState.selfValueBonus += actionSpec.selfEffects.deltaSelfValue;
        }
      }

      const paidScalar = deductCost(actionSpec.cost, senderState.budgetVecSpent);
      senderState.budgetSpent += paidScalar;
      senderState.stepsActive += 1;

      // Natural disengage via generic `isTerminal` property (zero hardcoded STOP branch)
      if (actionSpec.isTerminal) {
        senderState.terminated = true;
      }

      // Smooth similarity-attenuated delivered value: V_delivered = S[a][a_hat] * V_sender(a)
      // Prevents noise from creating value out of thin air (idle -> 0) while preserving smooth boundary attenuation
      let deliveredVal: number | Record<string, number> | undefined = undefined;
      if (actionSpec.outputValue !== undefined) {
        const simMatrix =
          scenario.environment.baseKernel.S ??
          senderCfg.outKernel?.S ??
          receiverCfg.inKernel?.S;
        const atten = simMatrix
          ? (simMatrix[actionSpec.index]?.[observedIdx] ?? 0)
          : observedIdx === actionSpec.index
          ? 1
          : 0;
        if (typeof actionSpec.outputValue === 'number') {
          deliveredVal = actionSpec.outputValue * atten;
        } else {
          const scaled: Record<string, number> = {};
          for (const [k, v] of Object.entries(actionSpec.outputValue)) {
            scaled[k] = v * atten;
          }
          deliveredVal = scaled;
        }
      }

      fullHistory.push({
        t,
        fromId: senderCfg.id,
        toId: receiverCfg.id,
        intendedActionId: actionSpec.id,
        intendedActionIdx: actionSpec.index,
        observedActionId: observedSpec.id,
        observedActionIdx: observedIdx,
        costPaidBySender: paidScalar,
        ...(deliveredVal !== undefined ? { deliveredValue: deliveredVal } : {}),
      });

      // Subjective Bayesian update using ONLY receiver's own assumedKernel & assumedSignalMap
      const rHighIdx = receiverCfg.assumedSignalMap?.highIdx ?? assumedHighIdx;
      const rLowIdx = receiverCfg.assumedSignalMap?.lowIdx ?? assumedLowIdx;
      receiverState.beliefs[senderCfg.id] = subjectiveBayesianUpdate(
        receiverState.beliefs[senderCfg.id],
        observedIdx,
        rHighIdx,
        rLowIdx,
        receiverCfg.assumedKernel ?? DEFAULT_SUBJECTIVE_KERNEL,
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
      selfValueBonus: st.selfValueBonus,
      budgetMax: st.budgetMax,
      budgetSpent: st.budgetSpent,
      budgetRem: Math.max(0, st.budgetMax - st.budgetSpent),
      ...(st.budgetVecSpent ? { budgetVecSpent: { ...st.budgetVecSpent } } : {}),
      terminated: st.terminated,
      peerTrueStates,
    };

    const won = agCfg.objective.successCondition(fullHistory, finalState);
    const score = agCfg.objective.utilityFn(fullHistory, finalState);
    const ruined = agCfg.objective.ruinCondition
      ? agCfg.objective.ruinCondition(fullHistory, finalState)
      : false;
    const ruinReason = won
      ? null
      : agCfg.objective.ruinReason
      ? agCfg.objective.ruinReason(fullHistory, finalState)
      : ruined
      ? '翻车失败'
      : '时间/预算耗尽';

    settlements[st.id] = {
      agentId: st.id,
      score,
      won,
      ruined,
      ruinReason,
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

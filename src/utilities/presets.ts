/**
 * Pluggable Utility Function Library (Zero UI Dependencies)
 *
 * Replaces hardcoded alpha_i / lambda_i with composable AgentObjective factories.
 */

import { AgentFinalState, AgentObjective, FullHistoryRecord } from '../core/types.js';

/**
 * Helper: checks whether focal agent committed to a peer whose trueState === 1
 * AND that peer observed at least a positive signal (e.g. observedActionId === 'commit' or 'probe').
 */
export function didSucceedOnHighValuePeer(
  history: readonly FullHistoryRecord[],
  finalState: AgentFinalState,
  commitActionId = 'commit'
): boolean {
  return history.some(
    (rec) =>
      rec.fromId === finalState.id &&
      rec.intendedActionId === commitActionId &&
      rec.observedActionId === commitActionId &&
      finalState.peerTrueStates[rec.toId] === 1
  );
}

/**
 * Helper: checks whether focal agent committed to a low-value peer (trueState === 0)
 * or had its commit misread while paying high cost.
 */
export function didRuinOnLowValuePeer(
  history: readonly FullHistoryRecord[],
  finalState: AgentFinalState,
  commitActionId = 'commit'
): boolean {
  return history.some(
    (rec) =>
      rec.fromId === finalState.id &&
      rec.intendedActionId === commitActionId &&
      finalState.peerTrueStates[rec.toId] === 0
  );
}

/**
 * 1. Expected-Value Utility (期望派)
 * Score = (won ? winReward : 0) - costWeight * budgetSpent
 */
export function createExpectedValueObjective(
  winReward = 100,
  costWeight = 1.0,
  commitActionId = 'commit'
): AgentObjective {
  const successCondition = (h: readonly FullHistoryRecord[], f: AgentFinalState) =>
    didSucceedOnHighValuePeer(h, f, commitActionId);
  const ruinCondition = (h: readonly FullHistoryRecord[], f: AgentFinalState) =>
    didRuinOnLowValuePeer(h, f, commitActionId);
  return {
    successCondition,
    ruinCondition,
    utilityFn: (h, f) => {
      const won = successCondition(h, f);
      return (won ? winReward : 0) - costWeight * f.budgetSpent;
    },
  };
}

/**
 * 2. Cliff Risk-Averse Utility (风险厌恶断崖派)
 * Imposes a severe cliff penalty if the agent commits to a low-value peer (ruin).
 */
export function createCliffRiskAverseObjective(
  winReward = 100,
  ruinPenalty = 120,
  costWeight = 1.0,
  commitActionId = 'commit'
): AgentObjective {
  const successCondition = (h: readonly FullHistoryRecord[], f: AgentFinalState) =>
    didSucceedOnHighValuePeer(h, f, commitActionId);
  const ruinCondition = (h: readonly FullHistoryRecord[], f: AgentFinalState) =>
    didRuinOnLowValuePeer(h, f, commitActionId);
  return {
    successCondition,
    ruinCondition,
    utilityFn: (h, f) => {
      const won = successCondition(h, f);
      const ruined = ruinCondition(h, f);
      return (won ? winReward : 0) - (ruined ? ruinPenalty : 0) - costWeight * f.budgetSpent;
    },
  };
}

/**
 * 3. Long-Term Cumulative Utility (长期累计派)
 * Rewards every round of sustained mutual positive interaction with a high-value peer,
 * minus cumulative resource expenditure.
 */
export function createLongTermCumulativeObjective(
  perRoundReward = 25,
  costWeight = 1.0,
  positiveActionIds: readonly string[] = ['probe', 'commit']
): AgentObjective {
  const successCondition = (h: readonly FullHistoryRecord[], f: AgentFinalState) =>
    h.some(
      (rec) =>
        rec.fromId === f.id &&
        positiveActionIds.includes(rec.observedActionId) &&
        f.peerTrueStates[rec.toId] === 1
    );
  return {
    successCondition,
    utilityFn: (h, f) => {
      let reward = 0;
      for (const rec of h) {
        if (
          rec.fromId === f.id &&
          positiveActionIds.includes(rec.observedActionId) &&
          f.peerTrueStates[rec.toId] === 1
        ) {
          reward += perRoundReward;
        }
      }
      return reward - costWeight * f.budgetSpent;
    },
  };
}

/**
 * 4. Neutral Passive Objective (for DummyPassivePolicy peer agents)
 */
export function createNeutralObjective(): AgentObjective {
  return {
    successCondition: () => false,
    utilityFn: (_h, f) => -f.budgetSpent,
  };
}

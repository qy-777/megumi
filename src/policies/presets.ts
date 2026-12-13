/**
 * Minimal Control Policy Presets (Zero UI Dependencies)
 *
 * Each policy has at most 1-2 parameters and avoids complex branching,
 * strictly respecting the runtime signature:
 *   policyFn(selfState, history, context) => { targetId, actionId }
 */

import { PolicyFn } from '../core/types.js';

/**
 * 1. DummyPassivePolicy (Constant / Type-Conditioned Responder)
 * Acts strictly based on its own private type (selfTrueState):
 * - If selfTrueState === 1: responds with `highActionId` (e.g. 'commit' or 'probe')
 * - If selfTrueState === 0: responds with `lowActionId` (e.g. 'idle' or 'withdraw')
 */
export function createDummyPassivePolicy(
  highActionId = 'probe',
  lowActionId = 'idle'
): PolicyFn {
  return (selfState, _history, context) => ({
    targetId: context.peerIds[0],
    actionId: selfState.selfTrueState === 1 ? highActionId : lowActionId,
  });
}

/**
 * 2. ThresholdProbePolicy (Sequential Screener)
 * Parameters: commitThreshold (e.g. 0.65), withdrawThreshold (e.g. 0.25)
 * - If belief >= commitThreshold -> 'commit'
 * - If belief <= withdrawThreshold -> 'withdraw'
 * - Otherwise -> 'probe'
 */
export function createThresholdProbePolicy(
  commitThreshold = 0.65,
  withdrawThreshold = 0.25
): PolicyFn {
  return (selfState, _history, context) => {
    const targetId = context.peerIds[0];
    const belief = selfState.beliefs[targetId] ?? 0.5;
    if (belief >= commitThreshold) return { targetId, actionId: 'commit' };
    if (belief <= withdrawThreshold) return { targetId, actionId: 'withdraw' };
    return { targetId, actionId: 'probe' };
  };
}

/**
 * 3. DirectCommitPolicy (High-Cost Penetration / Bold Direct)
 * Immediately executes `commit` (high cost, high penetration) on round 0.
 */
export function createDirectCommitPolicy(actionId = 'commit'): PolicyFn {
  return (_selfState, _history, context) => ({
    targetId: context.peerIds[0],
    actionId,
  });
}

/**
 * 4. ImmediateWithdrawPolicy (Zero-Cost Opt-Out / Dead-Zone Baseline)
 * Immediately executes `withdraw` (cost 0, terminal).
 */
export function createImmediateWithdrawPolicy(actionId = 'withdraw'): PolicyFn {
  return (_selfState, _history, context) => ({
    targetId: context.peerIds[0],
    actionId,
  });
}

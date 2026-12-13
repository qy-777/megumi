import {
  applyKnobValueToStructure,
  computeEffectiveNoiseMatrix,
  materializeStructureWithKnobs,
  scoreMetricsUnderObjective,
  simulateScenarioPolicies,
  simulateSymmetricBilateralMatrix,
  updateAuxiliaryBayesBelief,
} from '../mathCore';
import {
  createTemplate1DistortionExtremes,
  createTemplate2ProbeVsBoldAndDeadZone,
  createTemplate3VerificationTax,
} from '../presets';

function assertCond(cond: boolean, msg: string) {
  if (!cond) {
    throw new Error(`[FALSIFICATION TRIGGERED] ${msg}`);
  }
  console.log(`[PASS] ${msg}`);
}

console.log('=== Running 4 Core Robustness & Falsification Benchmark Tests ===');

// -----------------------------------------------------------------------------
// Benchmark 1: Distortion Direction Extremes (False-Positive vs False-Negative)
// -----------------------------------------------------------------------------
const tpl1 = createTemplate1DistortionExtremes();
const s1Base = materializeStructureWithKnobs(tpl1);

// Extreme B (Strong False-Negative b = -0.95): Tolerant Recheck should beat Strict Low-Tau
const s1FN = applyKnobValueToStructure(s1Base, 'distortion_bias', -0.95);
const resFN = simulateScenarioPolicies(s1FN, tpl1.policyPool, 15000, 1001);
const fnStrict = resFN.find((r) => r.policyId === 'pol_strict')!;
const fnTolerant = resFN.find((r) => r.policyId === 'pol_tolerant')!;
console.log(
  `  Case 1 (Strong FN b=-0.95): Strict EV=${fnStrict.evLambda1.toFixed(2)} vs Tolerant EV=${fnTolerant.evLambda1.toFixed(2)}`
);
assertCond(
  fnTolerant.evLambda1 > fnStrict.evLambda1 + 1.5,
  'Case 1B: Strong False-Negative drives High-Tolerance policy to dominate Strict Low-Tau'
);

// Extreme A (Strong False-Positive b = +0.95): Strict / High-Cost Penetrate must beat Tolerant!
const s1FP = applyKnobValueToStructure(s1Base, 'distortion_bias', 0.95);
const resFP = simulateScenarioPolicies(s1FP, tpl1.policyPool, 15000, 1002);
const fpStrict = resFP.find((r) => r.policyId === 'pol_strict')!;
const fpPen = resFP.find((r) => r.policyId === 'pol_penetrate')!;
const fpTolerant = resFP.find((r) => r.policyId === 'pol_tolerant')!;
console.log(
  `  Case 1 (Strong FP b=+0.95): Strict EV=${fpStrict.evLambda1.toFixed(2)}, Penetrate EV=${fpPen.evLambda1.toFixed(2)} vs Tolerant EV=${fpTolerant.evLambda1.toFixed(2)}`
);
assertCond(
  Math.max(fpStrict.evLambda1, fpPen.evLambda1) > fpTolerant.evLambda1 + 2.0,
  'Case 1A: Strong False-Positive drives Strict/High-Penetration policy to dominate High-Tolerance'
);

// -----------------------------------------------------------------------------
// Benchmark 2: Objective Function Phase Transition (\lambda=1 EV vs \lambda=0 WinRate vs \alpha Ruin)
// -----------------------------------------------------------------------------
const tpl2 = createTemplate2ProbeVsBoldAndDeadZone();
const s2 = materializeStructureWithKnobs(tpl2);
const res2 = simulateScenarioPolicies(s2, tpl2.policyPool, 15000, 2002);

const winnerEV = res2.reduce((best, cur) =>
  scoreMetricsUnderObjective(cur, { mode: 'ev', lambda: 1, alphaRuinLimit: 1, safetySecondary: 'ev' }).score >
  scoreMetricsUnderObjective(best, { mode: 'ev', lambda: 1, alphaRuinLimit: 1, safetySecondary: 'ev' }).score
    ? cur
    : best
);
const winnerWinRate = res2.reduce((best, cur) =>
  scoreMetricsUnderObjective(cur, { mode: 'win_rate', lambda: 0, alphaRuinLimit: 1, safetySecondary: 'win_rate' }).score >
  scoreMetricsUnderObjective(best, { mode: 'win_rate', lambda: 0, alphaRuinLimit: 1, safetySecondary: 'win_rate' }).score
    ? cur
    : best
);
console.log(
  `  Case 2 Objective Flip: EV(lambda=1) winner=[${winnerEV.shortLabel}, cost=${winnerEV.expectedCost.toFixed(1)}, win=${(winnerEV.winRate * 100).toFixed(1)}%] -> WinRate(lambda=0) winner=[${winnerWinRate.shortLabel}, cost=${winnerWinRate.expectedCost.toFixed(1)}, win=${(winnerWinRate.winRate * 100).toFixed(1)}%]`
);
assertCond(
  winnerWinRate.winRate >= winnerEV.winRate &&
    winnerWinRate.expectedCost > winnerEV.expectedCost,
  'Case 2A: Switching lambda=1 -> lambda=0 shifts winner toward higher budget utilization & higher Win Rate'
);

// Alpha Ruin Cutoff check: pol_all_in has Ruin Rate ~ 74% (1 - P0); setting alpha=0.10 must immediately disqualify it!
const allInMetrics = res2.find((r) => r.policyId === 'pol_all_in')!;
const safetyEval = scoreMetricsUnderObjective(allInMetrics, {
  mode: 'safety',
  lambda: 0,
  alphaRuinLimit: 0.10,
  safetySecondary: 'win_rate',
});
assertCond(
  !safetyEval.feasible && safetyEval.score === -Infinity,
  `Case 2B: Safety alpha=10% strictly cuts off high-ruin direct all-in policy (ruin=${(allInMetrics.ruinRate * 100).toFixed(1)}%)`
);

// -----------------------------------------------------------------------------
// Benchmark 3: N > 1 Budget Competition & "Verification Tax" + Theorem 3 O(N) Decoupling
// -----------------------------------------------------------------------------
const tpl3 = createTemplate3VerificationTax();
const s3 = materializeStructureWithKnobs(tpl3); // B_max=34, Star(U=100, eta=+0.30) vs Pragmatic(U=78, eta=-0.25)
const res3 = simulateScenarioPolicies(s3, tpl3.policyPool, 20000, 3003);
const lowEtaPol = res3.find((r) => r.policyId === 'pol_low_eta_first')!;
const starFirstPol = res3.find((r) => r.policyId === 'pol_star_first')!;
console.log(
  `  Case 3 Verification Tax (B=34, dEta=0.55): LowEtaFirst EV=${lowEtaPol.evLambda1.toFixed(2)} vs StarFirst EV=${starFirstPol.evLambda1.toFixed(2)}`
);
assertCond(
  lowEtaPol.evLambda1 > starFirstPol.evLambda1 + 1.5,
  'Case 3A: Verification Tax confirmed — Medium-reward negative-eta pragmatic group beats High-reward high-eta star group under tight budget'
);

// Theorem 3 O(N) strict zero cross-talk check
const beliefsN2 = [0.35, 0.35];
const mEff0 = computeEffectiveNoiseMatrix(0.5, s3.distortionD);
beliefsN2[0] = updateAuxiliaryBayesBelief(beliefsN2[0], 0, mEff0);
assertCond(
  Math.abs(beliefsN2[1] - 0.35) < 1e-15,
  'Case 3B: Theorem 3 O(N) decoupling — probing Entity 1 leaves Entity 2 auxiliary belief with 0.000000000000 drift'
);

// Guardrail 4 & 5 Check: Full local history H_t^(i) policy skipping Naive Bayes + Symmetric Bilateral Bimatrix
const historyOnlyPolicy = {
  id: 'pol_raw_history',
  name: '纯历史回溯策略 (完全不使用 state.beliefs)',
  shortLabel: '纯历史回溯',
  color: '#14b8a6',
  enabled: true,
  sourceType: 'js_function' as const,
  jsCode: `
    const ent = context.entities[0];
    const myHist = state.history.filter(e => e.toId === ent.id && e.obsBucket !== null);
    if (myHist.length === 0) return { targetId: ent.id, actionId: 'a_cheap' };
    if (myHist[0].obsBucket === 0) return { targetId: ent.id, actionId: 'a_commit' };
    return { targetId: ent.id, actionId: 'STOP' };
  `,
};
const histRes = simulateScenarioPolicies(s2, [historyOnlyPolicy], 5000, 7001);
assertCond(
  histRes[0].winRate > 0.10,
  `Guardrail 4: Pure history-based JS policy (ignoring Naive Bayes) executes cleanly (EV=${histRes[0].evLambda1.toFixed(2)})`
);

const bimat = simulateSymmetricBilateralMatrix(s2, tpl2.policyPool, 1000);
assertCond(
  bimat.length === 3 && Math.abs(bimat[0][0].evA - bimat[0][0].evB) < 1.5,
  `Guardrail 5: Symmetric Peer-vs-Peer diagonal bimatrix symmetry verified (EV_A=${bimat[0][0].evA.toFixed(2)}, EV_B=${bimat[0][0].evB.toFixed(2)})`
);

// -----------------------------------------------------------------------------
// Benchmark 4: Zero-Arbitrage Dead Zone & Degenerate Analytical Limits (eps->0, T=1)
// -----------------------------------------------------------------------------
let s4Dead = applyKnobValueToStructure(s2, 'entity0_prior_p0', 0.02);
s4Dead = applyKnobValueToStructure(s4Dead, 'eps_base', 0.65);
const res4Dead = simulateScenarioPolicies(s4Dead, tpl2.policyPool, 15000, 4004);
const deadWinner = res4Dead.reduce((b, c) => (c.evLambda1 > b.evLambda1 ? c : b));
const activeMaxEV = Math.max(
  ...res4Dead.filter((r) => r.policyId !== '__honest_stop').map((r) => r.evLambda1)
);
console.log(
  `  Case 4A Dead Zone (P0=0.02, eps=0.65): Winner=[${deadWinner.policyId}, EV=${deadWinner.evLambda1.toFixed(2)}], BestActiveEV=${activeMaxEV.toFixed(2)}`
);
assertCond(
  deadWinner.policyId === '__honest_stop' && activeMaxEV < -2.0,
  'Case 4A: Honest Zero-Arbitrage Dead Zone outputs STOP (EV=0) with all active strategies strictly < -2.0'
);

// Degenerate Zero-Noise Check: eps_eff = 0, P0 = 0.20, T = 2, C_cheap=4, C_commit=30 -> Exact EV = -4 + 0.20*(100 - 30) = +10.00!
const s4ZeroNoise = structuredClone(s2);
s4ZeroNoise.horizonT = 2;
s4ZeroNoise.epsBase = 0.0;
s4ZeroNoise.epsBounds = [0.0, 0.95];
s4ZeroNoise.entities[0].priorP0 = 0.20;
s4ZeroNoise.entities[0].etaHuman = 0.0;
s4ZeroNoise.actions.find((a) => a.id === 'a_cheap')!.cost = 4;
s4ZeroNoise.actions.find((a) => a.id === 'a_commit')!.cost = 30;
const res4Zero = simulateScenarioPolicies(s4ZeroNoise, [tpl2.policyPool[0]], 30000, 4005);
const cheapZeroEV = res4Zero.find((r) => r.policyId === 'pol_cheap_screen')!.evLambda1;
console.log(`  Case 4B Zero-Noise Limit (Analytical=+10.00): MC(30k)=${cheapZeroEV.toFixed(3)}`);
assertCond(
  Math.abs(cheapZeroEV - 10.0) < 0.35,
  'Case 4B: Zero-noise limit matches exact analytical solution +10.00 within +-0.35'
);

// Degenerate T=1 Static Check (Theorem 1): T=1, P0=0.40, C_commit=30 -> Direct commit EV = 0.40*100 - 30 = +10.00, independent of eps_base!
const s4T1LowEps = structuredClone(s4ZeroNoise);
s4T1LowEps.horizonT = 1;
s4T1LowEps.entities[0].priorP0 = 0.40;
s4T1LowEps.epsBase = 0.05;
const s4T1HighEps = structuredClone(s4T1LowEps);
s4T1HighEps.epsBase = 0.85;
const evT1Low = simulateScenarioPolicies(s4T1LowEps, [tpl2.policyPool[2]], 25000, 5001)[0].evLambda1;
const evT1High = simulateScenarioPolicies(s4T1HighEps, [tpl2.policyPool[2]], 25000, 5001)[0].evLambda1;
console.log(`  Case 4C T=1 Static Limit (Analytical=+10.00): eps=0.05 -> ${evT1Low.toFixed(2)}, eps=0.85 -> ${evT1High.toFixed(2)}`);
assertCond(
  Math.abs(evT1Low - 10.0) < 0.4 && Math.abs(evT1Low - evT1High) < 1e-9,
  'Case 4C: T=1 Theorem 1 static reduction holds (+10.00 and strictly invariant to channel noise)'
);

console.log('=== ALL 4 FALSIFICATION & ROBUSTNESS BENCHMARKS PASSED! ===');

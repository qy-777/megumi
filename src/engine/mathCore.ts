import {
  BilateralMatchupCell,
  CompiledPolicyFn,
  DiscreteActionDef,
  InteractionHistoryEvent,
  ObjectiveConfig,
  PolicyDefinition,
  PolicyRuntimeContext,
  PolicyRuntimeState,
  RawPolicySimMetrics,
  ScenarioTemplate,
  TemplateStructure,
} from './types';

export function clip(val: number, minV: number, maxV: number): number {
  return Math.min(maxV, Math.max(minV, val));
}

export function normalizeRow3(row: number[]): [number, number, number] {
  const c0 = Math.max(0, row[0] ?? 0);
  const c1 = Math.max(0, row[1] ?? 0);
  const c2 = Math.max(0, row[2] ?? 0);
  const s = c0 + c1 + c2;
  if (s <= 1e-12) return [0, 1, 0];
  return [c0 / s, c1 / s, c2 / s];
}

export function buildDistortionMatrixFromBias(b: number): number[][] {
  const pFP = Math.max(0, Math.min(1, b));
  const pFN = Math.max(0, Math.min(1, -b));

  const row0 = normalizeRow3([
    0.75 * pFP + 0.10 * (1 - pFP) * (1 - pFN),
    0.20 * pFP + 0.65 * (1 - Math.abs(b)) + 0.50 * pFN,
    0.05 * pFP + 0.25 * (1 - Math.abs(b)) + 0.50 * pFN,
  ]);
  const row1 = normalizeRow3([0.20, 0.60, 0.20]);
  const row2 = normalizeRow3([
    0.55 * pFP + 0.25 * (1 - Math.abs(b)) + 0.02 * pFN,
    0.40 * pFP + 0.65 * (1 - Math.abs(b)) + 0.23 * pFN,
    0.05 * pFP + 0.10 * (1 - pFP) * (1 - pFN) + 0.75 * pFN,
  ]);
  return [row0, row1, row2];
}

/**
 * 铁律 1 & 3: 对称定向含噪成本穿透信道
 * \epsilon_eff(i -> j, a) = clip(\epsilon_base + \eta_i + \eta_j - \delta(C(a)), \epsilon_min, \epsilon_max)
 * 严禁将 \eta_i 合并进 \epsilon_base；支付客观成本换取 \delta(C(a)) 是压缩噪声的唯一合法路径。
 */
export function computeSymmetricEffectiveNoise(
  epsBase: number,
  etaSender: number,
  etaReceiver: number,
  deltaPenetration: number,
  epsBounds: [number, number]
): number {
  return clip(
    epsBase + etaSender + etaReceiver - deltaPenetration,
    epsBounds[0],
    epsBounds[1]
  );
}

export function computeEffectiveNoiseMatrix(
  epsEff: number,
  distortionD: number[][]
): number[][] {
  const oneMinus = 1 - epsEff;
  const M: number[][] = [
    [0, 0, 0],
    [0, 0, 0],
    [0, 0, 0],
  ];
  for (let r = 0; r < 3; r++) {
    const dRow = normalizeRow3(distortionD[r] || [0.25, 0.5, 0.25]);
    for (let c = 0; c < 3; c++) {
      M[r][c] = (r === c ? oneMinus : 0) + epsEff * dRow[c];
    }
  }
  return M;
}

/**
 * 铁律 4: 可选默认辅助统计量 — 单步朴素贝叶斯信念算子
 * (仅供策略按需参考，策略可直接读取 state.history 跳过本算子)
 */
export function updateAuxiliaryBayesBelief(
  priorP: number,
  obsBucket: number,
  Meff: number[][]
): number {
  const likeS1 = Meff[0][obsBucket];
  const likeS0 = Meff[2][obsBucket];
  const num = priorP * likeS1;
  const den = num + (1 - priorP) * likeS0;
  if (den <= 1e-14) return priorP;
  return num / den;
}

export function applyKnobValueToStructure(
  baseStruct: TemplateStructure,
  bindPath: string,
  val: number
): TemplateStructure {
  const s = structuredClone(baseStruct);

  if (bindPath === 'eps_base') {
    s.epsBase = clip(val, 0, 0.98);
  } else if (bindPath === 'budget_max') {
    s.budgetMax = Math.max(0, val);
  } else if (bindPath === 'focal_self_eta') {
    s.focalSelfEta = clip(val, -0.8, 0.8);
  } else if (bindPath === 'horizon_T') {
    s.horizonT = Math.max(1, Math.round(val));
  } else if (bindPath === 'distortion_bias') {
    s.distortionBiasParam = clip(val, -1, 1);
    s.distortionD = buildDistortionMatrixFromBias(s.distortionBiasParam);
  } else if (bindPath === 'all_prior_p0') {
    const p = clip(val, 0.005, 0.99);
    for (const ent of s.entities) ent.priorP0 = p;
  } else if (bindPath === 'entity0_prior_p0') {
    if (s.entities[0]) s.entities[0].priorP0 = clip(val, 0.005, 0.99);
  } else if (bindPath === 'entity0_eta') {
    if (s.entities[0]) s.entities[0].etaHuman = clip(val, -0.8, 0.8);
  } else if (bindPath === 'eta_gap_star_vs_pragmatic') {
    if (s.entities.length >= 2) {
      const basePrag = -0.25;
      s.entities[1].etaHuman = basePrag;
      s.entities[0].etaHuman = clip(basePrag + val, -0.5, 0.75);
    }
  } else if (bindPath === 'star_reward_u') {
    if (s.entities[0]) s.entities[0].rewardU = Math.max(10, val);
  } else if (bindPath === 'pragmatic_reward_u') {
    if (s.entities[1]) s.entities[1].rewardU = Math.max(10, val);
  } else if (bindPath === 'bold_probe_cost') {
    const boldAct = s.actions.find((a) => a.kind === 'probe' && a.deltaPenetration >= 0.2);
    if (boldAct) boldAct.cost = Math.max(1, val);
  } else if (bindPath === 'cheap_probe_cost') {
    const cheapAct = s.actions.find((a) => a.kind === 'probe' && a.deltaPenetration < 0.2);
    if (cheapAct) cheapAct.cost = Math.max(0.5, val);
  } else if (bindPath === 'commit_cost') {
    const cAct = s.actions.find((a) => a.kind === 'commit');
    if (cAct) cAct.cost = Math.max(1, val);
  }

  return s;
}

export function materializeStructureWithKnobs(tpl: ScenarioTemplate): TemplateStructure {
  let s = structuredClone(tpl.templateStructure);
  for (const knob of tpl.exposedKnobs.knobs) {
    s = applyKnobValueToStructure(s, knob.bindPath, knob.value);
  }
  return s;
}

/**
 * 策略编译器: 统一编译为 policyFn(state, context) => { targetId, actionId }
 * 包含 `DummyPassivePolicy` (无记忆零消耗被动响应策略) 及任意完整历史读取策略。
 */
export function compilePolicyToFunction(
  pol: PolicyDefinition,
  struct: TemplateStructure
): { fn: CompiledPolicyFn; compileError?: string } {
  const stopAct = struct.actions.find((a) => a.kind === 'stop')?.id || 'STOP';
  const probeActions = struct.actions
    .filter((a) => a.kind === 'probe')
    .sort((a, b) => a.cost - b.cost);
  const cheapProbe = probeActions[0]?.id || stopAct;
  const deepProbe = probeActions[probeActions.length - 1]?.id || cheapProbe;
  const commitAct = struct.actions.find((a) => a.kind === 'commit')?.id || stopAct;

  if (pol.templateKey === 'DummyPassivePolicy') {
    return {
      fn: () => ({ targetId: '', actionId: stopAct }),
    };
  }

  // 1. Custom JS Function Mode (with full access to `state.history`!)
  if (pol.sourceType === 'js_function' && pol.jsCode) {
    try {
      const rawFn = new Function(
        'state',
        'context',
        `"use strict";\n${pol.jsCode}`
      ) as CompiledPolicyFn;

      const safeWrapper: CompiledPolicyFn = (state, context) => {
        try {
          const out = rawFn(state, context);
          if (!out || typeof out.actionId !== 'string') {
            return { targetId: context.entities[0]?.id || '', actionId: stopAct };
          }
          return {
            targetId: out.targetId || context.entities[0]?.id || '',
            actionId: out.actionId,
          };
        } catch {
          return { targetId: context.entities[0]?.id || '', actionId: stopAct };
        }
      };
      return { fn: safeWrapper };
    } catch (err) {
      return {
        fn: () => ({ targetId: '', actionId: stopAct }),
        compileError: String(err),
      };
    }
  }

  // 2. Low-Code Rule Builder Chain Mode
  if (pol.sourceType === 'rule_chain' && pol.rules && pol.rules.length > 0) {
    const rules = pol.rules;
    const fn: CompiledPolicyFn = (state, context) => {
      const unlockedIndices = context.entities
        .map((_, idx) => idx)
        .filter(
          (idx) =>
            context.entities[idx].id !== state.selfId &&
            !state.lockedIds.includes(context.entities[idx].id)
        );
      if (unlockedIndices.length === 0) {
        return { targetId: '', actionId: stopAct };
      }

      const pickTargetIdx = (selector: string): number => {
        if (selector === 'entity_0' && unlockedIndices.includes(0)) return 0;
        if (selector === 'entity_1' && unlockedIndices.includes(1)) return 1;
        if (selector === 'lowest_eta') {
          return unlockedIndices.reduce((best, idx) =>
            context.entities[idx].eta < context.entities[best].eta ? idx : best
          );
        }
        return unlockedIndices.reduce((best, idx) =>
          state.beliefs[idx] * context.entities[idx].rewardU >
          state.beliefs[best] * context.entities[best].rewardU
            ? idx
            : best
        );
      };

      for (const r of rules) {
        const tIdx = pickTargetIdx(r.targetSelector);
        let lhs = 0;
        if (r.metric === 'max_belief') lhs = state.beliefs[tIdx];
        else if (r.metric === 'min_eta_unprobed') lhs = context.entities[tIdx].eta;
        else if (r.metric === 'step_t') lhs = state.t;
        else if (r.metric === 'budget_rem') lhs = state.budgetRem;
        else if (r.metric === 'fail_streak') lhs = state.negOrAmbStreaks[tIdx];
        else if (r.metric === 'history_len') lhs = state.history.length;

        let matched = false;
        if (r.operator === '>=') matched = lhs >= r.threshold - 1e-9;
        else if (r.operator === '<=') matched = lhs <= r.threshold + 1e-9;
        else if (r.operator === '>') matched = lhs > r.threshold;
        else if (r.operator === '<') matched = lhs < r.threshold;
        else if (r.operator === '==') matched = Math.abs(lhs - r.threshold) < 1e-6;

        if (matched) {
          return {
            targetId: context.entities[tIdx].id,
            actionId: r.actionId,
          };
        }
      }
      return { targetId: context.entities[unlockedIndices[0]].id, actionId: stopAct };
    };
    return { fn };
  }

  // 3. Built-in Parameterized Templates
  const p = pol.params || {};
  const tauHigh = p.tauHigh ?? 0.52;
  const tauLow = p.tauLow ?? 0.14;
  const maxFail = p.maxFailStreak ?? 1;
  const chosenProbe = p.probeActionId || cheapProbe;
  const chosenCommit = p.commitActionId || commitAct;
  const commitCost = struct.actions.find((a) => a.id === chosenCommit)?.cost ?? 25;
  const key = pol.templateKey || 'low_cost_tau';

  const fn: CompiledPolicyFn = (state, context) => {
    const unlocked = context.entities
      .map((e, idx) => ({ e, idx }))
      .filter(({ e }) => e.id !== state.selfId && !state.lockedIds.includes(e.id));
    if (unlocked.length === 0) return { targetId: '', actionId: stopAct };

    const bestCommitCandidate = unlocked.reduce((best, cur) =>
      state.beliefs[cur.idx] * cur.e.rewardU > state.beliefs[best.idx] * best.e.rewardU
        ? cur
        : best
    );

    if (key === 'direct_commit') {
      if (state.budgetRem >= commitCost) {
        return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
      }
      return { targetId: '', actionId: stopAct };
    }

    if (key === 'high_cost_penetrate') {
      const pBest = state.beliefs[bestCommitCandidate.idx];
      if (
        state.budgetRem >= commitCost &&
        (pBest >= tauHigh || (state.t === context.T && pBest >= (p.tauLow ?? 0.32)))
      ) {
        return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
      }
      const viable = unlocked.filter(
        ({ idx }) =>
          (state.probedCounts[idx] === 0 || state.beliefs[idx] >= tauLow) &&
          state.negOrAmbStreaks[idx] <= maxFail
      );
      if (viable.length === 0 || state.t === context.T) {
        return { targetId: '', actionId: stopAct };
      }
      const probeId = p.probeActionId || deepProbe;
      const pCost = context.actions.find((a) => a.id === probeId)?.cost ?? 10;
      if (state.budgetRem < pCost) return { targetId: '', actionId: stopAct };
      const target = viable.reduce((b, c) =>
        state.beliefs[c.idx] * c.e.rewardU > state.beliefs[b.idx] * b.e.rewardU ? c : b
      );
      return { targetId: target.e.id, actionId: probeId };
    }

    if (key === 'low_eta_first') {
      if (
        state.budgetRem >= commitCost &&
        state.beliefs[bestCommitCandidate.idx] >= tauHigh
      ) {
        return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
      }
      const viable = unlocked.filter(
        ({ idx }) =>
          (state.probedCounts[idx] === 0 || state.beliefs[idx] >= tauLow) &&
          state.negOrAmbStreaks[idx] <= maxFail
      );
      if (viable.length === 0) return { targetId: '', actionId: stopAct };
      if (state.t === context.T) {
        if (
          state.budgetRem >= commitCost &&
          state.beliefs[bestCommitCandidate.idx] * bestCommitCandidate.e.rewardU > commitCost
        ) {
          return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
        }
        return { targetId: '', actionId: stopAct };
      }
      const lowestEtaTarget = viable.reduce((b, c) =>
        c.e.eta < b.e.eta - 1e-6
          ? c
          : Math.abs(c.e.eta - b.e.eta) <= 1e-6 &&
            state.beliefs[c.idx] * c.e.rewardU > state.beliefs[b.idx] * b.e.rewardU
          ? c
          : b
      );
      return { targetId: lowestEtaTarget.e.id, actionId: chosenProbe };
    }

    if (key === 'star_reward_first') {
      if (
        state.budgetRem >= commitCost &&
        state.beliefs[bestCommitCandidate.idx] >= tauHigh
      ) {
        return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
      }
      const viable = unlocked.filter(
        ({ idx }) =>
          (state.probedCounts[idx] === 0 || state.beliefs[idx] >= tauLow) &&
          state.negOrAmbStreaks[idx] <= maxFail
      );
      if (viable.length === 0) return { targetId: '', actionId: stopAct };
      if (state.t === context.T) {
        if (
          state.budgetRem >= commitCost &&
          state.beliefs[bestCommitCandidate.idx] * bestCommitCandidate.e.rewardU > commitCost
        ) {
          return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
        }
        return { targetId: '', actionId: stopAct };
      }
      const starTarget = viable.reduce((b, c) => (c.e.rewardU > b.e.rewardU ? c : b));
      return { targetId: starTarget.e.id, actionId: chosenProbe };
    }

    if (key === 'fence_sit_then_pick') {
      const tSwitch = p.tSwitch ?? Math.max(2, context.T - 1);
      if (state.t >= tSwitch) {
        if (
          state.budgetRem >= commitCost &&
          state.beliefs[bestCommitCandidate.idx] >= tauLow
        ) {
          return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
        }
        return { targetId: '', actionId: stopAct };
      }
      const leastProbed = unlocked.reduce((b, c) =>
        state.probedCounts[c.idx] < state.probedCounts[b.idx] ? c : b
      );
      return { targetId: leastProbed.e.id, actionId: chosenProbe };
    }

    // Default: 'low_cost_tau' / 'tolerant_recheck'
    const pBest = state.beliefs[bestCommitCandidate.idx];
    if (state.budgetRem >= commitCost && pBest >= tauHigh) {
      return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
    }
    if (state.t === context.T) {
      if (
        state.budgetRem >= commitCost &&
        pBest >= tauHigh * 0.88 &&
        pBest * bestCommitCandidate.e.rewardU > commitCost
      ) {
        return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
      }
      return { targetId: '', actionId: stopAct };
    }

    const viable = unlocked.filter(
      ({ idx }) =>
        (state.probedCounts[idx] === 0 || state.beliefs[idx] >= tauLow) &&
        state.negOrAmbStreaks[idx] <= maxFail
    );
    if (viable.length === 0) return { targetId: '', actionId: stopAct };
    const target = viable.reduce((b, c) =>
      state.beliefs[c.idx] * c.e.rewardU > state.beliefs[b.idx] * b.e.rewardU ? c : b
    );
    return { targetId: target.e.id, actionId: chosenProbe };
  };

  return { fn };
}

export function scoreMetricsUnderObjective(
  raw: RawPolicySimMetrics,
  obj: ObjectiveConfig
): { feasible: boolean; score: number } {
  if (obj.mode === 'safety' && raw.ruinRate > obj.alphaRuinLimit + 1e-6) {
    return { feasible: false, score: -Infinity };
  }
  if (obj.mode === 'ev') {
    return {
      feasible: true,
      score: raw.expectedGrossU - obj.lambda * raw.expectedCost,
    };
  }
  if (obj.mode === 'win_rate') {
    return {
      feasible: true,
      score: raw.winRate * 100 - 0.001 * raw.expectedCost,
    };
  }
  if (obj.safetySecondary === 'win_rate') {
    return {
      feasible: true,
      score: raw.winRate * 100 - 0.001 * raw.expectedCost,
    };
  }
  return {
    feasible: true,
    score: raw.expectedGrossU - raw.expectedCost,
  };
}

/**
 * 通用对称多实体含噪交互总线模拟器 (Universal Symmetric Multi-Agent Interaction Bus)
 * - 核心循环绝不强绑定 z_t (仅当 optionalExtensions 显式开启时按需挂载)
 * - 任意拓扑: 焦点实体与所有绑定了非 DummyPassivePolicy 的同行实体均可在总线上对称发起交互、扣减各自 B_i 并记录完整历史!
 * - 完整历史 `history` 实时传入 `policyFn(state, context)`，朴素贝叶斯 `beliefs` 仅作默认辅助字段。
 */
export function simulateScenarioPolicies(
  struct: TemplateStructure,
  policies: PolicyDefinition[],
  nTrials: number = 4000,
  baseSeed: number = 202612
): RawPolicySimMetrics[] {
  const peerCount = struct.entities.length;
  const activePolicies = policies.filter((p) => p.enabled);

  const hasExplicitStopPolicy = activePolicies.some((p) => p.id === '__honest_stop');
  const allEvalPolicies: PolicyDefinition[] = hasExplicitStopPolicy
    ? activePolicies
    : [
        ...activePolicies,
        {
          id: '__honest_stop',
          name: '不入局 / 直接放弃 (STOP)',
          shortLabel: '不入局(STOP)',
          color: '#64748b',
          enabled: true,
          sourceType: 'js_function',
          jsCode: `return { targetId: '', actionId: 'STOP' };`,
        },
      ];

  const actionMap = new Map<string, DiscreteActionDef>();
  for (const a of struct.actions) actionMap.set(a.id, a);

  const focalEta = struct.focalSelfEta ?? 0.0;

  // Precompute directional channel matrices M_eff(0 -> i, a) and peer-to-peer M_eff(i -> j, a)
  const getDirectionalMeff = (etaFrom: number, etaTo: number, act: DiscreteActionDef) => {
    const epsEff = computeSymmetricEffectiveNoise(
      struct.epsBase,
      etaFrom,
      etaTo,
      act.deltaPenetration,
      struct.epsBounds
    );
    return computeEffectiveNoiseMatrix(epsEff, struct.distortionD);
  };

  const MeffFocalToPeer: Record<string, number[][]> = {};
  for (let i = 0; i < peerCount; i++) {
    for (const a of struct.actions) {
      if (a.kind === 'stop') continue;
      MeffFocalToPeer[`${i}|${a.id}`] = getDirectionalMeff(
        focalEta,
        struct.entities[i].etaHuman,
        a
      );
    }
  }

  // Compile any non-passive peer policies for arbitrary-topology symmetric bus execution!
  const policyById = new Map<string, CompiledPolicyFn>();
  for (const p of policies) {
    policyById.set(p.id, compilePolicyToFunction(p, struct).fn);
  }

  const focalContext: PolicyRuntimeContext = {
    T: struct.horizonT,
    uWin: struct.uWinAnchor,
    epsBase: struct.epsBase,
    selfEta: focalEta,
    entities: struct.entities.map((e) => ({
      id: e.id,
      name: e.name,
      eta: e.etaHuman,
      rewardU: e.rewardU,
      priorP0: e.priorP0,
      groupId: e.groupId,
    })),
    actions: struct.actions.map((a) => ({
      id: a.id,
      name: a.name,
      kind: a.kind,
      cost: a.cost,
      delta: a.deltaPenetration,
    })),
  };

  const entityIdxById = new Map<string, number>();
  struct.entities.forEach((e, idx) => entityIdxById.set(e.id, idx));

  const extGroups = struct.optionalExtensions?.groups;
  const groupMap = new Map<string, NonNullable<typeof extGroups>[number]>();
  if (extGroups) {
    for (const g of extGroups) groupMap.set(g.groupId, g);
  }
  const extSpillover = struct.optionalExtensions?.spilloverZ;

  // Common Random Numbers (CRN)
  let seed = baseSeed >>> 0;
  const rand = () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  const trueStatesAll = new Uint8Array(nTrials * peerCount);
  for (let tr = 0; tr < nTrials; tr++) {
    const groupGood: Record<string, boolean> = {};
    if (extGroups) {
      for (const g of extGroups) groupGood[g.groupId] = rand() < g.sharedPriorGood;
    }
    for (let i = 0; i < peerCount; i++) {
      const ent = struct.entities[i];
      let p1 = ent.priorP0;
      if (ent.groupId && groupMap.has(ent.groupId)) {
        const g = groupMap.get(ent.groupId)!;
        p1 = groupGood[ent.groupId] ? g.condProbS1GivenGood : g.condProbS1GivenBad;
      }
      trueStatesAll[tr * peerCount + i] = rand() < p1 ? 1 : 0;
    }
  }

  const stepUniforms = new Float64Array(
    nTrials * Math.max(1, struct.horizonT) * Math.max(1, peerCount + 1)
  );
  for (let k = 0; k < stepUniforms.length; k++) stepUniforms[k] = rand();

  const results: RawPolicySimMetrics[] = [];

  for (const pol of allEvalPolicies) {
    const { fn: focalFn } = compilePolicyToFunction(pol, struct);

    let winCount = 0;
    let ruinCount = 0;
    let sumGrossU = 0;
    let sumCost = 0;
    let sumSteps = 0;

    for (let tr = 0; tr < nTrials; tr++) {
      const beliefs = struct.entities.map((ent) => {
        if (ent.groupId && groupMap.has(ent.groupId)) {
          const g = groupMap.get(ent.groupId)!;
          return (
            g.sharedPriorGood * g.condProbS1GivenGood +
            (1 - g.sharedPriorGood) * g.condProbS1GivenBad
          );
        }
        return ent.priorP0;
      });

      const groupBelief: Record<string, number> = {};
      if (extGroups) {
        for (const g of extGroups) groupBelief[g.groupId] = g.sharedPriorGood;
      }

      let budgetRem = struct.budgetMax;
      const peerBudgets = struct.entities.map((e) => e.budgetB ?? struct.budgetMax);
      const history: InteractionHistoryEvent[] = [];
      const lockedIds: string[] = [];
      const probedCounts = new Array(peerCount).fill(0);
      const posCounts = new Array(peerCount).fill(0);
      const negOrAmbStreaks = new Array(peerCount).fill(0);
      const lastObsByEntity: (number | null)[] = new Array(peerCount).fill(null);

      // Optional extension state ONLY initialized if template explicitly mounted spilloverZ
      let optionalPublicExt: Record<string, unknown> | undefined = extSpillover?.enabled
        ? { committedGroup: null }
        : undefined;

      let trialGrossU = 0;
      let trialCost = 0;
      let trialSteps = 0;
      let trialWins = 0;
      let falseCommitTriggered = false;

      for (let t = 1; t <= struct.horizonT; t++) {
        if (trialWins >= struct.utilityRules.maxWinners) break;

        const stateObj: PolicyRuntimeState = {
          selfId: 'focal_0',
          t,
          budgetRem,
          history,
          beliefs,
          lockedIds,
          probedCounts,
          posCounts,
          negOrAmbStreaks,
          lastObsByEntity,
          optionalPublicExt,
        };

        const decision = focalFn(stateObj, focalContext);
        if (!decision || decision.actionId === 'STOP') break;

        const act = actionMap.get(decision.actionId);
        if (!act || act.kind === 'stop' || act.cost > budgetRem + 1e-9) break;

        const tIdx = entityIdxById.get(decision.targetId) ?? 0;
        const targetEnt = struct.entities[tIdx];
        if (lockedIds.includes(targetEnt.id)) break;

        trialSteps++;
        budgetRem -= act.cost;
        trialCost += act.cost;

        const sTrue = trueStatesAll[tr * peerCount + tIdx];

        if (act.kind === 'commit') {
          lockedIds.push(targetEnt.id);
          history.push({
            t,
            fromId: 'focal_0',
            toId: targetEnt.id,
            actionId: act.id,
            actionKind: 'commit',
            costPaid: act.cost,
            obsBucket: null,
          });

          if (extSpillover?.enabled && optionalPublicExt && targetEnt.groupId) {
            const prevGrp = optionalPublicExt.committedGroup as string | null;
            if (prevGrp && prevGrp !== targetEnt.groupId) {
              trialGrossU -= extSpillover.factionSwitchPenalty;
            }
            optionalPublicExt.committedGroup = targetEnt.groupId;
          }

          if (sTrue === 1) {
            trialWins++;
            trialGrossU += targetEnt.rewardU;
          } else {
            trialGrossU -= targetEnt.falseCommitLoss;
            if (struct.utilityRules.ruinOnFalseCommit) {
              falseCommitTriggered = true;
            }
          }

          if (struct.utilityRules.maxWinners <= 1) break;
        } else {
          // Bus Transmission: focal_0 -> targetEnt
          probedCounts[tIdx]++;
          const Meff = MeffFocalToPeer[`${tIdx}|${act.id}`];
          const distRow = sTrue === 1 ? Meff[0] : Meff[2];
          const uDraw =
            stepUniforms[(tr * struct.horizonT + (t - 1)) % stepUniforms.length];

          let obs = 2;
          if (uDraw < distRow[0]) obs = 0;
          else if (uDraw < distRow[0] + distRow[1]) obs = 1;

          lastObsByEntity[tIdx] = obs;
          if (obs === 0) {
            posCounts[tIdx]++;
            negOrAmbStreaks[tIdx] = 0;
          } else {
            negOrAmbStreaks[tIdx]++;
          }

          // Append full event to history (enabling non-Markov custom history policies)
          history.push({
            t,
            fromId: 'focal_0',
            toId: targetEnt.id,
            actionId: act.id,
            actionKind: 'probe',
            costPaid: act.cost,
            obsBucket: obs,
          });

          // Update optional auxiliary Naive Bayes belief
          beliefs[tIdx] = updateAuxiliaryBayesBelief(beliefs[tIdx], obs, Meff);

          if (extGroups && targetEnt.groupId && groupMap.has(targetEnt.groupId)) {
            const g = groupMap.get(targetEnt.groupId)!;
            const pG = groupBelief[g.groupId];
            const likeS1 = Meff[0][obs];
            const likeS0 = Meff[2][obs];
            const likeGood =
              g.condProbS1GivenGood * likeS1 + (1 - g.condProbS1GivenGood) * likeS0;
            const likeBad =
              g.condProbS1GivenBad * likeS1 + (1 - g.condProbS1GivenBad) * likeS0;
            const nextPG =
              (pG * likeGood) / Math.max(1e-12, pG * likeGood + (1 - pG) * likeBad);
            groupBelief[g.groupId] = nextPG;

            for (let j = 0; j < peerCount; j++) {
              if (
                j !== tIdx &&
                struct.entities[j].groupId === g.groupId &&
                probedCounts[j] === 0
              ) {
                beliefs[j] =
                  nextPG * g.condProbS1GivenGood + (1 - nextPG) * g.condProbS1GivenBad;
              }
            }
          }
        }

        // Arbitrary Topology Peer-to-Peer Bus Step: any peer i bound to a non-passive policy executes symmetrically!
        for (let pi = 0; pi < peerCount; pi++) {
          const peerEnt = struct.entities[pi];
          if (
            !peerEnt.boundPolicyId ||
            peerEnt.boundPolicyId === 'DummyPassivePolicy' ||
            !policyById.has(peerEnt.boundPolicyId)
          ) {
            continue;
          }
          const peerFn = policyById.get(peerEnt.boundPolicyId)!;
          const peerDec = peerFn(
            {
              selfId: peerEnt.id,
              t,
              budgetRem: peerBudgets[pi],
              history,
              beliefs,
              lockedIds,
              probedCounts,
              posCounts,
              negOrAmbStreaks,
              lastObsByEntity,
            },
            {
              ...focalContext,
              selfEta: peerEnt.etaHuman,
            }
          );
          if (peerDec && peerDec.actionId !== 'STOP') {
            const pAct = actionMap.get(peerDec.actionId);
            if (pAct && pAct.kind !== 'stop' && peerBudgets[pi] >= pAct.cost) {
              peerBudgets[pi] -= pAct.cost;
              const destIdx = entityIdxById.get(peerDec.targetId) ?? 0;
              const destEnt = struct.entities[destIdx];
              const mPeer = getDirectionalMeff(
                peerEnt.etaHuman,
                destEnt.etaHuman,
                pAct
              );
              const sDest = trueStatesAll[tr * peerCount + destIdx];
              const rowP = sDest === 1 ? mPeer[0] : mPeer[2];
              const uP =
                stepUniforms[
                  (tr * struct.horizonT * (pi + 2) + t) % stepUniforms.length
                ];
              const obsP = uP < rowP[0] ? 0 : uP < rowP[0] + rowP[1] ? 1 : 2;
              history.push({
                t,
                fromId: peerEnt.id,
                toId: destEnt.id,
                actionId: pAct.id,
                actionKind: pAct.kind,
                costPaid: pAct.cost,
                obsBucket: pAct.kind === 'probe' ? obsP : null,
              });
            }
          }
        }
      }

      const netTrial = trialGrossU - trialCost;
      const isRuin =
        falseCommitTriggered || netTrial <= struct.utilityRules.ruinNetThreshold;

      if (trialWins > 0) winCount++;
      if (isRuin) ruinCount++;
      sumGrossU += trialGrossU;
      sumCost += trialCost;
      sumSteps += trialSteps;
    }

    const expectedGrossU = sumGrossU / nTrials;
    const expectedCost = sumCost / nTrials;
    results.push({
      policyId: pol.id,
      policyName: pol.name,
      shortLabel: pol.shortLabel,
      color: pol.color,
      winRate: winCount / nTrials,
      expectedGrossU,
      expectedCost,
      evLambda1: expectedGrossU - expectedCost,
      ruinRate: ruinCount / nTrials,
      avgSteps: sumSteps / nTrials,
    });
  }

  return results;
}

/**
 * 铁律 5: 对称双边固定策略互打矩阵求解器 (Symmetric Peer-A vs Peer-B Payoff Bimatrix)
 * 严禁引入 IBR 或 PBE 演化，仅在给定策略池 \Pi_A \times \Pi_B 下秒级精确计算双边耦合马尔可夫链收益映射!
 */
export function simulateSymmetricBilateralMatrix(
  struct: TemplateStructure,
  policies: PolicyDefinition[],
  nTrials: number = 2000
): BilateralMatchupCell[][] {
  const active = policies.filter((p) => p.enabled);
  const entA = struct.entities[0];
  const entB = struct.entities[1] || {
    ...entA,
    id: 'peer_B',
    name: '对称实体 B',
  };

  const actionMap = new Map<string, DiscreteActionDef>();
  for (const a of struct.actions) actionMap.set(a.id, a);

  const compiled = active.map((p) => ({
    meta: p,
    fn: compilePolicyToFunction(p, struct).fn,
  }));

  const matrix: BilateralMatchupCell[][] = [];

  for (let i = 0; i < compiled.length; i++) {
    const row: BilateralMatchupCell[] = [];
    for (let j = 0; j < compiled.length; j++) {
      const polA = compiled[i];
      const polB = compiled[j];

      let seed = (918273 + i * 31 + j * 7) >>> 0;
      const rand = () => {
        seed |= 0;
        seed = (seed + 0x6d2b79f5) | 0;
        let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
        t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
      };

      let sumNetA = 0;
      let sumNetB = 0;
      let winsA = 0;
      let winsB = 0;

      const ctxForA: PolicyRuntimeContext = {
        T: struct.horizonT,
        uWin: struct.uWinAnchor,
        epsBase: struct.epsBase,
        selfEta: entA.etaHuman,
        entities: [
          {
            id: entB.id,
            name: entB.name,
            eta: entB.etaHuman,
            rewardU: entB.rewardU,
            priorP0: entB.priorP0,
          },
        ],
        actions: struct.actions.map((a) => ({
          id: a.id,
          name: a.name,
          kind: a.kind,
          cost: a.cost,
          delta: a.deltaPenetration,
        })),
      };

      const ctxForB: PolicyRuntimeContext = {
        T: struct.horizonT,
        uWin: struct.uWinAnchor,
        epsBase: struct.epsBase,
        selfEta: entB.etaHuman,
        entities: [
          {
            id: entA.id,
            name: entA.name,
            eta: entA.etaHuman,
            rewardU: entA.rewardU,
            priorP0: entA.priorP0,
          },
        ],
        actions: ctxForA.actions,
      };

      for (let tr = 0; tr < nTrials; tr++) {
        const sA = rand() < entA.priorP0 ? 1 : 0;
        const sB = rand() < entB.priorP0 ? 1 : 0;

        let pAonB = entB.priorP0;
        let pBonA = entA.priorP0;
        let bRemA = entA.budgetB ?? struct.budgetMax;
        let bRemB = entB.budgetB ?? struct.budgetMax;

        const histA: InteractionHistoryEvent[] = [];
        const histB: InteractionHistoryEvent[] = [];
        let probedA = 0, posA = 0, failA = 0;
        let probedB = 0, posB = 0, failB = 0;
        let activeA = true, activeB = true;
        let lockedA = false, lockedB = false;

        let grossA = 0, costA = 0;
        let grossB = 0, costB = 0;

        for (let t = 1; t <= struct.horizonT; t++) {
          if (!activeA && !activeB) break;

          // Symmetric Turn A -> B
          if (activeA && !lockedA) {
            const decA = polA.fn(
              {
                selfId: entA.id,
                t,
                budgetRem: bRemA,
                history: histA,
                beliefs: [pAonB],
                lockedIds: lockedA ? [entB.id] : [],
                probedCounts: [probedA],
                posCounts: [posA],
                negOrAmbStreaks: [failA],
                lastObsByEntity: [histA.length ? histA[histA.length - 1].obsBucket : null],
              },
              ctxForA
            );
            const actA = decA ? actionMap.get(decA.actionId) : undefined;
            if (!actA || actA.kind === 'stop' || actA.cost > bRemA + 1e-9) {
              activeA = false;
            } else {
              bRemA -= actA.cost;
              costA += actA.cost;
              if (actA.kind === 'commit') {
                lockedA = true;
                activeA = false;
                if (sB === 1) {
                  grossA += entB.rewardU;
                  winsA++;
                } else {
                  grossA -= entB.falseCommitLoss;
                }
              } else {
                probedA++;
                const epsAB = computeSymmetricEffectiveNoise(
                  struct.epsBase,
                  entA.etaHuman,
                  entB.etaHuman,
                  actA.deltaPenetration,
                  struct.epsBounds
                );
                const mAB = computeEffectiveNoiseMatrix(epsAB, struct.distortionD);
                const rRow = sB === 1 ? mAB[0] : mAB[2];
                const u = rand();
                const obs = u < rRow[0] ? 0 : u < rRow[0] + rRow[1] ? 1 : 2;
                if (obs === 0) { posA++; failA = 0; } else { failA++; }
                pAonB = updateAuxiliaryBayesBelief(pAonB, obs, mAB);
                const ev: InteractionHistoryEvent = {
                  t,
                  fromId: entA.id,
                  toId: entB.id,
                  actionId: actA.id,
                  actionKind: 'probe',
                  costPaid: actA.cost,
                  obsBucket: obs,
                };
                histA.push(ev);
                histB.push(ev);
              }
            }
          }

          // Symmetric Turn B -> A
          if (activeB && !lockedB) {
            const decB = polB.fn(
              {
                selfId: entB.id,
                t,
                budgetRem: bRemB,
                history: histB,
                beliefs: [pBonA],
                lockedIds: lockedB ? [entA.id] : [],
                probedCounts: [probedB],
                posCounts: [posB],
                negOrAmbStreaks: [failB],
                lastObsByEntity: [histB.length ? histB[histB.length - 1].obsBucket : null],
              },
              ctxForB
            );
            const actB = decB ? actionMap.get(decB.actionId) : undefined;
            if (!actB || actB.kind === 'stop' || actB.cost > bRemB + 1e-9) {
              activeB = false;
            } else {
              bRemB -= actB.cost;
              costB += actB.cost;
              if (actB.kind === 'commit') {
                lockedB = true;
                activeB = false;
                if (sA === 1) {
                  grossB += entA.rewardU;
                  winsB++;
                } else {
                  grossB -= entA.falseCommitLoss;
                }
              } else {
                probedB++;
                const epsBA = computeSymmetricEffectiveNoise(
                  struct.epsBase,
                  entB.etaHuman,
                  entA.etaHuman,
                  actB.deltaPenetration,
                  struct.epsBounds
                );
                const mBA = computeEffectiveNoiseMatrix(epsBA, struct.distortionD);
                const rRow = sA === 1 ? mBA[0] : mBA[2];
                const u = rand();
                const obs = u < rRow[0] ? 0 : u < rRow[0] + rRow[1] ? 1 : 2;
                if (obs === 0) { posB++; failB = 0; } else { failB++; }
                pBonA = updateAuxiliaryBayesBelief(pBonA, obs, mBA);
                const ev: InteractionHistoryEvent = {
                  t,
                  fromId: entB.id,
                  toId: entA.id,
                  actionId: actB.id,
                  actionKind: 'probe',
                  costPaid: actB.cost,
                  obsBucket: obs,
                };
                histB.push(ev);
                histA.push(ev);
              }
            }
          }
        }

        sumNetA += grossA - costA;
        sumNetB += grossB - costB;
      }

      row.push({
        policyAId: polA.meta.id,
        policyBId: polB.meta.id,
        evA: sumNetA / nTrials,
        evB: sumNetB / nTrials,
        winRateA: winsA / nTrials,
        winRateB: winsB / nTrials,
      });
    }
    matrix.push(row);
  }

  return matrix;
}

import {
  CompiledPolicyFn,
  DiscreteActionDef,
  EntityDef,
  ObjectiveConfig,
  PolicyDecisionOutput,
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

/**
 * 参数化失真方向矩阵构造器 D(b), b in [-1(强假阴性冷淡), +1(强假阳性客套)]
 * 行 0 (真 s_1 基准信号 '0:推进' 的失真去向)
 * 行 1 (中性基准信号 '1:模糊' 的失真去向)
 * 行 2 (真 s_0 基准信号 '2:拒绝' 的失真去向)
 */
export function buildDistortionMatrixFromBias(b: number): number[][] {
  const pFP = Math.max(0, Math.min(1, b));
  const pFN = Math.max(0, Math.min(1, -b));

  // 非对称失真矩阵 D(b):
  // - 当 b -> -1 (强假阴性冷淡环境，低调骨干): s_1(行0)发生失真时极易表现为模糊/冷淡[0.0, 0.55, 0.45]，而 s_0(行2)本身就诚实表现为拒绝[0.02, 0.18, 0.80] (几乎无假阳性水分！)
  // - 当 b -> +1 (强假阳性客套环境，高水分海选): s_0(行2)发生失真时大量伪装成推进/模糊[0.55, 0.40, 0.05]，而 s_1(行0)保持积极不掉线[0.80, 0.18, 0.02] (几乎无假阴性！)
  // - 当 b = 0 (对称均衡模糊环境): 双方失真均主要落入中间模糊桶 1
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
 * 对称定向信道有效噪声公式:
 * 1. 有效噪声标量: \epsilon_eff(0 -> i, a) = clip(\epsilon_base + \eta_0 + \eta_i - \delta(C(a)), \epsilon_min, \epsilon_max)
 * 2. 有效噪声矩阵: M_eff(0 -> i, a) = (1 - \epsilon_eff) * I_3 + \epsilon_eff * D
 */
export function computeEffectiveNoiseScalar(
  struct: TemplateStructure,
  entity: EntityDef,
  action: DiscreteActionDef
): number {
  const [eMin, eMax] = struct.epsBounds;
  const selfEta = struct.selfEta ?? 0.0;
  return clip(
    struct.epsBase + selfEta + entity.etaHuman - action.deltaPenetration,
    eMin,
    eMax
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
 * 定理 2 & 定理 3 核心: O(1) 单实体标量贝叶斯更新 (其余 N-1 个独立实体信念严格保持不变!)
 * 无噪基准下: s_1 对应理想行 0 ('0:推进'), s_0 对应理想行 2 ('2:拒绝')
 */
export function updateSingleEntityBelief(
  priorP: number,
  obsBucket: number,
  Meff: number[][]
): number {
  const likeS1 = Meff[0][obsBucket]; // [e(s_1) * M_eff]_o = Row 0
  const likeS0 = Meff[2][obsBucket]; // [e(s_0) * M_eff]_o = Row 2
  const num = priorP * likeS1;
  const den = num + (1 - priorP) * likeS0;
  if (den <= 1e-14) return priorP;
  return num / den;
}

/**
 * 将 exposed_knobs 的绑定值注入到 template_structure 中
 */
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
    // 固定务实组 entity[1].eta = -0.25, 调节明星组与务实组的人噪差 \Delta\eta = \eta^(1) - \eta^(2)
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
    // 找到高穿透探测动作 (delta >= 0.25) 修改其成本
    const boldAct = s.actions.find((a) => a.kind === 'probe' && a.deltaPenetration >= 0.2);
    if (boldAct) boldAct.cost = Math.max(1, val);
  } else if (bindPath === 'cheap_probe_cost') {
    const cheapAct = s.actions.find((a) => a.kind === 'probe' && a.deltaPenetration < 0.2);
    if (cheapAct) cheapAct.cost = Math.max(0.5, val);
  } else if (bindPath === 'commit_cost') {
    const cAct = s.actions.find((a) => a.kind === 'commit');
    if (cAct) cAct.cost = Math.max(1, val);
  } else if (bindPath === 'spillover_penalty') {
    s.utilityRules.spilloverPenalty = Math.max(0, val);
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
 * 策略编译器: 将内置模板 (Template)、低代码规则链 (Rule Builder) 或自定义 JS 函数 (Custom JS)
 * 统一编译为标准纯函数签名: policyFn(state, context) => { targetId, actionId }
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

  // 1. Custom JS Function Mode (Sandboxed Function Constructor)
  if (pol.sourceType === 'js_function' && pol.jsCode) {
    try {
      // Construct pure function `(state, context) => { ... }`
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
        .filter((idx) => !state.lockedIds.includes(context.entities[idx].id));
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
        if (selector === 'highest_ev_static') {
          return unlockedIndices.reduce((best, idx) =>
            state.beliefs[idx] * context.entities[idx].rewardU >
            state.beliefs[best] * context.entities[best].rewardU
              ? idx
              : best
          );
        }
        // Default: highest expected net belief * U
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

  // 3. Built-in Parameterized Strategy Templates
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
      .filter(({ e }) => !state.lockedIds.includes(e.id));
    if (unlocked.length === 0) return { targetId: '', actionId: stopAct };

    // Helper: check if committing to idx has positive expected net gain under belief (or if belief >= tauHigh)
    const bestCommitCandidate = unlocked.reduce((best, cur) =>
      state.beliefs[cur.idx] * cur.e.rewardU > state.beliefs[best.idx] * best.e.rewardU
        ? cur
        : best
    );

    if (key === 'direct_commit') {
      // 直接重注冲刺模板: 跳过试探，只要预算够立即冲刺 commit (若极低先验必巨亏，由 __honest_stop 击败)!
      if (state.budgetRem >= commitCost) {
        return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
      }
      return { targetId: '', actionId: stopAct };
    }

    if (key === 'high_cost_penetrate') {
      // 高成本强穿透直球: 若信念已达 tauHigh 直接 commit；若在最后一步且信念达中等门槛也冲刺；否则用高穿透 deepProbe 一锤消歧！
      const pBest = state.beliefs[bestCommitCandidate.idx];
      if (
        state.budgetRem >= commitCost &&
        (pBest >= tauHigh || (state.t === context.T && pBest >= (p.tauLow ?? 0.32)))
      ) {
        return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
      }
      // Pick candidate that either hasn't been probed at least once yet, OR remains above tauLow after probing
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
      // Ensure after probing we still have budget to commit (unless T=1)
      if (state.budgetRem < pCost) return { targetId: '', actionId: stopAct };
      const target = viable.reduce((b, c) =>
        state.beliefs[c.idx] * c.e.rewardU > state.beliefs[b.idx] * b.e.rewardU ? c : b
      );
      return { targetId: target.e.id, actionId: probeId };
    }

    if (key === 'low_eta_first') {
      // N > 1 专杀验证税策略:
      // 1) 若已有某实体经过验证后信念越过 tauHigh，立即重仓锁定兑现！
      if (
        state.budgetRem >= commitCost &&
        state.beliefs[bestCommitCandidate.idx] >= tauHigh
      ) {
        return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
      }
      // 2) 在尚未被淘汰 (belief >= tauLow 且连败 <= maxFail) 的候选人中，优先挑选人噪 \eta 最低的透明对象试探！
      const viable = unlocked.filter(
        ({ idx }) =>
          state.beliefs[idx] >= tauLow && state.negOrAmbStreaks[idx] <= maxFail
      );
      if (viable.length === 0) return { targetId: '', actionId: stopAct };
      if (state.t === context.T) {
        // 最后一轮若最优候选期望净利 > commitCost 则锁定，否则退
        if (
          state.budgetRem >= commitCost &&
          state.beliefs[bestCommitCandidate.idx] * bestCommitCandidate.e.rewardU > commitCost
        ) {
          return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
        }
        return { targetId: '', actionId: stopAct };
      }
      // Sort by lowest eta first among un-eliminated entities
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
      // N > 1 名义高回报优先 (优先死磕静态名义价值 U 最高的明星组)
      if (
        state.budgetRem >= commitCost &&
        state.beliefs[bestCommitCandidate.idx] >= tauHigh
      ) {
        return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
      }
      const viable = unlocked.filter(
        ({ idx }) =>
          state.beliefs[idx] >= tauLow && state.negOrAmbStreaks[idx] <= maxFail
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
      // Prioritize highest nominal rewardU first! If its noise is high, use deepProbe if budget allows or cheapProbe
      const starTarget = viable.reduce((b, c) =>
        c.e.rewardU > b.e.rewardU ? c : b
      );
      return { targetId: starTarget.e.id, actionId: chosenProbe };
    }

    if (key === 'fence_sit_then_pick') {
      // 双派系小团体骑墙观望至 tSwitch 轮，再挑后验最高派系站队锁定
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
      // 在观望期轮流对探查次数最少的实体做低成本试探(不提前站队以避免触发派系排他溢出惩罚 z_t)
      const leastProbed = unlocked.reduce((b, c) =>
        state.probedCounts[c.idx] < state.probedCounts[b.idx] ? c : b
      );
      return { targetId: leastProbed.e.id, actionId: chosenProbe };
    }

    // Default: 'low_cost_tau' and 'tolerant_recheck' (differs cleanly by tauLow & maxFailStreak)
    // Active screening strategy probes at least once at t=1 before filtering by posterior tauLow;
    // when even 1 probe loses money, __honest_stop (EV=0) wins the dead zone cleanly!
    const pBest = state.beliefs[bestCommitCandidate.idx];
    if (state.budgetRem >= commitCost && pBest >= tauHigh) {
      return { targetId: bestCommitCandidate.e.id, actionId: chosenCommit };
    }
    if (state.t === context.T) {
      // Final step check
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
    if (viable.length === 0) {
      return { targetId: '', actionId: stopAct };
    }
    const target = viable.reduce((b, c) =>
      state.beliefs[c.idx] * c.e.rewardU > state.beliefs[b.idx] * b.e.rewardU ? c : b
    );
    return { targetId: target.e.id, actionId: chosenProbe };
  };

  return { fn };
}

/**
 * 根据当前“胜出判据切换器 (Objective Mode: \lambda, \alpha)”对原始蒙特卡洛统计量打分（零底层重算！）
 */
export function scoreMetricsUnderObjective(
  raw: RawPolicySimMetrics,
  obj: ObjectiveConfig
): { feasible: boolean; score: number } {
  if (obj.mode === 'safety' && raw.ruinRate > obj.alphaRuinLimit + 1e-6) {
    return { feasible: false, score: -Infinity };
  }
  if (obj.mode === 'ev') {
    // \lambda = 1.0 (or custom obj.lambda)
    return {
      feasible: true,
      score: raw.expectedGrossU - obj.lambda * raw.expectedCost,
    };
  }
  if (obj.mode === 'win_rate') {
    // \lambda = 0: Maximize Win Rate (tie-break gently by tiny cost saving 1e-4 * cost)
    return {
      feasible: true,
      score: raw.winRate * 100 - 0.001 * raw.expectedCost,
    };
  }
  // Safety mode feasible branch: rank by safetySecondary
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
 * 核心星型 (T >= 1, N >= 1) 蒙特卡洛仿真引擎
 * 严格遵循定理 1 / 定理 2 / 定理 3 (O(N) 边缘信念解耦 + 可选小团体共享先验更新)
 * 单次运行同步产出每个策略的: EV (lambda=1), Win Rate (lambda=0), Expected Cost, Ruin Rate
 */
export function simulateScenarioPolicies(
  struct: TemplateStructure,
  policies: PolicyDefinition[],
  nTrials: number = 4000,
  baseSeed: number = 202612
): RawPolicySimMetrics[] {
  const N = struct.entities.length;
  const activePolicies = policies.filter((p) => p.enabled);

  // Always include 'STOP (直接放弃 / 不入局)' as an honest zero-arbitrage baseline!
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

  // Precompute M_eff^(i)(a) for all (entity i, action a)
  const actionMap = new Map<string, DiscreteActionDef>();
  for (const a of struct.actions) actionMap.set(a.id, a);

  const MeffCache: Record<string, number[][]> = {};
  for (let i = 0; i < N; i++) {
    for (const a of struct.actions) {
      if (a.kind === 'stop') continue;
      const epsEff = computeEffectiveNoiseScalar(struct, struct.entities[i], a);
      MeffCache[`${i}|${a.id}`] = computeEffectiveNoiseMatrix(epsEff, struct.distortionD);
    }
  }

  const context: PolicyRuntimeContext = {
    T: struct.horizonT,
    uWin: struct.uWinAnchor,
    epsBase: struct.epsBase,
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

  const groupMap = new Map<string, NonNullable<TemplateStructure['groups']>[number]>();
  if (struct.groups) {
    for (const g of struct.groups) groupMap.set(g.groupId, g);
  }

  // Pre-generate common random numbers (CRN) for variance reduction across policies!
  let seed = baseSeed >>> 0;
  const rand = () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  // Sample true hidden states s^(i) in {0, 1} for nTrials
  const trueStatesAll = new Uint8Array(nTrials * N);
  for (let tr = 0; tr < nTrials; tr++) {
    // First sample group latent E_g if groups exist
    const groupGood: Record<string, boolean> = {};
    if (struct.groups) {
      for (const g of struct.groups) {
        groupGood[g.groupId] = rand() < g.sharedPriorGood;
      }
    }
    for (let i = 0; i < N; i++) {
      const ent = struct.entities[i];
      let p1 = ent.priorP0;
      if (ent.groupId && groupMap.has(ent.groupId)) {
        const g = groupMap.get(ent.groupId)!;
        p1 = groupGood[ent.groupId] ? g.condProbS1GivenGood : g.condProbS1GivenBad;
      }
      trueStatesAll[tr * N + i] = rand() < p1 ? 1 : 0;
    }
  }

  // Pre-generate step uniform draws for observations so comparisons are smooth & deterministic!
  const stepUniforms = new Float64Array(nTrials * Math.max(1, struct.horizonT));
  for (let k = 0; k < stepUniforms.length; k++) stepUniforms[k] = rand();

  const results: RawPolicySimMetrics[] = [];

  for (const pol of allEvalPolicies) {
    const { fn } = compilePolicyToFunction(pol, struct);

    let winCount = 0;
    let ruinCount = 0;
    let sumGrossU = 0;
    let sumCost = 0;
    let sumSteps = 0;

    for (let tr = 0; tr < nTrials; tr++) {
      // Initialize O(N) marginal beliefs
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
      // Optional group belief P_t(E_g = 1)
      const groupBelief: Record<string, number> = {};
      if (struct.groups) {
        for (const g of struct.groups) groupBelief[g.groupId] = g.sharedPriorGood;
      }

      let budgetRem = struct.budgetMax;
      const poolRem: Record<string, number> = {};
      if (struct.multiBudgets?.enabled) {
        for (const pool of struct.multiBudgets.pools) {
          poolRem[pool.key] = pool.limit;
        }
      }

      const lockedIds: string[] = [];
      const probedCounts = new Array(N).fill(0);
      const posCounts = new Array(N).fill(0);
      const negOrAmbStreaks = new Array(N).fill(0);
      const lastObsByEntity: (number | null)[] = new Array(N).fill(null);
      let zFactionCommitted: string | null = null;

      let trialGrossU = 0;
      let trialCost = 0;
      let trialSteps = 0;
      let trialWins = 0;
      let falseCommitTriggered = false;

      for (let t = 1; t <= struct.horizonT; t++) {
        if (trialWins >= struct.utilityRules.maxWinners) break;

        const stateObj: PolicyRuntimeState = {
          t,
          beliefs,
          budgetRem,
          poolRem,
          lockedIds,
          probedCounts,
          posCounts,
          negOrAmbStreaks,
          lastObsByEntity,
          zFactionCommitted,
        };

        const decision = fn(stateObj, context);
        if (!decision || decision.actionId === 'STOP') break;

        const act = actionMap.get(decision.actionId);
        if (!act || act.kind === 'stop') break;

        // Check total & multi-pool budget feasibility
        if (act.cost > budgetRem + 1e-9) break;
        if (struct.multiBudgets?.enabled && act.poolCosts) {
          let poolExceeded = false;
          for (const p of struct.multiBudgets.pools) {
            const need = act.poolCosts[p.key] ?? 0;
            if (need > (poolRem[p.key] ?? 0) + 1e-9) {
              poolExceeded = true;
              break;
            }
          }
          if (poolExceeded) break;
        }

        const tIdx = entityIdxById.get(decision.targetId) ?? 0;
        const targetEnt = struct.entities[tIdx];
        if (lockedIds.includes(targetEnt.id)) break;

        // Deduct objective cost C(a_t)
        trialSteps++;
        budgetRem -= act.cost;
        trialCost += act.cost;
        if (struct.multiBudgets?.enabled && act.poolCosts) {
          for (const p of struct.multiBudgets.pools) {
            poolRem[p.key] -= act.poolCosts[p.key] ?? 0;
          }
        }

        const sTrue = trueStatesAll[tr * N + tIdx]; // 1 or 0

        if (act.kind === 'commit') {
          lockedIds.push(targetEnt.id);

          // Check faction spillover penalty z_t if switching faction commitment
          if (targetEnt.groupId) {
            if (zFactionCommitted && zFactionCommitted !== targetEnt.groupId) {
              trialGrossU -= struct.utilityRules.spilloverPenalty;
            }
            zFactionCommitted = targetEnt.groupId;
          }

          if (sTrue === 1) {
            trialWins++;
            trialGrossU += targetEnt.rewardU + struct.utilityRules.exclusivityBonus;
          } else {
            // Committed to s_0!
            trialGrossU -= targetEnt.falseCommitLoss;
            if (struct.utilityRules.ruinOnFalseCommit) {
              falseCommitTriggered = true;
            }
          }

          // If maxWinners == 1, single lock concludes the game!
          if (struct.utilityRules.maxWinners <= 1) break;
        } else {
          // Probe action: sample 1D observation bucket o_t in {0, 1, 2} via M_eff^(i)(a)
          probedCounts[tIdx]++;
          const Meff = MeffCache[`${tIdx}|${act.id}`];
          const distRow = sTrue === 1 ? Meff[0] : Meff[2];
          const uDraw = stepUniforms[(tr * struct.horizonT + (t - 1)) % stepUniforms.length];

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

          // Theorem 3: Strict O(1) Marginal Belief Update! (All other j != tIdx untouched unless sharing group E_g)
          const oldP = beliefs[tIdx];
          const newP = updateSingleEntityBelief(oldP, obs, Meff);
          beliefs[tIdx] = newP;

          // Optional Theorem 3.2: Tree-structured group belief propagation O(|group|)
          if (targetEnt.groupId && groupMap.has(targetEnt.groupId)) {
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

            // Update sibling unprobed priors in the same faction smoothly
            for (let j = 0; j < N; j++) {
              if (j !== tIdx && struct.entities[j].groupId === g.groupId && probedCounts[j] === 0) {
                beliefs[j] =
                  nextPG * g.condProbS1GivenGood + (1 - nextPG) * g.condProbS1GivenBad;
              }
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

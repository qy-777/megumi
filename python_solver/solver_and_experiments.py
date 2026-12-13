#!/usr/bin/env python3
"""
Isomorphic Python / NumPy Engine for the Symmetric Fixed-Policy Multi-Agent Noisy Interaction Theory
(U_win = 100 Anchor, Symmetric Channel eps_eff(i->j, a), Decoupled C(a) & delta(a), Full Local History H_t^(i))

Axioms 1-4 Core Formulas:
  1. eps_eff(i->j, a) = clip(eps_base + eta_i + eta_j - delta(a), eps_min, eps_max)
  2. M_eff(i->j, a)   = (1 - eps_eff) * I_3 + eps_eff * D
  3. pi_i(H_t^(i), B_t^(i), t) -> (j, a_t^(i)) in I x A_i  (where zero-cost stop action is inside A_i)
  4. Objective        = max_{pi_i} [ P(Success|pi)*U_win - lambda_i * E[sum C(a_t^(i))] ]  s.t. P(Ruin|pi) <= alpha_i
"""

import json
from dataclasses import dataclass
from typing import Callable, Dict, List, Tuple
import numpy as np


def build_distortion_matrix(b: float) -> np.ndarray:
    p_fp = max(0.0, min(1.0, b))
    p_fn = max(0.0, min(1.0, -b))
    row0 = np.array([
        0.75 * p_fp + 0.10 * (1 - p_fp) * (1 - p_fn),
        0.20 * p_fp + 0.65 * (1 - abs(b)) + 0.50 * p_fn,
        0.05 * p_fp + 0.25 * (1 - abs(b)) + 0.50 * p_fn,
    ])
    row1 = np.array([0.20, 0.60, 0.20])
    row2 = np.array([
        0.55 * p_fp + 0.25 * (1 - abs(b)) + 0.02 * p_fn,
        0.40 * p_fp + 0.65 * (1 - abs(b)) + 0.23 * p_fn,
        0.05 * p_fp + 0.10 * (1 - p_fp) * (1 - p_fn) + 0.75 * p_fn,
    ])
    D = np.vstack([row0 / row0.sum(), row1 / row1.sum(), row2 / row2.sum()])
    return D


@dataclass
class ActionSpec:
    id: str
    kind: str  # 'probe' | 'commit' | 'stop'
    cost: float
    delta: float


@dataclass
class EntitySpec:
    id: str
    prior_p0: float
    eta_human: float
    reward_u: float = 100.0
    false_commit_loss: float = 0.0


@dataclass
class StarScreeningTemplate:
    horizon_t: int
    budget_max: float
    eps_base: float
    distortion_d: np.ndarray  # 3x3
    entities: List[EntitySpec]
    actions: List[ActionSpec]
    ruin_on_false_commit: bool = True
    ruin_net_threshold: float = -30.0
    focal_self_eta: float = 0.0
    eps_bounds: Tuple[float, float] = (0.02, 0.95)

    def effective_noise_matrix(self, ent: EntitySpec, act: ActionSpec) -> np.ndarray:
        eps_eff = float(np.clip(
            self.eps_base + self.focal_self_eta + ent.eta_human - act.delta,
            self.eps_bounds[0],
            self.eps_bounds[1],
        ))
        return (1.0 - eps_eff) * np.eye(3) + eps_eff * self.distortion_d


PolicyFn = Callable[[Dict, StarScreeningTemplate], Tuple[int, str]]


def run_policy_mc(
    tpl: StarScreeningTemplate,
    policy_fn: PolicyFn,
    n_trials: int = 30_000,
    seed: int = 202612,
) -> Dict[str, float]:
    rng = np.random.default_rng(seed)
    N = len(tpl.entities)
    act_map = {a.id: a for a in tpl.actions}
    m_cache = {
        (i, a.id): tpl.effective_noise_matrix(tpl.entities[i], a)
        for i in range(N)
        for a in tpl.actions
        if a.kind == "probe"
    }

    priors = np.array([e.prior_p0 for e in tpl.entities])
    true_s = (rng.random((n_trials, N)) < priors[None, :]).astype(np.int8)

    wins = 0
    ruins = 0
    sum_u = 0.0
    sum_c = 0.0

    for tr in range(n_trials):
        beliefs = priors.copy()
        rem_b = tpl.budget_max
        probed = np.zeros(N, dtype=int)
        streaks = np.zeros(N, dtype=int)
        locked = set()
        gross_u = 0.0
        spent_c = 0.0
        false_commit = False
        won = False

        for t in range(1, tpl.horizon_t + 1):
            state = {
                "t": t,
                "beliefs": beliefs,
                "budget_rem": rem_b,
                "probed": probed,
                "streaks": streaks,
                "locked": locked,
            }
            target_idx, act_id = policy_fn(state, tpl)
            if act_id == "STOP" or act_id not in act_map:
                break
            act = act_map[act_id]
            if act.kind == "stop" or act.cost > rem_b + 1e-9 or target_idx in locked:
                break

            rem_b -= act.cost
            spent_c += act.cost
            s_val = int(true_s[tr, target_idx])

            if act.kind == "commit":
                locked.add(target_idx)
                if s_val == 1:
                    won = True
                    gross_u += tpl.entities[target_idx].reward_u
                else:
                    gross_u -= tpl.entities[target_idx].false_commit_loss
                    if tpl.ruin_on_false_commit:
                        false_commit = True
                break
            else:
                probed[target_idx] += 1
                Meff = m_cache[(target_idx, act.id)]
                row = Meff[0] if s_val == 1 else Meff[2]
                u = rng.random()
                obs = 0 if u < row[0] else (1 if u < row[0] + row[1] else 2)
                if obs == 0:
                    streaks[target_idx] = 0
                else:
                    streaks[target_idx] += 1

                # Theorem 3: O(1) marginal belief update on target_idx only!
                p_old = beliefs[target_idx]
                l1, l0 = Meff[0, obs], Meff[2, obs]
                beliefs[target_idx] = (p_old * l1) / max(1e-14, p_old * l1 + (1.0 - p_old) * l0)

        net = gross_u - spent_c
        if won:
            wins += 1
        if false_commit or net <= tpl.ruin_net_threshold:
            ruins += 1
        sum_u += gross_u
        sum_c += spent_c

    eu = sum_u / n_trials
    ec = sum_c / n_trials
    return {
        "ev_lambda1": round(eu - ec, 2),
        "win_rate_pct": round(100.0 * wins / n_trials, 2),
        "expected_cost": round(ec, 2),
        "ruin_rate_pct": round(100.0 * ruins / n_trials, 2),
    }


if __name__ == "__main__":
    # Quick verification of Benchmark 3 (Verification Tax: Star U=100, eta=+0.30 vs Pragmatic U=78, eta=-0.25)
    D = np.array([[0.15, 0.55, 0.30], [0.20, 0.60, 0.20], [0.35, 0.50, 0.15]])
    tpl3 = StarScreeningTemplate(
        horizon_t=5,
        budget_max=34.0,
        eps_base=0.35,
        distortion_d=D,
        entities=[
            EntitySpec("star", 0.35, +0.30, 100.0),
            EntitySpec("pragmatic", 0.35, -0.25, 78.0),
        ],
        actions=[
            ActionSpec("STOP", "stop", 0.0, 0.0),
            ActionSpec("a_probe", "probe", 5.0, 0.0),
            ActionSpec("a_join", "commit", 20.0, 0.0),
        ],
    )

    def low_eta_first_fn(st: Dict, tp: StarScreeningTemplate) -> Tuple[int, str]:
        b = st["beliefs"]
        best = int(np.argmax([b[i] * tp.entities[i].reward_u for i in range(2)]))
        if st["budget_rem"] >= 20 and b[best] >= 0.55:
            return best, "a_join"
        viable = [i for i in range(2) if (st["probed"][i] == 0 or b[i] >= 0.20) and st["streaks"][i] <= 0]
        if not viable or st["t"] == tp.horizon_t:
            return 0, "STOP"
        pick = min(viable, key=lambda i: tp.entities[i].eta_human)
        return pick, "a_probe"

    def star_first_fn(st: Dict, tp: StarScreeningTemplate) -> Tuple[int, str]:
        b = st["beliefs"]
        best = int(np.argmax([b[i] * tp.entities[i].reward_u for i in range(2)]))
        if st["budget_rem"] >= 20 and b[best] >= 0.55:
            return best, "a_join"
        viable = [i for i in range(2) if (st["probed"][i] == 0 or b[i] >= 0.20) and st["streaks"][i] <= 1]
        if not viable or st["t"] == tp.horizon_t:
            return 0, "STOP"
        pick = max(viable, key=lambda i: tp.entities[i].reward_u)
        return pick, "a_probe"

    out = {
        "benchmark_3_low_eta_first": run_policy_mc(tpl3, low_eta_first_fn),
        "benchmark_3_star_first": run_policy_mc(tpl3, star_first_fn),
    }
    print(json.dumps(out, indent=2, ensure_ascii=False))

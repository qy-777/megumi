"""MEGUMI 全局默认基准场景：N=8, T=8, K=4（学术严谨性修正版）。

本文件是**默认基准环境的配置与理论规格**，只定义参数、机制函数与学术闸门，
不修改 core/ 与 solvers/ 任何现有文件；实际求解由后续新增的向量化轨迹
MCCFR 引擎（须先过 (N=3,T=3,K=3) 前置对拍）承担。

四项学术硬约束（与 experiments/_academic_gates.py 单点定义严格一致）
------------------------------------------------------------------
1. 竞争均衡非退化：A 与 R_1/R_2 在预算、成本、信号产出、平局结算上严格对称；
   锚点均衡 u_win ∈ [0.30, 0.70]，越界 STATUS: FAILED。
2. 消除严格劣策略：响应 D 有确定性资源回血 + 保底收益，完全无视 D 触发
   群体情绪惩罚；锚点均衡 u_distract ∈ [0.15, 0.55]（不再靠启发式凑数）。
3. ANOVA 实用显著性熔断：SS_total<1e-6 / |效应|<1e-4 => DEGENERATE/NEGLIGIBLE，
   F/p 不输出数值（由 _suite_common.anova_md / run_megumi_l32.step3 统一执行）。
4. 双档样本外压力测试：局部 |dev_Q|∈[0.005,0.02]（ΔA 锁 ±0.02），
   Stress |dev_Q|∈[0.03,0.08]；由 _suite_common.dirichlet_shift_ensemble
   + G.gate_oos_band 逐样本断言（由 run_megumi_l32.step4 执行）。

六项核心机制（默认全开，不做消融式临时开启）
-------------------------------------------
M1 联合行动即时干扰   M2 2D 动态资源结算（含原生 a4）
M3 三档重尾 + 马尔可夫持续扰动                 M4 非对称滞后（影响 p 与 A）
M5 三态旁观元数据观测                         M6 非线性效用熔断
"""
from dataclasses import dataclass, field

import numpy as np

from experiments import _academic_gates as G

# --------------------------------------------------------------------------
# 0. 规模、角色、行动
# --------------------------------------------------------------------------
N, T, K = 8, 8, 4
A, M = 0, 1
R = (2, 3)                    # 2 名同类竞争者
D = (4, 5, 6, 7)             # 4 名同类混淆/旁观者
SUITORS = (A,) + R            # 3 名同类求偶者，策略共享、严格对称
BYSTANDERS = D
PAIRS = [(i, j) for i in range(N) for j in range(N) if i != j]   # 56 ordered pairs
N_MATRICES = len(PAIRS) * 3                                       # 168 张三层矩阵

# 5 个行动：a0 维持 / a1 深耕 M / a2 广播 / a3 响应 D / a4 复合双线(a1+a3)
ACTION_LABELS = ("a0", "a1", "a2", "a3", "a4")
N_ACTIONS = len(ACTION_LABELS)
A_IDX_RESPOND_D, A_IDX_COMPOSITE = 3, 4

# 2D 异质不可替代资源 (time, energy)：列线性无关（a1 偏精力，a3 偏时间，a4 兼顾）
COST2 = np.array([[1.0, 1.0],     # a0
                  [1.0, 2.0],     # a1 偏精力
                  [2.0, 2.0],     # a2 广播
                  [2.0, 0.5],     # a3 偏时间
                  [2.4, 3.0]],    # a4 复合（未含 C3 拥堵溢价）
                  dtype=float)
C_MAX = COST2.max(0) * T          # 逐维最高总消耗
C_MIN = COST2.min(0) * T

# 修正 1：A 与 R_k 共享同一张成本表、产出表、预算表与平局结算律（严格对称）
SUITOR_COST = {r: COST2.copy() for r in SUITORS}
SUITOR_OUTPUT_TO_M = np.array([1.0, 2.0, 2.0, 0.0, 2.0])   # V_{i,M}(a)
SUITOR_OUTPUT_TO_R = np.array([0.0, 1.0, 2.0, 0.0, 1.0])
SUITOR_OUTPUT_TO_D = np.array([0.0, 0.0, 2.0, 2.0, 2.0])
BUDGET0_2D = np.array([14.0, 14.0])                        # 全员相同（含 R_k）
TIE_SETTLEMENT = "equal_share_no_protagonist_bonus"        # 平局按参与者等分，无 A 偏向
M_INCLINATION_PRIOR = np.ones(len(SUITORS)) / len(SUITORS) # 无先验优势

# 修正 2：D 的真实博弈经济激励（使响应 D 与深耕 M 构成帕累托权衡）
D_RESPONSE_RECOVERY = np.array([0.0, 1.2])   # 确定性精力回血
D_RESPONSE_FLOOR = 0.35                      # 确定性短期保底收益（进入 u_res/u_stab 通道）
IGNORE_D_PENALTY = np.array([0.0, 0.9])      # 全期无视 D 的群体情绪惩罚（额外精力扣减）
D_SWITCH_PREMIUM = 0.275                     # a4 多线切换拥堵溢价 27.5%（C3 +1 水平）
FUSE_STABILITY_THRESHOLD = 0.45              # M6：稳定度熔断阈值
FUSE_PENALTY = 0.6                           # M6：非线性惩罚强度

# CFR+ 标量化权重（4 维效用向量保留完整输出）
WEIGHTS = np.array([1.0, 0.3, 0.2, -0.1])
DVS = ("u_win", "u_res", "u_stab", "u_distract")


# --------------------------------------------------------------------------
# 1. 六项核心机制（默认开启，纯配置层函数，不触碰引擎）
# --------------------------------------------------------------------------
def m1_joint_interference(p_am, actions, shock=0.0):
    """M1：当期多方同时高声量（a2）即时压低 p_AM 并抬高传播层噪声。"""
    n_broadcast = sum(1 for r in SUITORS if int(actions[r]) == 2)
    crowd = min(n_broadcast / max(len(SUITORS) - 1, 1), 1.0)
    p_eff = float(np.clip(p_am * (1.0 - 0.35 * crowd) - 0.05 * shock, 0.0, 1.0))
    base_noise = float(0.10 * crowd + 0.03 * abs(shock))
    return {"p_am_effective": p_eff, "M_base_noise_inflation": base_noise,
            "n_broadcast": n_broadcast, "enabled": True}


def m2_settle_budget(b, action, *, respond_d=False, full_ignore_d=False,
                     conflict=False, low_intensity=False, premium=0.0):
    """M2：2D 逐维动态结算；低强度恢复精力、冲突/冷暴力/无视 D 额外扣减。"""
    cost = COST2[int(action)].copy()
    if int(action) == A_IDX_COMPOSITE:
        cost *= (1.0 + premium)
    gain = np.zeros(2)
    if respond_d:
        gain += D_RESPONSE_RECOVERY          # 确定性回血 -> a3/a4 非严格劣
    if low_intensity:
        gain += np.array([0.0, 0.4])
    loss = np.zeros(2)
    if full_ignore_d:
        loss += IGNORE_D_PENALTY
    if conflict:
        loss += np.array([0.5, 0.5])
    return np.clip(np.asarray(b, float) - cost + gain - loss, 0.0, None)


def m3_heavy_tail_shock(rng, state=0, persist=0.45):
    """M3：三档重尾（平稳 .70 / 中度 .20 / 极端 .10）+ 马尔可夫跨期持续。"""
    trans = np.array([[0.80, 0.15, 0.05],
                      [0.60, 0.25, 0.15],
                      [0.30, 0.25, 0.45]])
    nxt = int(rng.choice(3, p=trans[state])) if state == 2 and rng.random() < persist \
        else int(rng.choice(3, p=np.array([0.70, 0.20, 0.10])))
    magnitude = {0: 0.0, 1: 0.15, 2: 0.40}[nxt]
    return {"state": nxt, "magnitude": magnitude, "stationary": [0.70, 0.20, 0.10],
            "persistence": persist, "enabled": True}


def m4_hysteresis(trust, event, *, repair=False):
    """M4：信任建立慢(+0.04)、崩塌快(-0.20)，同时影响 p 与解码偏斜 A；含高成本修复通道。"""
    delta = 0.20 if repair else (0.04 if event > 0 else -0.20 * abs(event))
    t = float(np.clip(trust + delta, 0.0, 1.0))
    return {"trust": t, "p_gain": 0.25 * t, "A_skew": 0.8 * (1.0 - t),
            "repair_cost": np.array([2.0, 2.0]) if repair else np.zeros(2),
            "asymmetric": "build_slow_collapse_fast", "enabled": True}


BYSTANDER_STATES = ("UNDISCOVERED", "CONTACT_ONLY", "FULL_CONTENT")  # M5 三态


def m5_bystander_metadata(detected, content_visible):
    """M5：三态旁观元数据；CONTACT_ONLY 只知接触发生、无内容元数据。"""
    if not detected:
        return BYSTANDER_STATES[0]
    return BYSTANDER_STATES[2] if content_visible else BYSTANDER_STATES[1]


def m6_nonlinear_fuse(u4, weights=WEIGHTS):
    """M6：关系稳定度跌破阈值的非线性惩罚，禁止纯线性无限替代。"""
    u4 = np.asarray(u4, float)
    stab = u4[2]
    penalty = FUSE_PENALTY * (FUSE_STABILITY_THRESHOLD - stab) ** 2 \
        if stab < FUSE_STABILITY_THRESHOLD else 0.0
    return {"scalar": float(weights @ u4 - penalty), "utility_vector": u4.copy(),
            "fuse_triggered": bool(stab < FUSE_STABILITY_THRESHOLD),
            "fuse_penalty": float(penalty), "enabled": True}


# --------------------------------------------------------------------------
# 2. 理论矩阵生成器（K=4 推广，零手调单个元素）
# --------------------------------------------------------------------------
def iso_kernel(z, k=K):
    return z * np.eye(k) + (1.0 - z) * np.ones((k, k)) / k


def skew_kernel(z, skew, k=K):
    """保持每行对角元 d 不变，把非对角误差压向低档或高档信号。"""
    Mx = iso_kernel(z, k)
    out = np.zeros_like(Mx)
    for i in range(k):
        d = Mx[i, i]
        e = 1.0 - d
        low = 0.5 * (1.0 + skew) * e
        high = 0.5 * (1.0 - skew) * e
        others = [j for j in range(k) if j != i]
        lows = [j for j in others if j < i]
        highs = [j for j in others if j > i]
        if lows:
            for j in lows: out[i, j] = low / len(lows)
        if highs:
            for j in highs: out[i, j] = high / len(highs)
        if not lows and highs:
            for j in highs: out[i, j] += low / len(highs)
        if not highs and lows:
            for j in lows: out[i, j] += high / len(lows)
        out[i, i] = d
    return out


def theory_matrices(Q=0.65, skew=0.0, alpha=(1 / 3, 1 / 3, 1 / 3),
                    delta_heterogeneity=False, M_src=0.0):
    """由标称 Q 反解 z 并按层级分配；返回 (56,3,K,K)。

    对称核下乘积保真度恒为 Q；定向偏斜会保持每行对角元但重分配非对角误差，
    故实际端到端 Q 允许有微小偏离，必须由 fidelity() 实测后写入审计清单，
    不得把标称值当作实测值（零造假红线）。
    """
    z_total = ((K * Q - 1.0) / (K - 1.0)) ** (1.0 / 3.0)
    zs = [z_total ** (3.0 * a) for a in alpha]
    mats = np.empty((len(PAIRS), 3, K, K))
    for p, (i, j) in enumerate(PAIRS):
        s = skew
        if delta_heterogeneity and j in D:          # D 放大偏斜
            s = min(1.0, skew + 0.4)
        if delta_heterogeneity and j == M:          # M 防御偏斜
            s = max(-1.0, -skew)
        for l in range(3):
            mats[p, l] = skew_kernel(zs[l], s)
        if M_src > 0 and j == M:                    # 来源混淆：锁定 Q 仅混合发送者身份
            mats[p, 0] = (1 - M_src) * mats[p, 0] + M_src * iso_kernel(zs[0])
    return mats


def fidelity(mats):
    """(Q, A)：群体平均合成核的端到端正确率与定向偏斜。"""
    comp = np.einsum("pij,pjk,pkl->pil", mats[:, 0], mats[:, 1], mats[:, 2]).mean(0)
    q = float(sum(comp[i, i] for i in range(K)) / K)
    off = comp.sum() - np.trace(comp)
    num = sum(comp[u, w] for u in range(K) for w in range(u)) - \
          sum(comp[u, w] for u in range(K) for w in range(u + 1, K))
    return q, float(num / max(off, 1e-12))


# --------------------------------------------------------------------------
# 3. 终局结算（对称 + 非严格劣 + 非线性熔断）
# --------------------------------------------------------------------------
def win_share(inclination):
    """修正 1：按 M 终期倾向做严格对称结算，平局等分，无 A 偏向。"""
    inc = np.asarray(inclination, float)
    w = np.exp(3.0 * (inc - inc.max()))
    w /= w.sum()
    return (w + M_INCLINATION_PRIOR * 0.02) / (1.0 + 0.02)


def terminal_utility(*, inclination, budget, budget0, stability, distract_share,
                     respond_d_share, floor_accrued):
    """4 维效用向量 [u_win, u_res, u_stab, u_distract]。

    修正 2：u_distract 不再是纯负项——响应 D 的回血与保底收益进入 u_res/u_stab，
    完全无视 D 触发情绪惩罚，故 a3/a4 与 a1 构成真实帕累托权衡。
    """
    w = win_share(inclination)
    u_res = float(np.mean(np.clip(np.asarray(budget) / np.asarray(budget0), 0, 1)))
    u_stab = float(np.clip(stability + D_RESPONSE_FLOOR * floor_accrued, 0, 1))
    u_distract = float(np.clip(distract_share + 0.25 * respond_d_share, 0, 1))
    return np.array([float(w[0]), u_res, u_stab, u_distract])


# --------------------------------------------------------------------------
# 4. 学术闸门接线（四条硬约束在此显式落地）
# --------------------------------------------------------------------------
ACADEMIC_CONSTRAINTS = dict(G.ALL_CONSTRAINTS)


def validate_anchor(metrics, raise_on_fail=True):
    """修正 1/2：锚点 CFR+ 均衡非退化闸门（含前序 mask/lock/expl 闸门）。"""
    return G.gate_anchor_non_degenerate(metrics, raise_on_fail=raise_on_fail)


def validate_design(alias_result, raise_on_fail=True):
    return G.gate_alias(alias_result, raise_on_fail=raise_on_fail)


def validate_frontend_crosscheck(max_policy_error, max_utility_error, raise_on_fail=True):
    """(N=3,T=3,K=3) 新向量化 MCCFR 与旧 tabular CFR+ 对拍放行闸门。"""
    return G.gate_crosscheck(max_policy_error, max_utility_error,
                             raise_on_fail=raise_on_fail)


def validate_trajectory_engine(mc_standard_error, raise_on_fail=True):
    return G.gate_mc_standard_error(mc_standard_error, raise_on_fail=raise_on_fail)


def validate_oos(tier, dev_q, raise_on_fail=True):
    """修正 4：双档 dev_Q 实带断言；越界 STATUS: FAILED。"""
    band = G.OOS_LOCAL_BAND if tier == "local" else G.OOS_STRESS_BAND
    return G.gate_oos_band(tier, dev_q, band, raise_on_fail=raise_on_fail)


BASELINE_SPEC = {
    "N": N, "T": T, "K": K, "roles": {"A": A, "M": M, "R": list(R), "D": list(D)},
    "ordered_pairs": len(PAIRS), "n_transition_matrices": N_MATRICES,
    "shared_strategy_groups": {"suitors": list(SUITORS), "bystanders": list(D)},
    "suitor_symmetry": {"cost": "identical COST2", "output_to_M": "identical vector",
                        "budget": BUDGET0_2D.tolist(), "tie": TIE_SETTLEMENT,
                        "inclination_prior": M_INCLINATION_PRIOR.tolist()},
    "d_incentives": {"recovery": D_RESPONSE_RECOVERY.tolist(),
                     "short_term_floor": D_RESPONSE_FLOOR,
                     "ignore_penalty": IGNORE_D_PENALTY.tolist(),
                     "composite_switch_premium": D_SWITCH_PREMIUM},
    "resources": {"dimensions": ["time", "energy"], "cost_matrix": COST2.tolist(),
                  "C_max": C_MAX.tolist(), "C_min": C_MIN.tolist(),
                  "linear_independence_rank": int(np.linalg.matrix_rank(COST2)),
                  "native_composite_action": "a4"},
    "mechanisms_enabled": {"M1_joint_interference": True, "M2_dynamic_2d_budget": True,
                           "M3_heavy_tail_markov": True, "M4_hysteresis": True,
                           "M5_three_state_metadata": True, "M6_nonlinear_fuse": True},
    "academic_constraints": ACADEMIC_CONSTRAINTS,
    "min_trajectories": G.MIN_TRAJECTORIES, "mc_standard_error_max": G.MC_STANDARD_ERROR_MAX,
    "master_seed": G.MASTER_SEED,
}

AUDIT_MANIFEST_FIELDS = ("master_seed", "engine_and_script_sha256", "design_matrix_X",
                         "alias_inner_products", "calibrated_parameters",
                         "per_batch_max_mean_exploitability", "mc_standard_error",
                         "gpu_memory_peak_bytes", "device", "total_runtime_s", "status")


# --------------------------------------------------------------------------
# 5. 自检（CPU 秒级，验证四项约束的接线与对称性，不代替 GPU 全量实验）
# --------------------------------------------------------------------------
def self_check():
    out = {}
    out["cost_rank"] = int(np.linalg.matrix_rank(COST2))
    out["suitor_tables_identical"] = all(
        np.array_equal(SUITOR_COST[r], COST2) for r in SUITORS)
    out["tie_symmetric"] = np.allclose(win_share(np.ones(len(SUITORS))), 1 / 3, atol=0.01)
    # 修正 2：响应 D 的确定性回血 + 完全无视 D 的惩罚
    b_resp = m2_settle_budget(BUDGET0_2D, A_IDX_RESPOND_D, respond_d=True)
    b_deep = m2_settle_budget(BUDGET0_2D, 1, full_ignore_d=True)
    out["d_response_non_dominated"] = bool(b_resp[1] > b_deep[1])
    out["fix1_u_win_band"] = list(G.U_WIN_BAND)
    out["fix2_u_distract_band"] = list(G.U_DISTRACT_BAND)
    out["fix3_anova_fuse"] = [G.ANOVA_SS_TOTAL_MIN, G.ANOVA_EFFECT_MIN]
    out["fix4_oos_bands"] = [list(G.OOS_LOCAL_BAND), list(G.OOS_STRESS_BAND)]
    # 退化值必须触发 FAILED
    out["gate_rejects_u_win_ceiling"] = G.gate_anchor_non_degenerate(
        {"u_win": 1.0, "u_distract": 0.30}, raise_on_fail=False)["STATUS"]
    out["gate_rejects_u_distract_floor"] = G.gate_anchor_non_degenerate(
        {"u_win": 0.50, "u_distract": 0.0}, raise_on_fail=False)["STATUS"]
    out["gate_accepts_balanced"] = G.gate_anchor_non_degenerate(
        {"u_win": 0.50, "u_distract": 0.30}, raise_on_fail=False)["STATUS"]
    out["anova_degenerate"] = G.practical_significance(4e-20, 0.0)
    out["anova_negligible"] = G.practical_significance(1.0, 1e-9)
    out["anova_ok"] = G.practical_significance(1.0, 0.1)
    out["oos_local_pass"] = G.gate_oos_band(
        "local", np.array([0.006, 0.019]), G.OOS_LOCAL_BAND,
        raise_on_fail=False)["STATUS"]
    out["oos_pseudo_reject"] = G.gate_oos_band(
        "pseudo", np.full(5, 1e-12), G.OOS_LOCAL_BAND,
        raise_on_fail=False)["STATUS"]
    out["stress_pass"] = G.gate_oos_band(
        "stress", np.array([0.031, 0.078]), G.OOS_STRESS_BAND,
        raise_on_fail=False)["STATUS"]
    out["bystander_states"] = [m5_bystander_metadata(False, False),
                               m5_bystander_metadata(True, False),
                               m5_bystander_metadata(True, True)]
    out["fuse_triggered"] = m6_nonlinear_fuse([0.5, 0.5, 0.2, 0.3])["fuse_triggered"]
    out["theory_Q"] = fidelity(theory_matrices(Q=0.65))[0]
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(self_check(), ensure_ascii=False, indent=2))

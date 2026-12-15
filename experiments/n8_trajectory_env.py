"""N=8 / T=8 / K=4 GPU trajectory environment (vectorised, CRN replayable).

All 8 players are adaptive strategy subjects; same-type players share one
policy table (suitors A/R1/R2, bystanders D1..4, M alone).  Dirichlet ensembles
are carried in the trajectory-batch ``cfg`` dimension.  Infosets use the
bounded sufficient-statistic code of ``solvers.mccfr_trajectory.InfosetCodec``
(cognitive filter Phi_it), so no dense full-history table is materialised.

Six core mechanisms (from scenarios/megumi_n8_t8.py) are ON by default:
 M1 joint-action interference   M2 2D dynamic resource settlement + a4
 M3 heavy-tail Markov shock      M4 asymmetric hysteresis (p and A)
 M5 three-state bystander meta   M6 non-linear stability fuse
"""
import torch

from scenarios import megumi_n8_t8 as S
from solvers.mccfr_trajectory import InfosetCodec

GROUPS = ("suitors", "M", "bystanders")
GROUP_OF_PLAYER = torch.tensor([0, 1, 0, 0, 2, 2, 2, 2], dtype=torch.long)
N_ACTIONS_GROUP = (5, 3, 2)
GROUP_COST = torch.tensor(
    [S.COST2.tolist(),
     [[1., 1.], [1., 1.], [1., 1.], [0., 0.], [0., 0.]],
     [[1., .5], [1., .5], [0., 0.], [0., 0.], [0., 0.]]], dtype=torch.float64)
# objective signal V_{j->i}(a) in 0..K-1, per ordered pair, padded to 5 actions
OUT = torch.zeros((S.N, S.N, 5), dtype=torch.long)
for j in range(S.N):
    for i in range(S.N):
        if i == j:
            continue
        if j in S.SUITORS:
            v = (S.SUITOR_OUTPUT_TO_M if i == S.M else
                 S.SUITOR_OUTPUT_TO_R if i in S.SUITORS else
                 S.SUITOR_OUTPUT_TO_D if i in S.D else
                 S.SUITOR_OUTPUT_TO_M)
        elif j == S.M:
            v = (0., 1., 2.) if i in S.SUITORS else (0., 0.5, 1.)
        else:
            v = (1., 2.) if i in S.SUITORS else ((0., 1.5) if i == S.M else (0., 1.))
        for a, x in enumerate(v):
            OUT[j, i, a] = min(S.K - 1, int(round(x)))
PAIR_INDEX = {(i, j): p for p, (i, j) in enumerate(S.PAIRS)}
SENDERS = [torch.tensor([j for j in range(S.N) if j != i], dtype=torch.long)
           for i in range(S.N)]
PAIR_IDX = [torch.tensor([PAIR_INDEX[(int(j), i)] for j in SENDERS[i]],
                         dtype=torch.long) for i in range(S.N)]
# visibility channel type per (sender,receiver): 0=p1 core / 1=p2 confound / 2=p3 rival / 3=default
PTYPE = torch.zeros((S.N, S.N), dtype=torch.long)
for j in range(S.N):
    for i in range(S.N):
        if (j == S.M and i in S.SUITORS) or (j in S.SUITORS and i == S.M):
            PTYPE[j, i] = 0
        elif (j in S.D and i in S.SUITORS) or (j in S.SUITORS and i in S.D):
            PTYPE[j, i] = 1
        elif (j in S.R and i == S.A) or (j == S.A and i in S.R) or \
             (j in S.R and i in S.R):
            PTYPE[j, i] = 2
        else:
            PTYPE[j, i] = 3

# per-player scalarisation weights: suitors use the paper weights; M seeks a
# true high investor + stability; D seeks interaction share (M6 fuse applied to all)
WPLAYER = torch.zeros((S.N, 4), dtype=torch.float64)
for _p in S.SUITORS:
    WPLAYER[_p] = torch.as_tensor(S.WEIGHTS, dtype=torch.float64)
WPLAYER[S.M] = torch.tensor([0.3, 0.1, 1.0, -0.1], dtype=torch.float64)
for _p in S.D:
    WPLAYER[_p] = torch.tensor([0.0, 0.1, 0.2, 1.0], dtype=torch.float64)

# 稳定性保底叠加系数（审计修复 1）：D_RESPONSE_FLOOR 的短期保底已经通过
# D_RESPONSE_RECOVERY 进入 u_res 通道、通过 bonus 进入标量化效用；此处只保留
# 一个远小于原始 0.35 的叠加系数，防止 u_stab 顶死在 0.99+。
STAB_FLOOR_COEF = 0.08
# 有效稳定互动的边际折扣（M 每期都在行动 != 稳定度 1.0）
STAB_SLOPE = 0.72
# 遗忘率（审计修复 / Suite B5）：显式标记非完美回忆的近似前向仿真
FORGET_DELTA = 0.20


class N8TrajectoryEnv:
    def __init__(self, matrices, params, *, device="cuda", L=65536, seed=20261215,
                 dtype=torch.float64):
        """matrices [C,56,3,K,K]; params = per-config dict list (length C).

        ``run`` in each dict identifies which orthogonal row this ensemble
        member belongs to; used for the reported-mean MC standard error.
        """
        self.device = torch.device(device)
        self.dtype = dtype
        self.seed = int(seed)
        self.P, self.D, self.G, self.A = S.N, 4, len(GROUPS), 5
        self.C = int(matrices.shape[0])
        plist = [dict(params)] * self.C if isinstance(params, dict) else [dict(p) for p in params]
        if len(plist) != self.C:
            raise ValueError("params length must equal ensemble batch C")
        self.params = plist
        self.codec = InfosetCodec(self.G, S.T, S.K)
        self.I = self.codec.size
        self.L = int(L)
        self.group_of_player = GROUP_OF_PLAYER.to(self.device)
        get = lambda k, d: torch.tensor([float(p.get(k, d)) for p in plist],
                                        dtype=dtype, device=self.device)
        self.b0 = torch.stack([torch.as_tensor(p.get("budget", S.BUDGET0_2D),
                                               dtype=dtype) for p in plist]).to(self.device)
        self.mask_gain = get("mask_gain", 1.0)
        self.p1, self.p2, self.p3 = get("p1", .55), get("p2", .625), get("p3", .475)
        self.skew = get("skew", .4)
        self.hysteresis = get("hysteresis", .175)
        self.shock_amp = get("shock_amp", .35)
        # F3: 0 = 用独立乘积期望替代 xi_t 的马尔可夫联合期望
        self.shock_persist = get("shock_persist", 1.0)
        self.premium, self.fatigue = get("premium", 0.), get("fatigue", 0.)
        self.content_vis = get("content_vis", .60)
        self.crowd_coef = get("crowd_coef", .35)
        self.d_incentive = get("d_incentive", 1.0)
        # 第二阶段校准：D 响应回血增益与全期无视 D 的情绪惩罚强度
        self.d_recovery = get("d_recovery", 1.0)
        self.ignore_penalty = get("ignore_penalty", 0.20)
        # --- Suite B：认知记忆与策略解耦（逐配置开关，各自独立通道） -------
        self.phi_a = get("phi_a", 1.0)          # B1: A 记忆窗口 0=最近1期 1=全历史
        self.phi_m = get("phi_m", 1.0)          # B2: M 记忆窗口
        self.kernel_a = get("kernel_a", 1.0)    # B3: A 策略核 0=Salience-Chaser 1=MCCFR
        self.d_motive = get("d_motive", 1.0)    # B4: D 动机 0=U_D=0 外生脉冲 1=MCCFR
        self.delta_forget = get("delta_forget", 0.0)  # B5: 0=完美回忆 0.20=非完美回忆
        # --- Suite C：多维资源与复合行动 ------------------------------------
        self.a4_on = get("a4_on", 1.0)          # C1: 原生复合行动 a4 开关
        self.res_dim = get("res_dim", 1.0)      # C2: 0=1D 标量预算 1=2D 异质预算
        # C3 = budget (self.b0), C4 = premium, C5 = fatigue
        # --- Suite D：联合可见度 Copula 与沉默归因 --------------------------
        self.rho_vis = get("rho_vis", 0.0)      # D1: -1 Fréchet 下界 +1 上界 0 独立
        self.obs_confirm = get("obs_confirm", 0.0)   # D2: 0 中性缺失 1 可确认沉默
        self.silence_bias = get("silence_bias", 0.0) # D3: 0 中性 1 定向解码 0
        self.r_coupling = get("r_coupling", 0.0)     # D4: 0 独立 1 Fréchet 上界
        self.run_of_cfg = torch.tensor([int(p.get("run", 0)) for p in plist],
                                      dtype=torch.long, device=self.device)
        self.n_runs = int(self.run_of_cfg.max().item()) + 1
        mats = torch.as_tensor(matrices, dtype=dtype, device=self.device)
        # composed per-pair kernel: out @ base @ in
        self.comp = torch.einsum("cpij,cpjk,cpkl->cpil",
                                 mats[:, :, 0], mats[:, :, 1], mats[:, :, 2])
        self.comp = self.comp / self.comp.sum(-1, keepdim=True).clamp_min(1e-12)
        self.out = OUT.to(self.device)
        self.ptype = PTYPE.to(self.device)
        # C2：1D 通用标量预算时把成本与预算都投影到两维均值（线性无关性消失）
        gc = GROUP_COST[None].expand(self.C, -1, -1, -1).clone().to(dtype)
        b0 = self.b0.clone()
        one_d = (self.res_dim < 0.5)
        if bool(one_d.any()):
            gm = gc.mean(-1, keepdim=True).expand_as(gc)
            gc = torch.where(one_d.cpu()[:, None, None, None], gm, gc)
            bm = b0.mean(-1, keepdim=True).expand_as(b0)
            b0 = torch.where(one_d[:, None], bm, b0)
        self.gcost = gc.to(self.device)
        self.b0 = b0.to(self.device)
        self.wplayer = WPLAYER.to(dtype=dtype, device=self.device)
        self.senders = [x.to(self.device) for x in SENDERS]
        self.pair_idx = [x.to(self.device) for x in PAIR_IDX]
        self.weights_ = torch.as_tensor(S.WEIGHTS, dtype=dtype, device=self.device)
        self.legal = self._build_legal()
        self.set_trajectories(self.L, seed=self.seed)

    def _build_legal(self):
        """Legality from the bounded infoset code's budget bucket, per config."""
        B, H, Sh, M = self.codec.B, self.codec.H, self.codec.S, self.codec.M
        O, T = self.codec.n_obs, self.codec.T
        i = torch.arange(self.I, dtype=torch.long)
        bb = (i // (M * Sh * H)) % B
        g = i // (M * Sh * H * B * O * T)
        ratio = (bb.double() + 0.5) / B
        avail = ratio[None, :, None] * self.b0.cpu()[:, None, :] * \
            self.mask_gain.cpu()[:, None, None]                  # [C,I,2]
        cost = self.gcost.cpu()                                  # [C,G,5,2]
        legal = torch.zeros((self.C, self.G, self.I, self.A), dtype=torch.bool)
        for gg in range(self.G):
            ok = (cost[:, gg][:, None, :, :] <= avail[:, :, None, :]).all(-1)
            ok[:, :, N_ACTIONS_GROUP[gg]:] = False
            ok[:, :, 0] = True                                   # a0/m0/d0 always legal
            # C1: -1 禁用原生复合行动 a4，强制单选互斥
            ok[:, :, S.A_IDX_COMPOSITE] &= (self.a4_on.cpu()[:, None] > 0.5)
            legal[:, gg] = ok & (g == gg)[None, :, None]
        return legal.to(self.device)

    CRN_KEYS = ("u_act", "u_obs", "u_disc", "u_by", "u_shock", "u_forget",
                "u_joint", "u_rival", "u_pulse", "cfg", "forced_t", "forced_p")

    def set_trajectories(self, L, seed=None):
        """Regenerate CRN draws deterministically (bit-reproducible)."""
        self.L0 = int(L)
        g = torch.Generator(device="cpu").manual_seed(int(seed if seed is not None else self.seed))
        rnd = lambda *s: torch.rand(*s, generator=g, dtype=self.dtype).to(self.device)
        self._crn = {
            "u_act": rnd(self.L0, S.T, S.N), "u_obs": rnd(self.L0, S.T, S.N),
            "u_disc": rnd(self.L0, S.T, S.N), "u_by": rnd(self.L0, S.T, S.N),
            "u_shock": rnd(self.L0, S.T),
            "u_forget": rnd(self.L0, S.T, S.N), "u_joint": rnd(self.L0, S.T, 2),
            "u_rival": rnd(self.L0, S.T), "u_pulse": rnd(self.L0, S.T, S.N),
            "cfg": torch.randint(self.C, (self.L0,), generator=g).to(self.device),
            "forced_t": torch.randint(S.T, (self.L0,), generator=g).to(self.device),
            "forced_p": torch.randint(S.N, (self.L0,), generator=g).to(self.device)}
        self.set_view(getattr(self, "view_mode", "base"))

    def set_view(self, mode):
        """'base' = one trajectory per CRN draw; 'replay' = all A forced
        counterfactual actions replayed inside ONE vectorised simulate call.
        Replay rows are a-major: reshape(A, L0, ...) recovers action index.
        """
        self.view_mode = mode
        if mode == "base":
            for k, v in self._crn.items():
                setattr(self, k, v)
            self.L = self.L0
            self.replay_action = None
        elif mode == "replay":
            A = self.A
            for k, v in self._crn.items():
                setattr(self, k, v.repeat(A, *([1] * (v.ndim - 1))))
            self.L = A * self.L0
            self.replay_action = torch.arange(A, device=self.device).repeat_interleave(self.L0)
        else:
            raise ValueError(mode)
        self.lin = torch.arange(self.L, device=self.device)
        return self

    def _key(self, p, t, last_obs, budget, trust, shock_state, meta, forgot=None):
        """Bounded sufficient statistic Phi_it, with cognitive memory window.

        phi=1 -> full-history sufficient statistic (cumulative trust + Markov
                 shock state); phi=0 -> only the most recent period (trust and
                 shock buckets derived from last_obs / reset to neutral).
        B5 imperfect recall additionally masks the previous-period own action
        out of the code's metadata state (approximate forward simulation).
        """
        g = self.group_of_player[p]
        phi = torch.where(g == 0, self.phi_a[self.cfg],
                          torch.where(g == 1, self.phi_m[self.cfg],
                                      torch.ones_like(self.phi_a[self.cfg])))
        ratio = (budget[:, p] / self.b0[self.cfg]).mean(-1).clamp(0, 1)
        bb = torch.clamp((ratio * self.codec.B).long(), 0, self.codec.B - 1)
        hb_full = torch.clamp((trust[:, p] * self.codec.H).long(), 0, self.codec.H - 1)
        obs_recent = last_obs[:, p].clamp(0, S.K - 1)
        hb_recent = torch.clamp(((obs_recent.double() + 0.5) *
                                 self.codec.H / S.K).long(), 0, self.codec.H - 1)
        hb = torch.where(phi > 0.5, hb_full, hb_recent)
        sb = torch.where(phi > 0.5,
                         torch.clamp(shock_state.long(), 0, self.codec.S - 1),
                         torch.zeros_like(shock_state.long()))
        m = meta[:, p]
        if forgot is not None:
            m = torch.where(forgot, torch.zeros_like(m), m)
        return self.codec.encode(g.expand(self.L), t, last_obs[:, p], bb, hb, sb, m)

    def simulate(self, policy, forced_action=None):
        """One CRN-aligned trajectory simulation; returns utilities + diagnostics."""
        L, N, T, K = self.L, S.N, S.T, S.K
        cfg, lin = self.cfg, self.lin
        keys = torch.empty((L, T, N), dtype=torch.long, device=self.device)
        acts = torch.empty((L, T, N), dtype=torch.long, device=self.device)
        budget = self.b0[cfg][:, None, :].expand(L, N, 2).clone()
        trust = torch.full((L, N), 0.5, dtype=self.dtype, device=self.device)
        last_obs = torch.full((L, N), K, dtype=torch.long, device=self.device)
        meta = torch.zeros((L, N), dtype=torch.long, device=self.device)
        shock = torch.zeros(L, dtype=torch.long, device=self.device)
        incl = torch.zeros((L, 3), dtype=self.dtype, device=self.device)
        stab = torch.zeros(L, dtype=self.dtype, device=self.device)
        distract = torch.zeros(L, dtype=self.dtype, device=self.device)
        respond = torch.zeros(L, dtype=self.dtype, device=self.device)
        lock_ev = torch.zeros(L, dtype=self.dtype, device=self.device)
        mask_ev = torch.zeros(L, dtype=self.dtype, device=self.device)
        mask_tot = torch.zeros(L, dtype=self.dtype, device=self.device)
        floor_acc = torch.zeros(L, dtype=self.dtype, device=self.device)
        forgot_all = torch.zeros((L, T, N), dtype=torch.bool, device=self.device)
        silence_dec = torch.zeros(L, dtype=self.dtype, device=self.device)
        frechet_e1 = torch.zeros(L, dtype=self.dtype, device=self.device)
        frechet_e2 = torch.zeros(L, dtype=self.dtype, device=self.device)
        U = torch.ones(K, dtype=self.dtype, device=self.device) / K
        for t in range(T):
            # --- M3 heavy-tail Markov shock ---------------------------------
            u = self.u_shock[:, t]
            stationary = torch.tensor([.70, .20, .10], dtype=self.dtype, device=self.device)
            trans = torch.tensor([[.80, .15, .05], [.60, .25, .15], [.30, .25, .45]],
                                 dtype=self.dtype, device=self.device)
            persist = (self.shock_persist[cfg] > 0.5)
            pr = torch.where(((shock == 2) & (u < .45) & persist)[:, None],
                             trans[shock], stationary[None, :].expand(L, -1))
            nxt = (u[:, None] > pr.cumsum(-1)).sum(-1).clamp(0, 2).long()
            shock = nxt
            mag = torch.tensor([0., .15, .40], dtype=self.dtype, device=self.device)[shock] \
                * self.shock_amp[cfg]
            # --- decisions ---------------------------------------------------
            a_t = torch.empty((L, N), dtype=torch.long, device=self.device)
            for p in range(N):
                forgot = self.u_forget[:, t, p] < self.delta_forget[cfg]
                forgot_all[:, t, p] = forgot
                key = self._key(p, t, last_obs, budget, trust, shock, meta, forgot)
                g = int(self.group_of_player[p].item())
                legal = self.legal[cfg, g, key]                       # [L,5]
                pa = policy[cfg, g, key] * legal.to(self.dtype)
                pa = pa / pa.sum(-1, keepdim=True).clamp_min(1e-300)
                cum = pa.cumsum(-1)
                a = (cum < self.u_act[:, t, p][:, None]).sum(-1).clamp(0, self.A - 1)
                a = torch.where(legal[lin, a], a, torch.zeros_like(a))
                # B3: A 策略核 = 固定启发式 Salience-Chaser（追逐高信号）
                if g == 0:
                    chase = last_obs[:, p].clamp(0, S.K - 1) >= 2
                    heur = torch.where(chase, torch.full_like(a, 2),
                                       torch.full_like(a, 1))
                    heur = torch.where(legal[lin, heur], heur, torch.zeros_like(heur))
                    a = torch.where(self.kernel_a[cfg] < 0.5, heur, a)
                # B4: D 动机退化 -> 无效用导向的外生随机脉冲 (U_D = 0)
                if g == 2:
                    nlegal = legal.to(self.dtype).sum(-1)
                    pulse = (legal.to(self.dtype).cumsum(-1) <
                             self.u_pulse[:, t, p][:, None] * nlegal[:, None]).sum(-1)
                    pulse = pulse.clamp(0, self.A - 1)
                    pulse = torch.where(legal[lin, pulse], pulse, torch.zeros_like(pulse))
                    a = torch.where(self.d_motive[cfg] < 0.5, pulse, a)
                if forced_action is not None:
                    force = (self.forced_t == t) & (self.forced_p == p) & \
                            legal[:, forced_action]
                    a = torch.where(force, torch.full_like(a, forced_action), a)
                elif self.replay_action is not None:
                    fa = self.replay_action
                    force = (self.forced_t == t) & (self.forced_p == p) & \
                            torch.gather(legal, 1, fa[:, None]).squeeze(1)
                    a = torch.where(force, fa, a)
                keys[:, t, p], acts[:, t, p] = key, a
                a_t[:, p] = a
                if t >= 2:
                    mask_ev += (~legal).any(-1).to(self.dtype)
                    mask_tot += 1.
            self.codec.mark(keys[:, t, :], self.group_of_player[None, :].expand(L, N),
                            self.device)
            # --- M1 joint-action interference --------------------------------
            crowd = (a_t[:, list(S.SUITORS)] == 2).to(self.dtype).mean(-1)
            # --- M5 three-state bystander metadata + observations ------------
            obs_t = torch.full((L, N), K, dtype=torch.long, device=self.device)
            for i in range(N):
                send = self.senders[i]
                vs = self.out[send[None, :], i, a_t[:, send]]      # [L,7] signal values
                ty = self.ptype[send, i][None, :]
                p1c, p2c, p3c = self.p1[cfg][:, None], self.p2[cfg][:, None], self.p3[cfg][:, None]
                pj = torch.where(ty == 0, p1c, torch.where(ty == 1, p2c,
                          torch.where(ty == 2, p3c, 0.20))).clone()
                # X3 rival旁观 scales with the sender's action
                rival = self.ptype[send, i] == 2
                scale = torch.where((a_t[:, send] == 0), 0.10,
                            torch.where((a_t[:, send] == 1), .5 * p3c, p3c))
                pj = torch.where(rival[None, :], scale, pj)
                # M2/X2: D choosing d1 pulls visibility to the top
                if i in S.SUITORS:
                    dsel = (send[None, :] >= S.D[0]) & (a_t[:, send] == 1)
                    pj = torch.where(dsel, p2c.expand_as(pj), pj)
                # M4 hysteresis gain + M1/M3 instantaneous interference
                pj = pj + .25 * trust[:, i][:, None] * self.hysteresis[cfg][:, None] * 4.0
                pj = pj * (1.0 - self.crowd_coef[cfg][:, None] * crowd[:, None]) - \
                    .05 * mag[:, None]
                pj = pj.clamp(0.01, 0.995)
                if i == S.M:
                    pj = pj * (1.0 - self.crowd_coef[cfg][:, None] * crowd[:, None])
                # --- D1: Fréchet–Hoeffding copula of joint discovery -------
                # Marginal (p1,p2) is LOCKED: E1 ~ p1, E2 | E1 drawn from the
                # Fréchet lower / independent / upper joint with those edges.
                pc, pf, pr = self.p1[cfg], self.p2[cfg], self.p3[cfg]
                p11 = torch.where(self.rho_vis[cfg] > 0.5, torch.minimum(pc, pf),
                          torch.where(self.rho_vis[cfg] < -0.5,
                                      (pc + pf - 1.0).clamp_min(0.0), pc * pf))
                e1 = self.u_joint[:, t, 0] < pc
                e2 = self.u_joint[:, t, 1] < torch.where(
                    e1, p11 / pc.clamp_min(1e-9),
                    (pf - p11) / (1.0 - pc).clamp_min(1e-9))
                # D4: R metadata discovery coupled to M's core discovery
                # (Fréchet upper with edges (p3,p1)); independent otherwise.
                p11r = torch.minimum(pr, pc)
                er_coup = self.u_rival[:, t] < torch.where(
                    e1, p11r / pc.clamp_min(1e-9),
                    (pr - p11r) / (1.0 - pc).clamp_min(1e-9))
                er = torch.where(self.r_coupling[cfg] > 0.5, er_coup,
                                 self.u_rival[:, t] < pr)
                core, conf, riv = (ty[0] == 0), (ty[0] == 1), (ty[0] == 2)
                gate = torch.ones_like(pj)
                gate = torch.where(core[None, :], e1[:, None].to(self.dtype), gate)
                gate = torch.where(conf[None, :], e2[:, None].to(self.dtype), gate)
                gate = torch.where(riv[None, :], er[:, None].to(self.dtype), gate)
                pj = (pj * gate).clamp_min(0.01)
                frechet_e1 += e1.to(self.dtype)
                frechet_e2 += e2.to(self.dtype)
                kern = self.comp[cfg[:, None], self.pair_idx[i][None, :], vs]  # [L,7,K]
                # M4 decoding skew: tilt the kernel towards low/high signals
                tilt = torch.linspace(-1., 1., K, dtype=self.dtype, device=self.device)
                kern = (kern + (self.skew[cfg] * .04)[:, None, None] * tilt[None, None, :]).clamp_min(1e-9)
                kern = kern / kern.sum(-1, keepdim=True)
                w = pj / pj.sum(-1, keepdim=True).clamp_min(1e-9)
                q = (w[:, :, None] * kern).sum(1)
                q = q / q.sum(-1, keepdim=True).clamp_min(1e-9)
                detected = self.u_disc[:, t, i] < pj.mean(-1).clamp(0.02, 0.98)
                o = (q.cumsum(-1) < self.u_obs[:, t, i][:, None]).sum(-1).clamp(0, K - 1)
                full = self.u_by[:, t, i] < self.content_vis[cfg]
                # --- D2/D3: confirmable silence vs neutral missing ---------
                no_content = ~(detected & full)
                confirm = self.obs_confirm[cfg] > 0.5
                bias = self.silence_bias[cfg] > 0.5
                meta_i = torch.where(detected, torch.where(full, 2, 1), 0).long()
                meta_i = torch.where(no_content & (confirm | bias),
                                     torch.ones_like(meta_i), meta_i)
                # D3: directional decoding of silence as negative signal 0,
                # which triggers M4 asymmetric-hysteresis penalty downstream.
                obs_code = torch.where(no_content & bias, torch.zeros_like(o),
                                       torch.full_like(o, K))
                obs_t[:, i] = torch.where(detected & full, o, obs_code)
                silence_dec += (no_content & bias).to(self.dtype)
                meta[:, i] = meta_i
                last_obs[:, i] = obs_t[:, i]
                if i == S.M:
                    # M inclination: attribute strong observed signal to suitors
                    su = torch.tensor(list(S.SUITORS), dtype=torch.long, device=self.device)
                    pos = (send[None, :] == su[:, None]).to(self.dtype)  # [3,7]
                    contrib = ((o >= 2).to(self.dtype)[:, None] * w * (vs + 1).to(self.dtype) / 4.0) \
                        @ pos.T
                    incl += contrib
            # --- M2 dynamic 2D resource settlement --------------------------
            for p in range(N):
                g = int(self.group_of_player[p].item())
                cost = self.gcost[cfg, g, a_t[:, p]]                  # [L,2]
                if g == 0:
                    cost = cost * torch.where((a_t[:, p] == S.A_IDX_COMPOSITE)[:, None],
                                              1.0 + self.premium[cfg][:, None], 1.0)
                if g == 0 and t > 0:
                    # B5: with imperfect recall the previous-period own action
                    # is dropped with calibrated probability delta_forget=0.20.
                    prev_hi = (acts[:, t - 1, p] >= 2) & ~forgot_all[:, t, p]
                    cost = cost + self.fatigue[cfg][:, None] * prev_hi[:, None]
                gain = torch.zeros_like(cost)
                if g == 0:
                    resp = (a_t[:, p] == S.A_IDX_RESPOND_D) | (a_t[:, p] == S.A_IDX_COMPOSITE)
                    gain += resp[:, None].to(self.dtype) * \
                        (torch.as_tensor(S.D_RESPONSE_RECOVERY, dtype=self.dtype,
                                         device=self.device)[None, :] *
                         self.d_recovery[cfg][:, None])
                    gain += (a_t[:, p] == 0)[:, None].to(self.dtype) * \
                        torch.tensor([0., .4], dtype=self.dtype, device=self.device)[None, :]
                budget[:, p] = (budget[:, p] - cost + gain).clamp_min(0.)
            # --- accumulators ------------------------------------------------
            aA, aM = a_t[:, S.A], a_t[:, S.M]
            is_resp = (aA == S.A_IDX_RESPOND_D) | (aA == S.A_IDX_COMPOSITE)
            stab += (aM != 0).to(self.dtype)
            distract += is_resp.to(self.dtype) + (aA == 2).to(self.dtype) * .25
            respond += is_resp.to(self.dtype)
            floor_acc += (is_resp.to(self.dtype) * S.D_RESPONSE_FLOOR)
            if t > 0:
                lock_ev += ((last_obs[:, S.A] == 0) | (last_obs[:, S.A] == K)).to(self.dtype)
            # M4 asymmetric hysteresis: trust builds slowly, collapses fast
            ev = torch.where(obs_t[:, S.M] >= 2, 1.0,
                             torch.where(obs_t[:, S.M] == 0, -1.0, 0.0))
            trust[:, S.M] = (trust[:, S.M] +
                             torch.where(ev > 0, .04, -.20 * ev.abs())).clamp(0., 1.)
        # --- terminal 4-D utility vector -------------------------------------
        inc = incl / (incl.sum(-1, keepdim=True).clamp_min(1e-9) + 1e-3)
        w = torch.softmax(3.0 * inc, -1)                      # strictly symmetric win share
        stab = stab / S.T
        resp_share = respond / S.T
        u = torch.zeros((L, N, self.D), dtype=self.dtype, device=self.device)
        for k, p in enumerate(S.SUITORS):
            u[:, p, 0] = w[:, k]
            u[:, p, 3] = (distract / S.T + .25 * resp_share).clamp(0, 1)
        attention = resp_share.clamp(0, 1)
        u[:, S.M, 0] = w.amax(-1)
        u[:, S.M, 3] = 0.
        for p in S.D:
            u[:, p, 0] = attention * .5
            u[:, p, 3] = attention
        # 修正 2：完全无视 D 触发群体情绪惩罚（额外精力扣减）
        ignore = (respond == 0).to(self.dtype)
        budget[:, list(S.SUITORS), 1] -= (ignore[:, None] *
            torch.as_tensor(S.IGNORE_D_PENALTY, dtype=self.dtype,
                            device=self.device)[1])
        budget = budget.clamp_min(0.)
        res = (budget / self.b0[cfg][:, None, :]).mean(-1).clamp(0, 1)
        # 审计修复 1：D_RESPONSE_FLOOR 的短期保底激励已通过 u_res 的
        # D_RESPONSE_RECOVERY 回血通道与标量化 bonus 生效；u_stab 只保留一个
        # 下调后的叠加系数 STAB_FLOOR_COEF，避免软天花板顶死在 0.99+。
        u[:, :, 1] = (res + 0.02 * floor_acc[:, None]).clamp(0, 1)
        st = (STAB_SLOPE * stab[:, None] +
              STAB_FLOOR_COEF * floor_acc[:, None]).clamp(0, 1)
        u[:, :, 2] = st.expand(L, N).clone()
        # M6 non-linear fuse
        fuse = torch.where(st < S.FUSE_STABILITY_THRESHOLD,
                           S.FUSE_PENALTY * (S.FUSE_STABILITY_THRESHOLD - st) ** 2,
                           torch.zeros_like(st))
        scores = (u * self.wplayer[None]).sum(-1) - fuse.expand(L, N)
        # 修正 2：确定性短期保底收益 + 无视 D 的情绪惩罚，使响应 D 与深耕 M
        # 构成真实帕累托权衡（不再有严格劣策略）
        # 保底收益饱和化：D_RESPONSE_FLOOR 是「确定性保底」而非无限线性补贴，
        # 边际收益递减才能让均衡出现响应 D 与深耕 M 的真实混合。
        sat = 1.0 - torch.exp(-floor_acc / 0.7)
        bonus = self.d_incentive[cfg] * S.D_RESPONSE_FLOOR * sat - \
            self.ignore_penalty[cfg] * ignore
        for _p in S.SUITORS:
            scores[:, _p] = scores[:, _p] + bonus
        # B4: U_D = 0 -> D players have no utility gradient, so their regret
        # table cannot adapt; their actions are the exogenous random pulse.
        zero_d = self.d_motive[cfg] < 0.5
        for _p in S.D:
            scores[:, _p] = torch.where(zero_d, torch.zeros_like(scores[:, _p]),
                                        scores[:, _p])
        return {"keys": keys, "actions": acts, "scores": scores, "utilities": u,
                "cfg": cfg, "forced_t": self.forced_t, "forced_p": self.forced_p,
                "diagnostics": {"mask_rate": float((mask_ev / mask_tot.clamp_min(1)).mean()),
                                "lock_rate": float((lock_ev / (S.T - 1)).mean()),
                                "u_distract": float(u[:, S.A, 3].mean()),
                                "u_win": float(u[:, S.A, 0].mean()),
                                "u_stab": float(u[:, S.A, 2].mean()),
                                "u_res": float(u[:, S.A, 1].mean()),
                                "frechet_edge_p1": float((frechet_e1 / (T * N)).mean()),
                                "frechet_edge_p2": float((frechet_e2 / (T * N)).mean()),
                                "silence_decoded_rate": float((silence_dec / (T * N)).mean()),
                                "imperfect_recall_approx": bool((self.delta_forget > 0).any()),
                                "n_full_content": float((meta == 2).float().mean()),
                                "n_contact_only": float((meta == 1).float().mean()),
                                "n_undiscovered": float((meta == 0).float().mean())}}

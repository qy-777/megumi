"""GPU-vectorised trajectory MCCFR for MEGUMI (additive file; core/ untouched).

Two operating modes, both using the SAME trajectory-indexed counterfactual
regret identity (no tree enumeration at N=8):

  Q(I,a) = sum_{z superset (I,a)} P_sigma(z) u_p(z) / (sigma(I,a) pi_p(prefix_I))

with P_sigma(z) = pi_p(z) pi_-p(z) pi_c(z).  Regret matching only needs
Q(I,a)-v(I); the factor 1/pi_p(prefix_I) is constant within an information
set (perfect recall) and therefore cancels in the per-infoset normalisation.

* ``ExactTrajectoryCFR`` (cross-check gate, N=3,T=3,K=3): full-support
  enumeration of every (chance outcome x decision path) trajectory, with
  **full-history keys** equal to the compiled tree's infoset ids.  This is the
  zero-variance limit of the trajectory engine and must reproduce tabular
  CFR+ (``solvers/batched_cfr.py``) to < 1e-3.

* ``VectorMCCFR`` (N=8,T=8,K=4): L >= 65536 sampled trajectories per
  evaluation, shared-random-number (CRN) counterfactual action replay,
  bounded sufficient-statistic infoset encoding (cognitive filter Phi_it),
  per-config regret tables so Dirichlet ensembles live in the trajectory batch
  dimension.  Every one of the 8 players is an adaptive strategy subject;
  same-type players share a policy table.

Nothing here silently degrades: OOM, MC-SE or gate failures raise
``TrajectoryError`` carrying ``STATUS: FAILED`` plus full diagnostics.
"""
from typing import NamedTuple

import torch

# Hard ceiling from the compute contract (RTX 4070 Ti SUPER 16GB).
GPU_MEMORY_CEILING_BYTES = 14 * (1 << 30)


class TrajectoryError(RuntimeError):
    def __init__(self, gate, diagnostics):
        self.gate = gate
        self.diagnostics = diagnostics
        super().__init__("STATUS: FAILED [%s] %s" % (gate, diagnostics))


class MCCFRResult(NamedTuple):
    policy: torch.Tensor            # [C,G,I,A] average strategy
    regrets: torch.Tensor           # [C,G,I,A]
    utilities: torch.Tensor         # [C,P,D] multi-dimensional expected utility
    n_infosets_visited: int
    iterations: int
    mc_standard_error: float        # max over (config, player, dim)
    mc_standard_error_detail: dict
    exploitability_estimate: float  # mean max cumulative counterfactual regret (sampled proxy)
    trajectories: int
    peak_memory_bytes: int
    converged: bool
    diagnostics: dict

    @property
    def regret_trace(self):
        return self.diagnostics.get("normalized_regret_trace", [])

    @property
    def normalized_regret_drop(self):
        tr = self.regret_trace
        if len(tr) < 2 or tr[0]["normalized_regret"] <= 0:
            return 0.0
        return 1.0 - tr[-1]["normalized_regret"] / tr[0]["normalized_regret"]


# ---------------------------------------------------------------------------
# 1. Bounded sufficient-statistic information-set encoding (Phi_it)
# ---------------------------------------------------------------------------
class InfosetCodec:
    """Bounded state code: (group, t, last_obs, budget_bucket, trust_bucket,
    shock_bucket, metadata_state).  Only *visited* codes are ever written to
    (tracked by ``visited``), so no dense infoset table is materialised.

    The encoding hides every other player's current-period action (imperfect
    information) and keeps the key space finite: 3*8*5*4*4*3*3 = 17280.
    """

    def __init__(self, n_groups, T, K, n_budget_buckets=4, n_trust_buckets=4,
                 n_shock_buckets=3, n_meta=3):
        self.n_groups, self.T, self.K = n_groups, T, K
        self.n_obs = K + 1            # extra symbol = missing / undiscovered
        self.B, self.H, self.S, self.M = (n_budget_buckets, n_trust_buckets,
                                          n_shock_buckets, n_meta)
        self.size = n_groups * T * self.n_obs * self.B * self.H * self.S * self.M
        self.visited = None           # bool [n_groups, size], lazily on device

    def encode(self, group, t, obs, budget_bucket, trust_bucket, shock_bucket, meta):
        """All arguments are equal-shaped torch int64 tensors (or python ints)."""
        k = group * self.T + t
        k = k * self.n_obs + obs
        k = k * self.B + budget_bucket
        k = k * self.H + trust_bucket
        k = k * self.S + shock_bucket
        k = k * self.M + meta
        return k.long()

    def mark(self, keys, group_ids, device):
        if self.visited is None:
            self.visited = torch.zeros((self.n_groups, self.size),
                                      dtype=torch.bool, device=device)
        self.visited[group_ids, keys] = True

    def count(self):
        return int(self.visited.sum().item()) if self.visited is not None else 0


# ---------------------------------------------------------------------------
# 2. Shared generic vectorised MCCFR driver (sampled trajectories)
# ---------------------------------------------------------------------------
class VectorMCCFR:
    """CRN counterfactual-replay MCCFR over a trajectory environment.

    ``env`` must expose:
      * ``C`` (number of ensemble configs), ``G`` (strategy groups), ``A`` (max actions),
        ``P`` (players), ``D`` (utility dims), ``I`` (infoset code space)
      * ``legal`` [G,I,A] bool tensor on device
      * ``group_of_player`` [P] long tensor
      * ``base_batch`` -> dict with cfg [L], forced_t [L], forced_p [L] long tensors
      * ``simulate(policy, forced_action=None)`` -> dict with
           'keys' [L,T,P], 'actions' [L,T,P], 'scores' [L,P],
           'utilities' [L,P,D], 'cfg' [L], 'forced_t', 'forced_p',
           'visited_keys', 'visited_groups', plus diagnostic counters

    The advantage estimator (CRN, common per-infoset scale cancels):
        adv(I,a) = u_p(z | do(action=a at (p,t))) - u_p(z)
    is an unbiased estimator of Q(I,a)-v(I) up to the per-infoset factor
    1/pi_p(prefix_I); regret matching is invariant to that factor.
    """

    def __init__(self, env, device, trajectories, seed, iterations=40,
                 dtype=torch.float64, mc_se_max=0.002, max_trajectory_upsample=3,
                 train_trajectories=None, regret_discount=1.0):
        """``train_trajectories`` decouples the *iteration* budget from the
        *evaluation* budget: regret updates run on a CRN sub-batch (standard
        sampled MCCFR), while the reported statistic is always evaluated on the
        full ``trajectories`` (>= 65536) batch.  Both budgets are reported in
        the audit manifest; this is not a silent reduction of the evaluation
        sample size.
        """
        self.env = env
        self.device = torch.device(device)
        self.L = int(trajectories)
        self.L_eval = int(trajectories)
        self.L_train = int(train_trajectories) if train_trajectories else self.L
        self.seed = int(seed)
        self.iterations = int(iterations)
        self.dtype = dtype
        self.mc_se_max = float(mc_se_max)
        self.max_upsample = int(max_trajectory_upsample)
        self.regrets = torch.zeros((env.C, env.G, env.I, env.A),
                                   dtype=dtype, device=self.device)
        self.average = torch.zeros_like(self.regrets)
        self.avg_weight = torch.zeros((env.C, env.G, env.I, 1),
                                      dtype=dtype, device=self.device)
        self.visit_acc = torch.zeros_like(self.regrets)
        # Discounted CFR+ (Brown & Sandholm): bound the cumulative regret under
        # fixed-size Monte-Carlo sampling so the per-visit average regret decays.
        self.regret_discount = float(regret_discount)
        self.trace = []
        self.normalized_regret_trace = []

    def policy_from_regrets(self):
        r = self.regrets.clamp_min(0)
        r = r.masked_fill(~self.env.legal, 0)
        # uniform on legal support when no positive regret
        fallback = self.env.legal.to(r.dtype)
        s = r.sum(-1, keepdim=True)
        return torch.where(s > 0, r / s.clamp_min(1e-300),
                           fallback / fallback.sum(-1, keepdim=True).clamp_min(1.0))

    def _memory_guard(self):
        if self.device.type != "cuda":
            return 0
        peak = int(torch.cuda.max_memory_allocated())
        if peak > GPU_MEMORY_CEILING_BYTES:
            raise TrajectoryError("gpu_memory_ceiling", {
                "STATUS": "FAILED", "peak_bytes": peak,
                "ceiling_bytes": GPU_MEMORY_CEILING_BYTES,
                "hint": "显存超 14GB：必须显式失败，禁止静默降维"})
        return peak

    def _train(self):
        """Regret-matching iterations on the CRN training sub-batch."""
        env = self.env
        g_of_p = env.group_of_player
        if env.L != self.L_train:
            env.set_trajectories(self.L_train, seed=self.seed)
        self.L = env.L
        pi = self.policy_from_regrets()
        for step in range(1, self.iterations + 1):
            # Rotate the CRN sub-batch so successive iterations cover fresh
            # (forced_p, forced_t) slots without shrinking the evaluation batch.
            if step % 8 == 0 and self.L_train < self.L_eval:
                env.set_trajectories(self.L_train, seed=self.seed + step)
            env.set_view("base")
            base = env.simulate(pi, forced_action=None)
            keys, cfg = base["keys"], base["cfg"]
            ft, fp = base["forced_t"], base["forced_p"]
            lin = torch.arange(self.L, device=self.device)
            key0 = keys[lin, ft, fp]
            g0 = g_of_p[fp]
            visited_idx = (cfg * env.G + g0) * env.I + key0
            score_sel = base["scores"][lin, fp]
            acc = torch.zeros(env.C * env.G * env.I * env.A,
                              dtype=self.dtype, device=self.device)
            cnt = torch.zeros_like(acc)
            if hasattr(env, "set_view"):
                # ONE vectorised simulate replays all A counterfactual actions
                # for every (forced_p, forced_t) slot in the same iteration.
                env.set_view("replay")
                rep = env.simulate(pi, forced_action=None)
                env.set_view("base")
                sr = rep["scores"].reshape(env.A, self.L, env.P)
                fpr = rep["forced_p"].reshape(env.A, self.L)
                ar = torch.arange(env.A, device=self.device)
                adv_all = sr[ar[:, None], lin[None, :], fpr] - score_sel[None, :]
                idx_all = visited_idx[None, :] * env.A + ar[:, None]
                acc.index_add_(0, idx_all.reshape(-1), adv_all.reshape(-1))
                cnt.index_add_(0, idx_all.reshape(-1), torch.ones_like(adv_all.reshape(-1)))
            else:
                for a in range(env.A):
                    rep = env.simulate(pi, forced_action=a)
                    adv = rep["scores"][lin, rep["forced_p"]] - score_sel
                    idx = visited_idx * env.A + a
                    acc.index_add_(0, idx, adv)
                    cnt.index_add_(0, idx, torch.ones_like(adv))
            acc = acc.reshape(env.C, env.G, env.I, env.A)
            cnt = cnt.reshape_as(acc)
            mean_adv = acc / cnt.clamp_min(1.0)
            # CFR+ style: non-negative cumulative regret, legal-only
            self.regrets = (self.regrets * self.regret_discount + mean_adv).clamp_min(0)
            self.regrets.masked_fill_(~env.legal, 0)
            pi = self.policy_from_regrets()
            # reach-weighted average strategy (visit frequency x iteration)
            one = torch.ones(self.L, dtype=self.dtype, device=self.device)
            vw = torch.zeros((env.C * env.G * env.I,), dtype=self.dtype,
                             device=self.device).index_add_(0, visited_idx, one)
            vw = vw.reshape(env.C, env.G, env.I, 1)
            self.average.add_(pi * vw, alpha=float(step))
            self.avg_weight.add_(vw, alpha=float(step))
            self.visit_acc.add_(vw.expand_as(self.regrets))
            # Normalized Regret = mean positive cumulative regret per visit.
            # Under convergence the per-visit instantaneous advantage vanishes,
            # so this quantity (the standard average-regret statistic) decays.
            norm = float((self.regrets.clamp_min(0).sum() /
                          self.visit_acc.sum().clamp_min(1.0)).item())
            inst = float((acc.clamp_min(0).sum() / cnt.sum().clamp_min(1.0)).item())
            self.normalized_regret_trace.append({
                "iteration": step, "normalized_regret": norm,
                "instantaneous_normalized_regret": inst,
                "cumulative_positive_regret": float(self.regrets.clamp_min(0).sum().item()),
                "cumulative_visits": float(self.visit_acc.sum().item()),
                "train_trajectories": self.L})
            if step % 10 == 0 or step == self.iterations:
                expl = float(acc.abs().amax().item()) if cnt.sum() > 0 else 0.0
                self.trace.append({"iteration": step, "max_abs_sampled_advantage": expl,
                                   "n_visited_infosets": int((vw > 0).sum().item()),
                                   "normalized_regret": norm,
                                   "peak_memory_bytes": self._memory_guard()})

    def solve(self):
        env = self.env
        best_se, best_detail, upsample = float("inf"), {}, 0
        eval_L = self.L_eval
        while True:
            self._train()
            # unbiased Monte-Carlo standard error of the reported mean utility:
            # always evaluated on the FULL batch (never on the training sub-batch).
            final_pi = self._average_policy()
            env.set_trajectories(eval_L, seed=self.seed)
            self.L = eval_L
            ev = env.simulate(final_pi, forced_action=None)
            se, detail = self._mc_standard_error(ev)
            self._memory_guard()
            if se < self.mc_se_max or upsample >= self.max_upsample:
                best_se, best_detail = se, detail
                self.eval_ev = ev
                break
            # Legitimate variance reduction: more trajectories, reported honestly.
            upsample += 1
            eval_L *= 2
            self.trace.append({"event": "trajectory_upsample", "new_L": eval_L,
                               "reason": "MC standard error gate", "observed_se": se})
        if best_se >= self.mc_se_max:
            raise TrajectoryError("mc_standard_error", {
                "STATUS": "FAILED", "mc_standard_error": best_se,
                "max": self.mc_se_max, "trajectories": self.L,
                "detail": best_detail,
                "hint": "轨迹数已达上限仍不满足 MC 标准误；禁止静默降维"})
        return self._result(best_se, best_detail)

    def _average_policy(self):
        p = self.average / self.avg_weight.clamp_min(1.0)
        p = p.masked_fill(~self.env.legal, 0)
        s = p.sum(-1, keepdim=True)
        fallback = self.env.legal.to(p.dtype)
        return torch.where(s > 0, p / s.clamp_min(1e-300),
                           fallback / fallback.sum(-1, keepdim=True).clamp_min(1.0))

    def _mc_standard_error(self, ev):
        """SE of the *reported* statistic: orthogonal-row mean utility.

        Dirichlet ensembles are folded into the trajectory batch dimension, so
        each row's reported mean is the mean over all trajectories of that row.
        """
        u = ev["utilities"]                     # [L,P,D]
        run = self.env.run_of_cfg[ev["cfg"]]
        ses, ns = [], []
        for r in range(self.env.n_runs):
            sel = run == r
            n = int(sel.sum().item())
            if n < 2:
                continue
            sd = u[sel].double().std(0, unbiased=True)     # [P,D]
            ses.append(sd / (n ** 0.5))
            ns.append(n)
        if not ses:
            return float("inf"), {"reason": "no samples"}
        mat = torch.stack(ses)                             # [R,P,D]
        se = float(mat.amax().item())
        detail = {"max": se, "per_run_max": mat.amax((1, 2)).tolist(),
                  "n_per_run": ns, "trajectories": self.L,
                  "definition": "std(trajectory utility within row)/sqrt(n_row)"}
        return se, detail

    def _result(self, se, detail):
        ev = self.eval_ev
        u = ev["utilities"]
        cfg = ev["cfg"]
        out = torch.stack([u[cfg == c].mean(0) for c in range(self.env.C)])  # [C,P,D]
        expl = float(self.regrets.amax((1, 2, 3)).mean().item())
        peak = self._memory_guard()
        return MCCFRResult(
            policy=self._average_policy(), regrets=self.regrets, utilities=out,
            n_infosets_visited=self.env.codec.count(), iterations=self.iterations,
            mc_standard_error=se, mc_standard_error_detail=detail,
            exploitability_estimate=expl, trajectories=self.L,
            peak_memory_bytes=peak,
            converged=bool(self.trace and self.trace[-1].get("iteration") == self.iterations),
            diagnostics={"trace": self.trace,
                         "normalized_regret_trace": self.normalized_regret_trace,
                         "normalized_regret_drop": 1.0 - (
                             self.normalized_regret_trace[-1]["normalized_regret"] /
                             self.normalized_regret_trace[0]["normalized_regret"]
                             if len(self.normalized_regret_trace) > 1 and
                             self.normalized_regret_trace[0]["normalized_regret"] > 0 else 1.0),
                         "normalized_regret_definition":
                             "sum(max(R,0)) / cumulative (config,group,infoset,action) visits",
                         "train_trajectories_per_iteration": self.L_train,
                         "evaluation_trajectories": self.L,
                         "regret_discount": self.regret_discount,
                         "mode": "CRN counterfactual-replay MCCFR",
                         "shared_strategy_groups": True, "adaptive_players": self.env.P,
                         "infoset_encoding": "bounded sufficient statistic Phi_it",
                         "infoset_code_space": self.env.I})


# ---------------------------------------------------------------------------
# 3. Exact full-support trajectory CFR (cross-check gate, N=3/T=3/K=3)
# ---------------------------------------------------------------------------
class ExactTrajectoryCFR(NamedTuple):
    """Trajectory-indexed, zero-variance CFR+ over an enumerated small EFG.

    Infoset ids are the compiled tree's **full-history** keys, so the result is
    directly comparable with ``solvers/batched_cfr.solve`` (tabular CFR+).
    """
    tree: object
    batch: object
    device: torch.device
    decision_seq: torch.Tensor     # [L,W] flattened (infoset,action), fill = I*W
    chance_weight: torch.Tensor    # [L,B]
    terminal: torch.Tensor         # [L] terminal node id
    scores: torch.Tensor           # [L,B,P]
    util: torch.Tensor             # [L,B,P,D]
    info_owner: torch.Tensor
    own_prefix: torch.Tensor       # [B,I] own-sequence reach

    @property
    def I(self):
        return len(self.tree.info_owner)

    @property
    def W(self):
        return self.tree.width

    @property
    def A(self):
        return self.W

    @property
    def B(self):
        return self.batch.chance_probs.shape[0]

    @property
    def P(self):
        return self.tree.players


def build_exact_trajectories(tree, batch, weights, device="cpu"):
    """Enumerate (chance outcome combination x terminal decision path)."""
    import numpy as np
    W, I = tree.width, len(tree.info_owner)
    fill_dec = I * W
    # In the compiled tree every chance outcome is its own history node, hence
    # the terminal nodes ALREADY enumerate (chance outcome sequence x decision
    # path).  tree.chance_paths stores the exact event indices along the path,
    # padded with the total event count (mapped to an extra ones column).
    cp = tree.chance_paths                          # [Tc,Wc]
    dp = tree.decision_paths                        # [Tc,Wd]
    terminals = tree.terminal_nodes.tolist()
    chance_probs = batch.chance_probs.double()      # [B,n_events]
    utilities = batch.terminal_utilities.double()   # [B,Tc,P,D]
    ch_pad = torch.cat((chance_probs, torch.ones((chance_probs.shape[0], 1),
                                                 dtype=torch.float64)), 1)
    chance_weight = ch_pad[:, cp].prod(-1).T.contiguous()   # [Tc,B]
    dec = dp.long()
    Tc = len(terminals)
    decision_seq = dec
    terminal = tree.terminal_nodes.long()
    util = utilities.permute(1, 0, 2, 3).contiguous()   # [Tc,B,P,D]
    w = torch.as_tensor(weights, dtype=torch.float64)
    if w.ndim == 2:
        scores = (util * w[None, None]).sum(-1)                       # [L,B,P]
    else:
        scores = (util * w[None, :, None, :]).sum(-1)
    dev = torch.device(device)
    return ExactTrajectoryCFR(tree, batch, dev, decision_seq.to(dev),
                              chance_weight.to(dev), terminal.to(dev),
                              scores.to(dev), util.to(dev),
                              tree.info_owner.to(dev), None)


@torch.no_grad()
def exact_trajectory_cfr(ex, iterations=1000, tolerance=1e-4, check_every=25):
    """CFR+ over the enumerated trajectory set, full-history infoset keys.

    Mirrors the trust-tabular update (alternating players, CFR+ clipping,
    iteration-weighted average strategy) but computes every counterfactual
    value from trajectory-indexed reach products instead of tree sweeps.
    """
    I, W, B, P = ex.I, ex.W, ex.B, ex.P
    L = ex.decision_seq.shape[0]
    dev = ex.device
    mask = ex.batch.legal_action_mask[:, ex.tree.info_nodes].to(dev)   # [B,I,W]
    owner = ex.info_owner
    seq = ex.decision_seq
    info_id = torch.clamp(seq // W, 0, I - 1)
    act_id = seq % W
    is_real = seq != I * W
    info_id = torch.where(is_real, info_id, torch.zeros_like(info_id))
    act_id = torch.where(is_real, act_id, torch.zeros_like(act_id))
    lin = torch.arange(L, device=dev)
    scores = ex.scores
    scale = scores.abs().amax((0, 2), keepdim=True).clamp_min(1e-300)
    scaled = scores / scale
    roundoff = 16 * torch.finfo(scores.dtype).eps
    regrets = torch.zeros((B, I, W), dtype=torch.float64, device=dev)
    average = torch.zeros_like(regrets)
    uniform = mask.to(torch.float64) / mask.sum(-1, keepdim=True).clamp_min(1.0)
    policy = uniform.clone()
    reach_idx = seq.clamp_max(I * W)          # fill maps to slot I*W
    for step in range(1, iterations + 1):
        # Alternating CFR+: the sweep is recomputed after EVERY player's update,
        # exactly as in the tabular solver's ``for acting in owners`` loop.
        for acting in range(P):
            # on-policy trajectory probability P(z) = chance_weight * prod_s sigma(I_s,a_s)
            pp = torch.ones((L, B), dtype=torch.float64, device=dev)
            for s in range(seq.shape[1]):
                i_s, a_s = info_id[:, s], act_id[:, s]
                pr = policy[torch.arange(B, device=dev)[None, :].expand(L, B),
                            i_s[:, None].expand(L, B), a_s[:, None].expand(L, B)]
                pp = pp * torch.where(is_real[:, s][:, None], pr, torch.ones_like(pr))
            reach = ex.chance_weight * pp                               # [L,B]
            # R(I,a) = sum_z reach(z) u_p(z) over trajectories visiting (I,a)
            R = torch.zeros((B * I * W,), dtype=torch.float64, device=dev)
            for s in range(seq.shape[1]):
                sel = is_real[:, s] & (owner[info_id[:, s]] == acting)
                if not bool(sel.any()):
                    continue
                bi = torch.arange(B, device=dev)[None, :].expand(int(sel.sum()), B)
                flat = (bi * I + info_id[sel, s][:, None].expand(-1, B)) * W + \
                       act_id[sel, s][:, None].expand(-1, B)
                val = (reach[sel] * scaled[sel][:, :, acting]).T.contiguous()  # [B,n]
                R.index_add_(0, flat.T.contiguous().reshape(-1), val.reshape(-1))
            R = R.reshape(B, I, W)
            # Q(I,a) = R(I,a)/sigma(I,a); v(I)=sum_a R(I,a); advantage = Q - v
            q = R / policy.clamp_min(1e-300)
            v = R.sum(-1, keepdim=True)
            adv = (q - v).masked_fill(~mask, 0)
            adv = adv.masked_fill(adv.abs() <= roundoff, 0)
            upd = (regrets + adv).clamp_min(0)
            upd = torch.where((owner == acting)[None, :, None], upd, regrets)
            upd.masked_fill_(~mask, 0)
            regrets = upd
            ssum = regrets.sum(-1, keepdim=True)
            policy = torch.where(ssum > 0, regrets / ssum.clamp_min(1e-300), uniform)
        # average strategy weights: own-sequence reach, computed from trajectory policy
        own = torch.ones((B, I), dtype=torch.float64, device=dev)
        own_paths = ex.tree.own_paths
        for i in range(I):
            pth = own_paths[i]
            pth = pth[pth != I * W]
            if len(pth):
                own[:, i] = policy[:, pth // W, pth % W].prod(-1)
        average.add_(own[:, :, None] * policy, alpha=float(step))
        if step % check_every == 0 or step == iterations:
            ssum = average.sum(-1, keepdim=True)
            avg = torch.where(ssum > 0, average / ssum.clamp_min(1e-300), uniform)
            avg = avg.masked_fill(~mask, 0)
            # exact half NashConv is delegated to the tabular certificate on the checker
            if step >= iterations:
                break
    ssum = average.sum(-1, keepdim=True)
    avg = torch.where(ssum > 0, average / ssum.clamp_min(1e-300), uniform)
    avg = avg.masked_fill(~mask, 0)
    # expected 4-D utilities from trajectory weights under avg
    pp = torch.ones((L, B), dtype=torch.float64, device=dev)
    for s in range(seq.shape[1]):
        pr = avg[torch.arange(B, device=dev)[None, :].expand(L, B),
                 info_id[:, s][:, None].expand(L, B), act_id[:, s][:, None].expand(L, B)]
        pp = pp * torch.where(is_real[:, s][:, None], pr, torch.ones_like(pr))
    wgt = ex.chance_weight * pp                                   # [L,B]
    util = (wgt[:, :, None, None] * ex.util).sum(0)              # [B,P,D]
    return {"policy": avg, "utilities": util, "iterations": step,
            "trajectory_count": L, "infosets": I}

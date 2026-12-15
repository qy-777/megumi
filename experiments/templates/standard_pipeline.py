"""Fail-closed six-stage runner. An experiment design is separate from the game."""
import hashlib
import json
import platform
from dataclasses import dataclass, field, asdict
from itertools import combinations, product
from pathlib import Path

import numpy as np
import torch

from core.scenario_spec import ScenarioSpec
from core.trajectory_engine import TrajectoryEngine
from experiments._suite_common import dirichlet_shift_ensemble, f_pvalue
from solvers.batched_cfr import prepare, solve
from solvers.mccfr_trajectory import VectorMCCFR, build_exact_trajectories, exact_trajectory_cfr

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Factor:
    parameter: str
    low: object
    high: object
    context: dict = field(default_factory=dict)
    attribute: str = ""


@dataclass
class Plan:
    exact: object  # callable returning (tree, packed batch, weights)
    matrices: np.ndarray
    fidelity: object  # callable returning (correctness, secondary statistic)
    params: dict
    factors: dict[str, Factor]
    reductions: dict[str, dict]  # filter parameter overrides
    biases: dict[str, tuple]  # (estimated matrices, estimated parameter overrides)
    design: object = None
    resolution: int = 5
    seed: int = 20261215
    iterations: int = 160
    train: int = 8192
    evaluation: int = 65536
    samples: int = 50
    discount: float = .9
    min_drop: float = .85
    max_se: float = .002


def require(ok, label):
    if not ok:
        raise ValueError(label)


def crosscheck(fixture, device):
    tree, batch, weights = fixture()
    tab = solve(prepare(tree, batch, device), weights, iterations=600,
                check_every=25, tolerance=0.)
    exact = exact_trajectory_cfr(build_exact_trajectories(tree, batch, weights, device),
                                 iterations=600, check_every=25)
    errors = {k: float((getattr(tab, k)-exact[k]).abs().max()) for k in ("policy","utilities")}
    require(max(errors.values()) < .001 and all(np.isfinite(list(errors.values()))),
            f"full support mismatch {errors}")
    return errors


def verify_wiring(spec, plan, device):
    report = {}
    for name, factor in plan.factors.items():
        key = factor.parameter
        require(key not in [v["parameter"] for v in report.values()], "duplicate parameter")
        def probe(level):
            params = {**plan.params, **factor.context, key: level}
            env = TrajectoryEngine(spec, plan.matrices[None], params, device=device,
                                   L=2048, seed=plan.seed+555)
            ev = env.simulate(env.legal.double())
            return getattr(env, factor.attribute or key), ev
        a, lo = probe(factor.low)
        b, hi = probe(factor.high)
        delta = max(float((lo[k]-hi[k]).abs().max()) for k in
                    ("actions","keys","scores","utilities"))
        delta = max(delta, *(abs(float(v)-float(hi["diagnostics"][k]))
                            for k,v in lo["diagnostics"].items()))
        require(not torch.equal(a,b) and np.isfinite(delta) and delta>0, f"inactive {name}")
        report[name] = dict(parameter=key, change=delta, context=factor.context)
    return report


def check_design(x, resolution):
    require(resolution in (4,5) and x.ndim==2 and x.shape[1]>0 and len(x)>0
            and np.isin(x, [-1,1]).all(), "invalid design")
    for size in range(1,resolution):
        for cols in combinations(range(x.shape[1]),size):
            require(x[:,cols].prod(1).sum()==0, f"alias {cols}")


def analyze(x, rows, names):
    report = {}
    for metric in rows[0]:
        y = np.asarray([r[metric] for r in rows],dtype=float)
        require(np.isfinite(y).all(), "nonfinite outcome")
        y -= y.mean()
        ss = float(y@y)
        beta = x.T@y/len(y)
        residual = y-x@beta
        rss = float(residual@residual)
        df = len(y)-len(names)-1
        report[metric] = {}
        for name,b in zip(names,beta):
            effect = float(2*b)
            status = ("DEGENERATE" if ss<1e-6 else "NEGLIGIBLE" if abs(effect)<1e-4
                      else "NO_RESIDUAL" if df<=0 or rss<=1e-14*ss else "OK")
            f = float(b*b*len(y)*df/rss) if status=="OK" else None
            report[metric][name] = dict(status=status,effect=effect,
                share=float(b*b*len(y)/ss) if ss>=1e-6 else None,
                F=f,p=f_pvalue(f,1,df) if f is not None else None)
    return report


def frontier(records):
    for row in records:
        v = np.array(row["cost_error"])
        row["pareto"] = not any(np.all(w<=v) and np.any(w<v)
                                for w in (np.array(r["cost_error"]) for r in records))
    return records


def write(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,allow_nan=False,indent=2,
                    default=lambda x:x.tolist())+"\n",encoding="utf8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(spec: ScenarioSpec, plan: Plan, output, device="cuda"):
    out = Path(output).resolve()
    require(not out.is_relative_to(ROOT/"results"), "read-only archive")
    out.mkdir(parents=True,exist_ok=False)
    audit = dict(STATUS="FAILED", seed=plan.seed, device=str(device),
                 python=platform.python_version(), torch=torch.__version__, numpy=np.__version__,
                 scenario=type(spec).__module__, cuda=torch.version.cuda)
    def env(mats, params, seed):
        return TrajectoryEngine(spec,mats[None],params,device=device,L=plan.evaluation,seed=seed)
    def fit(mats, params):
        engine = env(mats,params,plan.seed+7)
        solver = VectorMCCFR(engine,device,plan.evaluation,plan.seed+7,
            iterations=plan.iterations,train_trajectories=plan.train,
            regret_discount=plan.discount,mc_se_max=plan.max_se)
        result = solver.solve()
        return result,solver.eval_ev["diagnostics"]
    def evaluate(policy,mats,params,seed):
        event = env(mats,params,seed).simulate(policy)
        return event["utilities"].mean(0).flatten().cpu().numpy()
    try:
        audit["stage"] = "exact"
        require(isinstance(spec,ScenarioSpec), "invalid scenario")
        inputs = {k:v for k,v in vars(plan).items() if k not in ("exact","fidelity","factors")}
        inputs["factors"] = {k:asdict(v) for k,v in plan.factors.items()}
        write(out/"inputs.json",inputs)
        write(out/"exact.json",crosscheck(plan.exact,device))
        audit["stage"] = "wiring"
        write(out/"wiring.json",verify_wiring(spec,plan,device))
        audit["stage"] = "anchor"
        anchor, metrics = fit(plan.matrices,plan.params)
        health = spec.health(metrics)
        write(out/"anchor.json",dict(metrics=metrics,health=health,utilities=anchor.utilities.tolist(),
              regret=anchor.regret_trace,drop=anchor.normalized_regret_drop,se=anchor.mc_standard_error,
              peak_bytes=anchor.peak_memory_bytes))
        require(health["STATUS"]=="PASS" and anchor.normalized_regret_drop>=plan.min_drop,
                "unhealthy or undertrained anchor")
        audit["stage"] = "design"
        names = list(plan.factors)
        require(plan.design is not None or len(names)<=10,"supply fractional design")
        x = np.asarray(plan.design if plan.design is not None else
                       list(product((-1,1),repeat=len(names))))
        check_design(x,plan.resolution)
        require(x.shape[1]==len(names),"column count")
        rows = []
        for levels in x:
            params = {**plan.params,**{f.parameter:f.high if v>0 else f.low
                       for f,v in zip(plan.factors.values(),levels)}}
            result,_ = fit(plan.matrices,params)
            rows.append({f"u_{i}_{j}":float(result.utilities[0,i,j])
                         for i,j in np.ndindex(result.utilities.shape[1:])})
        write(out/"rows.json",dict(columns=names,design=x,outcomes=rows))
        write(out/"anova.json",analyze(x,rows,names))
        audit["stage"] = "reduction_and_bias"
        require(plan.reductions and plan.biases, "missing stress conditions")
        pi = anchor.policy
        seed = plan.seed+90001
        truth = evaluate(pi,plan.matrices,plan.params,seed)
        records = []
        for name,change in {"reference":{},**plan.reductions}.items():
            engine = env(plan.matrices,{**plan.params,**change},seed)
            event = engine.simulate(pi)
            u = event["utilities"].mean(0).flatten().cpu().numpy()
            records.append(dict(name=name,cost_error=[engine.codec.count(),*abs(u-truth)]))
        write(out/"reduction.json",frontier(records))
        losses = {}
        for name,(mats,change) in plan.biases.items():
            estimated,_ = fit(mats,{**plan.params,**change})
            losses[name] = truth-evaluate(estimated.policy,plan.matrices,plan.params,seed)
        write(out/"bias.json",losses)
        audit["stage"] = "oos"
        require(plan.samples>0,"empty ensemble")
        for tier,band,conc,offset in (("local",(.005,.02),45,700001),
                                      ("stress",(.03,.08),12,800001)):
            seed = plan.seed+offset
            matrices,dq,da = dirichlet_shift_ensemble(plan.matrices,plan.fidelity,
                band,plan.samples,seed,conc,preserve_a=tier=="local")
            require(((abs(dq)>=band[0]) & (abs(dq)<=band[1])).all() and
                    (tier!="local" or (abs(da)<=.02).all()),"invalid shift")
            np.save(out/f"{tier}.npy",matrices)
            write(out/f"{tier}.json",[dict(dev_q=q,dev_secondary=a,
                  delta=evaluate(pi,m,plan.params,seed+i)-
                        evaluate(pi,plan.matrices,plan.params,seed+i))
                  for i,(m,q,a) in enumerate(zip(matrices,dq,da))])
        audit.update(STATUS="PASS",stage="complete")
    except Exception as exc:
        audit["error"] = str(exc)
        raise
    finally:
        audit["sources"] = {p.relative_to(ROOT).as_posix():sha(p)
            for folder in ("core","solvers","scenarios","experiments")
            for p in (ROOT/folder).rglob("*.py")}
        audit["files"] = {p.relative_to(out).as_posix():sha(p) for p in out.rglob("*") if p.is_file()}
        manifest = out/"audit_manifest.json"
        write(manifest,audit)
        (out/"manifest.sha256").write_text(sha(manifest)+"  audit_manifest.json\n",encoding="ascii")
    return audit

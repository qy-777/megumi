"""Runtime-only contracts. No changes to physical transition semantics."""
import math
from types import MappingProxyType
from megumi.kernel.rng import STAGE_EXECUTION, STAGE_OBJECTIVE


def assign_goals(bindings,rng):
    scenario=bindings.meta.get('scenario')
    if not scenario:
        return {}
    goals={}
    assigned = bindings.meta.get('sampled_goals', {})
    for i,(name,actor) in enumerate(scenario.actors.items()):
        pool=actor.hidden_objectives
        if name in assigned:
            goals[i] = next(g for g in pool if g.id == assigned[name])
        elif pool:
            goals[i]=pool[int(rng.uniform(0,STAGE_OBJECTIVE,i)*len(pool))]
    return goals


def execute(act,legal,info,budget,rng,t,i,probability,hook):
    draw=rng.uniform(t,STAGE_EXECUTION,i)
    if hook:
        actual=tuple(hook(act,info,budget,tuple(legal),draw))
    elif probability and draw<probability and len(legal)>1:
        if hasattr(legal,'canonical'):
            # Rank skipping is exact without constructing a second menu.
            rank=int(draw/probability*(len(legal)-1))
            return legal[rank+int(rank>=legal.rank(act))]
        others=[x for x in legal if x!=act]
        actual=others[min(len(others)-1,int(draw/probability*len(others)))]
    else:
        actual=act
    if actual not in legal:
        raise ValueError('execution outside legal mask')
    return actual


def probe_loss(metric,prediction,truth,classes=2):
    if prediction is None or truth is None:
        return None
    if type(truth) not in (int,float,bool) or not math.isfinite(truth):
        return None
    if metric=='log_loss':
        if not isinstance(prediction,(tuple,list)) or len(prediction)!=classes:
            return None
        if any(type(x) not in (int,float) or not 0<=x<=1 for x in prediction):
            return None
        if not math.isclose(sum(prediction),1,abs_tol=1e-7) or truth not in range(classes):
            return None
        return -math.log(max(1e-15,prediction[int(truth)]))
    if type(prediction) not in (int,float) or not math.isfinite(prediction):
        return None
    if metric=='brier' and truth in (0,1) and 0<=prediction<=1:
        return (prediction-truth)**2
    if metric=='mae':
        return abs(prediction-truth)
    return None


def score_beliefs(opts,answers,state):
    out={}
    for name,p in (opts.belief_probe.items() if opts else ()):
        estimate=answers.get(name) if isinstance(answers,dict) else None
        loss=probe_loss(p.metric,estimate,state.get(p.state),p.classes)
        out[name]=(p.metric,(tuple(estimate) if isinstance(estimate,list) else estimate)
                    if loss is not None else None,loss)
    return MappingProxyType(out)


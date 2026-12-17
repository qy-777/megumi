# Studio audit 2caea09
Frozen directories: CLEAN
## git diff --stat
```
README.md                      |   5 +-
 docs/API.md                    |  28 +++
 docs/ENGINE.md                 |  17 ++
 docs/README.md                 |  15 ++
 studio/desktop/app.py          |   2 +-
 studio/engine/__init__.py      |  47 ++++-
 studio/engine/adapter.py       | 264 ++++++++++++++++++++++--
 studio/engine/bindings.py      |  18 +-
 studio/engine/defaults.py      |  87 ++++++++
 studio/engine/guards.py        | 441 ++++++++++++++++++++++++++++++++++++-----
 studio/engine/interventions.py | 233 ++++++++++++++++------
 studio/engine/kernel.py        | 396 +++++++++++++++++++++++++++++-------
 studio/engine/protocols.py     | 297 ++++++++++++++++++++++++++-
 studio/engine/rng.py           |  98 +++++++--
 studio/engine/timeline.py      |  84 ++++++--
 studio/schemas/__init__.py     |   1 +
 studio/schemas/policies.py     |   4 +-
 studio/server/app.py           | 360 +++++++++++++++++++++++++++++++--
 studio/server/play.py          |  11 +-
 studio/server/storage.py       |   4 +-
 studio/server/worlds.py        | 178 ++++++++++++++++-
 studio/web/check.mjs           | 118 +++++++++++
 studio/web/play.jsx            |  69 ++++++-
 studio/web/style.css           |  16 ++
 tests/test_studio_desktop.py   |   5 +-
 25 files changed, 2505 insertions(+), 293 deletions(-)
```
## pytest -v
|Invariant|Test|Status|
|---|---|---|
|deadline|test_kernel_deadline|PASSED|
|declarative fallback|test_world_without_labels|PASSED|
|sandbox|test_sandbox_refuses_external_python_limits_and_timeout|PASSED|
|data-only replay|test_replay_data_only|PASSED|
|private seats, credentials and repair|test_mixed_private_retry|PASSED|
|CRN prefix|test_counterfactual_locks_crn_and_is_byte_stable|PASSED|
|telemetry|test_misreading_labels_and_effort_shares_are_exact|PASSED|
|stream and batch|test_seat_stream_and_batch|PASSED|
|UI schema|test_ui_protocol_validation_api_and_llm_fix|PASSED|
|hot reload|test_load_hooks_by_path_and_hot_reload|PASSED|
## Engine diff (added / removed)
```
39	8	studio/engine/__init__.py
242	22	studio/engine/adapter.py
17	1	studio/engine/bindings.py
87	0	studio/engine/defaults.py
386	55	studio/engine/guards.py
167	66	studio/engine/interventions.py
326	70	studio/engine/kernel.py
294	3	studio/engine/protocols.py
82	16	studio/engine/rng.py
71	13	studio/engine/timeline.py
+203 new bridge.py
+156 new counterfactual.py
+251 new events.py
+54 new llm_bridge.py
+20 new multiaction.py
+272 new replay_bundle.py
+156 new sandbox.py
+191 new scaffold.py
+54 new seats.py
+120 new session.py
+118 new telemetry.py
+188 new ui_schema.py
```
## AST signatures (parameter names)
```
# __init__.py
# adapter.py
set_sandbox_mode(enabled)
_sb(override)
load_hooks(folder,sandbox)
has_custom_engine(manifest)
_resolve(value,slot,hooks,sandbox)
_instantiate_class(obj,label)
_parse_interventions(decl,hooks,sandbox)
parse_action_model(raw,hooks,sandbox)
build_bindings(scenario,manifest,folder,sandbox)
build_runtime(scenario,manifest,folder,sandbox)
scan_contracts(worlds_module,sandbox)
# bindings.py
class Bindings
 replace(**changes)
 replace_meta(**entries)
 standard(cls,actions,actors,pairs,values,cost_table,discovery_p,resource_dim,rounds,disclosure,accuracy,cost,gain,value,info,shock,policy,objective,preference,channel,discovery,meta,active_actors,feasible,resolver,visibility)
# bridge.py
_step_fn(b)
_actor_names(s)
_edge_keys(s)
engine_summary(s,manifest,folder,seed,paths,guard,sandbox)
engine_contract(s,manifest,folder,seed,steps,sandbox)
engine_counterfactual(s,manifest,folder,seed,from_step,interventions,actor,sandbox)
# counterfactual.py
_split_overrides(raw,sandbox)
class TimelineDiff
 to_dict()
 to_json()
class CounterfactualRunner
 __init__(base_history,at_step,override_actions_or_interventions,bindings,seed,episode_id,sandbox,base_ops)
 _base_timeline()
 branch()
 run()
# defaults.py
class StaticCost
 __call__(a_i,H_t,i,t)
class ContextCost
 __call__(a_i,H_t,i,t)
class ZeroGain
 __call__(H_t,a_t,i,t)
class BaselineGain
 __call__(H_t,a_t,i,t)
class TableValueSignal
 __call__(H_t,a_t,i,j,t)
class ConstantValueSignal
 __call__(H_t,a_t,i,j,t)
class FullInformation
 __call__(H_t,i,t)
class SlidingWindowFilter
 __call__(H_t,i,t)
class TruncatedFilter
 __call__(H_t,i,t)
class NoShock
 __call__(H_t,t,rng)
class DiscreteShock
 __call__(H_t,t,rng)
class ExogenousShock
 __call__(H_t,t,rng)
class MarginalDiscovery
 __call__(H_t,a_t,xi_t,i,rng)
h_t_len(H_t)
class SymmetricChannelLayer
 distribution(u,layer)
 __call__(u,H_t,a_t,xi_t,i,j,layer,rng)
class ContextChannel
 distribution(u,layer)
 __call__(u,H_t,a_t,xi_t,i,j,layer,rng)
class CountObjective
 __call__(H_T,i)
class FirstComponentPreference
 __call__(H_T,i,objective)
class RiskPreference
 __call__(H_T,i,objective)
class UniformPolicy
 __call__(I_it,legal_mask,ctx)
class UniformBundlePolicy
 __call__(I_it,legal_mask,ctx)
class AllActors
 __call__(ctx)
class BudgetFeasible
 __call__(ctx,actor)
class StandardResolver
 __call__(events,ctx)
class ScopeVisibility
 __call__(events,ctx)
# events.py
recipients(event,actors,model)
visibility(events,actors,model)
bundle_cost(events,dim)
mutex_violation(events,model)
check_bundle(b,events,budget,actor,t,model,tol)
legal_bundles(b,budget,actor,t,model,legal_mask)
normalize_events(value,actor,t,b,H_t,model,default_targets,event_idx_base)
relay_chain(H,ref)
describe_events(H)
# guards.py
locate(fn,where,t)
class ContractViolation
 __init__(code,message,**context)
class GuardReport
 raise_if_dirty()
 as_dict()
check_distribution(dist,tol,where,loc)
check_resource(vec,where,loc,nonnegative,tol)
class RuntimeGuard
 __init__(strict_info,tol)
 pre_step(b,H_t,budgets,t)
 pre_policy(b,legal_mask,budget,i,t)
 pre_sample(b,dist,legal_mask,i,t)
 check_info_consistency(policy,info,legal_mask,i,t)
 _check_policy_mass(b,dist,legal_mask,i,t)
 pre_bundle(b,dist,bundles,actor,t,model,budget)
 check_bundle(b,events,budget,actor,t,model)
 check_feasible(b,events,legal_mask,ctx,actor,t)
 check_visibility(b,events,actors,model,t)
 pre_channel(b,dist,i,j,layer,t)
 post_step(b,record,H_t,t)
audit_bindings(b,tol)
llm_fix_pack(violation,file)
_file_from_loc(loc)
_path_from_code(code)
_fix_hint(code,path)
llm_fix_packs(violations,file)
format_diagnostics(result,fmt,file)
# interventions.py
class Scope
 covers(t,actor,pair)
 as_dict()
class Intervention
 active(t)
 apply(b,H_t,t)
 __call__(b,H_t,t)
_edge_override(base,pair,impl)
class do
 __init__(ops)
 add(name,transform,scope,meta)
 set(slot,value,scope,meta)
 replace_layer(i,j,channel,scope,meta)
 filter_for(i,information_filter,scope,meta)
 override_discovery(p,copula,scope,meta)
 override_preference(preference,scope,meta)
 override_policy(policy,scope,meta)
 override_cost(table,scope,meta)
 override_gain(gain,scope,meta)
 override_objective(objective,scope,meta)
 override_shock(shock,scope,meta)
 override_value(value,scope,meta)
 clamp_budget(actor,amount,scope,meta)
 describe()
 from_descriptors(cls,descriptors)
apply_clamps(budgets,b)
# kernel.py
initial_budgets(b,amount)
legal_actions(b,budgets,i)
apply_interventions(b,ops,H_t,t)
_execute_effect(effect,budgets,ws,b,t)
_effective_bindings(b,ws,H_t,t)
prepare_step(b,H_t,budgets,t,rng,guard,world_state)
step(b,H_t,budgets,t,rng,guard,world_state)
advance(b,H_t,budgets,t,rng,interventions,guard,world_state)
advance_record(b,H_t,budgets,t,rng,interventions,guard,step_fn,world_state)
run(b,seed,episode_id,budgets,interventions,guard,step_fn,world_state)
replay(b,seed,base,from_step,interventions,guard,episode_id,step_fn)
terminal_objective(b,H_T,i)
terminal_preference(b,H_T,i)
# llm_bridge.py
decide(info,legal,config,transport)
# multiaction.py
action_model(b)
# protocols.py
class ResourceVec
 __add__(other)
 __sub__(other)
 clamp_min(floor)
 __le__(other)
 __ge__(other)
 __iter__()
 __len__()
 __getitem__(index)
 zeros(cls,dim)
class ObjectiveVector
 __iter__()
 __len__()
 __getitem__(index)
class InfoSet
class ShockState
class DiscoveryVector
 keys()
 __getitem__(pair)
class EventRef
 as_tuple()
class ActionEvent
 __post_init__()
 payload_dict()
 actor_id()
 event_id()
class ActionModel
 scope_of(action_id)
 group_members(name)
class BundlePolicy
 __call__(I_it,legal_mask,ctx)
class ResourceDelta
class StatePatch
class ScheduleEffect
class AttachIntervention
class Terminate
class WorldState
 patch(updates)
 with_scheduled(effect)
 with_intervention(intervention,start_t,end_t,label)
 with_terminated(reason)
 at_turn(turn)
 due_at(turn)
 after(turn)
class VisibilityPlan
class StepContext
 get(key,default)
class ActiveActorsFn
 __call__(ctx)
class FeasibleActionsFn
 __call__(ctx,actor)
class JointResolver
 __call__(events,ctx)
class VisibilityFn
 __call__(events,ctx)
class StepRecord
class CostFunction
 __call__(a_i,H_t,i,t)
class GainFunction
 __call__(H_t,a_t,i,t)
class ValueSignalFunction
 __call__(H_t,a_t,i,j,t)
class InformationFilter
 __call__(H_t,i,t)
class ShockProcess
 __call__(H_t,t,rng)
class DiscoveryKernel
 __call__(H_t,a_t,xi_t,i,rng)
class ChannelLayer
 __call__(u,H_t,a_t,xi_t,i,j,layer,rng)
class ObjectiveUtilityFunction
 __call__(H_T,i)
class DecisionPreferenceFunction
 __call__(H_T,i)
class Policy
 __call__(I_it,legal_mask,ctx)
class CounterfactualRNG
 stream(t,stage,actor_i,target_j)
# replay_bundle.py
validate_descriptor(item)
hash_config(*parts)
history_fingerprint(history)
class ReplayBundle
 action_map()
 to_dict()
 to_json(**kw)
 verify(config_hash)
 from_dict(cls,raw)
 from_json(cls,text)
export_bundle(history,world_id,config_hash,master_seed,interventions,episode_id)
class ScriptedPolicy
 __call__(I_it,legal_mask,ctx)
class ScriptedBundlePolicy
 __call__(I_it,legal_mask,ctx)
scripted_bindings(bindings,actions)
replay_bundle(bundle,bindings,config_hash,interventions,guard,sandbox)
describe_history(history)
import_bundle(data)
# rng.py
_derive_seed(master_seed,episode_id,t,stage,actor_i,target_j,event_idx)
class CoordinateRNG
 __post_init__()
 seed_for(t,stage,actor_i,target_j,event_idx)
 stream(t,stage,actor_i,target_j,event_idx)
 uniform(t,stage,actor_i,target_j,event_idx)
 choice(options,probs,t,stage,actor_i,target_j,event_idx)
 for_event(event_idx)
 replace_episode(episode_id)
class EventRNG
 master_seed()
 episode_id()
 seed_for(t,stage,actor_i,target_j)
 stream(t,stage,actor_i,target_j)
 uniform(t,stage,actor_i,target_j)
 choice(options,probs,t,stage,actor_i,target_j)
 for_event(event_idx)
stream_cache(rng,coordinates)
# sandbox.py
class SandboxLimits
configure_from_env(environ)
effective(override)
class SandboxLimitError
 __init__(code,message,status,**context)
enforce_limits(sandbox_mode,turns,episodes,solver_iters,limits)
assert_no_external_code(folder,sandbox_mode,field_path)
assert_builtin_declaration(value,slot,sandbox_mode)
check_deadline()
call_with_timeout(fn,sandbox_mode,timeout_s,*args,**kwargs)
# scaffold.py
ensure_scaffold(folder,hooks,ui)
# seats.py
class SeatPolicy
 choose(info,legal,action,draw,evaluate,config)
class HumanSeat
 choose(info,legal,action,**kwargs)
class LLMSeat
 __init__(transport)
 choose(info,legal,config,**kwargs)
class ScriptSeat
 __init__(random)
 choose(info,legal,draw,**kwargs)
class SolverSeat
 __init__(method,iterations)
 choose(info,legal,evaluate,draw,**kwargs)
# session.py
class Session
 __init__(bindings,seats,seed,ops,tags)
 control(command)
 events(actions,credentials,auto)
 report(world_id,config_hash)
class BatchRunner
 __init__(bindings,seats,ops,tags)
 run(seeds,credentials)
# telemetry.py
extract_misreading_chains(history,bindings,seed,episode_id)
extract_effort_ledger(history,action_tags,internal_tags)
telemetry_report(history,bindings,action_tags,seed,episode_id)
# timeline.py
class Timeline
 start(cls,b,amount,rng,step_fn)
 t()
 _replay_budgets()
 advance(interventions,guard,episode_id)
 run(steps,interventions,guard,episode_id)
 fork(at_step,bindings,interventions,guard,episode_id)
 replay(from_step,interventions,guard,episode_id)
 regret_at(from_step,actor,interventions,guard)
 _budgets_at(prefix)
 observations(pair)
 actions_of(i)
 diff(other)
# ui_schema.py
class UIProtocol
 to_dict()
_violation(code,path,invariant,message,example,file)
_string_list(raw,path,violations)
validate_ui_protocol(raw,strict,file)
```

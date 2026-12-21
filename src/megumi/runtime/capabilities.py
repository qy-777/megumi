"""Structural wiring is independent of effect estimates."""
UNSUPPORTED = ('joint_det_corr','meta_fp','source_attrition','open_exit','time_weight')


def wiring(s, manifest=None):
    decl = (manifest or {}).get('engine',{})
    report = {}

    def record(path, consumer, active=True, masked=False):
        status = 'MASKED' if masked else 'ACTIVE' if active else 'INACTIVE'
        report[path] = dict(status=status, consumer=consumer)

    for key in UNSUPPORTED:
        record('theory.'+key, 'not implemented', False)
        if getattr(s.theory,key):
            report['theory.'+key]['status']='UNSUPPORTED'
    actors = s.actors
    for key in ('memory_window','silence_as_neg'):
        record('theory.'+key,'scripted observation',bool(getattr(s.theory,key)))
    for key in ('send_cost','check_cost'):
        record(key,'default actions',masked=bool(s.actions))
    record('false_cost','default preference',masked='preference' in decl)
    record('controls.verification','scripted verification',any(a.verify for a in s.action_pool()),
           'policy' in decl)
    record('controls.suspicion','scripted missing signal',any(a.worry for a in actors.values())
           and not s.theory.silence_as_neg, 'policy' in decl)
    expressed={e.source for e in s.edges if not actors[e.target].bypasses('out')}
    record('controls.audit','expression and alert',any(a.distortion for a in actors.values()),
           'channel' in decl or not any(actors[name].distortion for name in expressed))
    record('controls.reach','discovery',bool(s.edges),'discovery' in decl)
    record('controls.visibility','contact kernel',any(e.disclosure and not actors[e.target].contact_only
           for e in s.edges),'channel' in decl)
    layers=[False]*3
    friction=False
    for n,e in enumerate(s.edges):
        a,b=actors[e.source],actors[e.target]
        record(f'edges.{n}.detection','discovery',bool(a.presence),'discovery' in decl)
        record(f'edges.{n}.disclosure','contact kernel',not b.contact_only,'channel' in decl)
        for k in range(3):
            bypass = b.bypasses(('out','base','in')[k]) or (k==0 and a.emission=='identity')
            fixed=bool(e.matrices and e.matrices[k] is not None) or any(r[0]==k for r in e.shifts)
            if fixed:
                record(f'edges.{n}.shifts' if e.shifts else f'edges.{n}.matrices.{k}',
                       'channel',True,bypass or 'channel' in decl)
            edge_noise=bool(e.noise and e.noise[k] is not None)
            if edge_noise:
                record(f'edges.{n}.noise.{k}','channel',True,bypass or fixed or 'channel' in decl)
            if not (bypass or fixed or edge_noise or s.theory.matrices):
                if k==0 and a.variable_noise:
                    friction=True
                elif not ((k==0 and a.expression is not None) or (k==2 and b.decoding is not None)):
                    layers[k]=True
    for k,name in enumerate(('out','base','in')):
        record('noise_'+name,'compiled channel',bool(s.edges),not layers[k] or 'channel' in decl)
    record('controls.friction','variable expression',friction,'channel' in decl)
    for name,a in actors.items():
        if a.emission!='standard':
            record('actors.'+name+'.emission','sender expression layer',any(e.source==name for e in s.edges))
        if a.reception!='standard':
            record('actors.'+name+'.reception','receiver content layers',any(e.target==name for e in s.edges))
        record('actors.'+name+'.budget','feasibility','initial_budget' not in decl,'initial_budget' in decl)
        record('actors.'+name+'.distortion','expression',bool(a.distortion),'channel' in decl or name not in expressed)
    if s.theory.noise_prior is not None:
        record('theory.noise_prior', 'channel', bool(s.edges), 'channel' in decl or
               all(e.matrices and all(m is not None for m in e.matrices) for e in s.edges))
    for index,rule in enumerate(s.runtime.channel_modifiers if s.runtime else ()):
        record(f'runtime.channel_modifiers.{index}', 'conditional '+rule.layer,
               rule.fidelity_scale<1, 'channel' in decl or not any(
                   rule.matches(e.source,e.target) and not actors[e.target].bypasses(rule.layer)
                   and not (rule.layer=='out' and actors[e.source].emission=='identity') for e in s.edges))
    if s.runtime:
        if s.runtime.bounded:
            record('runtime.bounded','indexed action domains and channel budget',True)
        if s.runtime.initial_distribution:
            record('runtime.initial_distribution','session initialization',True)
        if s.runtime.cycle_renewable:
            record('runtime.cycle_renewable','logical round budget reset',s.rounds>1)
        record('runtime.compact_plans','action menu',s.runtime.compact_plans)
        if s.runtime.systems:
            for k,v in s.runtime.systems.model_dump().items():
                record(f'runtime.systems.{k}','structured runtime',bool(v) and v!='independent')
    for key in decl:
        report['engine.'+key]=dict(status='UNVERIFIED',consumer='custom binding, inspect with contract check')
    return report


def static_batch(s, manifest=None):
    """Exact lowering only for the stateless binary, scalar-budget subset."""
    return bool(s.edges and not s.runtime and not (manifest or {}).get('engine')
                and not (manifest or {}).get('events') and not any(a.hidden_objectives or a.require_action for a in s.actors.values())
                and not any(a.max_per_step for a in s.action_pool())
                and all(a.signal in (None,0,1) for a in s.action_pool())
                and getattr(s,'signal_count',2)==2)

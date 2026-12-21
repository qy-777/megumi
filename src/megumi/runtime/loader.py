"""Explicit world input boundary. No product, transport or benchmark dependencies."""
from pathlib import Path
from megumi.runtime.adapter import build_runtime
from megumi.replay.bundle import hash_config
from megumi.runtime.files import read_folder, world_name, parse_world, YAML_SUFFIXES, ARCHIVES
from megumi.runtime.capabilities import wiring
from megumi.schemas import Controls

SEMANTICS = "studio-3"  # physical hash domain, independent of package version


def folder_for(world_id):
    """Only explicit files/directories. Products resolve ids in their own registries."""
    path = Path(world_id).expanduser()
    if path.is_symlink() or not (path.is_dir() or
        (path.is_file() and path.suffix.lower() in YAML_SUFFIXES + ARCHIVES)):
        raise ValueError(f"expected an existing world file or directory: {path}")
    return path.resolve()


def _apply_overrides(scenario, manifest, values):
    if values is None:
        return {}
    if not isinstance(values, dict):
        raise ValueError('overrides must be a mapping')
    if not values:
        return {}
    report = wiring(scenario, manifest)
    layers = ('noise_out', 'noise_base', 'noise_in')
    normalized = {}
    for key, value in values.items():
        if key not in layers and key not in Controls.model_fields:
            raise ValueError(f'unknown override: {key}')
        if type(value) not in (int, float) or not 0 <= value <= 1:
            raise ValueError(f'{key}: expected a number in [0,1]')
        path = key if key in layers else 'controls.' + key
        status = report[path]['status']
        if status != 'ACTIVE':
            raise ValueError(f'{key}: {status} override')
        normalized[key] = float(value)
    scenario.noise = tuple(normalized.get(k, x) for k, x in zip(layers, scenario.noise))
    scenario.controls = Controls.model_validate({
        **scenario.controls.model_dump(),
        **{k:v for k,v in normalized.items() if k not in layers},
    })
    return normalized


def compile_docs(docs, *, settings=None, overrides=None, sandbox=None, data_only=False, generated=False):
    from megumi.kernel.sandbox import effective, SandboxLimitError
    if settings is not None and (not isinstance(settings, dict) or settings):
        raise ValueError('settings are host-owned; materialize world rules or use overrides')
    unknown = set(docs) - {'scenario','name','origin','path','folder','manifest','single','origins'}
    if unknown:
        raise ValueError(f'unexpected world document fields: {sorted(unknown)}')
    manifest = docs.get('manifest', {})
    if not isinstance(manifest, dict) or set(manifest) - {'name','engine','events','hook_sha256'}:
        raise ValueError('unexpected world manifest fields')
    manifest = dict(manifest)
    if not isinstance(manifest.get('engine', {}), dict):
        raise ValueError('engine must be a mapping')
    if generated:
        from megumi.schemas import ScenarioTemplate
        if set(docs) != {'scenario'}:
            raise ValueError("generated worlds must be data only")
        scenario = ScenarioTemplate.model_validate(docs['scenario'])
        if scenario.runtime and scenario.runtime.parser in ('hook','model'):
            raise ValueError("generated worlds cannot load external parsers")
    else:
        scenario = parse_world(docs['scenario'], docs.get('origins'))
    if scenario.runtime and scenario.runtime.parser == 'model' and effective(sandbox):
        raise SandboxLimitError('network_disabled','sandbox forbids model parser',status=403)
    overrides = _apply_overrides(scenario, manifest, overrides)
    folder = docs.get('folder', docs.get('path'))
    hook = Path(folder)/'hooks.py' if folder and Path(folder).is_dir() else None
    local_parser=scenario.runtime and (scenario.runtime.parser=='hook' or
                                       'objective' in scenario.runtime.observation)
    if hook and hook.is_file() and not hook.is_symlink() and (manifest.get('engine') or local_parser):
        import hashlib
        manifest.setdefault('hook_sha256', hashlib.sha256(hook.read_bytes()).hexdigest())
    # Parser-only code selects intents. Replaying settled actions must not need
    # that code (or its original bytes). Track it separately for new decisions.
    spec = {key:manifest[key] for key in ('engine','events') if key in manifest}
    if manifest.get('engine') and manifest.get('hook_sha256'):
        spec['hook_sha256']=manifest['hook_sha256']
    # Ordered actor names matter for action logs despite stable random coordinates.
    physical = scenario.model_dump(mode='json')
    # Frozen digest padding only. These bytes are constant for every world
    # and cannot be set via input, metadata, or a host preference.
    physical['focus'] = None
    if scenario.runtime:
        physical['runtime'].update(save_slots=1, allow_saves=False, allow_takeover=False)
        for phase in physical['runtime']['phases']:
            if not phase['defer']:
                phase.pop('defer')
    actions = list(physical['actions'])
    for actor in physical['actors'].values():
        if actor['emission']=='standard':
            actor.pop('emission')
        if actor['reception']=='standard':
            actor.pop('reception')
        if not actor['require_action']:
            actor.pop('require_action')
        actions.extend(a for a in actor['actions'] or () if isinstance(a, dict))
        for reaction in actor['reactions']:
            if not reaction['budget_min']:
                reaction.pop('budget_min')
            if not reaction['estimate_min']:
                reaction.pop('estimate_min')
    for action in actions:
        if action['max_per_step'] is None:
            action.pop('max_per_step')
    if scenario.theory.noise_prior is None:
        physical['theory'].pop('noise_prior', None)
    if scenario.runtime and not scenario.runtime.channel_modifiers:
        physical['runtime'].pop('channel_modifiers', None)
    if scenario.runtime and not scenario.runtime.social:
        physical['runtime'].pop('social', None)
    if scenario.runtime:
        if not scenario.runtime.joint:
            physical['runtime'].pop('joint')
        else:
            joint=physical['runtime']['joint']
            joint['draws'].sort(key=lambda r:(r['source'],r['target'],r['layer']))
            joint['decoders']={n:r for n,r in joint['decoders'].items() if r['conflict_erasure']}
            if not any(joint.values()):
                physical['runtime'].pop('joint')
        if not scenario.runtime.visible_equal:
            physical['runtime'].pop('visible_equal')
        if scenario.runtime.cycle_renewable:
            physical['runtime']['cycle_renewable'].sort()
        else:
            physical['runtime'].pop('cycle_renewable')
        if not scenario.runtime.initial_distribution:
            physical['runtime'].pop('initial_distribution')
        if not scenario.runtime.speech_actions:
            physical['runtime'].pop('speech_actions')
        for key in ('accounts','exchanges','commitments'):
            if scenario.runtime.systems and not getattr(scenario.runtime.systems,key):
                physical['runtime']['systems'].pop(key)
        if scenario.runtime.systems is None:
            physical['runtime'].pop('systems')
        else:
            if scenario.runtime.systems._auto_draws:
                physical['runtime']['systems']['implicit_lottery']='v1'
            for exchange in physical['runtime']['systems'].get('exchanges',{}).values():
                if exchange['lottery_key'] is None:
                    exchange.pop('lottery_key')
            for process in physical['runtime']['systems']['processes']:
                for key in ('at_least','below','success_add','failure_add','cancel_add'):
                    if not process[key]:
                        process.pop(key)
        for gate in physical['runtime']['availability'].values():
            if gate['condition'] is None:
                gate.pop('condition')
            if gate['received'] is None:
                gate.pop('received')
        for rule in physical['runtime']['effects']:
            if not rule['per_event']:
                rule.pop('per_event')
    if scenario.runtime and not scenario.runtime.compact_plans:
        physical['runtime'].pop('compact_plans', None)
    physics = hash_config(SEMANTICS, list(scenario.actors), physical, spec)
    digest = hash_config(physics, {})  # retain the frozen empty extension domain
    opts = scenario.runtime
    if data_only and opts and (opts.parser=='hook' or 'objective' in opts.observation) and not effective(sandbox):
        # Policy text is resolved already. The replay boundary never imports a parser.
        scenario.runtime = opts.model_copy(update={'parser':'passthrough'})
        folder = None
    b, seq = build_runtime(scenario, manifest, folder, sandbox=True if data_only else sandbox)
    # A folder can opt into simultaneous actions outside the scenario. Hosts
    # that bound eager menus from scenario data must be able to detect this.
    if manifest.get("events") is not None:
        b = b.replace_meta(manifest_events=True)
    b = b.replace_meta(overrides=overrides,
                       physics_hash=physics, config_hash=digest, semantics=SEMANTICS,
                       hook_sha256=manifest.get('hook_sha256'))
    return scenario, b, tuple(seq.ops), digest


def load(world_id, *, settings=None, overrides=None):
    return compile_docs(read_folder(folder_for(world_id), 'headless'),
                        settings=settings, overrides=overrides)



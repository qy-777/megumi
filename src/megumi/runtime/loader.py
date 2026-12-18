"""Explicit world input boundary. No product, transport or benchmark dependencies."""
from pathlib import Path
from .documents import parse
import yaml
from megumi.runtime.adapter import build_runtime
from megumi.replay.bundle import hash_config
from megumi.runtime.files import read_folder, world_name, YAML_SUFFIXES, ARCHIVES, decode
from megumi.runtime.world import tune, apply_overrides
from megumi.schemas import ScenarioTemplate, UITemplate

SEMANTICS = "studio-3"  # physical hash domain, independent of package version


def folder_for(world_id):
    """Only explicit files/directories. Products resolve ids in their own registries."""
    path = Path(world_id).expanduser()
    if path.is_symlink() or not (path.is_dir() or
        (path.is_file() and path.suffix.lower() in YAML_SUFFIXES + ARCHIVES)):
        raise ValueError(f"expected an existing world file or directory: {path}")
    return path.resolve()


def compile_docs(docs, *, settings=None, overrides=None, sandbox=None, data_only=False):
    from megumi.kernel.sandbox import effective
    from megumi.schemas.ui_schema import split_protocol
    manifest = dict(docs.get('manifest') or {})
    _,protocol=split_protocol(decode(docs['ui'],'ui.yaml'),manifest.get('ui_protocol'))
    if protocol:
        manifest['ui_protocol']=protocol
    scenario, ui = parse(docs['scenario'], docs['ui'])
    settings, overrides = settings or {}, overrides or {}
    scenario = tune(scenario, ui, settings)
    apply_overrides(scenario, overrides)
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
    actions = list(physical['actions'])
    for actor in physical['actors'].values():
        if not actor['require_action']:
            actor.pop('require_action')
        actions.extend(a for a in actor['actions'] or () if isinstance(a, dict))
        for reaction in actor['reactions']:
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
        if not scenario.runtime.initial_distribution:
            physical['runtime'].pop('initial_distribution')
        if scenario.runtime.systems is None:
            physical['runtime'].pop('systems')
        for gate in physical['runtime']['availability'].values():
            if gate['received'] is None:
                gate.pop('received')
        for rule in physical['runtime']['effects']:
            if not rule['per_event']:
                rule.pop('per_event')
    if scenario.runtime and not scenario.runtime.compact_plans:
        physical['runtime'].pop('compact_plans', None)
    physics = hash_config(SEMANTICS, list(scenario.actors), physical, spec)
    # Slot integrity covers the installed protocol. Playback preferences are local.
    digest = hash_config(physics, manifest.get('ui_protocol',{}))
    opts = scenario.runtime
    if data_only and opts and (opts.parser=='hook' or 'objective' in opts.observation) and not effective(sandbox):
        # Policy text is resolved already. The replay boundary never imports a parser.
        scenario.runtime = opts.model_copy(update={'parser':'passthrough'})
        folder = None
    b, seq = build_runtime(scenario, manifest, folder, sandbox=True if data_only else sandbox)
    tags = manifest.get('ui_protocol',{}).get('action_tags',{})
    b = b.replace_meta(settings=settings, overrides=overrides, action_tags=tags,
                       stage_advisor=ui.stage.advisor if ui.stage else None,
                       controls_map=ui.tuning.controls if ui.tuning else {},
                       physics_hash=physics, config_hash=digest, semantics=SEMANTICS,
                       hook_sha256=manifest.get('hook_sha256'))
    return scenario, b, tuple(seq.ops), digest


def load(world_id, *, settings=None, overrides=None):
    return compile_docs(read_folder(folder_for(world_id), 'headless'),
                        settings=settings, overrides=overrides)



"""Studio world boundary. No product, transport or benchmark dependencies."""
from pathlib import Path
import re
import yaml
from engine.adapter import build_runtime
from engine.replay_bundle import hash_config
from runtime.files import read_folder, world_name, YAML_SUFFIXES, ARCHIVES, decode
from runtime.world import tune, apply_overrides
from schemas import ScenarioTemplate, UITemplate

SEMANTICS = 'studio-3'
ROOT = Path(__file__).resolve().parents[1] / 'templates'


def parse(scenario, ui):
    s = ScenarioTemplate.model_validate(decode(scenario,'world.yaml'))
    from runtime.files import normalize_ui
    u = UITemplate.model_validate(normalize_ui(s,'world',decode(ui,'ui.yaml'),{}))
    u.match(s)
    return s,u


def folder_for(world_id):
    path = Path(world_id)
    if path.suffix.lower() in YAML_SUFFIXES+ARCHIVES and not path.is_dir():
        if path.is_symlink() or not path.is_file():
            raise ValueError('invalid YAML file')
        return path.resolve()
    if path.is_dir() or path.is_absolute() or path.parent != Path('.'):
        return path.resolve()
    if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,31}', str(path)):
        raise ValueError('invalid world id')
    return ROOT / path



def compile_docs(docs, *, settings=None, overrides=None, sandbox=None, data_only=False):
    from engine.sandbox import effective
    from engine.ui_schema import split_protocol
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
    for actor in physical['actors'].values():
        for reaction in actor['reactions']:
            if not reaction['estimate_min']:
                reaction.pop('estimate_min')
    if scenario.theory.noise_prior is None:
        physical['theory'].pop('noise_prior', None)
    if scenario.runtime and not scenario.runtime.channel_modifiers:
        physical['runtime'].pop('channel_modifiers', None)
    if scenario.runtime and not scenario.runtime.social:
        physical['runtime'].pop('social', None)
    if scenario.runtime:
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


def scripted_history(b, *, seed, episode_id=0, interventions=(),guard=None):
    from engine.seats import ScriptSeat
    from engine.session import Session
    game=Session(b,{i:ScriptSeat() for i in b.actors},seed,interventions,episode=episode_id)
    game.guard=guard
    list(game.events(auto=True))
    if game.state!='FINISHED':
        raise ValueError('incomplete simulation')
    return game.line.history

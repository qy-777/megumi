"""Studio world boundary. No product, transport or benchmark dependencies."""
from pathlib import Path
import re
import yaml
from engine.adapter import build_runtime
from engine.replay_bundle import hash_config
from runtime.files import read_folder, world_name, YAML_SUFFIXES
from runtime.world import tune, apply_overrides
from schemas import ScenarioTemplate, UITemplate

SEMANTICS = 'studio-3'
ROOT = Path(__file__).resolve().parents[1] / 'templates'


def parse(scenario, ui):
    # No aliases: bound document expansion for editor submissions.
    for raw in (scenario, ui):
        if len(raw)>32000 or any(isinstance(e,yaml.AliasEvent) for e in yaml.parse(raw)):
            raise ValueError('YAML exceeds 32000 characters or uses aliases')
    s = ScenarioTemplate.model_validate(yaml.safe_load(scenario))
    u = UITemplate.model_validate(yaml.safe_load(ui))
    u.match(s)
    return s,u


def folder_for(world_id):
    path = Path(world_id)
    if path.suffix.lower() in YAML_SUFFIXES and not path.is_dir():
        if path.is_symlink() or not path.is_file():
            raise ValueError('invalid YAML file')
        return path.resolve()
    if path.is_absolute() or path.parent != Path('.'):
        return path.resolve()
    if not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,31}', str(path)):
        raise ValueError('invalid world id')
    return ROOT / path



def compile_docs(docs, *, settings=None, overrides=None, sandbox=None, data_only=False):
    from engine.sandbox import effective
    scenario, ui = parse(docs['scenario'], docs['ui'])
    settings, overrides = settings or {}, overrides or {}
    scenario = tune(scenario, ui, settings)
    apply_overrides(scenario, overrides)
    folder = docs.get('folder', docs.get('path'))
    manifest = dict(docs.get('manifest') or {})
    hook = Path(folder)/'hooks.py' if folder and Path(folder).is_dir() else None
    if hook and hook.is_file() and not hook.is_symlink() and manifest.get('engine'):
        import hashlib
        manifest.setdefault('hook_sha256', hashlib.sha256(hook.read_bytes()).hexdigest())
    spec = {key:manifest[key] for key in ('engine','events','hook_sha256') if key in manifest}
    # Ordered actor names matter for action logs despite stable random coordinates.
    physics = hash_config(SEMANTICS, list(scenario.actors), scenario.model_dump(mode='json'), spec)
    digest = hash_config(physics, manifest.get('ui_protocol',{}))
    opts = scenario.runtime
    if data_only and opts and (opts.parser=='hook' or 'objective' in opts.observation) and not effective(sandbox):
        # Policy text is resolved already. The replay boundary never imports a parser.
        scenario.runtime = opts.model_copy(update={'parser':'passthrough'})
        folder = None
    b, seq = build_runtime(scenario, manifest, folder, sandbox=True if data_only else sandbox)
    tags = manifest.get('ui_protocol',{}).get('action_tags',{})
    b = b.replace_meta(settings=settings, overrides=overrides, action_tags=tags,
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

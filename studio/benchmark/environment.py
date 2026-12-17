"""A single external decision maker over the same session as interactive play."""
from pathlib import Path
import re

from engine.adapter import build_runtime
from engine.replay_bundle import hash_config
from engine.seats import HumanSeat, ScriptSeat
from engine.session import Session
from runtime.files import read_folder, world_name, YAML_SUFFIXES
from runtime.world import tune, apply_overrides
from schemas.simulate import parse, ROOT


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


def load(world_id, *, settings=None, overrides=None):
    folder = folder_for(world_id)
    docs = read_folder(folder, 'headless')
    raw, ui, manifest = (docs[k] for k in ('scenario','ui','manifest'))
    scenario, labels = parse(raw, ui)
    scenario = tune(scenario, labels, settings or {})
    apply_overrides(scenario,overrides or {})
    bindings, seq = build_runtime(scenario, manifest, docs['path'])
    import yaml
    text = folder/'ui.yaml'
    protocol = yaml.safe_load(text.read_text('utf8')) if text.exists() else {}
    tags = manifest.get('ui_protocol',protocol or {}).get('action_tags',{})
    bindings = bindings.replace_meta(settings=settings or {}, overrides=overrides or {},action_tags=tags)
    return scenario, bindings, tuple(seq.ops), hash_config(raw, ui, manifest)


class Environment:
    def __init__(self, world_id, role, *, settings=None, overrides=None, seats=None):
        self.world_id = world_name(folder_for(world_id))
        self.world, self.bindings, self.ops, self.digest = load(
            world_id, settings=settings, overrides=overrides)
        self.actor = tuple(self.world.actors).index(role)
        self.seats = {i: (seats or {}).get(name, ScriptSeat())
                      for i,name in enumerate(self.world.actors)}
        self.seats[self.actor] = HumanSeat()
        self.game = None
        self.menu = ()

    def _drive(self, **kwargs):
        obs = {}
        self.menu = ()
        for event in self.game.events(auto=True, **kwargs):
            if event['event']=='waiting':
                obs = event['info']
                self.menu = tuple(map(tuple,event['legal']))
        return obs, {'legal_actions':self.menu, 'state':self.game.state,
                     'resources':self.bindings.meta['resource_names']}

    def reset(self, seed=20261215):
        self.close()
        self.game = Session(self.bindings,self.seats,seed,self.ops)
        return self._drive()

    def step(self, action, *, beliefs=None, utterance=None):
        ids = (action,) if isinstance(action,str) else tuple(action)
        if ids not in self.menu:
            raise ValueError('action outside legal menu')
        obs, info = self._drive(actions={self.actor:ids}, beliefs={self.actor:beliefs or {}},
                                texts={self.actor:utterance} if utterance else {})
        done = self.game.state=='FINISHED'
        history = self.game.line.history
        objective = tuple(self.bindings.objective(history,self.actor))
        if done:
            info['private_payoff'] = self.game.private_payoff(self.actor,history)
        return obs, objective if done else (0.,)*len(objective), done, False, info

    def legal_actions(self):
        return self.menu

    def action_mask(self):
        return {a:any(a in combo for combo in self.menu) for a in self.bindings.actions}

    def replay(self):
        if not self.game or self.game.state!='FINISHED':
            raise ValueError('complete episode before exporting')
        return self.game.report(self.world_id,self.digest)['bundle']

    def close(self):
        if self.game:
            self.game.control('abort')
        self.game = None
        self.menu = ()


def make(world_id, role, **kwargs):
    return Environment(world_id,role,**kwargs)

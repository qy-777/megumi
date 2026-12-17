"""A single external decision maker over the same session as interactive play."""




from engine.seats import HumanSeat, ScriptSeat
from engine.session import Session
from runtime.loader import load, folder_for, world_name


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

"""Public SDK only. Run with lab, benchmark or encounters after installing rc2."""
import asyncio
import json
import sys

from megumi import World, history_fingerprint

LAB = """
rounds: 2
actors:
  guest: {budget: 2, stable_actor_id: visitor}
  host: {budget: 2}
runtime:
  initial_state: {short: 0, rush: 0, reserved: 0}
  visible_fields: {guest: [short, rush, reserved]}
  initial_distribution:
    arrival:
      rows:
        '*':
          a: {weight: 3, state: {short: 0, rush: 0}}
          b: {weight: 4, state: {short: 0, rush: 1}}
          c: {weight: 3, state: {short: 1, rush: 1}}
    booking:
      rows:
        '*':
          empty: {weight: '0.5', state: {reserved: 0}}
          held: {weight: '1/2', state: {reserved: 1}}
"""

BENCHMARK = """
rounds: 2
actors:
  a:
    stable_actor_id: personA
    budget: 2
    hidden_objectives: [{id: hold, prompt: keep}, {id: release, prompt: give}]
  b: {budget: 1}
runtime:
  initial_state: {stock: 0}
  visible_fields: {a: [stock]}
  initial_distribution:
    supply:
      rows:
        '*':
          low: {weight: 1, state: {stock: 0}}
          high: {weight: 3, state: {stock: 1}}
    assignment:
      parent: supply
      rows:
        low:
          a: {weight: 1, goals: {a: hold}}
        high:
          a: {weight: '1/3', goals: {a: hold}}
          b: {weight: '2/3', goals: {a: release}}
"""


async def finish(world, session):
    async for _ in session.stream(auto=True):
        pass
    bundle = world.export(session)
    assert history_fingerprint(world.replay(bundle.to_json())) == bundle.to_dict()['fingerprint']
    return bundle.to_dict()


async def lab():
    w = World.from_yaml(LAB)
    seen, outputs = set(), []
    for seed in range(12):
        s = w.session(7, streams={'initial': seed})
        hidden = w.observe(s, 'guest').info.visible
        pair = int(hidden['short']), int(hidden['rush'])
        seen.add(pair)
        if not seed:
            reference = w.observe(s, 'host')
        assert w.observe(s, 'host') == reference
        data = await finish(w, s)
        assert data['sampling']['outcomes']['arrival'] == {(0,0):'a', (0,1):'b', (1,1):'c'}[pair]
        outputs.append(data['integrity'])
    assert seen == {(0,0), (0,1), (1,1)}
    return outputs


async def benchmark():
    w = World.from_yaml(BENCHMARK)
    outputs, seen = [], set()
    for seed in range(12):
        s = w.session(42, episode=3, streams={'initial': seed, 'policy': 2, 'channel': 9})
        actor = w.observe(s, 'a')
        seen.add((actor.info.visible['stock'], actor.info.private_goal))
        if not seed:
            reference = w.observe(s, 'b')
        assert w.observe(s, 'b') == reference
        cp = s.checkpoint(w.id, w.config_hash)
        r = w.restore(json.loads(cp.model_dump_json()))
        assert w.observe(r, 'a') == actor
        data = await finish(w, r)
        assert await finish(w, w.resume(data, 1)) == data
        outputs.append(data['integrity'])
    assert seen == {(0, 'keep'), (1, 'keep'), (1, 'give')}
    return outputs


WIRE = """
rounds: 3
actors:
  a: {budget: 6, send: 0.7}
  b: {budget: 2}
edges: [{source: a, target: b, detection: 1, noise: [0.4, 0.4, 0.4]}]
runtime:
  initial_state: {x: 0}
  visible_fields: {a: [x]}
  initial_distribution:
    wide:
      rows:
        '*':
          first: {weight: '1645504557321206042154969182557350504982735865633579863348609024', state: {x: 1}}
          second: {weight: '7', state: {x: 2}}
          never: {weight: 0, state: {x: 3}}
"""


async def wire():
    w = World.from_yaml(WIRE)
    s = w.session(17, episode=1, streams={'initial': 4, 'policy': 6, 'channel': 5})
    return await finish(w, s)


async def encounters():
    # A remembers only its own number of previous meetings per stable peer.
    # The host supplies a fresh fixed schedule and the authorized count each episode.
    roster = {name: dict(stable_actor_id=identity, budget=1)
              for name, identity in [('a','alice'), ('b','bob'), ('c','carol')]}
    memory, counts = {}, []
    for episode, peer in enumerate(('b', 'c', 'b')):
        key = ('campaign1', roster['a']['stable_actor_id'], roster[peer]['stable_actor_id'])
        runtime = dict(initial_state=dict(previous=memory.get(key, 0)),
                       visible_fields=dict(a=['previous']),
                       phases=[dict(id='meet', active=['a',peer])],
                       effects=[dict(add=dict(previous=1))])
        w = World.from_yaml(json.dumps(dict(rounds=1, actors=roster, runtime=runtime)))
        s = w.session(7, episode=episode)
        counts.append(w.observe(s, 'a').info.visible['previous'])
        assert w.observe(s, peer).info.visible == {}
        assert [k for k in roster if w.observe(s,k).active] == ['a', peer]
        await finish(w, s)
        memory[key] = w.observe(s, 'a').info.visible['previous']
    assert counts == [0, 0, 1]
    return counts


if __name__ == '__main__':
    main = {'lab': lab, 'benchmark': benchmark, 'encounters': encounters}[sys.argv[1]]
    print(json.dumps(asyncio.run(main())))

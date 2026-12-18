"""Resolve a session without mutating the compiled template."""
from dataclasses import replace
from hashlib import shake_256

from megumi.kernel.rng import validate_episode, validate_seed
from megumi.schemas.initial import integer_weights, ordered
from megumi.schemas.continuation import digest

SOURCES = ('initial', 'policy', 'channel')


def ticket(total, seed, episode, key):
    """Exact rejection from a domain-separated, independently addressed bit string."""
    bits = (total - 1).bit_length()
    attempt = 0
    while True:
        address = f'megumi-initial-v1|{seed}|{episode}|{key}|{attempt}'
        raw = shake_256(address.encode('ascii')).digest((bits + 7) // 8)
        n = int.from_bytes(raw, 'big') & ((1 << bits) - 1)
        if n < total:
            return n
        attempt += 1


def pick(row, seed, episode, key):
    counts = integer_weights(row)
    n = ticket(sum(counts), seed, episode, key)
    for name, count in zip(sorted(row), counts):
        if n < count:
            return name
        n -= count
    raise AssertionError('invalid sampling interval')


def initialize(b, seed, episode, streams):
    validate_seed(seed)
    validate_episode(episode)
    opts = b.meta.get('options')
    factors = opts.initial_distribution if opts else {}
    if streams is None:
        streams = {}
    if not isinstance(streams, dict) or streams.keys() - set(SOURCES):
        raise ValueError('unknown stream source')
    if not factors and not streams:
        if 'sample_coordinate' in b.meta:
            raise ValueError('use original bindings to start a new session')
        return b, None
    if not b.meta.get('compiler') or b.meta.get('declared_slots') or b.meta.get('parser') or b.meta.get('observe_objective'):
        raise ValueError('sampled sessions require standard compiled bindings')
    for value in streams.values():
        validate_seed(value)
    seeds = {name: streams.get(name, seed) for name in SOURCES}
    state = dict(opts.initial_state) if opts else {}
    outcomes, goals = {}, {}
    for key in ordered(factors):
        factor = factors[key]
        row = factor.rows[outcomes[factor.parent] if factor.parent else '*']
        name = outcomes[key] = pick(row, seeds['initial'], episode, key)
        state.update(row[name].state)
        goals.update(row[name].goals)
    compiler = b.meta['compiler']
    stable = {a.stable_actor_id or k: goals[k] for k, a in compiler.scenario.actors.items()
              if k in goals}
    record = dict(algorithm='finite-v1', streams=seeds, outcomes=outcomes,
                  goals=stable, definition=digest({k: v.model_dump() for k, v in factors.items()}))
    if compiler.modifiers:
        compiler = replace(compiler, initial=state)
        b = b.replace(channel=compiler.channel)
    return b.replace_meta(initial_state=state, compiler=compiler, sampled_goals=goals,
                          streams=tuple(seeds.values()), sample_coordinate=(seed, episode)), record


def verify_initial(b, bundle):
    ext = bundle.extension or {}
    if "initial" in ext:
        from megumi.schemas.initial import check_initial
        check_initial(ext["initial"], steps=b.rounds)
    given = ext.get('sampling')
    resolved, expected = initialize(b, bundle.master_seed, bundle.episode_id,
                                    given['streams'] if given else None)
    if given != expected or (expected and ext.get('initial') != resolved.meta['initial_state']):
        raise ValueError('initial sampling provenance mismatch')
    opts = resolved.meta.get('options')
    if opts and opts.systems and opts.systems.protected_fields():
        initial = ext.get('initial',resolved.meta['initial_state'])
        if any(initial.get(k)!=resolved.meta['initial_state'][k] for k in opts.systems.protected_fields()):
            raise ValueError('exchange account initialization mismatch')
    return resolved

"""The shareable examples use the production compiler, projection and replay verifier."""
import asyncio
from pathlib import Path
import unittest

import yaml

from lab.experiment import run
from runtime.structures import expand


SOURCE = (Path(__file__).parents[1] / 'lab' / 'dispatch.yaml').read_text('utf8')


def trial(*changes, raw=SOURCE, controls=None, random_roles=()):
    return asyncio.run(run(raw, 'dispatch', 14, controls or {}, random_roles, list(changes)))


class LabTests(unittest.TestCase):
    def test_private_delivery_and_replay(self):
        a = trial()
        self.assertEqual(a, trial())
        first = a['frames'][0]
        self.assertEqual([e['observed'] for e in first['last']['observed']
                          if e['action'] == 'warn'], [0, '⊥', '∅'])
        self.assertEqual(first['private'][1]['observations'], ((0, 0, 0),))
        self.assertEqual(first['private'][2]['events'][0]['symbol'], '⊥')
        self.assertNotIn('truth', first['private'][2]['events'][0])
        self.assertFalse(first['private'][3]['events'])

    def test_fork_prefix_and_subsequent_decisions(self):
        before, after = trial(), trial([1, 1, ['hold']])
        self.assertEqual(before['frames'][0], after['frames'][0])
        self.assertEqual(before['frames'][2]['last']['actions'][3], ['board'])
        self.assertEqual(after['frames'][2]['last']['actions'][3], ['close'])
        self.assertNotEqual(before['bundle']['fingerprint'], after['bundle']['fingerprint'])
        self.assertEqual(after['bundle'], trial([1, 1, ['hold']])['bundle'])

    def test_targeted_family_matches_explicit_variants(self):
        doc = yaml.safe_load(SOURCE)
        family = doc['blueprint']['actions']['tell']
        targets = family.pop('targets')
        family['variants'] = [dict(v, id=t+'_'+v['id'], audience=[t])
                              for t in targets for v in family['variants']]
        self.assertEqual(expand(doc), expand(yaml.safe_load(SOURCE)))
        plan = [0, 0, ['tell_pier_stop', 'tell_rescue_go']]
        result = trial(plan)
        events = result['frames'][0]['last']['observed']
        self.assertEqual([(e['action'], e['receiver']) for e in events if e['actor']==0],
                         [('tell_pier_stop', 1), ('tell_rescue_go', 2)])
        self.assertEqual(result['bundle']['fingerprint'],
                         trial(plan,raw=yaml.safe_dump(doc,sort_keys=False))['bundle']['fingerprint'])

    def test_invalid_audience_and_collision(self):
        for overrides in [dict(targets=['radio']), dict(targets=['dock','dock']),
                          dict(owners=['radio','dock']), dict(targets=['unknown']),
                          dict(variants=[dict(id='m', signal=1, audience=['pier'])])]:
            doc = yaml.safe_load(SOURCE)
            doc['blueprint']['actions']['tell'].update(overrides)
            with self.assertRaisesRegex(ValueError, 'targets'):
                expand(doc)
        doc = yaml.safe_load(SOURCE)
        doc['actions'][0]['id'] = 'tell_pier_go'
        with self.assertRaisesRegex(ValueError, 'collision'):
            expand(doc)

    def test_sandbox_and_budget(self):
        for raw in (SOURCE+'\nhooks: unsafe\n', SOURCE+'\nengine: unsafe\n'):
            with self.assertRaisesRegex(ValueError,'YAML'):
                trial(raw=raw)
        with self.assertRaisesRegex(ValueError,'illegal'):
            trial([0, 0, ['warn']*4])
        with self.assertRaises(ValueError):
            trial(controls={'unknown':1})

    def test_recompute_from_new_settings(self):
        a = trial(controls={'reach':0})
        self.assertTrue(all(not p['events'] for f in a['frames'] for p in f['private']))
        self.assertEqual(a, trial(controls={'reach':0}))
        self.assertNotEqual(a['bundle']['fingerprint'], trial()['bundle']['fingerprint'])

    def test_play_yields_only_one_private_seat_then_matches_replay(self):
        def play(*moves):
            return asyncio.run(run(SOURCE,'dispatch',14,{},[],list(moves),seat=1))
        before = play()
        self.assertEqual(set(before), {'decision','rounds'})
        self.assertEqual(before['decision']['info']['actor'], 1)
        self.assertEqual(before['decision']['info']['events'], [])
        move = [0,1,['idle']]
        second = play(move)
        self.assertEqual(second['decision']['info']['observations'], ((0,0,0),))
        self.assertNotIn('state',second['decision']['info'])
        moves = [move,[1,1,['hold']],[2,1,['idle']]]
        self.assertEqual(play(*moves), trial(*moves))
        for invalid in ([[0,0,['warn']]], [[1,1,['hold']]]):
            with self.assertRaises(ValueError):
                play(*invalid)

    def test_public_strategy_by_information_set(self):
        from lab.watch import strategy
        clear, fog = strategy()
        self.assertAlmostEqual(clear['clear'], .7)
        self.assertAlmostEqual(clear['scores']['release'], 10*.7 - 12*.3)
        self.assertAlmostEqual(fog['scores']['cancel'], 10*.7 - 4*.3)
        self.assertAlmostEqual(clear['after']['1']['clear'], .7*.05/(.7*.05 + .3*.95))
        for row in (clear,fog):
            self.assertAlmostEqual(sum(x['prob'] for x in row['after'].values()), 1)
            self.assertAlmostEqual(row['after']['⊥']['clear'],row['clear'])
            self.assertGreater(row['query']-1,max(row['scores'].values()))
            self.assertLess(row['query']-6,max(row['scores'].values()))
        self.assertAlmostEqual(clear['query'], 8.602)
        self.assertAlmostEqual(fog['query'], 8.698)

    def test_challenge_uses_real_orders_and_reproducible_branches(self):
        from lab.watch import deck, RAW
        sample=asyncio.run(deck(run, count=1))['cases'][0]
        self.assertEqual(len(set(sample['hashes'].values())),4)
        match=asyncio.run(run(RAW,'watch',0,{},[],[[1,1,['query']],[3,1,['release']]]))
        self.assertEqual(match['bundle']['fingerprint'],sample['hashes']['query-release'])
        self.assertEqual(match['frames'][1]['menus'][1]['info']['events'][0]['symbol'],sample['first'])
        self.assertEqual(match['frames'][3]['menus'][1]['info']['events'][-1]['symbol'],sample['reply'])
        self.assertNotIn('reading',match['frames'][1]['menus'][1]['info']['visible'])
        with self.assertRaisesRegex(ValueError,'illegal'):
            asyncio.run(run(RAW,'watch',0,{},[],[[1,1,['release']],[3,1,['cancel']]]))

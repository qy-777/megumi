"""Life theater projections and repeatable interventions on the production engine."""
import asyncio
import unittest

from lab.experiment import prepare, play, run
from lab.social import MODES, TIMES, paths, stories, source


class SocialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stories = {item['id']:item for item in stories()}

    def trial(self, name, *actions, mode='normal', seat=None):
        story = self.stories[name]
        return asyncio.run(run(source(story), name, story['seeds'][0], MODES[mode], [],
                               [[t,0,[a]] for t,a in zip(TIMES,actions)], seat))

    def test_dorm_private_prefix_and_same_seed_single_change(self):
        story = self.stories['dorm']
        tree = asyncio.run(paths(story,4,{},prepare,play))
        self.assertEqual(tree['direct/soft']['events'], [[2,1,1],[4,1,'⊥']])
        self.assertEqual(set(tree['direct/soft']), {'energy','events','legal'})
        self.assertEqual(tree['direct/frank']['energy'],0)
        self.assertEqual(tree['direct/frank']['legal'],['no','idle'])
        self.assertNotIn('direct/frank/yes',tree)
        for key,reply in [('direct',1),('ask',0)]:
            end = tree[key+'/soft/yes']
            self.assertEqual((end['offer'],end['reply']), (1,reply))
            self.assertEqual(end['hash'],self.trial('dorm',key,'soft','yes')['bundle']['fingerprint'])
        self.assertIn([4,1,0,'p4_0',0,1,1,1],tree['ask/soft/yes']['messages'])

    def test_conditions_change_channels_and_preserve_private_edges(self):
        clear = self.trial('dorm','ask','soft','yes',mode='clear')
        haze = self.trial('dorm','ask','soft','yes',mode='haze')
        def observed(result):
            return [e for frame in result['frames'] for e in frame['last']['observed']]
        self.assertTrue(any(e['observed']=='⊥' for e in observed(clear)))
        self.assertFalse(any(e['classification']=='distorted' for e in observed(clear)))
        self.assertTrue(any(e['classification']=='distorted' for e in observed(haze)))

    def test_date_independent_final_answers(self):
        left,right = [self.trial('date','direct','soft',k)['frames'] for k in ['yes','no']]
        self.assertEqual(left[:-1], right[:-1])
        self.assertEqual(left[-1]['state']['reply'],right[-1]['state']['reply'])
        self.assertNotEqual(left[-1]['state']['offer'],right[-1]['state']['offer'])
        for frames in (left,right):
            audit = frames[-1]['last']['observed']
            self.assertEqual({e['actor'] for e in audit}, {0,1})
            self.assertEqual({e['observed'] for e in audit}, {'∅'})
            for info in frames[-1]['private']:
                self.assertFalse(any(e['turn']==5 for e in info['events']))

    def test_last_train_needs_a_received_reply(self):
        for first,available in [('ask',False),('post',True)]:
            d = self.trial('last',first,seat=0)['decision']
            self.assertEqual('frank' in d['legal'],available)

    def test_work_public_evidence_delayed(self):
        for action,value in [('open',1),('soft',0)]:
            trail = self.trial('work','ask',action,'yes')['frames']
            self.assertEqual(trail[3]['state']['proof'],0)
            self.assertEqual(trail[-1]['state']['proof'],value)

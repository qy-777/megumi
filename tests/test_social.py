"""Life theater projections and repeatable interventions on the production engine."""
import asyncio
import unittest

from lab.experiment import prepare, play, run
from lab.social import TIMES, paths, stories, source, settings
from lab.booking import booking_view, payload
from lab.try_booking import attempt


class SocialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stories = {item['id']:item for item in stories()}

    def trial(self, name, *actions, mode='normal', seat=None):
        story = self.stories[name]
        return asyncio.run(run(source(story), name, story['seeds'][0], settings(story,mode), [],
                               [[t,0,[a]] for t,a in zip(TIMES,actions)], seat))

    def test_dorm_private_prefix_and_same_seed_single_change(self):
        story = self.stories['dorm']
        tree = asyncio.run(paths(story,4,{},prepare,play))
        self.assertEqual(tree['direct/soft']['events'], [[1,3,2],[2,1,1],[4,1,1]])
        self.assertEqual(set(tree['direct/soft']), {'energy','events','legal'})
        self.assertEqual(tree['direct/frank']['energy'],1)
        self.assertEqual(tree['direct/frank']['legal'],['yes','no','idle','later','decline'])
        for key,reply in [('direct',1),('ask',0)]:
            end = tree[key+'/soft/later']
            self.assertEqual((end['offer'],end['reply']), (1,reply))
            self.assertEqual(end['hash'],self.trial('dorm',key,'soft','later')['bundle']['fingerprint'])
        self.assertIn([0,0,1,'ask',2,2,2,'⊥'],tree['ask/soft/yes']['messages'])
        for k,row in tree.items():
            if 'desk' not in row:
                self.assertTrue(all(v!='⊥' for t,i,v in row['events']))
            elif k.endswith('/later'):
                other=tree[k.replace('/later','/decline')]
                self.assertEqual(row['desk'],other['desk'])
                self.assertNotEqual(row['offer'],other['offer'])
                self.assertEqual(row['reply'],other['reply'])

    def test_payment_is_live_legal_action_before_settlement(self):
        story=self.stories['dorm']
        prompts=[]
        async def model(body):
            prompts.append(body)
            return 'in', 20
        a,b,c=[asyncio.run(attempt(story,condition,model)) for condition in ['trace','unseen','explicit']]
        self.assertEqual((a['paid'],a['arrived']),(4,4))
        self.assertEqual(prompts[0]['messages'][1]['content'].splitlines()[2:],
                         prompts[1]['messages'][1]['content'].splitlines()[1:])
        self.assertNotIn('你们还有个群',str(prompts))
        self.assertNotIn('offer',str(prompts))
        self.assertNotIn('阳台',str(prompts[1]))
        self.assertIn('十二点十分',str(prompts[2]))
        async def invalid(body):
            return 'idle',0
        with self.assertRaisesRegex(ValueError,'No valid decision'):
            asyncio.run(attempt(story,'trace',invalid))

    def test_opposite_private_intents_identical_model_inputs(self):
        story=self.stories['dorm']
        def project(act):
            info=self.trial('dorm','ask','soft',act)['frames'][5]['private'][1]
            return payload(story,booking_view(story,info))
        self.assertEqual(project('later'),project('decline'))
        self.assertNotEqual(project('later'),project('yes'))

    def test_empty_budget_still_limits_non_booking_story(self):
        decision=self.trial('date','direct','frank',seat=0)['decision']
        self.assertEqual(decision['legal'],['no','idle'])
        self.assertNotIn(('yes',),decision['plans'])

    def test_conditions_change_channels_and_preserve_private_edges(self):
        clear = self.trial('dorm','direct','frank','yes',mode='clear')
        haze = self.trial('dorm','direct','frank','yes',mode='haze')
        def observed(result):
            return [e for frame in result['frames'] for e in frame['last']['observed']]
        self.assertTrue(any(e['observed']=='⊥' for e in observed(clear)))
        self.assertFalse(any(e['classification']=='distorted' for e in observed(clear)))
        self.assertTrue(any(e['classification']=='distorted' for e in observed(haze)))
        for row in observed(haze):
            if row['classification']=='distorted':
                self.assertIn(row['actor'],(2,3))
                self.assertEqual(row['receiver'],1)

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

    def test_active_roommates_observe_only_their_inbox(self):
        def inbox(changes, until):
            return asyncio.run(run(source(self.stories['dorm']),'dorm',4,{},[],changes,until=until))
        start=[[0,0,['ask']]]
        stage=inbox(start,1)
        self.assertEqual(set(stage),{'step','views'})
        self.assertIsNone(stage['views'][0])
        for i,events in enumerate([[[0,0,'⊥']],[[0,0,2]],[]],1):
            self.assertEqual(set(stage['views'][i]),{'legal','events'})
            self.assertEqual(stage['views'][i]['events'],events)
        decisions=[[1,3,['o1_2']],[1,2,['f1_1']],[1,1,['mind1']]]
        self.assertEqual(inbox(start+decisions,2),inbox(start+decisions[::-1],2))
        with self.assertRaisesRegex(ValueError,'无效干预'):
            inbox(start+decisions+decisions,2)
        with self.assertRaisesRegex(ValueError,'预填'):
            inbox(start+decisions,1)
        with self.assertRaisesRegex(ValueError,'illegal'):
            inbox(start+[[1,2,['out']]],2)

    def test_mixed_seats_locked_actions_and_local_randomness(self):
        raw=source(self.stories['dorm'])
        def trial(seed,changes,controls=None):
            return asyncio.run(run(raw,'dorm',seed,controls or {},[],changes))
        moves=[[0,0,['ask']],[3,0,['soft']],[5,0,['yes']]]
        self.assertEqual({trial(seed,moves)['frames'][-1]['state']['reply']
                          for seed in self.stories['dorm']['seeds']},{0,1})
        chosen=moves+[[1,2,['f1_1']],[1,3,['o1_0']],[1,1,['mind0']],[6,1,['out']]]
        result=trial(4,chosen)
        locked=[[t,i,p] for t,f in enumerate(result['frames'])
                for i,p in f['last']['actions'].items() if p]
        self.assertEqual(trial(4,locked)['bundle']['fingerprint'],result['bundle']['fingerprint'])
        clear=trial(4,locked,settings(self.stories['dorm'],'clear'))
        for a,b in zip(result['frames'],clear['frames']):
            self.assertEqual(a['last']['actions'],b['last']['actions'])
            self.assertFalse(any(e['classification']=='distorted' for e in b['last']['observed']))

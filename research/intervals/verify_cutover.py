import json
import unittest
from unittest.mock import patch

import cost
import cursor
import cutover
import hybrid
import rooms


class CutoverTests(unittest.TestCase):
    def setUp(self):
        self.training = json.loads((cost.HERE/'training.json').read_text())
        self.validation = json.loads((cost.HERE/'holdout.json').read_text())

    def test_candidates_follow_observations(self):
        rows = [(1,3),(-1,-1),(0,7),(0,2),(0,7)]
        self.assertEqual(cutover.candidates(rows),['dictionary','prefix2','prefix7'])
        self.assertEqual(cutover.candidates(rows[:2]),['dictionary'])
        for width in (0,128,False):
            with self.assertRaises(ValueError):
                hybrid.prefix_client(width)

    def test_training_does_not_consult_holdout(self):
        real = cutover.sample
        def training_only(seed):
            self.assertEqual(seed,cutover.TRAIN)
            return real(seed)
        with patch('cutover.sample',side_effect=training_only), patch('subprocess.run',side_effect=AssertionError):
            files = cutover.frozen(self.training)
        self.assertEqual(rooms.stamp(files),self.validation['clients'][self.training['choice']])
        self.assertEqual(self.validation['trainingDigest'],self.training['digest'])

    def test_distinct_batches_and_frozen_choice(self):
        self.assertEqual(self.training['choice'],self.validation['choice'])
        training = self.training['training']
        self.assertEqual(self.training['choice'],cutover.winner(training['ns']))
        splits = [training,self.validation['holdout'],self.validation['shift']]
        self.assertEqual(len({s['positionsHash'] for s in splits}),3)
        for split in splits:
            self.assertEqual(split['positionsHash'],rooms.stamp(cutover.sample(split['seed'])))
            self.assertEqual(sum(split['counts'].values()),cutover.COUNT)
            self.assertGreater(split['counts']['otherRow'],0)
            self.assertGreater(split['counts']['unique'],0)
        self.assertNotIn('firstRow',self.validation['shift']['counts'])
        for name,digest in self.validation['clients'].items():
            self.assertEqual(digest,rooms.stamp(cutover.client(name)))

    def test_stale_or_reselected_source(self):
        self.training['choice'] = 'prefix1'
        with self.assertRaisesRegex(ValueError,'Changed training'):
            cutover.frozen(self.training)
        del self.training['digest']
        self.training['digest'] = rooms.stamp(self.training)
        with self.assertRaisesRegex(ValueError,'Changed training'):
            cutover.frozen(self.training)

    def test_compiled_choice_at_cutover(self):
        files = cutover.frozen(self.training)
        cases = list(hybrid.cases())
        for j in (8,9,10,127):
            values = list(map(str,range(128)))
            values[j] = values[0]
            values[2] = values[1]
            cases.append(('\t'.join(values),f'0,{j}'))
        self.assertIsNone(cursor.compare(files,cases))

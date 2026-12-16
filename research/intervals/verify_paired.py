import unittest

import guarded
import paired
import rooms


def observations():
    return [[dict.fromkeys(paired.LABELS,100) for _ in range(15)] for _ in range(3)]


def winner(runs):
    return paired.assess(runs)['comparisons']['prefix vs dictionary']['winner']


class PairedTests(unittest.TestCase):
    def test_thresholds_in_every_run_and_both_directions(self):
        for candidate in ('prefix','dictionary'):
            runs = observations()
            for run in runs:
                for row in run[:11]:
                    row[candidate] = 97
            self.assertEqual(winner(runs),candidate)
            runs[-1][10][candidate] = 97.01
            self.assertEqual(winner(runs),'inconclusive')

    def test_alternating_noise_vetoes_even_a_consistent_winner(self):
        runs = observations()
        for run in runs:
            for row in run:
                row['prefix'] = 50
        for i,row in enumerate(runs[0][:8]):
            row['replica' if i%2 else 'pooled'] = 97
        self.assertEqual(paired.assess(runs)['control']['winner'],'inconclusive')
        self.assertTrue(paired.assess(runs)['veto'])
        self.assertEqual(winner(runs),'inconclusive')

    def test_single_outlier_and_ties(self):
        runs = observations()
        runs[1][0]['pooled'] = 5000
        self.assertFalse(paired.assess(runs)['veto'])
        self.assertEqual(winner(runs),'inconclusive')

    def test_incomplete_or_invalid_pairs(self):
        for bad in [0,-1,float('nan'),float('inf'),True]:
            runs = observations()
            runs[1][0]['prefix'] = bad
            with self.assertRaises(ValueError):
                paired.assess(runs)
        runs = observations()
        runs[0].pop()
        with self.assertRaises(ValueError):
            paired.assess(runs)
        with self.assertRaises(ValueError):
            paired.assess([])

    def test_saved_decisions_replay_and_reject_relabelled_winner(self):
        report = guarded.read('paired.json')
        results = paired.checked_results(report)
        self.assertEqual(len(results),6)
        trial = report['streams']['rare-low']
        trial['comparisons']['prefix vs dictionary']['winner'] = 'invented'
        del report['digest']
        report['digest'] = rooms.stamp(report)
        with self.assertRaisesRegex(ValueError,'decision'):
            paired.checked_results(report)

    def test_separate_positive_evidence(self):
        report = guarded.read('positive.json')
        self.assertEqual(set(paired.checked_results(report,positive=True)),{'early'})
        with self.assertRaisesRegex(ValueError,'workloads'):
            paired.checked_results(report)
        _,_,rows,trace = next(paired.workloads({},True))
        self.assertEqual(len(rows),32*len(trace))
        for i in range(0,len(rows),32):
            self.assertEqual(sum(a==0 and b<=9 for a,b in rows[i:i+32]),30)

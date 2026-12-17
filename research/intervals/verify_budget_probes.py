import unittest
from unittest.mock import patch

import budget_probes as budget
import guarded
import rooms


class BudgetTests(unittest.TestCase):
    def test_preserve_different_wrong_answers(self):
        # Probe two rejects all three clients but merges two previously distinct ones.
        choice = budget.optimise(['a','b'],1,dict(one=['x','z'],two=['y','z'],three=['ok','z']),['ok','ok'])
        self.assertEqual(choice['indices'],[0])
        self.assertEqual(choice['feasible'],1)

    def test_exchanges_only_when_evidence_improves(self):
        choice = budget.optimise(['long','a','b'],2,dict(one=['x','x','ok'],two=['ok','ok','z']),['ok']*3)
        self.assertEqual(choice['indices'],[1,2])
        tie = budget.optimise(['long','b'],1,dict(one=['x','x']),['ok']*2)
        self.assertEqual(tie['indices'],[0])

    @patch('subprocess.run',side_effect=AssertionError('Expected offline optimisation'))
    def test_replay_keeps_every_prior_distinction(self,_):
        record = guarded.read('budget-replay.json')
        plan = budget.freeze()
        self.assertEqual(plan,guarded.read('budget-plan.json'))
        self.assertEqual(plan['examined'],969)
        indices = plan['indices']
        self.assertEqual(len(set(indices)),16)
        rows = [record['oracle'],*record['outputs'].values()]
        for i,a in enumerate(rows):
            for b in rows[:i]:
                if a[:16]!=b[:16]:
                    self.assertTrue(any(a[k]!=b[k] for k in indices))

    def test_incomplete_measurements_rejected(self):
        clients,suite,_,meta = budget.training()
        record = guarded.read('budget-replay.json')
        record['outputs']['cursor'].pop()
        del record['digest']
        record['digest'] = rooms.stamp(record)
        with self.assertRaisesRegex(ValueError,'Incomplete'):
            budget.validate(record,clients,suite,meta)

    def test_challenge_separates_replacement_from_extension(self):
        result = budget.summary()
        self.assertEqual(result['previous']['replaced']['missed'],[])
        self.assertEqual(result['challenge']['extended']['missed'],[])
        self.assertEqual(result['challenge']['replaced']['missed'],['foldTwo','lastAfterMatch'])
        self.assertEqual(result['challenge']['original']['missed'],['multiple','trimSpaces'])
        self.assertEqual(len(result['hindsight']['oracleOnly']),14)
        self.assertEqual(len(result['hindsight']['allPairs']),17)

    def test_minimum_depends_on_goal(self):
        rows = [['ok','ok'],['wrong','a'],['wrong','b']]
        self.assertEqual(budget.minimum(rows),[1])
        rows = [['ok','ok'],['wrong','ok'],['wrong','b']]
        self.assertEqual(budget.minimum(rows,oracle_only=True),[0])
        self.assertEqual(budget.minimum(rows),[0,1])
        self.assertEqual(budget.minimum([['ok'],['ok']]),[])

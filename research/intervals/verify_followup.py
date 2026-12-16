"""Check question selection offline and replay both possible answers in xUnit."""
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from followup import choose, fact
from test_recipe import HERE, run_probe


class FollowupTests(unittest.TestCase):
    def setUp(self):
        self.evidence = json.loads((HERE/'recipe.json').read_text())
        self.catalogue = json.loads((HERE/'extended.json').read_text())

    def test_offline_split(self):
        with patch('subprocess.run', side_effect=AssertionError('external process during lookup')):
            q = choose(self.evidence,self.catalogue)
            self.assertEqual(q['status'],'ask')
            self.assertEqual(q['inputs']['by'],-1)
            self.assertEqual(q['allowed'],['strict','noSeparation'])
            self.assertEqual(q['collision'],['otherAxis'])
            self.catalogue['questions'].reverse()
            self.assertEqual(choose(self.evidence,self.catalogue),q)
            for answer, status, key in [(False,'equivalent','allowed'),(True,'single','collision')]:
                result = choose(self.evidence,self.catalogue,[(q['inputs'],answer)])
                self.assertEqual(result,dict(status=status,matches=q[key]))

    def test_missing_split_is_not_proof(self):
        self.catalogue['questions'].pop()
        self.assertEqual(choose(self.evidence,self.catalogue)['status'],'unresolved')

    def test_mismatched_evidence(self):
        for key in ('fingerprints','questions'):
            edited = deepcopy(self.catalogue)
            if key == 'fingerprints':
                edited[key]['otherAxis'] = 'changed'
            else:
                del edited[key][0]['answers']['strict']
            with self.assertRaises(ValueError):
                choose(self.evidence,edited)

    def test_answer_required(self):
        with self.assertRaises(ValueError):
            fact(self.catalogue['questions'][0]['inputs'],None)

    def test_generated_facts(self):
        q = choose(self.evidence,self.catalogue)
        facts = fact(q['inputs'],False)+'\n'+fact(q['inputs'],True)
        names = ','.join(json.dumps(n) for n in q['matches'])
        wrapper = """
    [Fact]
    public void CheckFollowup()
    {
        var results = new Dictionary<string, bool[]>();
        foreach (var mode in new string[] { NAMES })
        {
            BoxGeometry.Reset(mode);
            var allow = Record.Exception(PlacementReportsFalse);
            var collide = Record.Exception(PlacementReportsTrue);
            if (allow != null) Assert.IsType<Xunit.Sdk.FalseException>(allow);
            if (collide != null) Assert.IsType<Xunit.Sdk.TrueException>(collide);
            results[mode] = [allow == null, collide == null];
        }
        File.WriteAllText(Environment.GetEnvironmentVariable("PLANE_OUTPUT")!,
            System.Text.Json.JsonSerializer.Serialize(results));
    }
"""
        results = run_probe('CheckFollowup',facts+wrapper.replace('NAMES',names))
        self.assertEqual(results, {n:[n in q['allowed'],n in q['collision']] for n in q['matches']})


if __name__ == '__main__':
    unittest.main()

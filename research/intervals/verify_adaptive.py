import json
import unittest

import adaptive
import cost
import cursor
import hybrid
import rooms


def read(name):
    return json.loads((cost.HERE/(name+'.json')).read_text())


class AdaptiveTests(unittest.TestCase):
    def setUp(self):
        self.training = read('training')
        self.prior = read('holdout')
        self.record = read('adaptive')

    def test_policy_has_no_lookahead(self):
        config = self.record['config']
        hit,miss = (0,9),(1,2)
        for continuation in (hit,miss):
            rows = [miss]*32+[continuation]*32+[miss]
            actual = list(adaptive.decisions(rows,config))
            self.assertEqual(actual,[True,False,continuation == hit])

    def test_thresholds_and_deadband_in_compiled_policy(self):
        files = adaptive.checked_client(self.training,self.prior,self.record)
        files['Program.cs'] = """
var policy = new Adaptive();
string[][] samples = { new[] { "a", "a" }, new[] { "a", "b", "b" } };
foreach (int hits in new[] { 5, 4, 7, 8 })
{
    bool before = policy.UsePrefix;
    for (int i = 0; i < 32; i++)
    {
        if (before != policy.UsePrefix) throw new Exception("Changed inside batch");
        policy.Find(samples[i < hits ? 0 : 1]);
    }
    Console.WriteLine(policy.UsePrefix ? "prefix" : "dictionary");
}
"""
        expected = ['prefix','dictionary','dictionary','prefix']
        self.assertIsNone(cursor.compare(files,[('',answer) for answer in expected]))

    def test_stream_replay(self):
        for (seed,phases,rows),saved in zip(adaptive.streams(),self.record['streams']):
            self.assertEqual(seed,saved['seed'])
            self.assertEqual(rooms.stamp(rows),saved['positionsHash'])
            self.assertEqual(sum(n for n,_ in phases),len(rows))
            choices = list(adaptive.decisions(rows+[(-1,-1)],self.record['config']))
            switches = [32*i for i in range(1,len(choices)) if choices[i] != choices[i-1]]
            self.assertEqual(switches,saved['switches'])
        slow,rapid = self.record['streams']
        self.assertEqual(slow['switches'],[544,1536])
        self.assertEqual(rapid['switches'],list(range(64,1025,32)))

    def test_fallback_and_order(self):
        files = adaptive.checked_client(self.training,self.prior,self.record)
        cases = [('A\tB','unique')]*32 + [('A\tB\tB\tA','0,3')]*32 + list(hybrid.cases())
        self.assertIsNone(cursor.compare(files,cases))

    def test_stale_evidence(self):
        self.prior['holdout']['ns']['dictionary'] += 1
        with self.assertRaisesRegex(ValueError,'Stale adaptive'):
            adaptive.checked_client(self.training,self.prior,self.record)

    def test_no_switch_without_crossover(self):
        self.prior['shift']['ns']['dictionary'] = 10000
        with self.assertRaisesRegex(ValueError,'bracket'):
            adaptive.calibrate(self.training,self.prior)

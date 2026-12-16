import unittest

import cursor
import guarded
import rooms


class GuardedTests(unittest.TestCase):
    def setUp(self):
        self.report = guarded.read('guarded.json')
        self.config = guarded.read('adaptive.json')['config']

    def test_compiled_pause_neutral_and_recovery(self):
        files = guarded.checked_client(self.report)
        files['Program.cs'] = """
var guard = new Guarded();
string[][] rows = { new[] { "a", "a" }, new[] { "a", "b", "b" } };
foreach (int hits in new[] { 32, 0, 32, 0, 6, 0, 0, 0, 32 })
{
    var before = guard.UsePrefix;
    for (int i = 0; i < 32; i++)
    {
        if (before != guard.UsePrefix) throw new Exception("Changed inside block");
        guard.Find(rows[i < hits ? 0 : 1]);
    }
    Console.WriteLine((guard.Forecast ? "P" : "D") + (guard.Paused ? "!" : ".") +
                      (guard.UsePrefix ? "P" : "D"));
}
"""
        expected = ['P.P','D.D','P.P','D!P','D!P','D!P','D!P','D.D','P.P']
        self.assertIsNone(cursor.compare(files,[('',answer) for answer in expected]))

    def test_partial_block_cannot_change_score_or_its_own_decision(self):
        prefix = ([(0,9)]*32+[(1,2)]*32)*2
        for row in [(0,1),(1,2)]:
            partial = guarded.replay(prefix+[row]*31,self.config)
            self.assertEqual(partial['scored'],4)
            self.assertEqual(partial['trace'][-1],'D!P')
            self.assertEqual(partial['trace'],guarded.replay(prefix+[row]*32,self.config)['trace'])

    def test_replayed_workloads(self):
        streams = {label:guarded.replay(rows,self.config) for label,_,rows in guarded.streams()}
        self.assertEqual(streams['sustained']['pausedBlocks'],0)
        for name in ('alternating','offset','recovery'):
            self.assertLess(streams[name]['switches'],streams[name]['unguardedSwitches'])
        self.assertEqual(streams['recovery']['trace'][16:20],['D!P']*3+['D.D'])

    def test_recomputed_digest_does_not_hide_wrong_decisions(self):
        self.report['streams']['alternating']['trace'][4] = 'D.D'
        del self.report['digest']
        self.report['digest'] = rooms.stamp(self.report)
        with self.assertRaisesRegex(ValueError,'decision trace'):
            guarded.checked_client(self.report)

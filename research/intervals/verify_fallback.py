import unittest

import cursor
import fallback
import guarded
import rooms


class FallbackTests(unittest.TestCase):
    def setUp(self):
        self.report = guarded.read('fallback.json')

    def test_compiled_cutover_and_rolloff_while_paused(self):
        files = fallback.checked_client(self.report)
        files['Program.cs'] = """
var guard = new PooledGuard();
string[][] rows = { new[] { "a", "a" }, new[] { "a", "b", "b" } };
foreach (int hits in new[] { 8, 0, 12, 0, 13, 0, 8, 0 })
{
    bool before = guard.UsePrefix;
    for (int i = 0; i < 32; i++)
    {
        if (before != guard.UsePrefix) throw new Exception("Changed inside block");
        guard.Find(rows[i < hits ? 0 : 1]);
    }
    Console.WriteLine((guard.Paused ? "!" : ".") + (guard.UsePrefix ? "P" : "D"));
}
"""
        expected = ['.P','.D','.P','!D','!P','!P','!D','!D']
        self.assertIsNone(cursor.compare(files,[('',answer) for answer in expected]))

    def test_same_decision_up_to_first_new_completed_block(self):
        rows = {name:data for name,_,data in fallback.streams()}
        for stem in ('rare','frequent','changing'):
            low,high = (stem+'-'+end for end in ('low','high'))
            self.assertEqual(rows[low][:48*32],rows[high][:48*32])
            left,right = (self.report['streams'][k]['trace'] for k in (low,high))
            self.assertEqual(left[:49],right[:49])
            self.assertEqual((left[49][-1],right[49][-1]),('D','P'))

    def test_fallback_switches_without_resuming_forecast(self):
        trace = self.report['streams']['changing-low']['trace']
        self.assertEqual(trace[24][1:],'!PDD')
        self.assertEqual(trace[25][1:],'!PDP')
        for entry in trace:
            if entry[1]=='.':
                self.assertEqual(entry[2:],entry[0]*3)

    def test_replay_rejects_changed_decisions_or_medians(self):
        for key in ('trace','ns'):
            report = guarded.read('fallback.json')
            trial = report['streams']['changing-low']
            if key=='trace':
                trial[key][24] = 'D!PDP'
            else:
                trial[key]['pooled'] += 1
            del report['digest']
            report['digest'] = rooms.stamp(report)
            with self.assertRaisesRegex(ValueError,'fallback decisions or measurements'):
                fallback.checked_client(report)

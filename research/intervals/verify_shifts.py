import unittest
from unittest.mock import patch

import shifts
from turnaround import analyse


class ShiftTests(unittest.TestCase):
    def test_search_replay(self):
        for gap in (0,1,2,37,2014,2015,2016):
            result = shifts.derive(gap)
            amount = min(gap,2015)
            self.assertEqual(result['outwardSlots'],[0,amount,0,amount])
            self.assertEqual(len(result['rejected']),2 if gap else 0)
            for row in result['rejected']:
                s,e,t,u = row['endpoints']
                p,q,r,v = row['outwardSlots']
                actual = max(s-p,t-r) < min(e+q,u+v)
                self.assertNotEqual(actual,row['clash'])
                self.assertEqual(row['clash'],max(t-e,s-u) < gap)

    def test_bound_is_observable_in_compiled_decision(self):
        result, files = analyse(2016,derive=True)
        self.assertEqual(result['search']['outwardSlots'],[0,2015,0,2015])
        self.assertIn('e + 2015',files['Turnaround.cs'])
        self.assertEqual(result['checks']['ExtendBeforeRanking'],'proved')

    def test_bad_renderer_cannot_emit(self):
        with patch('shifts.render',return_value=shifts.render([0,2,0,0])):
            with self.assertRaises(ValueError) as failure:
                analyse(2,derive=True)
        checks = {c['method']:c['status'] for c in failure.exception.args[0]['checks']}
        self.assertEqual(checks['ExtendBeforeRanking'],'refuted')

    def test_inconsistent_examples(self):
        pair = (0,1,2,3)
        self.assertIsNone(shifts.fit([(pair,True),(pair,False)]))

    def test_unknown_stops_search(self):
        with patch('shifts.subprocess.run') as run:
            run.return_value.stdout = 'unknown'
            with self.assertRaisesRegex(ValueError,'unknown'):
                shifts.derive(2)

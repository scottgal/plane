import json
import unittest
from unittest.mock import patch

from copy_site import predict_progress
from observations import BOUNDS, SOURCE, experiment, index, lookup, observation, readers, select


class ObservationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = json.loads((SOURCE/'observations-il.json').read_text())
        cls.methods = cls.fixture['methods']
        cls.rows = readers()
        cls.catalog = index(cls.rows)

    def test_guard_and_compiled_decisions(self):
        for history,output in self.fixture['outputs'].items():
            counts = list(map(int,history.split(',')))
            expected = [counts[0] == 8,len(counts) >= 2 and counts[1] == 8,counts[-1] == 8,
                        counts[min(1,len(counts)-1)] == 8]
            self.assertEqual(output,' '.join(map(str,expected)))
        self.assertEqual(self.fixture['outputs']['8'],'True False True True')
        self.assertEqual(self.fixture['outputs']['1,8,3,8'],'False True True True')
        ops = self.methods['Second']
        for altered in [ops[8:],ops[:4]+['ldc.i4.1']+ops[5:],ops[:5]+['bge.s #9']+ops[6:]]:
            self.assertIsNone(observation(dict(self.methods,Second=altered),'Second'))
        self.assertEqual(observation(dict(self.methods,First=ops),'First'),'second')

    def test_missing_policy(self):
        strict = select(self.catalog,self.methods,'withhold')
        fallback = select(self.catalog,self.methods,'useFirst')
        self.assertEqual(list(strict),['Second'])
        self.assertEqual(list(fallback),['SecondOrFirst'])
        self.assertEqual(strict['Second']['matches'],fallback['SecondOrFirst']['matches'])
        self.assertEqual(select(self.catalog,self.methods,'unknown'),{})
        for methods in (dict(self.methods,First=self.methods['Last']),
                        dict(self.methods,SecondOrFirst=self.methods['SecondOrFirst'][9:])):
            self.assertEqual(select(self.catalog,methods,'useFirst'),{})

    def test_different_positions_incomparable(self):
        with patch('induction.solve',side_effect=AssertionError('Lookup called solver')):
            result = experiment(self.catalog,self.methods)
            self.assertEqual(result,json.loads((SOURCE/'observations-results.json').read_text()))
            q = result['queries']
            first,second,last,both = [set(q[k]['matches']) for k in ('First','Second','Last','First+Second')]
            self.assertEqual(first-second,{'laterEarly'})
            self.assertEqual(second-first,{'finalise'})
            self.assertEqual(first & second,both)
            self.assertEqual(first | second,last)
            self.assertNotIn('catchUp',last)
            self.assertEqual(lookup(self.catalog,self.methods,['Last','Unknown'])['status'],'unknown')
        failure = self.catalog['laterEarly']['second']
        replay, = [r for r in self.rows['laterEarly']['replays'] if r['plan'] == failure['plan']]
        key = ','.join(str(s['counter']) for s in replay['steps'])
        self.assertLess(sum(s['length'] for s in replay['steps'][:2]),8)
        self.assertEqual(self.fixture['outputs'][key].split()[1],'True')

    def test_all_partitions_with_a_fixed_prefix(self):
        for name,row in self.rows.items():
            if name not in self.catalog:
                continue
            valid = {'first','second','last'}
            for cuts in range(128):
                ends = [0]+[i+1 for i in range(7) if cuts & (1 << i)]+[8]
                chunks = [b-a for a,b in zip(ends,ends[1:])]
                # Include the 4094-byte first read that distinguishes finalise.
                plan = ([4092+chunks[0]]+chunks[1:] if chunks[0] <= 4 else [4092]+chunks)
                trace = predict_progress(row['copySite'],BOUNDS,plan,4100)
                self.assertTrue(trace['release'])
                for label,step in zip(('first','second'),trace['steps']):
                    if (step['counter'] == 8) != (step['total'] == 8):
                        valid.discard(label)
            self.assertEqual(set(self.catalog[name]['supported']),valid,name)

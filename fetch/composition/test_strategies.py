import json
import unittest

from strategies import SOURCE, attempt, experiment, learn


class StrategyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def load(name):
            return json.loads((SOURCE/name).read_text())
        cls.report = load('parents-observed.json')
        cls.pending = load('pending-observed.json')
        cls.records = load('strategies.json')
        cls.results = experiment(cls.report,cls.records,cls.pending)

    def test_saved_strategies_and_fresh_target(self):
        self.assertEqual(learn(self.report),self.records)
        self.assertEqual(len(self.records),2)
        self.assertNotIn(self.pending['binary'],[r['source'] for r in self.records])
        self.assertEqual(self.results,json.loads((SOURCE/'transfer-observed.json').read_text()))
        self.assertEqual(self.pending['contracts']['firstComplete']['status'],'proved')
        self.assertEqual(self.pending['contracts']['perCopy']['status'],'counterexample')
        split = next(r for r in self.pending['replays'] if r['plan'] == [4094,6])
        self.assertEqual([s['counter'] for s in split['steps']],[1,8])

    def test_transfer_can_help_or_hurt(self):
        cold,warm,poor = [self.results[k] for k in ('cold','retrieved','exactOnly')]
        self.assertEqual(warm['source'],self.report['children']['candidates']['completionOnly']['binary'])
        for proof in (cold,warm,poor):
            self.assertEqual(proof['status'],'proved')
            self.assertEqual(proof['retained'],cold['retained'])
        self.assertLess(warm['analyses'],cold['analyses'])
        self.assertGreater(poor['rounds'],warm['rounds'])
        self.assertGreater(self.results['reverse']['analyses'],self.results['reverseCold']['analyses'])
        self.assertEqual(self.results['reverse']['retained'],['coverage == count'])

    def test_reuse_never_transfers_the_verdict(self):
        for kind in ('early','late'):
            self.assertEqual(self.results[kind]['status'],'counterexample')
            self.assertEqual(self.results[kind]['failure'],kind)
        def run(rows,target):
            return attempt(rows,target,self.report['methods'],'SingleCopy',[4092,4100])
        record = self.records[0]
        for wrong in [dict(record,source=self.pending['binary']),
                      dict(record,scope=dict(record['scope'],bounds=[0,8]))]:
            self.assertEqual(run([wrong],self.pending),self.results['cold'])
        stale = dict(self.pending,copySite=dict(self.pending['copySite'],listingHash='stale'))
        self.assertEqual(run(self.records,stale)['status'],'unknown')
        self.assertEqual(run([dict(record,predicates=['bogus'])],self.pending)['status'],'unknown')

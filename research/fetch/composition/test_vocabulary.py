import json
import unittest
from unittest.mock import patch

from vocabulary import SOURCE, derive, experiment


class VocabularyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((SOURCE/'parents-observed.json').read_text())
        with patch('discover.STATES',{}):
            cls.results = experiment(cls.report)

    def setUp(self):
        self.methods = self.report['methods'].copy()
        row = self.report['children']['candidates']['completionOnly']
        self.site = row['copySite']
        self.sample, = [r for r in row['replays'] if r['plan'] == [4093,7]]

    def check_entries(self,*entries):
        return derive(self.site,self.methods,entries,[4092,4100],self.sample)

    def test_generated_predicates_recover_baseline(self):
        self.assertEqual(self.results,json.loads((SOURCE/'vocabulary-observed.json').read_text()))
        previous = json.loads((SOURCE/'discovery-observed.json').read_text())
        for name,result in self.results.items():
            decision = result['SingleCopy']
            self.assertEqual(decision['guarantees'],previous['readers'][name]['guarantees'])
            self.assertEqual(len(decision['predicates']),3)
            self.assertEqual(result['EitherWay']['predicates'],['coverage == count'])
            self.assertFalse(set(decision['states']) & {'011','101','110'})

    def test_visible_effect_and_helper_rename(self):
        weak = self.check_entries('EitherWay','History')
        self.assertEqual(weak['guarantees'],[])
        self.methods['Inspect'] = self.methods.pop('Decide')
        self.methods['SingleCopy'] = [op.replace('::Decide','::Inspect')
                                      for op in self.methods['SingleCopy']]
        full = self.check_entries('EitherWay','SingleCopy')
        self.assertEqual(full['terms']['length'],'payload ldlen in Inspect')
        self.assertEqual(full['guarantees'],['finalOutput','firstComplete'])

    def test_reversed_operands_and_unsupported_shapes(self):
        ops = self.methods['Decide']
        self.methods['Decide'] = ops[4:8]+ops[:4]+ops[8:]
        self.assertEqual(self.check_entries('SingleCopy'),self.results['completionOnly']['SingleCopy'])
        self.methods['Decide'] = [op.replace('ldc.i4.0','ldc.i4.1') for op in ops]
        for entries in [(),('SingleCopy',),('History','Unsupported')]:
            self.assertEqual(self.check_entries(*entries),dict(status='unknown'))
        self.site = dict(self.site,listingHash='stale')
        self.assertEqual(self.check_entries('History'),dict(status='unknown'))

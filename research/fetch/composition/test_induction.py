import json
import unittest
from unittest.mock import patch

from induction import INT_MAX, SOURCE, ask, experiment, prove_counter


class InductionTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((SOURCE/'contracts-observed.json').read_text())
        self.site = self.report['candidates']['direct']['copySite']

    def test_induction_agrees_with_enumeration_and_replay(self):
        result = experiment(self.report)
        self.assertEqual(result,json.loads((SOURCE/'induction-observed.json').read_text()))
        for name,proof in result['readers'].items():
            row = self.report['candidates'][name]
            self.assertEqual(proof['status'] == 'proved',row['contracts']['perCopy']['status'] == 'proved')
            if name != 'direct':
                self.assertEqual(proof['checks']['step'],'failed')
                mismatch = proof['firstMismatch']
                self.assertNotEqual(mismatch['expected'],mismatch['observed'])
        self.assertEqual(result['generalDirect']['checks'],dict.fromkeys(['base','step','exit'],'proved'))
        self.assertEqual(result['boundary'],dict(lastLegal='sat',beyondLimit='unsat',uncheckedWrap='sat'))

    def test_read_shapes_are_reachable(self):
        for case in ['(<= next start)','(>= offset end)','(and (< offset start) (> next end))',
                     '(and (> offset start) (< next end))','(and (= size 4096) (= next end))']:
            self.assertEqual(ask('representable','allowed',case),'sat')
        self.assertEqual(ask('allowed','(= size 0)'),'unsat')
        self.assertEqual(ask('allowed','(> size 4096)'),'unsat')

    def test_counter_scope_and_missing_evidence(self):
        for bounds in ([0,1],[0,INT_MAX],[INT_MAX-1,INT_MAX]):
            self.assertEqual(prove_counter(self.site,bounds)['status'],'proved')
        for bounds in ([0,0],[-1,8],[0,INT_MAX+1],[False,1]):
            self.assertEqual(prove_counter(self.site,bounds)['status'],'unknown')
        for site in (None,{},dict(self.site,listingHash='stale')):
            self.assertEqual(prove_counter(site)['status'],'unknown')
        for response in ('unsat','unknown'):
            with patch('induction.solve',return_value=response):
                self.assertEqual(prove_counter(self.site)['status'],'unknown')
        with patch('induction.solve',side_effect=['sat','unsat','sat','unknown']):
            self.assertEqual(prove_counter(self.site)['status'],'unknown')

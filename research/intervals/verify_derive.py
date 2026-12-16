"""Compare derived and manually supplied projection families."""
from itertools import permutations
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import derive as d
from salon import run_client


class DerivationTests(unittest.TestCase):
    def test_emit_full_domain(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'app'
            report = d.search(d.MAX,d.HERE/'generated',target)
            self.assertEqual(report,json.loads((d.HERE/'salon/derived.json').read_text()))
            attempt, = report['attempts']
            self.assertEqual(attempt['request']['layout'],['time','constant','technician'])
            self.assertEqual(attempt['request']['stride'],1)
            self.assertEqual(attempt['history'][0]['status'],'refuted')
            files = {p.name:p.read_text() for p in target.iterdir()}
            cases = [(d.MAX,0,1,t,0,1) for t in (d.MAX,d.MAX-1,0)]
            self.assertEqual(run_client(files,cases),['clash','free','free'])

    def test_recover_spacing_with_axes_fixed(self):
        result = d.derive('y-face',1023,(d.BASE,))
        self.assertEqual(result['request']['stride'],2)
        self.assertEqual(d.derive('y-face',d.MAX,(d.BASE,))['status'],'noMatch')

    def test_proof_depends_on_contract(self):
        self.assertEqual(d.derive('volume',d.MAX)['request']['layout'],list(d.BASE))
        result = d.derive('contact',1023)
        self.assertEqual(result['status'],'noMatch')
        self.assertTrue(any(a==b and s+n==t for a,s,n,b,t,m in
                            (row['case'] for row in result['history'])))

    def test_other_order(self):
        layouts = tuple(reversed(list(permutations(d.BASE))))
        result = d.derive('y-face',d.MAX,layouts)
        self.assertEqual(result['status'],'proved')
        self.assertEqual(result['request']['layout'][1],'constant')

    def test_unknown_and_budget_do_not_emit(self):
        self.assertEqual(d.derive('y-face',d.MAX,budget=1)['status'],'unresolved')
        for outcome in [['unknown'],subprocess.TimeoutExpired('z3',15)]:
            with tempfile.TemporaryDirectory() as tmp, patch('derive.solve',side_effect=outcome):
                target = Path(tmp)/'app'
                report = d.search(1023,d.HERE/'generated',target)
                self.assertEqual(report['status'],'unresolved')
                self.assertFalse(target.exists())

    def test_invalid_role(self):
        with self.assertRaises(ValueError):
            d.bindings(['time','time','constant'],1)

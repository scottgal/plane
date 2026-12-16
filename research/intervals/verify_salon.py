"""Exercise transfer of a prior result to a distinct caller."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import salon as s

CATALOGUE = s.HERE/'generated'


class SalonTests(unittest.TestCase):
    def test_select_and_emit(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'app'
            with patch('resolve.generate',side_effect=AssertionError('unexpected generation')), \
                 patch('acceptance.check',side_effect=AssertionError('repeated source proof')):
                result = s.search(1023,CATALOGUE,emit=target)
            self.assertEqual(result,json.loads((s.TEMPLATES/'observed.json').read_text()))
            bad, good = result['attempts']
            self.assertEqual((bad['expected'],bad['compiled']),('free','clash'))
            self.assertEqual(bad['parent'],good['parent'])
            self.assertNotEqual(good['parentRecipe'],good['requestHash'])
            self.assertEqual(good['compiledCases'],11670)
            files = {p.name:p.read_text() for p in target.iterdir()}
            self.assertEqual(s.stamp(files),good['clientHash'])
            self.assertIn('packing.LICENSE',files)

    def test_overflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)/'invalid'
            result = s.search(s.MAX,CATALOGUE,(2,),target)
            self.assertFalse(target.exists())
        self.assertEqual(result,json.loads((s.TEMPLATES/'overflow.json').read_text()))
        self.assertEqual(result['status'],'noMatch')
        self.assertEqual(result['attempts'][0]['compiled'],'overflow')

    def test_domain_boundaries(self):
        self.assertEqual(s.obligation('y-face',s.recipe(2,s.MAX//2))['status'],'proved')
        self.assertEqual(s.obligation('y-face',s.recipe(1,0))['status'],'proved')
        self.assertEqual(s.obligation('y-face',s.recipe(1,1))['status'],'refuted')
        for invalid in [-1,True,1.5,s.MAX+1]:
            with self.assertRaises(ValueError):
                s.recipe(invalid,1)

    def test_tampered_or_inapplicable_evidence(self):
        original = json.loads(next(CATALOGUE.glob('*.json')).read_text())
        for field in ('contractHash','modelHash','revision','source'):
            record = deepcopy(original)
            record['entry'][field] = 'changed'
            record['digest'] = s.stamp(record['entry'])
            with self.assertRaises(ValueError):
                s.assess(record,s.recipe(2,1023))

    def test_unknown_cannot_emit(self):
        with tempfile.TemporaryDirectory() as tmp, patch('salon.distinguish',return_value=('unknown',None)):
            target = Path(tmp)/'invalid'
            self.assertEqual(s.search(1023,CATALOGUE,(2,),target)['status'],'unresolved')
            self.assertFalse(target.exists())

    def test_client_error_prevents_reuse(self):
        with patch('salon.run_client',return_value=['invalid']):
            with self.assertRaisesRegex(ValueError,'Compiled client differs'):
                s.search(1023,CATALOGUE,(2,))

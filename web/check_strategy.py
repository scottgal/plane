"""Negative controls for extracting an exit policy from existing adapters."""
import json
import unittest

from strategy import HERE, extract


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.recipe = json.loads((HERE / 'publication.recipe.json').read_text())
        self.reader = (HERE / 'state' / self.recipe['reader']).read_text()
        self.source = (HERE / 'callers.py').read_text()

    def analyse(self, source):
        return extract(source, self.reader, self.recipe)

    def test_alias_and_early_return(self):
        report = self.analyse(self.source.replace('pending', 'temporary').replace('ok', 'flag'))
        self.assertEqual(report['eligible'], ['second', 'sixth'])
        self.assertEqual(report['selected'], dict(chunkDestination='private byte buffer',
                         onSuccess='append', onRejection='discard', onInterruption='discard'))
        self.assertIsNone(report['strategies']['eighth'])

    def test_visible_prefix_does_not_establish_when_published(self):
        self.recipe['publicBytes'] = dict.fromkeys(self.recipe['publicBytes'], 'visible')
        report = self.analyse(self.source)
        self.assertEqual(report['eligible'], ['first', 'fourth', 'fifth'])
        self.assertIsNone(report['selected'])
        direct = self.analyse(self.source.split('def second')[0])
        self.assertEqual(direct['selected']['chunkDestination'], 'output')

    def test_policy_changes_selected_transfers(self):
        for event, name, action in [('rejected', 'third', 'onRejection'),
                                    ('interrupted', 'seventh', 'onInterruption')]:
            self.recipe['publicBytes'][event] = 'visible'
            report = self.analyse(self.source)
            self.assertEqual(report['eligible'], [name])
            self.assertEqual(report['selected'][action], 'append')
            self.recipe['publicBytes'][event] = 'withheld'

    def test_reject_double_commit_and_unknown_dispatch(self):
        doubled = self.source.replace('output.extend(pending)', 'output.extend(pending); output.extend(pending)')
        self.assertIsNone(self.analyse(doubled)['selected'])
        self.assertIsNone(self.analyse(self.source.split('def second')[0])['selected'])


if __name__ == '__main__':
    unittest.main()

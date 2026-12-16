import json
import unittest

from parents import SOURCE, choose, choose_shared, infer


class ParentTests(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((SOURCE/'parents-observed.json').read_text())
        self.methods = self.report['methods']
        self.recipe = self.report['children']['recipe']
        self.rows = self.report['children']['candidates']

    def test_infer_from_compiled_results(self):
        for entry,contract,candidate in [('Download','finalOutput','finalise'),
                                         ('History','perCopy','direct'),
                                         ('SingleCopy','firstComplete','completionOnly'),
                                         ('EitherWay','finalOutput','finalise'),
                                         ('Unsupported',None,None)]:
            decision = choose(self.methods,entry,self.recipe,self.rows)
            self.assertEqual((decision['required'],decision['selected']),(contract,candidate))
            saved = self.report['decisions'][entry]
            self.assertEqual({k:saved[k] for k in decision},decision)
            if candidate:
                self.assertEqual(len(saved['outputs']),3)
                self.assertTrue(all(output['correct'] for output in saved['outputs']))
            else:
                self.assertNotIn('outputs',saved)

    def test_inference_follows_fields_across_methods(self):
        self.assertEqual(infer(self.methods,'Forward')['required'],'perCopy')
        self.assertEqual(infer(self.methods,'Download'),
                         dict(calls=['Download','Forward','Payload'],required='finalOutput'))
        self.methods['Download'] = self.methods['History']
        self.assertEqual(infer(self.methods,'Download')['required'],'perCopy')
        self.methods['Forward'] = self.methods['Payload']
        self.assertEqual(infer(self.methods,'History')['required'],'finalOutput')

    def test_unknown_or_recursive_does_not_weaken_requirement(self):
        for name in ('Forward','Missing'):
            self.methods['Forward'] = ['ldarg.0',f'call class Reading Parents::{name}(class Reading)','ret']
            self.assertIsNone(choose(self.methods,'History',self.recipe,self.rows)['selected'])
        self.assertIsNone(infer(self.methods,'Unsupported')['required'])

    def test_progress_cannot_fall_back_to_bytes(self):
        del self.rows['direct']
        self.assertIsNone(choose(self.methods,'History',self.recipe,self.rows)['selected'])
        self.assertEqual(choose(self.methods,'Download',self.recipe,self.rows)['selected'],'finalise')

    def test_same_bytes_different_history(self):
        def split(outputs):
            return next(row for row in outputs if row['plan'][0] == 4094)
        download = split(self.report['decisions']['Download']['outputs'])
        history = split(self.report['decisions']['History']['outputs'])
        control = split(self.report['historyWithFinalise'])
        self.assertEqual({r['data'] for r in [download,history,control]},{'fcfdfeff00010203'})
        self.assertEqual([r['counts'] for r in [download,history,control]],['-','2,8','8,8'])
        self.assertFalse(control['correct'])


    def test_same_comparison_different_observable_outcomes(self):
        single = infer(self.methods,'SingleCopy')
        either = infer(self.methods,'EitherWay')
        self.assertEqual(single['condition'],dict(methods=['Decide'], firstComplete='bytes',
                                                  firstIncomplete='withheld'))
        self.assertEqual(either['condition'],dict(methods=['EitherWay'], firstComplete='bytes',
                                                  firstIncomplete='bytes'))
        self.assertEqual(self.methods['Decide'][:8],self.methods['EitherWay'][:8])
        self.methods['Decide'] = self.methods['EitherWay']
        self.assertEqual(infer(self.methods,'SingleCopy')['required'],'finalOutput')

    def test_control_replay(self):
        def outputs(rows):
            self.assertTrue(all(r['counts']=='-' for r in rows))
            return {tuple(r['plan']):r['data'] for r in rows}
        selected = self.report['decisions']
        single = outputs(selected['SingleCopy']['outputs'])
        control = outputs(self.report['singleCopyWithFinalise'])
        either = outputs(selected['EitherWay']['outputs'])
        self.assertEqual(single[(6,4094)],'fcfdfeff00010203')
        self.assertEqual(single[(4094,6)],'withheld')
        self.assertEqual(control[(4094,6)],'fcfdfeff00010203')
        self.assertEqual(control[(6,4094)],either[(6,4094)])
        self.assertEqual(control[(4094,6)],either[(4094,6)])
        self.assertEqual(control[(4093,7)],'withheld')
        self.assertEqual(single[(4093,7)],'withheld')
        self.assertEqual(either[(4093,7)],'fcfdfeff00010203')
        del self.rows['direct']
        self.assertEqual(choose(self.methods,'SingleCopy',self.recipe,self.rows)['selected'],'completionOnly')
        del self.rows['completionOnly']
        self.assertIsNone(choose(self.methods,'SingleCopy',self.recipe,self.rows)['selected'])
        self.assertEqual(choose(self.methods,'EitherWay',self.recipe,self.rows)['selected'],'finalise')

    def test_guard_edges_and_missing_history(self):
        original = self.methods['Decide']
        self.methods['Decide'] = [op.replace('beq.s','bne.un.s') for op in original]
        self.assertEqual(infer(self.methods,'SingleCopy')['condition']['firstComplete'],'withheld')
        for op in ['beq.s #0','beq.s #999','bgt.s #11']:
            self.methods['Decide'] = original[:8]+[op]+original[9:]
            self.assertIsNone(infer(self.methods,'SingleCopy')['required'])
        self.methods['Decide'] = original
        self.methods['Forward'] = self.methods['Payload']
        self.assertIsNone(infer(self.methods,'SingleCopy')['required'])

    def test_unsupported_branch_does_not_imply_equivalence(self):
        self.methods['EitherWay'] = [op.replace('Parents::Download','Parents::Unsupported')
                                     for op in self.methods['EitherWay']]
        self.assertIsNone(infer(self.methods,'EitherWay')['required'])

    def test_completion_only_is_enough_for_decision_but_not_history(self):
        decisions = self.report['decisions']
        single = next(r for r in decisions['SingleCopy']['outputs'] if r['plan'][0] == 4093)
        self.assertEqual(single['data'],'withheld')
        coarse = next(r for r in self.report['historyWithCompletionOnly'] if r['plan'] == single['plan'])
        self.assertFalse(coarse['correct'])
        self.assertEqual(coarse['counts'],'0,8')
        del self.rows['completionOnly']
        self.assertEqual(choose(self.methods,'SingleCopy',self.recipe,self.rows)['selected'],'direct')

    def test_returning_history_on_either_arm_still_requires_per_copy(self):
        self.methods['Decide'] = [op.replace('Parents::Payload','Parents::Forward')
                                  for op in self.methods['Decide']]
        self.assertEqual(infer(self.methods,'SingleCopy')['required'],'perCopy')

    def test_shared_reselection_from_compiled_revisions(self):
        states = self.report['shared']
        self.assertEqual([s['role'] for s in states],['Download','EitherWay','History','Unsupported'])
        self.assertEqual(len({s['parentBinary'] for s in states}),4)
        self.assertEqual([s['selected'] for s in states],['completionOnly','completionOnly','direct',None])
        self.assertEqual([s['previousEligible'] for s in states],[None,True,False,False])
        for state in states:
            methods = dict(self.methods,Report=state['reportIL'])
            result = choose_shared(methods,['Report','SingleCopy'],self.recipe,self.rows)
            self.assertEqual(result,{key:state[key] for key in result})
            if result['selected'] is None:
                self.assertNotIn('outputs',state)
                continue
            self.assertEqual(set(state['outputs']),{'Report','SingleCopy'})
            for outputs in state['outputs'].values():
                self.assertEqual(len(outputs),3)
                self.assertTrue(all(r['correct'] for r in outputs))
        def split(outputs):
            return next(r for r in outputs if r['plan'] == [4094,6])
        stale = split(states[2]['staleReport'])
        fresh = split(states[2]['outputs']['Report'])
        self.assertEqual(stale['data'],fresh['data'])
        self.assertEqual((stale['counts'],fresh['counts']),('0,8','2,8'))
        self.assertFalse(stale['correct'])

    def test_each_requirement_needs_evidence_on_the_same_child(self):
        entries = ['History','SingleCopy']
        del self.rows['direct']['contracts']['firstComplete']
        for entry in entries:
            self.assertIsNotNone(choose(self.methods,entry,self.recipe,self.rows)['selected'])
        self.assertEqual(choose_shared(self.methods,entries,self.recipe,self.rows)['eligible'],[])

    def test_shared_rechecks_evidence_and_refuses_missing_parents(self):
        entries = ['SingleCopy','Report']
        self.rows['completionOnly']['allocatedBytes'][0] = self.recipe['maxAllocatedBytes']+1
        self.assertEqual(choose_shared(self.methods,entries,self.recipe,self.rows)['selected'],'direct')
        del self.rows['direct']['binary']
        for group in [entries,[],['Report','Missing']]:
            self.assertIsNone(choose_shared(self.methods,group,self.recipe,self.rows)['selected'])

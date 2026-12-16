import json
import re
import unittest
from unittest.mock import patch

from progress import schedules
from copy_site import predict_progress, BASELINE, accepts, evidence, solve_path, eligible_copy, DESTINATION, ARGUMENTS
from streaming import SOURCE, EXPECTED, OBLIGATIONS, select, render, digest, read_plan, check_trace


class StreamingTests(unittest.TestCase):
    record = 'observed.json'
    specification = 'recipe.json'

    def setUp(self):
        self.report = json.loads((SOURCE/self.record).read_text())
        self.rows = self.report['candidates']
        self.recipe = json.loads((SOURCE/self.specification).read_text())

    def test_resource_selection(self):
        self.assertEqual(self.report['payloadBytes'], 10 * 1024 * 1024)
        self.assertEqual(self.recipe,self.report['recipe'])
        self.assertEqual(select(self.recipe,self.rows),'Streamed')
        wide = max(self.rows['Whole']['allocatedBytes'])
        narrow = max(self.rows['Streamed']['allocatedBytes'])
        self.assertGreaterEqual(wide, self.report['payloadBytes'])
        self.assertEqual(select(dict(self.recipe,maxAllocatedBytes=wide),self.rows),'Whole')
        self.assertIsNone(select(dict(self.recipe,maxAllocatedBytes=narrow-1),self.rows))

    def test_managed_and_native_results(self):
        for row in [*self.rows.values(),self.report['native']]:
            self.assertEqual(row['outcomes'],EXPECTED)
            self.assertEqual(row['outcomes']['lastByteChanged'],'rejected')
            self.assertEqual(row['outcomes']['interrupted'],'rejected')
            self.assertEqual(row['outcomes']['split-1'],'correct')
        self.assertLessEqual(max(self.report['native']['allocatedBytes']),self.recipe['maxAllocatedBytes'])
        replay = self.report['integration']
        self.assertEqual(replay['consumed'],replay['requested'])
        self.assertNotEqual(replay['pathAfter'],replay['published'])

    def test_incomplete_evidence(self):
        row = self.rows['Streamed']
        self.assertEqual(row['proofs'],dict.fromkeys(OBLIGATIONS,'proved'))
        for field,key in [('proofs','Intersection'),('outcomes','lastByteChanged'),('allocatedBytes',0)]:
            original = row[field].copy()
            del row[field][key]
            self.assertIsNone(select(self.recipe,self.rows))
            row[field] = original

    def test_copy_site_required(self):
        row = self.rows['Streamed']
        site = row.pop('copySite')
        self.assertIsNone(select(self.recipe, self.rows))
        row['copySite'] = dict(site, listingHash='0'*64)
        self.assertIsNone(select(self.recipe, self.rows))

    def test_absent_outcomes(self):
        del self.rows['Streamed']['outcomes']
        self.assertIsNone(select(self.recipe, self.rows))

    def test_generated_sources(self):
        for stem in ('Reader', 'Whole', 'Proof'):
            self.assertEqual(self.report['sources'][stem], digest(render(stem, self.recipe).encode()))
        for row in [*self.rows.values(), self.report['native']]:
            self.assertEqual(row['interval'], self.recipe['range'])

    def test_reject_other_interval(self):
        self.assertIsNone(select(dict(self.recipe, range=[5,13]), self.rows))


class CrossingTests(StreamingTests):
    record = 'crossing-observed.json'
    specification = 'crossing.json'

    def test_stale_reader_refuted(self):
        stale = self.report['staleReader']
        self.assertEqual(self.recipe['range'], [4092,4100])
        self.assertEqual(stale['interval'], [4,12])
        expected = dict.fromkeys(OBLIGATIONS,'refuted')
        expected['CopyBounds'] = 'proved'
        self.assertEqual(stale['proofs'], expected)

    def test_proved_helper_can_be_called_and_ignored(self):
        bypass = self.report['bypassReader']
        mirror = self.report['mirroredReader']
        row = self.rows['Streamed']
        self.assertEqual(bypass['proofs'], dict.fromkeys(OBLIGATIONS, 'proved'))
        self.assertEqual(bypass['outputs'], mirror['outputs'])
        self.assertEqual(mirror['copySite'], row['copySite'])
        self.assertEqual(bypass['copySite']['destinationCalls'], 1)
        self.assertFalse(bypass['copySite']['matches'])
        self.assertNotEqual(bypass['copySite']['listingHash'], row['copySite']['listingHash'])
        # Hold runtime outcomes and all five proof results constant.
        row['copySite'] = bypass['copySite']
        self.assertIsNone(select(self.recipe, self.rows))

    def test_all_paths_before_witness(self):
        for variant, valid in [('branch',True),('badBranch',False)]:
            with self.subTest(variant=variant):
                row = self.report[variant]
                site = row['copySite']
                self.assertEqual(site['destinationCalls'],2)
                self.assertEqual(site['paths'],{'size == 4094':valid,'size != 4094':True})
                self.assertEqual(evidence(site['listing']),site)
                self.assertEqual(row['proofs'],dict.fromkeys(OBLIGATIONS,'proved'))
                self.assertEqual(row['outcomes'],EXPECTED)
                self.assertLessEqual(max(row['allocatedBytes']),self.recipe['maxAllocatedBytes'])
                before = dict(row)
                witness = before.pop('witness')
                self.assertEqual(select(self.recipe,{'Streamed':before}), 'Streamed' if valid else None)
                self.assertEqual(witness['width'],4094)
                self.assertNotIn('split-4094',EXPECTED)
                self.assertEqual(witness['expected'],'fcfdfeff00010203')
                self.assertEqual(witness['actual'],'fcfdfeff00010203' if valid else '00fcfeff00010203')

    def test_copy_argument_witnesses(self):
        expected = {
            'shiftSource': ('sourceIndex','fbfcfeff00010203'),
            'shortCopy': ('copyLength','fc00feff00010203'),
            'badBranch': ('destination','00fcfeff00010203'),
        }
        for name,(argument,output) in expected.items():
            with self.subTest(name=name):
                row = self.report[name]
                self.assertEqual(row['proofs'],dict.fromkeys(OBLIGATIONS,'proved'))
                self.assertEqual(row['outcomes'],EXPECTED)
                self.assertIsNone(select(self.recipe,{'Streamed':row}))
                result = row['differences']['size == 4094']
                self.assertEqual(result['status'],'sat')
                for key in ARGUMENTS:
                    status = 'sat' if key == argument else 'identical'
                    self.assertEqual(result['arguments'][key]['status'],status)
                trial = row['witness']
                self.assertEqual(trial['plan'],[4094])
                self.assertEqual(trial['trace'],[[0,4094],[4094,258],[4352,0]])
                self.assertEqual(trial['expected'],'fcfdfeff00010203')
                self.assertEqual(trial['actual'],output)

    def test_copy_and_progress_are_independent(self):
        complete, hole = 'fcfdfeff00010203','fc00feff00010203'
        for name,first,increment,progress,output in [
            ('shortCopy',1,2,'sat',hole),
            ('underCount',2,1,'sat',None),
            ('matchedShort',1,1,'identical',None),
            ('rewriteCount',2,2,'unsat',complete),
        ]:
            with self.subTest(name=name):
                row = self.report[name]
                self.assertEqual(row['proofs'],dict.fromkeys(OBLIGATIONS,'proved'))
                self.assertEqual(row['outcomes'],EXPECTED)
                check = row['differences']['size == 4094']
                self.assertEqual(check['progress']['status'],progress)
                self.assertEqual(check['arguments']['copyLength']['status'],
                                 'identical' if first == 2 else 'sat')
                self.assertEqual(row['witness']['actual'],output)
                self.assertEqual(row['witness']['plan'],[4094])
                self.assertNotEqual(row['binary'],row['probe']['binary'])
                a,b = row['probe']['steps']
                self.assertEqual((a['length'],a['counter']),(first,increment))
                self.assertEqual((b['length'],b['counter']),(6,increment+6))
                self.assertEqual(b['staged'],complete if first == 2 else hole)
                self.assertEqual(select(self.recipe,{'Streamed':row}),
                                 'Streamed' if name == 'rewriteCount' else None)

    def test_two_bad_increments_cancel(self):
        row = self.report['catchUp']
        self.assertEqual(row['outcomes'],EXPECTED)
        self.assertEqual(row['proofs'],dict.fromkeys(OBLIGATIONS,'proved'))
        self.assertEqual(row['witness']['actual'],row['witness']['expected'])
        self.assertIsNone(select(self.recipe,{'Streamed':row}))
        predicted = predict_progress(row['copySite'],self.recipe['range'],[4094],4352)
        self.assertEqual(predicted,row['prediction'])
        self.assertTrue(predicted['release'])
        self.assertEqual([s['total'] for s in predicted['steps']],[2,8])
        self.assertEqual([s['counter'] for s in predicted['steps']],[1,8])
        self.assertEqual([s['incrementMatches'] for s in predicted['steps']],[False,False])
        self.assertEqual([s['counter'] for s in row['probe']['steps']],[1,8])
        self.assertEqual(row['probe']['steps'][-1]['staged'],row['witness']['expected'])

    def test_prediction_sweep(self):
        saved = json.loads((SOURCE/'progress-observed.json').read_text())
        site = self.report['catchUp']['copySite']
        self.assertEqual(saved['listingHash'],site['listingHash'])
        self.assertEqual(saved['correctOutputs'],128)
        partitions = set()
        for mask,plan in enumerate(schedules()):
            prediction = predict_progress(site,self.recipe['range'],plan,4352)
            self.assertTrue(prediction['release'])
            steps = prediction['steps']
            partitions.add(tuple(s['length'] for s in steps))
            self.assertEqual(any(not s['incrementMatches'] for s in steps),
                             mask in saved['incorrectProgressMasks'])
        self.assertEqual(len(partitions),128)
        self.assertEqual(sum(map(len,partitions)),saved['observedSteps'])
        self.assertEqual(saved['incorrectProgressMasks'],list(range(2,128,4)))

    def test_replay_requires_counter_evidence(self):
        row = self.report['rewriteCount']
        del row['differences']['size == 4094']['progress']
        self.assertIsNone(select(self.recipe,{'Streamed':row}))

    def test_three_equivalent_arguments(self):
        row = self.report['rewriteCopy']
        self.assertEqual(select(self.recipe,{'Streamed':row}),'Streamed')
        self.assertEqual(row['witness']['actual'],row['witness']['expected'])
        self.assertEqual(set(row['differences']),{'size == 4094','size != 4094'})
        for check in row['differences'].values():
            self.assertEqual(check['arguments'],dict.fromkeys(ARGUMENTS,{'status':'unsat'}))
        del row['differences']['size == 4094']['arguments']['copyLength']
        self.assertIsNone(select(self.recipe,{'Streamed':row}))

    def test_reachable_equivalent_rewrite(self):
        row = self.report['rewrite']
        guard = 'offset == 4097'
        self.assertFalse(row['copySite']['paths'][guard])
        self.assertEqual(row['reachability'][guard]['status'],'sat')
        self.assertEqual(row['differences'][guard]['status'],'unsat')
        self.assertEqual(row['differences'][guard]['arguments']['destination'],{'status':'unsat'})
        self.assertEqual(select(self.recipe,{'Streamed':row}),'Streamed')
        self.assertEqual(row['witness']['actual'],row['witness']['expected'])
        self.assertIsNone(select(self.recipe,{'Streamed':dict(row,differences=None)}))
        bad = dict(self.report['lateBranch'],differences=row['differences'])
        self.assertIsNone(select(self.recipe,{'Streamed':bad}))

    def test_late_branch_distinguished_on_first_trial(self):
        row = self.report['lateBranch']
        self.assertEqual(row['outcomes'],EXPECTED)
        self.assertEqual(row['proofs'],dict.fromkeys(OBLIGATIONS,'proved'))
        self.assertIsNone(select(self.recipe,{'Streamed':row}))
        self.assertNotIn('matchingTrials',row)
        first = row['reachabilityTrial']
        second = row['witness']
        guard = 'offset == 4097'
        original = row['reachability'][guard]
        self.assertEqual(solve_path(guard,self.recipe['range']),original)
        retry = row['differences'][guard]['arguments']['destination']
        self.assertEqual(retry,dict(status='sat',offset=4097,size=2))
        self.assertEqual(retry,solve_path(guard,self.recipe['range'],exclude=[(4097,1)]))
        for trial,model,size in [(first,original,1),(second,retry,2)]:
            self.assertEqual(trial['plan'],[4096,1,size])
            self.assertEqual(read_plan(model),trial['plan'])
            self.assertEqual(trial['trace'][2],[4097,size])
            check_trace(trial['plan'],trial['trace'],4352)
            self.assertEqual(trial['expected'],'fcfdfeff00010203')
        self.assertEqual(first['actual'],first['expected'])
        self.assertEqual(second['actual'],'fcfdfeff00000103')

    def test_unreachable_paths_require_replayable_evidence(self):
        for name,guard in [('overWidth','size == 4097'),('afterRange','offset == 4100')]:
            row = self.report[name]
            self.assertFalse(accepts(row['copySite']))
            self.assertFalse(row['copySite']['paths'][guard])
            self.assertEqual(row['reachability'],{guard:{'status':'unsat'}})
            self.assertNotIn('witness',row)
            self.assertEqual(select(self.recipe,{'Streamed':row}), 'Streamed')
            self.assertIsNone(select(self.recipe,{'Streamed':dict(row,reachability=None)}))
            with patch('copy_site.subprocess.check_output', return_value='unknown'):
                self.assertIsNone(select(self.recipe,{'Streamed':row}))
            with patch('copy_site.subprocess.check_output', side_effect=FileNotFoundError()):
                self.assertIsNone(select(self.recipe,{'Streamed':row}))

    def test_recheck_path_in_context(self):
        row = self.report['afterRange']
        self.assertFalse(eligible_copy(row['copySite'],[4093,4101],row['reachability']))
        text = row['copySite']['listing'].replace('ldc.i4 4096','ldc.i4 8192')
        self.assertFalse(eligible_copy(evidence(text),self.recipe['range'],row['reachability']))
        bad = self.report['badBranch']
        self.assertEqual(bad['reachability']['size == 4094'],
                         dict(status='sat',offset=0,size=bad['witness']['width']))
        forged = dict(bad,reachability={'size == 4094':{'status':'unsat'}})
        self.assertIsNone(select(self.recipe,{'Streamed':forged}))

    def test_branch_direction_and_unsupported_flow(self):
        text = self.report['badBranch']['copySite']['listing']
        reverse = evidence(text.replace('bne.un.s ', 'beq.s '))
        self.assertEqual(reverse['paths'],{'size == 4094':True,'size != 4094':False})
        self.assertFalse(accepts(reverse))
        good = self.report['branch']['copySite']['listing']
        for change in ('ble.s ', 'br.s '):
            self.assertFalse(accepts(evidence(good.replace('bne.un.s ',change))))
        start = re.search(r'(IL_[0-9a-f]+): ldc.i4 4094',good)[1]
        for opcode in ('br.s','bne.un.s'):
            backwards = re.sub(re.escape(opcode)+r' IL_[0-9a-f]+',opcode+' '+start,good)
            self.assertFalse(accepts(evidence(backwards)))

    def test_equivalent_temporary(self):
        row = self.report['temporaryReader']
        site = row['copySite']
        self.assertFalse(site['matches'])
        self.assertTrue(accepts(site))
        self.assertIn('stloc.s 10', site['listing'])
        self.assertIn('ldloc.s 10', site['listing'])
        self.assertEqual(select(self.recipe,{'Streamed':row}), 'Streamed')
        self.assertFalse(accepts(dict(site, listing=BASELINE.read_text())))
        self.assertFalse(accepts(dict(site, listingHash='0'*64)))

    def test_overwrite_loses_identity(self):
        row = self.report['overwriteReader']
        self.assertEqual(row['proofs'],dict.fromkeys(OBLIGATIONS,'proved'))
        self.assertEqual(row['outputs'],self.report['bypassReader']['outputs'])
        self.assertFalse(accepts(row['copySite']))
        candidate = dict(self.report['temporaryReader'],copySite=row['copySite'])
        self.assertIsNone(select(self.recipe,{'Streamed':candidate}))

    def test_order_is_independent_of_bounds(self):
        mirror = self.report['mirroredReader']
        expected = dict.fromkeys(OBLIGATIONS,'proved')
        expected['ByteOrder'] = 'refuted'
        self.assertEqual(mirror['proofs'], expected)
        data = bytes(range(256)) * 17
        reference = data[4092:4100]
        self.assertEqual(mirror['reference'], reference.hex())
        self.assertEqual(mirror['outputs'], {
            '2050': reference.hex(),
            '4096': (reference[4:] + reference[:4]).hex(),
            '1': reference[::-1].hex(),
        })
        # Even if every recorded fixture passed, a refutation must prevent selection.
        self.rows['Streamed']['proofs'] = mirror['proofs']
        self.assertIsNone(select(self.recipe,self.rows))


class GenerationTests(unittest.TestCase):
    def test_reject_invalid_bounds(self):
        for bounds in (None, [], [0], [-1,4], [1,1], [9,5], [True,4], [0,4.5],
                       [0,10485761], ['0',4], [0,1,2]):
            with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                render('Reader', {'range':bounds})

    def test_width_is_derived(self):
        proof = render('Proof', {'range':[4094,4105]})
        self.assertIn('copied == 11', proof)
        self.assertIn('(long)destination + count <= 11', proof)


class FlowTests(unittest.TestCase):
    def test_reject_unreviewed_changes(self):
        baseline = BASELINE.read_text()
        self.assertTrue(accepts(evidence(baseline)))
        for old,new in [('IL_0080: ldloc.s 7','IL_0080: ldloc.s 8'),
                        ('IL_007f: ldloc.2','IL_007f: ldloc.1'),
                        ('IL_0075: sub','IL_0075: add'),
                        ('IL_0075: sub','IL_0075: mul'),
                        ('bge.s IL_009d','bge.s IL_0068'),
                        ('brfalse.s IL_00a7','brfalse.s IL_009d'),
                        ('IL_0099: sub','IL_0099: add'),
                        ('IL_0093: ldloc.s 4','IL_0093: ldloc.s 6'),
                        ('IL_009b: stloc.s 4','IL_009b: stloc.s 6'),
                        ('IL_007b: stloc.s 10','IL_007b: stloc.s 7')]:
            with self.subTest(change=new):
                self.assertIn(old,baseline)
                self.assertFalse(accepts(evidence(baseline.replace(old,new))))


class PathTests(unittest.TestCase):
    def test_boundary_conditions(self):
        for guard in ('size == 4096','size == 1','offset == 4099','size != 4094'):
            model = solve_path(guard,[4092,4100])
            self.assertEqual(model['status'],'sat')
            self.assertLess(model['offset'],4100)
            self.assertGreater(model['offset']+model['size'],4092)
        for guard in ('size == 0','size == 4097','offset == 4100'):
            self.assertEqual(solve_path(guard,[4092,4100]),{'status':'unsat'})
        self.assertEqual(solve_path('offset == 0',[4096,4104]),{'status':'unsat'})
        self.assertEqual(solve_path('offset == 1',[4096,4104])['size'],4096)
        self.assertEqual(solve_path('size >= 4097',[4092,4100]),{'status':'unknown'})


class ScheduleTests(unittest.TestCase):
    def test_prefix_and_bounds(self):
        for offset,plan in [(0,[2]),(4096,[4096,2]),(8193,[4096,4096,1,2])]:
            self.assertEqual(read_plan(dict(status='sat',offset=offset,size=2)),plan)
        for offset,size in [(-1,1),(0,0),(0,4097),(10485759,2),(True,1)]:
            with self.assertRaises(ValueError):
                read_plan(dict(status='sat',offset=offset,size=size))

    def test_require_exact_observation(self):
        check_trace([3,1],[[0,3],[3,1],[4,0]],4)
        for trace in ([],[[0,3],[3,1]],[[0,3],[2,1],[4,0]],
                      [[0,2],[2,2],[4,0]],[[0,3],[3,1],[4,0],[4,0]]):
            with self.assertRaises(ValueError):
                check_trace([3,1],trace,4)


class DifferenceTests(unittest.TestCase):
    def test_independent_scalar_symbols(self):
        for key,term in ARGUMENTS.items():
            for other in ARGUMENTS:
                result = solve_path('size == 4094',[4092,4100],argument=other,differing=term)
                self.assertEqual(result['status'],'unsat' if key == other else 'sat')
            wrapped = ('add',('add',('add',term,2147483647),2147483647),2)
            result = solve_path('size == 4094',[4092,4100],argument=key,differing=wrapped)
            self.assertEqual(result['status'],'unsat')

    def test_unchecked_addition_wraps(self):
        # 2 * Int32.MaxValue + 2 is zero modulo 2^32.
        twice = ('add', ('add', DESTINATION, 2147483647), 2147483647)
        for delta,expected in [(2,'unsat'),(1,'sat')]:
            result = solve_path('size == 4094',[4092,4100],differing=('add',twice,delta))
            self.assertEqual(result['status'],expected)

    def test_equivalence_depends_on_guard(self):
        modified = ('sub',('add',DESTINATION,'size'),4094)
        for guard,status in [('size == 4094','unsat'),('size != 4094','sat')]:
            self.assertEqual(solve_path(guard,[4092,4100],differing=modified)['status'],status)

    def test_unsupported_destination_is_unknown(self):
        for term in [('destination','last','first'),('mul',DESTINATION,1),'first']:
            result = solve_path('offset == 4097',[4092,4100],differing=term)
            self.assertEqual(result,{'status':'unknown'})

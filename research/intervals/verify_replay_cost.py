import json
import unittest

import cost
import guarded
import replay_cost
import rooms


class ReplayCostTests(unittest.TestCase):
    def test_evidence_matches_current_inputs_and_run_summaries(self):
        files,program,parent = replay_cost.inputs()
        report = guarded.read('replay-cost.json')
        digest = report.pop('digest')
        self.assertEqual(digest,rooms.stamp(report))
        self.assertEqual(report['parent'],parent['digest'])
        self.assertEqual(report['programHash'],rooms.stamp(program))
        self.assertEqual(report['filesHash'],rooms.stamp(files))
        self.assertEqual(set(report['streams']),set(parent['streams']))
        for trial in report['streams'].values():
            runs = trial.pop('runs')
            self.assertEqual(trial,replay_cost.summary(runs))

    def test_same_median_can_hide_run_variation(self):
        runs = [dict(pooled=x,replica=y) for x,y in [(12,15),(15,12),(14,14)]]
        result = replay_cost.summary(runs)
        self.assertEqual(result['replicaGap'],0)
        self.assertEqual(result['worstRunGap'],3)

    def test_compiled_replay_with_partial_block_and_two_fallbacks(self):
        files,program,_ = replay_cost.inputs()
        rows = ([(0,9)]*8+[(1,2)]*24+[(-1,-1)]*32)*2+[(0,1)]
        trace = ['P.PPP','P.PPP','D.DDD','P.PPP','D!PDD']
        body = program.replace('TRACE',','.join(map(json.dumps,trace))).replace('START_ID','1')
        body = body.replace('POSITIONS',','.join(map(str,rows))).replace('SHUFFLE_SEED','47')
        measured = cost.measure(files,body)
        self.assertEqual(set(measured['ns']),{'prefix','dictionary','pooled','replica',
                                             'scorePrefix','scoreDictionary','scorePooled'})

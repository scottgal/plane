"""Prefer a plan only when a practical saving repeats across paired rounds."""
import argparse
import json
import random
import math
from statistics import median

import cost
import fallback
import guarded
import replay_cost
import rooms


RULE = dict(runs=3,rounds=15,required=11,minimumPercent=3)
CONTROL = ('pooled','replica')
PAIRS = (('prefix','dictionary'),('pooled','prefix'),('pooled','dictionary'),
         ('alwaysPrefix','alwaysDictionary'))
LABELS = set(CONTROL).union(*PAIRS)


def savings(a,b):
    # Positive when a is faster. Express the saving relative to the slower plan.
    return 100*(b-a)/max(a,b)


def compare(runs,left,right):
    counts = []
    for run in runs:
        deltas = [savings(row[left],row[right]) for row in run]
        counts.append([sum(x>=RULE['minimumPercent'] for x in deltas),
                       sum(x<=-RULE['minimumPercent'] for x in deltas)])
    winner = 'inconclusive'
    for column,name in enumerate((left,right)):
        if all(pair[column]>=RULE['required'] for pair in counts):
            winner = name
    return dict(winner=winner,counts=counts)


def assess(runs, *, control_pair=CONTROL, pairs=PAIRS):
    labels = set(control_pair).union(*pairs)
    original,replica = control_pair
    if len(runs)!=RULE['runs'] or any(len(run)!=RULE['rounds'] for run in runs):
        raise ValueError('Incomplete paired experiment')
    for run in runs:
        for row in run:
            if set(row)!=labels or any(type(x) not in (float,int) or not math.isfinite(x) or x<=0
                                      for x in row.values()):
                raise ValueError('Invalid paired measurements')
    gaps = [median(abs(savings(row[original],row[replica])) for row in run) for run in runs]
    control = compare(runs,*control_pair)
    noisy = max(gaps)>=RULE['minimumPercent']
    results = {}
    for left,right in pairs:
        result = compare(runs,left,right)
        if noisy:
            result['winner'] = 'inconclusive'
        results[left+' vs '+right] = result
    return dict(control=control,medianAbsoluteGapPercent=gaps,veto=noisy,comparisons=results)


def inputs():
    files,program,parent = replay_cost.inputs()
    head,_ = program.split('static double ScoreGuarded(')
    head = fallback.replace_once(head,'"pooled", "replica"', '"pooled", "replica", "alwaysPrefix", "alwaysDictionary"')
    head = fallback.replace_once(head,"block[column] == 'P'", """name switch {
        "alwaysPrefix" => true,
        "alwaysDictionary" => false,
        _ => block[column] == 'P'
    }""")
    return files,head+(cost.HERE/'Paired.cs.txt').read_text(),parent


def metadata(files,program,parent):
    return dict(parent=parent['digest'],filesHash=rooms.stamp(files),programHash=rooms.stamp(program),
                  rule=RULE,tieredCompilation=False)


def workloads(parent,positive):
    if positive:
        rng = random.Random(977)
        rows = []
        for _ in range(60):
            block = [(0,rng.randint(1,9)) for _ in range(30)]+[(-1,-1),(1,2)]
            rng.shuffle(block)
            rows.extend(block)
        yield 'early',977,rows,['P.PPP']*60
    else:
        for name,seed,rows in fallback.streams():
            yield name,seed,rows,parent['streams'][name]['trace']


def checked_results(report,positive=False):
    files,program,parent = inputs()
    record = dict(report)
    digest = record.pop('digest')
    if digest!=rooms.stamp(record) or any(record[k]!=v for k,v in metadata(files,program,parent).items()):
        raise ValueError('Stale paired evidence')
    if positive and record.get('positiveHash')!=rooms.stamp(list(workloads(parent,True))):
        raise ValueError('Changed positive control')
    if set(record['streams'])!={w[0] for w in workloads(parent,positive)}:
        raise ValueError('Missing or unexpected workloads')
    results = {}
    for name,trial in record['streams'].items():
        result = assess(trial['runs'])
        if trial!=dict(runs=trial['runs'],**result):
            raise ValueError('Inconsistent paired decision')
        results[name] = result
    return results


def experiment(positive=False):
    files,program,parent = inputs()
    report = dict(**metadata(files,program,parent),streams={})
    if positive:
        report['positiveHash'] = rooms.stamp(list(workloads(parent,True)))
    for name,seed,rows,trace in workloads(parent,positive):
        body = program.replace('START_ID',str(seed*1000)).replace('POSITIONS',','.join(map(str,rows)))
        body = body.replace('TRACE',','.join(map(json.dumps,trace)))
        runs = []
        for i in range(RULE['runs']):
            trial = cost.measure(files,body.replace('SHUFFLE_SEED',str(seed+i)))
            runs.append(trial.pop('rounds'))
            if report.setdefault('environment',trial)!=trial:
                raise ValueError('Changed benchmark environment')
        report['streams'][name] = dict(runs=runs,**assess(runs))
    report['digest'] = rooms.stamp(report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--positive',action='store_true',help='Run the separate early duplicate control')
    parser.add_argument('--check',action='store_true',help='Replay decisions from saved timings offline')
    args = parser.parse_args()
    if args.check:
        report = guarded.read('positive.json' if args.positive else 'paired.json')
        for name,result in checked_results(report,args.positive).items():
            print(name,'noise veto' if result['veto'] else 'control passed')
            for pair,decision in result['comparisons'].items():
                print(' ',pair,'->',decision['winner'])
    else:
        print(json.dumps(experiment(args.positive),indent=2))

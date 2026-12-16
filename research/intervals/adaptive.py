"""Use completed duplicate results to decide whether the next batch warrants a shortcut."""
import argparse
import json
import math
from pathlib import Path
import random
from statistics import median

import cost
import cursor
import cutover
import hybrid
import rooms


def calibrate(training, prior):
    chosen = training['choice']
    frozen = cutover.frozen(training)
    files = cost.assemble('dictionary')
    if (not chosen.startswith('prefix') or prior['trainingDigest'] != training['digest']
            or prior['clients'][chosen] != rooms.stamp(frozen)
            or prior['clients']['dictionary'] != rooms.stamp(files)):
        raise ValueError('Expected a measured prefix and matching dictionary')
    width = int(chosen[6:])
    # Linear interpolation of historical time differences. Leave a five-point deadband on each side.
    points = []
    for trial in (prior['shift'],prior['holdout']):
        rows = cutover.sample(trial['seed'])
        if rooms.stamp(rows) != trial['positionsHash']:
            raise ValueError('Changed historical sample')
        rate = sum(i == 0 and j <= width for i,j in rows)/len(rows)
        points.append((rate,trial['ns'][chosen]-trial['ns']['dictionary']))
    (low,loss),(high,gain) = points
    if not (loss > 0 > gain and low < high):
        raise ValueError('Historical comparison does not bracket a switch')
    threshold = low + (high-low)*loss/(loss-gain)
    config = dict(width=width,breakEven=threshold,disable=math.floor(32*(threshold-.05)),
                  enable=math.ceil(32*(threshold+.05)))
    if not (0 <= config['disable'] < config['enable'] <= 32):
        raise ValueError('Switch thresholds outside the batch')
    return files,frozen,config


def assemble(training,prior):
    files,frozen,config = calibrate(training,prior)
    head,marker,tail = files['Search.cs'].partition('        var first =')
    original = frozen['Search.cs']
    if not marker or not original.startswith(head) or not original.endswith(marker+tail):
        raise ValueError('Unrecognised fallback')
    prefix = original[len(head):-len(marker+tail)]
    template = (cost.HERE/'Adaptive.cs.txt').read_text()
    files['Adaptive.cs'] = (template.replace('WIDTH',str(config['width']))
                            .replace('LOW',str(config['disable'])).replace('HIGH',str(config['enable']))
                            .replace('PREFIX',prefix))
    program = files['Program.cs']
    files['Program.cs'] = 'var policy = new Adaptive();\n'+program.replace('Search.Find(values)','policy.Find(values)')
    return files,frozen,config


def streams():
    for seed,phases in [(491,[(503,True),(1009,False),(509,True)]),
                        (619,[(32,True),(32,False)]*16)]:
        rng = random.Random(seed)
        rows = []
        for count,favourable in phases:
            for _ in range(count):
                draw = rng.random()
                if draw < .15:
                    rows.append((-1,-1))
                elif favourable and draw >= .30:
                    rows.append((0,rng.randint(1,9)))
                else:
                    rows.append(tuple(sorted(rng.sample(range(1,128),2))))
        yield seed,phases,rows


def decisions(rows,config):
    # Independent replay. Yield the decision before consuming any outcome in its batch.
    shortcut = True
    for start in range(0,len(rows),32):
        yield shortcut
        batch = rows[start:start+32]
        hits = sum(i == 0 and j <= config['width'] for i,j in batch)
        if len(batch) == 32:
            if hits <= config['disable']:
                shortcut = False
            elif hits >= config['enable']:
                shortcut = True


def experiment(training,prior):
    files,frozen,config = assemble(training,prior)
    examples = list(hybrid.cases())
    failure = cursor.compare(files,examples)
    if failure:
        raise ValueError(failure)
    harness = (cost.HERE/'Stream.cs.txt').read_text()
    report = dict(config=config,priorHash=rooms.stamp(prior),clientHash=rooms.stamp(files),
                  harnessHash=rooms.stamp(harness),examplesHash=rooms.stamp(examples),
                  comparisons=len(examples),streams=[])
    benchmark = dict(files)
    benchmark['Frozen.cs'] = frozen['Search.cs'].replace('class Search','class Frozen')
    for seed,phases,rows in streams():
        program = harness.replace('START_ID',str(seed*1000)).replace('POSITIONS',','.join(map(str,rows)))
        trials = [cost.measure(benchmark,program) for _ in range(3)]
        timings = [trial.pop('ns') for trial in trials]
        result = trials[0]
        if any(trial != result for trial in trials):
            raise ValueError('Different execution environments or switch decisions')
        result['runs'] = timings
        result['ns'] = {name:median(t[name] for t in timings) for name in timings[0]}
        # Include a dummy future decision to observe switches at a complete final batch boundary.
        choices = list(decisions(rows+[(-1,-1)],config))
        changes = [32*i for i in range(1,len(choices)) if choices[i] != choices[i-1]]
        if changes != result['switches'] or result['shortcuts'] != sum(choices[i//32] for i in range(len(rows))):
            raise ValueError('Policy differs from independent replay')
        report['streams'].append(dict(result,seed=seed,phaseLengths=[n for n,_ in phases],
                                      positionsHash=rooms.stamp(rows)))
    report['digest'] = rooms.stamp(report)
    return report


def checked_client(training,prior,report):
    files,_,config = assemble(training,prior)
    record = dict(report)
    digest = record.pop('digest')
    if (digest != rooms.stamp(record) or record['config'] != config
            or record['priorHash'] != rooms.stamp(prior)
            or record['clientHash'] != rooms.stamp(files)
            or record['examplesHash'] != rooms.stamp(list(hybrid.cases()))
            or record['harnessHash'] != rooms.stamp((cost.HERE/'Stream.cs.txt').read_text())):
        raise ValueError('Stale adaptive evidence')
    return files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emit',type=Path)
    args = parser.parse_args()
    training = json.loads((cost.HERE/'training.json').read_text())
    prior = json.loads((cost.HERE/'holdout.json').read_text())
    if args.emit:
        files = checked_client(training,prior,json.loads((cost.HERE/'adaptive.json').read_text()))
        args.emit.mkdir(parents=True,exist_ok=False)
        rooms.write_client(files,args.emit)
    else:
        print(json.dumps(experiment(training,prior),indent=2))

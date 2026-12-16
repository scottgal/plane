"""Stop acting on unreliable forecasts, but keep scoring them after each block."""
import argparse
import json
from pathlib import Path
import random
from statistics import median

import adaptive
import cost
import cursor
import hybrid
import rooms


def read(name):
    return json.loads((cost.HERE/name).read_text())


def assemble():
    training,prior = read('training.json'),read('holdout.json')
    files,frozen,config = adaptive.assemble(training,prior)
    previous = read('adaptive.json')
    adaptive.checked_client(training,prior,previous)
    original = files.pop('Adaptive.cs')
    marker = '    private static (int, int)? Shortcut'
    _,found,tail = original.partition(marker)
    if not found or not tail.rstrip().endswith('}'):
        raise ValueError('Missing frozen shortcut')
    template = (cost.HERE/'Guarded.cs.txt').read_text()
    files['Guarded.cs'] = (template.replace('WIDTH',str(config['width']))
                           .replace('LOW',str(config['disable'])).replace('HIGH',str(config['enable']))
                           .replace('SHORTCUT',found+tail.rstrip()[:-1].rstrip()))
    files['Program.cs'] = files['Program.cs'].replace('new Adaptive()', 'new Guarded()')
    controls = {'Adaptive.cs':original,'Frozen.cs':frozen['Search.cs'].replace('class Search','class Frozen')}
    return files,controls,config,previous['digest']


def streams():
    scenarios = {
        'sustained': (811, [(515,True),(1011,False),(497,True)]),
        'alternating': (823, [(32,True),(32,False)]*24),
        'recovery': (837, [(32,True),(32,False)]*8+[(640,False),(512,True)]),
        'offset': (859, [(47,True),(47,False)]*20),
    }
    for label,(seed,phases) in scenarios.items():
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
        yield label,seed,rows


def replay(rows,config):
    forecast,paused = 'P',False
    errors,trace = [],[]
    for start in range(0,len(rows),32):
        trace.append(forecast+('!P' if paused else '.'+forecast))
        batch = rows[start:start+32]
        if len(batch) < 32:
            break
        hits = sum(i == 0 and j <= config['width'] for i,j in batch)
        if config['disable'] < hits < config['enable']:
            continue
        observed = 'P' if hits >= config['enable'] else 'D'
        errors.append(int(forecast != observed))
        if len(errors) >= 4:
            recent = sum(errors[-4:])
            if recent != 2:
                paused = recent > 2
        forecast = observed
    return dict(trace=trace,scored=len(errors),mistakes=sum(errors),
                pausedBlocks=sum(t[1]=='!' for t in trace),
                switches=sum(a[2]!=b[2] for a,b in zip(trace,trace[1:])),
                unguardedSwitches=sum(a[0]!=b[0] for a,b in zip(trace,trace[1:])))


def inputs():
    files,controls,config,parent = assemble()
    cases = list(hybrid.cases())
    harness = (cost.HERE/'GuardStream.cs.txt').read_text()
    record = dict(parent=parent,clientHash=rooms.stamp(files),controlsHash=rooms.stamp(controls),
                  harnessHash=rooms.stamp(harness),examplesHash=rooms.stamp(cases),comparisons=len(cases))
    return files,controls,config,cases,harness,record


def experiment():
    files,controls,config,cases,harness,record = inputs()
    failure = cursor.compare(files,cases)
    if failure:
        raise ValueError(failure)
    record['streams'] = {}
    for label,seed,rows in streams():
        program = harness.replace('START_ID',str(seed*1000)).replace('POSITIONS',','.join(map(str,rows)))
        expected = replay(rows,config)
        runs = []
        for _ in range(3):
            trial = cost.measure({**files,**controls},program)
            if trial.pop('trace') != expected['trace']:
                raise ValueError('Unexpected decision before block')
            runs.append(trial.pop('ns'))
            if record.setdefault('environment',trial) != trial:
                raise ValueError('Changed benchmark environment')
        ns = {k:median(sample[k] for sample in runs) for k in runs[0]}
        record['streams'][label] = dict(**expected,ns=ns,runs=runs,seed=seed,
                                        imports=len(rows),positionsHash=rooms.stamp(rows))
    record['digest'] = rooms.stamp(record)
    return record


def checked_client(report):
    files,_,config,_,_,expected = inputs()
    record = dict(report)
    digest = record.pop('digest')
    if digest != rooms.stamp(record) or any(record[key] != value for key,value in expected.items()):
        raise ValueError('Stale guarded evidence')
    for label,seed,rows in streams():
        trial = record['streams'][label]
        expected = dict(**replay(rows,config),seed=seed,imports=len(rows),positionsHash=rooms.stamp(rows))
        if any(trial[key] != value for key,value in expected.items()):
            raise ValueError('Changed workload or decision trace')
    return files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emit',type=Path)
    args = parser.parse_args()
    if args.emit:
        files = checked_client(read('guarded.json'))
        args.emit.mkdir(parents=True,exist_ok=False)
        rooms.write_client(files,args.emit)
    else:
        print(json.dumps(experiment(),indent=2))

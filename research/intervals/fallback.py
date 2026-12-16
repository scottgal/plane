"""Hold the pause rule constant and change only the search used during a pause."""
import argparse
import json
import math
from pathlib import Path
import random
from statistics import median

import cost
import cursor
import guarded
import hybrid
import rooms


def replace_once(source,old,new):
    if source.count(old) != 1:
        raise ValueError(f'Expected one template marker {old}')
    return source.replace(old,new)


def inputs():
    parent = guarded.read('guarded.json')
    files = guarded.checked_client(parent)
    config = guarded.read('adaptive.json')['config']
    threshold = math.ceil(64*config['breakEven'])
    original = files.pop('Guarded.cs')
    decision = 'Paused || Forecast'
    controls = {'Guarded.cs':original,'DictionaryGuard.cs':replace_once(
        original.replace('class Guarded','class DictionaryGuard'),decision,'!Paused && Forecast')}
    pooled = replace_once(original.replace('class Guarded','class PooledGuard'),decision,
                          'Paused ? pooledPrefix : Forecast')
    pooled = replace_once(pooled,'    private int seen', '''    private int previousHits;
    private bool pooledPrefix;
    private int seen''')
    files['PooledGuard.cs'] = replace_once(pooled,'            seen = hits = 0;',f'''            pooledPrefix = previousHits + hits >= {threshold};
            previousHits = hits;
            seen = hits = 0;''')
    files['Program.cs'] = replace_once(files['Program.cs'],'new Guarded()', 'new PooledGuard()')

    # Keep input construction, shuffled measurement and reporting identical to the parent.
    harness = (cost.HERE/'GuardStream.cs.txt').read_text()
    head,rest = harness.split('var policy = new Adaptive();')
    _,tail = rest.split('var times = ')
    before,after = tail.split('            "dictionary" => Search.Find,')
    _,end = after.split('            _ => new Guarded().Find')
    harness = head+(cost.HERE/'FallbackStream.cs.txt').read_text()+'var times = '+before+'''            "dictionary" => new DictionaryGuard().Find,
            "prefix" => new Guarded().Find,
            _ => new PooledGuard().Find'''+end
    cases = list(hybrid.cases())
    record = dict(parent=parent['digest'],threshold=threshold,clientHash=rooms.stamp(files),
                  controlsHash=rooms.stamp(controls),harnessHash=rooms.stamp(harness),
                  examplesHash=rooms.stamp(cases),comparisons=len(cases),tieredCompilation=False)
    return files,controls,harness,cases,config,record


def streams():
    # Paired experiments share the entire unstable period before opposite endings.
    for name,seed,blocks in [
        ('rare',901,[8,0]*24),
        ('frequent',911,[24,0]*24),
        ('changing',929,[8,0]*12+[24,0]*12),
    ]:
        for ending,hits in [('low',0),('high',24)]:
            rng = random.Random(seed)
            rows = []
            for count in blocks+[hits]*12:
                block = [(0,rng.randint(1,9)) for _ in range(count)]
                for _ in range(32-count):
                    block.append((-1,-1) if rng.random()<.15 else tuple(sorted(rng.sample(range(1,128),2))))
                rng.shuffle(block)
                rows.extend(block)
            yield name+'-'+ending,seed,rows


def replay(rows,config):
    trace = []
    for index,base in enumerate(guarded.replay(rows,config)['trace']):
        if base[1] == '!':
            prior = rows[index*32-64:index*32]
            rate = sum(i == 0 and j <= config['width'] for i,j in prior)/64
            trace.append(base+'D'+('P' if rate >= config['breakEven'] else 'D'))
        else:
            trace.append(base+base[0]*2)
    return dict(trace=trace,imports=len(rows),positionsHash=rooms.stamp(rows),
                pausedPrefix=trace_count(trace,'P'),pausedDictionary=trace_count(trace,'D'))


def trace_count(trace,choice):
    return sum(t[1]=='!' and t[-1]==choice for t in trace)


def experiment():
    files,controls,harness,cases,config,record = inputs()
    failure = cursor.compare(files,cases)
    if failure:
        raise ValueError(failure)
    record['streams'] = {}
    for name,seed,rows in streams():
        program = harness.replace('START_ID',str(seed*1000)).replace('POSITIONS',','.join(map(str,rows)))
        expected = replay(rows,config)
        runs = []
        for _ in range(3):
            trial = cost.measure({**files,**controls},program)
            if trial.pop('trace') != expected['trace']:
                raise ValueError('Different fallback decisions')
            runs.append(trial.pop('ns'))
            if record.setdefault('environment',trial) != trial:
                raise ValueError('Different benchmark environments')
        record['streams'][name] = dict(**expected,seed=seed,runs=runs,ns=medians(runs))
    record['digest'] = rooms.stamp(record)
    return record


def medians(runs):
    if len(runs) != 3:
        raise ValueError('Expected three runs')
    return {key:median(run[key] for run in runs) for key in ('prefix','dictionary','pooled')}


def checked_client(report):
    files,_,_,_,config,expected = inputs()
    record = dict(report)
    if record.pop('digest') != rooms.stamp(record) or any(record[k]!=v for k,v in expected.items()):
        raise ValueError('Stale fallback evidence')
    for name,seed,rows in streams():
        trial = record['streams'][name]
        checks = dict(**replay(rows,config),seed=seed,ns=medians(trial['runs']))
        if any(trial[k]!=v for k,v in checks.items()):
            raise ValueError('Changed fallback decisions or measurements')
    return files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emit',type=Path)
    args = parser.parse_args()
    if args.emit:
        files = checked_client(guarded.read('fallback.json'))
        args.emit.mkdir(parents=True,exist_ok=False)
        rooms.write_client(files,args.emit)
    else:
        print(json.dumps(experiment(),indent=2))

"""Fit a first-row prefix, freeze its source, then challenge it on separate imports."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random

import cost
import cursor
import hybrid
import rooms

SIZE = 128
COUNT = 1000
TRAIN = 73
HOLDOUT = 151
SHIFT = 271
CONTROLS = ('dictionary','cursor','prefix1','prefix4','prefix16')


def sample(seed):
    rng = random.Random(seed)
    rows = []
    for _ in range(COUNT):
        draw = rng.random()
        if draw < .15:
            rows.append((-1,-1))
        elif draw < .30 or seed == SHIFT:
            rows.append(tuple(sorted(rng.sample(range(1,SIZE),2))))
        else:
            rows.append((0,rng.randint(1,9)))
    return rows


def candidates(rows):
    # A wider shortcut can only catch more training matches at an observed first-row index.
    widths = sorted({j for i,j in rows if i == 0})
    return ['dictionary']+[f'prefix{width}' for width in widths]


def client(name):
    if name in cost.NAMES:
        return cost.assemble(name)
    return hybrid.prefix_client(int(name.removeprefix('prefix')))


def harness():
    return (cost.HERE/'Cutover.cs.txt').read_text()


def measure(seed,names):
    rows = sample(seed)
    files = {'References.csproj':cursor.project()}
    methods = []
    for name in names:
        source = client(name)
        if 'PairCursor.cs' in source:
            files['PairCursor.cs'] = source['PairCursor.cs']
        # Only the class name changes to let all candidates share a process.
        files[name+'.cs'] = source['Search.cs'].replace('class Search','class Search_'+name)
        methods.append('{"'+name+'", Search_'+name+'.Find}')
    program = (harness().replace('POSITIONS',','.join(map(str,rows)))
               .replace('START_ID',str(seed*COUNT)).replace('METHODS',','.join(methods)))
    result = cost.measure(files,program)
    counts = Counter('unique' if i < 0 else ('otherRow' if i else 'firstRow') for i,j in rows)
    return dict(result,seed=seed,positionsHash=rooms.stamp(rows),counts=counts)


def winner(times):
    return min(times,key=lambda name:(times[name],name))


def train():
    training = measure(TRAIN,candidates(sample(TRAIN)))
    choice = winner(training['ns'])
    files = client(choice)
    examples = list(hybrid.cases())
    failure = cursor.compare(files,examples)
    if failure:
        raise ValueError(failure)
    result = dict(training=training,choice=choice,clientHash=rooms.stamp(files),
                  examplesHash=rooms.stamp(examples),comparisons=len(examples),
                  harnessHash=rooms.stamp(harness()))
    result['digest'] = rooms.stamp(result)
    return result


def frozen(record):
    data = dict(record)
    digest = data.pop('digest')
    training = data['training']
    if (rooms.stamp(data) != digest or training['seed'] != TRAIN
            or training['positionsHash'] != rooms.stamp(sample(TRAIN))
            or set(training['ns']) != set(candidates(sample(TRAIN)))
            or data['choice'] != winner(training['ns'])
            or data['harnessHash'] != rooms.stamp(harness())
            or data['examplesHash'] != rooms.stamp(list(hybrid.cases()))):
        raise ValueError('Changed training evidence')
    files = client(data['choice'])
    if rooms.stamp(files) != data['clientHash']:
        raise ValueError('Changed chosen source')
    return files


def evaluate(record):
    frozen(record)
    names = list(dict.fromkeys((*CONTROLS,record['choice'])))
    result = dict(trainingDigest=record['digest'],choice=record['choice'],
                  clients={name:rooms.stamp(client(name)) for name in names})
    for label,seed in [('holdout',HOLDOUT),('shift',SHIFT)]:
        trial = measure(seed,names)
        if any(record['training'][key] != trial[key] for key in ('runtime','architecture','os')):
            raise ValueError('Changed benchmark environment')
        result[label] = dict(trial,fastest=winner(trial['ns']))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frozen',type=Path)
    parser.add_argument('--emit',type=Path)
    args = parser.parse_args()
    if args.frozen:
        record = json.loads(args.frozen.read_text())
        if args.emit:
            files = frozen(record)
            args.emit.mkdir(parents=True,exist_ok=False)
            rooms.write_client(files,args.emit)
        else:
            print(json.dumps(evaluate(record),indent=2))
    elif args.emit:
        parser.error('Supply a frozen training record')
    else:
        print(json.dumps(train(),indent=2))

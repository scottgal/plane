"""Retrieve verified turnaround source by exact gap and a covering window."""
import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import rooms
import shifts
import turnaround

DEFAULT = rooms.ROOMS/'catalogue.json'


def learn(gap, window):
    result, files = turnaround.analyse(gap,derive=True,window=window)
    source = files.get('Turnaround.cs') or shifts.render(result['search']['outwardSlots'])
    return dict(gapSlots=gap,through=window,source=source,proofHash=result['proofHash'],
                clientHash=result['clientHash'],parent=result['parent'],checks=result['checks'])


def validate(entry):
    gap, bound, source = entry['gapSlots'], entry['through'], entry['source']
    client, _ = turnaround.assemble(gap,bound,source)
    proof = turnaround.proof_inputs(gap,bound,source)
    required = ('WithinBounds','SameDecision','ExtendBeforeRanking')
    if (any(entry['checks'].get(k) != 'proved' for k in required)
            or entry['parent'] != client['parent'] or entry['clientHash'] != client['clientHash']
            or entry['proofHash'] != rooms.stamp(proof)):
        raise ValueError('Stale or incomplete turnaround evidence')


def read(path):
    saved = json.loads(path.read_text())
    if saved['digest'] != rooms.stamp(saved['entries']):
        raise ValueError('Changed catalogue')
    return saved['entries']


def save(path, entries):
    for entry in entries:
        validate(entry)
    data = dict(entries=entries,digest=rooms.stamp(entries))
    with NamedTemporaryFile('w',dir=path.parent,delete=False) as tmp:
        tmp.write(json.dumps(data,indent=2)+'\n')
    Path(tmp.name).replace(path)


def resolve(gap, window, path=DEFAULT, *, allow_search=False):
    turnaround.validate(gap,window)
    entries = read(path)
    matches = [e for e in entries if e['gapSlots'] == gap and e['through'] >= window]
    if matches:
        entry = min(matches,key=lambda e:e['through'])
        validate(entry)
        route = 'retrieved'
    elif allow_search:
        entry = learn(gap,window)
        save(path,entries+[entry])
        route = 'derived'
    else:
        return dict(status='outsideEvidence',gapSlots=gap,slots=window),None
    client, files = turnaround.assemble(gap,window,entry['source'])
    client.update(route=route,verifiedThrough=entry['through'],proofHash=entry['proofHash'])
    return client,files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalogue',type=Path,default=DEFAULT)
    parser.add_argument('--slots',type=int,default=2,help='turnaround in five-minute slots')
    parser.add_argument('--window',type=int,default=2016)
    parser.add_argument('--emit',type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--rebuild',action='store_true',help='regenerate the three research entries')
    mode.add_argument('--learn',action='store_true',help='derive and save a missing entry')
    args = parser.parse_args()
    if args.rebuild:
        save(args.catalogue,[learn(2,shifts.MAX_WINDOW),learn(2016,2016),learn(2016,2017)])
    else:
        decision, files = resolve(args.slots,args.window,args.catalogue,allow_search=args.learn)
        if args.emit and files:
            args.emit.mkdir(parents=True,exist_ok=False)
            rooms.write_client(files,args.emit)
        print(json.dumps(decision,indent=2))
        if not files:
            raise SystemExit(1)

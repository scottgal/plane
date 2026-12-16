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
    composition = entry.get('composition')
    if composition and (composition['overlapProof'] != client['adapterProof']
                        or composition['adjustmentHash'] != rooms.stamp(source)):
        raise ValueError('Stale child evidence')
    required = ('WithinBounds','SameDecision','ExtendBeforeRanking')
    if (any(entry['checks'].get(k) != 'proved' for k in required)
            or entry['parent'] != client['parent'] or entry['clientHash'] != client['clientHash']
            or entry['proofHash'] != rooms.stamp(proof)):
        raise ValueError('Stale or incomplete turnaround evidence')


def read_data(path):
    saved = json.loads(path.read_text())
    payload = saved['entries'] if 'parents' not in saved else {
        'entries':saved['entries'], 'parents':saved['parents']}
    if saved['digest'] != rooms.stamp(payload):
        raise ValueError('Changed catalogue')
    return saved


def read(path):
    return read_data(path)['entries']


def save(path, entries, *, parents=None):
    for entry in entries:
        validate(entry)
    if parents is None:
        parents = read_data(path).get('parents',{}) if path.exists() else {}
    _write(path,entries,parents)


def save_parent(path,key,record):
    saved = read_data(path)
    parents = saved.get('parents',{})
    parents[key] = record
    _write(path,saved['entries'],parents)


def _write(path,entries,parents):
    data = dict(entries=entries)
    if parents:
        data['parents'] = parents
    data['digest'] = rooms.stamp(data if parents else entries)
    with NamedTemporaryFile('w',dir=path.parent,delete=False) as tmp:
        tmp.write(json.dumps(data,indent=2)+'\n')
    Path(tmp.name).replace(path)


def extend(entries,gap,window):
    attempts = []
    seen = set()
    for old in sorted(entries,key=lambda e:e['through'],reverse=True):
        if old['gapSlots'] != gap or old['source'] in seen:
            continue
        validate(old)
        source = old['source']
        seen.add(source)
        evidence = turnaround.check(gap,window,source,allow_refutation=True)
        status = evidence['checks']['ExtendBeforeRanking']
        attempt = dict(previousProof=old['proofHash'],proofHash=evidence['proofHash'],status=status)
        attempts.append(attempt)
        if status == 'refuted':
            attempt['pair'] = evidence['replayed']['ExtendBeforeRanking'][0]
            continue
        client,_ = turnaround.assemble(gap,window,source)
        return dict(old,through=window,clientHash=client['clientHash'],
                    proofHash=evidence['proofHash'],checks=evidence['checks']), attempts
    return None, attempts


def resolve(gap, window, path=DEFAULT, *, allow_search=False, recheck_only=False):
    turnaround.validate(gap,window)
    entries = read(path)
    attempts = []
    matches = [e for e in entries if e['gapSlots'] == gap and e['through'] >= window]
    if matches:
        entry = min(matches,key=lambda e:e['through'])
        validate(entry)
        route = 'retrieved'
    elif allow_search or recheck_only:
        entry, attempts = extend(entries,gap,window)
        if entry is None and recheck_only:
            return dict(status='outsideEvidence',gapSlots=gap,slots=window,rechecks=attempts),None
        if entry is None:
            entry = learn(gap,window)
            route = 'derived'
        else:
            route = 'reverified'
        save(path,entries+[entry])
    else:
        return dict(status='outsideEvidence',gapSlots=gap,slots=window),None
    client, files = turnaround.assemble(gap,window,entry['source'])
    client.update(route=route,verifiedThrough=entry['through'],proofHash=entry['proofHash'])
    if 'composition' in entry:
        client['composition'] = entry['composition']
    if attempts:
        client['rechecks'] = attempts
    return client,files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--catalogue',type=Path,default=DEFAULT)
    parser.add_argument('--slots',type=int,default=2,help='turnaround in five-minute slots')
    parser.add_argument('--window',type=int,default=2016)
    parser.add_argument('--emit',type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--rebuild',action='store_true',help='regenerate the three research entries')
    mode.add_argument('--learn',action='store_true',help='recheck existing source before deriving a missing entry')
    args = parser.parse_args()
    if args.rebuild:
        save(args.catalogue,[learn(2,shifts.MAX_WINDOW),learn(2016,2016),learn(2016,2017)],parents={})
    else:
        decision, files = resolve(args.slots,args.window,args.catalogue,allow_search=args.learn)
        if args.emit and files:
            args.emit.mkdir(parents=True,exist_ok=False)
            rooms.write_client(files,args.emit)
        print(json.dumps(decision,indent=2))
        if not files:
            raise SystemExit(1)

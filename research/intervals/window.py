"""Find the first wider schedule that invalidates a verified turnaround adapter."""
import argparse
import json

import rooms
import shifts
import turnaround


def recheck(adapter, gap, window, expected, prover):
    proof = turnaround.proof_inputs(gap,window,adapter)
    report = rooms.compiled_report(proof,prover)
    rows = {row['method']:row for row in report['checks']}
    for name in ('WithinBounds','SameDecision'):
        if rows[name]['status'] != 'proved':
            raise ValueError(report)
    row = rows['ExtendBeforeRanking']
    if row['status'] != expected:
        raise ValueError(report)
    result = dict(window=window,proofHash=rooms.stamp(proof),status=expected)
    if expected == 'refuted':
        if 'replay #1 confirmed (returned false)' not in row['replays']:
            raise ValueError(row)
        args = row['problems'][0]['counterexample']
        values = {arg.split()[0]:int(arg.split()[2]) for arg in args}
        result['replayed'] = [values[k] for k in 'setu']
    return result


def audit(gap, limit=shifts.MAX_WINDOW, prover='dotnet-prove'):
    shifts.validate_window(limit)
    base, files = turnaround.analyse(gap,prover,derive=True)
    offsets = base['search']['outwardSlots']
    candidate = shifts.render(offsets)
    if files.get('Turnaround.cs',candidate) != candidate:
        raise ValueError('Adapter differs from the verified source')
    pair = shifts.counterexample(offsets,gap,limit,earliest=True)
    last = max(pair[1],pair[3])-1 if pair else limit
    if last < base['slots']:
        raise ValueError('Search contradicts the original proof')
    # Every shorter window is a subset of this domain.
    valid = recheck(candidate,gap,last,'proved',prover)
    result = dict(gapSlots=gap,baseWindow=base['slots'],baseProof=base['proofHash'],
                  offsets=offsets,limit=limit,verifiedThrough=valid,firstFailure=None)
    if pair:
        failure = recheck(candidate,gap,last+1,'refuted',prover)
        result['firstFailure'] = dict(failure,endpoints=list(pair))
        repaired, _ = turnaround.analyse(gap,prover,derive=True,window=last+1)
        result['replacement'] = dict(window=last+1,offsets=repaired['search']['outwardSlots'],
                                     proofHash=repaired['proofHash'],clientHash=repaired['clientHash'])
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slots',type=int,default=2016,help='turnaround in five-minute slots')
    parser.add_argument('--limit',type=int,default=shifts.MAX_WINDOW)
    args = parser.parse_args()
    print(json.dumps(audit(args.slots,args.limit),indent=2))

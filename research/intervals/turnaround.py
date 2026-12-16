"""Test information loss separately from the suitability of a specific decision."""
import argparse
import json
from pathlib import Path
import rooms as r
import shifts


def proof_inputs(gap, window, adapter):
    proof = r.proof_files(r.load()['entry'])
    proof['Turnaround.cs'] = adapter
    spec = (r.ROOMS/'TurnaroundProof.cs.txt').read_text()
    proof['TurnaroundProof.cs'] = spec.replace('REQUIRED',str(gap)).replace('WINDOW',str(window))
    return proof


def validate(gap,window):
    shifts.validate_window(window)
    if type(gap) is not int or not 0 <= gap <= 2016:
        raise ValueError('Expected 0 to 2016 five-minute slots')


def assemble(gap,window,adapter,derived=True):
    validate(gap,window)
    decision, files = r._lookup_slots(r.load(),5,window,True,window//288 if window%288 == 0 else None)
    if gap:
        files['Turnaround.cs'] = adapter
        files['Rooms.cs'] = files['Rooms.cs'].replace('return Rank.Clash(', 'return Turnaround.Clash(')
        if 'return Turnaround.Clash(' not in files['Rooms.cs']:
            raise ValueError('Unknown caller shape')
        decision['adapter'] = 'shiftThenRank' if derived else 'extendThenRank'
    decision.update(gapSlots=gap,clientHash=r.stamp(files))
    return decision, files


def analyse(gap, prover='dotnet-prove', *, derive=False, window=2016):
    validate(gap,window)
    decision = {}
    if derive:
        decision['search'] = shifts.derive(gap,window)
        adapter = shifts.render(decision['search']['outwardSlots'])
    else:
        adapter = (r.ROOMS/'Turnaround.cs.txt').read_text().replace('GAP',str(gap))
    decision.update(check(gap,window,adapter,prover))
    client, files = assemble(gap,window,adapter,derive)
    decision.update(client)
    return decision, files


def check(gap,window,adapter,prover='dotnet-prove',*,allow_refutation=False):
    validate(gap,window)
    proof = proof_inputs(gap,window,adapter)
    report = r.compiled_report(proof,prover)
    checks = {row['method']:row for row in report['checks']}
    required = {'WithinBounds','SameDecision'}
    if (set(checks) != required | {'RanksSuffice','OriginalDecision','ExtendBeforeRanking'}
            or any(checks[name]['status'] != 'proved' for name in required)):
        raise ValueError(report)
    if not allow_refutation and checks['ExtendBeforeRanking']['status'] != 'proved':
        raise ValueError(report)
    witnesses = {}
    for name in ('RanksSuffice','OriginalDecision','ExtendBeforeRanking'):
        row = checks[name]
        if row['status'] == 'proved':
            continue
        if row['status'] != 'refuted' or 'replay #1 confirmed (returned false)' not in row['replays']:
            raise ValueError(row)
        args = row['problems'][0]['counterexample']
        values = {item.split()[0]:int(item.split()[2]) for item in args}
        witnesses[name] = [[values[k] for k in keys] for keys in
                           (['setu','wxyz'] if name == 'RanksSuffice' else ['setu'])]
    return dict(proofHash=r.stamp(proof),
                checks={key:row['status'] for key,row in checks.items()},replayed=witnesses)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--slots',type=int,default=2,help='required gap in five-minute slots')
    parser.add_argument('--derive',action='store_true',help='learn the shifts using Z3')
    parser.add_argument('--window',type=int,default=2016,help='window length in five-minute slots')
    parser.add_argument('--emit',type=Path)
    args = parser.parse_args()
    decision, files = analyse(args.slots,derive=args.derive,window=args.window)
    if args.emit:
        args.emit.mkdir(parents=True,exist_ok=False)
        r.write_client(files,args.emit)
    print(json.dumps(decision,indent=2))

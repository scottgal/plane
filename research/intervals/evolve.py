"""Learn probes from the previous audit, then challenge them with separate clients."""
import argparse
import json

import cost
import cursor
import fingerprint
import guarded
import hybrid
import prompt
import rooms


def learn(index,audit):
    parent,probes,suite = fingerprint.training()
    historical = dict(parent=parent['digest'],contract=prompt.parse(prompt.REFERENCE_INTENT),
                      sources=index['sources'],probes=len(probes),probeHash=rooms.stamp(probes))
    matches = fingerprint.match(index,probes,historical)['needsVerification']
    record = dict(audit)
    digest = record.pop('digest')
    failures = record['failures']
    if (digest!=rooms.stamp(record) or record['index']!=index['digest']
            or record['suiteHash']!=rooms.stamp(suite) or record['examples']!=len(suite)
            or not set(failures)<=set(index['sources'])
            or record['missed']!=sorted(set(matches)&set(failures))
            or record['falseRejections'] or set(index['sources'])-set(matches)-set(failures)):
        raise ValueError('Inconsistent parent audit')
    witnesses = set()
    for name in record['missed']:
        failure = failures[name]
        i = failure['case']
        if (type(i)!=int or not 0<=i<len(suite) or suite[i]!=(failure['line'],failure['expected'])
                or failure['actual']==failure['expected'] or suite[i] in probes):
            raise ValueError('Invalid collision witness')
        witnesses.add(i)
    return probes,probes+[suite[i] for i in sorted(witnesses)],suite


def fresh():
    # Related implementations of the same contract, disjoint from the original sources.
    for width in (4,16):
        yield 'prefix'+str(width),hybrid.prefix_client(width)
    for name,op in [('cursorZeros',"TrimStart('0')"),('cursorSpaces','Trim()')]:
        files = cost.assemble('cursor')
        files['Search.cs'] = files['Search.cs'].replace('left, right,',f'left.{op}, right.{op},')
        yield name,files
    for name,op in [('dropTrailing','TrimEnd'),('dropLeading','TrimStart')]:
        files = cost.assemble('cursor')
        files['Program.cs'] = files['Program.cs'].replace('line.Split(',f"line.{op}('\\t').Split(")
        yield name,files
    files = hybrid.prefix_client(4)
    files['Search.cs'] = files['Search.cs'].replace('StringComparison.Ordinal','StringComparison.OrdinalIgnoreCase')
    yield 'foldPrefix',files


def inputs():
    old = guarded.read('fingerprints.json')
    audit = guarded.read('fingerprint-audit.json')
    base,probes,suite = learn(old,audit)
    clients = dict(fingerprint.candidates())
    new = dict(fresh())
    sources = {name:rooms.stamp(files) for name,files in {**clients,**new}.items()}
    training = {r['sourceHash'] for r in guarded.read('mutations.json')['variants'].values()}
    if (set(clients)&set(new) or len(set(sources.values()))!=len(sources)
            or {sources[k] for k in new} & (training|set(old['sources'].values()))):
        raise ValueError('Expected distinct fresh sources')
    metadata = dict(parent=old['digest'],audit=audit['digest'],contract=old['contract'],
                    sources=sources,probes=len(probes),probeHash=rooms.stamp(probes),fresh=list(new))
    return old,base,probes,suite,{**clients,**new},metadata


def observe(files,probes,base,old):
    if probes[:len(base)]!=base:
        raise ValueError('Prior probes must be an unchanged prefix')
    key = rooms.stamp(files)
    previous = next((old['outputs'][k] for k,h in old['sources'].items() if h==key),[])
    pending = probes[len(previous):]
    return previous+(cursor.responses(files,pending) if pending else [])


def index(clean=False):
    old,base,probes,_,clients,record = inputs()
    record['outputs'] = {name:cursor.responses(files,probes) if clean else observe(files,probes,base,old)
                         for name,files in clients.items()}
    return dict(record,digest=rooms.stamp(record))


def lookup(record):
    _,base,probes,_,_,metadata = inputs()
    result = fingerprint.match(record,probes,metadata)
    result['previousMatches'] = [name for name,answers in record['outputs'].items()
                                 if answers[:len(base)]==[v for _,v in base]]
    return result


def audit(record):
    result = lookup(record)
    _,_,_,suite,clients,metadata = inputs()
    failures = {}
    for name,files in clients.items():
        mismatch = cursor.compare(files,suite)
        if mismatch:
            failures[name] = dict(mismatch,line=suite[mismatch['case']][0])
    report = dict(index=record['digest'],suiteHash=rooms.stamp(suite),examples=len(suite),failures=failures)
    for label,group in [('previous',set(clients)-set(metadata['fresh'])),('fresh',set(metadata['fresh']))]:
        before = group.intersection(result['previousMatches'])
        after = group.intersection(result['needsVerification'])
        report[label] = dict(candidates=len(group),before=sorted(before),after=sorted(after),
                             missed=sorted(after.intersection(failures)),
                             falseRejections=sorted(group-after-set(failures)))
    return dict(report,digest=rooms.stamp(report))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--extend',action='store_true')
    modes.add_argument('--clean',action='store_true')
    modes.add_argument('--audit',action='store_true')
    args = parser.parse_args()
    if args.extend or args.clean:
        result = index(clean=args.clean)
    else:
        saved = guarded.read('evolved.json')
        result = audit(saved) if args.audit else lookup(saved)
    print(json.dumps(result,indent=2))

"""Use a frozen set of distinguishing examples to shortlist duplicate-search clients."""
import argparse
import json

import cost
import cursor
import guarded
import hybrid
import mutations
import prompt
import rooms


def training():
    record = guarded.read('mutations.json')
    selected = mutations.checked_examples(record)
    baseline,invoice,fresh = mutations.corpus()
    known = baseline+invoice
    # One recorded witness per fault already exposed before probe generation.
    indices = sorted({v['firstDifference']['index'] for v in record['variants'].values()
                      if v['baseline'] or v['invoice']})
    probes = [known[i] for i in indices]+list(selected.items())
    return record,probes,known+fresh


def candidates():
    yield 'cursor',cost.assemble('cursor')
    yield 'prefix1',hybrid.prefix_client(1)
    yield 'prefix9',hybrid.prefix_client(9)
    yield 'slice',hybrid.assemble('slice')
    for name,change in [('foldCase','StringComparison.OrdinalIgnoreCase'),
                        ('culture','StringComparison.InvariantCulture')]:
        files = cost.assemble('cursor')
        files['Search.cs'] = files['Search.cs'].replace('StringComparison.Ordinal',change)
        yield name,files
    for name,operation in [('trim','Trim()'),('stripZeros',"TrimStart('0')"),
                           ('shortKey','Substring(0, Math.Min(12, values[j].Length))')]:
        files = cost.assemble('dictionary')
        files['Search.cs'] = files['Search.cs'].replace('values[j]','values[j].'+operation)
        yield name,files
    files = cost.assemble('dictionary')
    files['Program.cs'] = files['Program.cs'].replace("line.Split('\\t')",
                                                     "line.Split('\\t', StringSplitOptions.RemoveEmptyEntries)")
    yield 'skipEmpty',files


def inputs():
    parent,probes,suite = training()
    clients = dict(candidates())
    hashes = {name:rooms.stamp(files) for name,files in clients.items()}
    seen = {row['sourceHash'] for row in parent['variants'].values()}
    if seen.intersection(hashes.values()) or len(set(hashes.values()))!=len(clients):
        raise ValueError('Expected distinct held-out sources')
    metadata = dict(parent=parent['digest'],contract=prompt.parse(prompt.REFERENCE_INTENT),
                    sources=hashes,probes=len(probes),probeHash=rooms.stamp(probes))
    return clients,probes,suite,metadata


def signature(probes,answers):
    return rooms.stamp(dict(probes=rooms.stamp(probes),answers=answers))


def index():
    clients,probes,_,record = inputs()
    record['outputs'] = {name:cursor.responses(files,probes) for name,files in clients.items()}
    return dict(record,digest=rooms.stamp(record))


def shortlist(record):
    _,probes,_,metadata = inputs()
    return match(record,probes,metadata)


def match(record,probes,metadata):
    data = dict(record)
    digest = data.pop('digest')
    outputs = data.pop('outputs')
    if digest!=rooms.stamp(dict(data,outputs=outputs)) or data!=metadata or set(outputs)!=set(data['sources']):
        raise ValueError('Stale fingerprint index')
    expected = [answer for _,answer in probes]
    target = signature(probes,expected)
    matches,rejected = [],{}
    for name,answers in outputs.items():
        if not isinstance(answers,list) or len(answers)!=len(probes) or any(type(a)!=str for a in answers):
            raise ValueError('Incomplete probe responses')
        if signature(probes,answers)==target:
            matches.append(name)
        else:
            i = next(i for i,answer in enumerate(answers) if answer!=expected[i])
            rejected[name] = dict(probe=i,expected=expected[i],actual=answers[i])
    return dict(index=digest,signature=target,needsVerification=matches,rejected=rejected)


def verify(record,*,all_candidates=False):
    selection = shortlist(record)
    clients,_,suite,_ = inputs()
    tested = list(clients) if all_candidates else selection['needsVerification']
    failures = {}
    for name in tested:
        mismatch = cursor.compare(clients[name],suite)
        if mismatch:
            failures[name] = dict(mismatch,line=suite[mismatch['case']][0])
    if not all_candidates:
        return dict(index=record['digest'],suiteHash=rooms.stamp(suite),examples=len(suite),
                    tested=tested,failures=failures,
                    passed={name:record['sources'][name] for name in tested if name not in failures})
    report = dict(index=record['digest'],suiteHash=rooms.stamp(suite),examples=len(suite),
                  failures=failures,missed=sorted(set(failures).intersection(selection['needsVerification'])),
                  falseRejections=sorted(set(selection['rejected'])-set(failures)))
    return dict(report,digest=rooms.stamp(report))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--index',action='store_true',help='Compile each client and collect probe answers')
    mode.add_argument('--verify',action='store_true',help='Run the full suite on the shortlist only')
    mode.add_argument('--audit',action='store_true',help='Run the full suite on all clients, including rejections')
    args = parser.parse_args()
    if args.index:
        result = index()
    else:
        saved = guarded.read('fingerprints.json')
        result = verify(saved,all_candidates=args.audit) if args.verify or args.audit else shortlist(saved)
    print(json.dumps(result,indent=2))

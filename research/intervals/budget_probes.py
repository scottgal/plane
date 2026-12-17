"""Keep historical answer distinctions while fitting new witnesses into 16 probes."""
import argparse
from itertools import combinations
import json

import cursor
import evolve
import guarded
import mutations
import probe_family
import rooms


def training():
    record = guarded.read('family-results.json')
    misses = probe_family.checked(record)['positions']['missed']
    _,family,suite,answers,groups,_ = probe_family.inputs()
    base = groups['positions']
    extra = [record['failures'][name]['line'] for name in misses]
    pool = list(dict.fromkeys(base+extra))
    prior = evolve.inputs()[4]
    clients = {**dict(mutations.variants()),**prior,**family}
    if len(clients)!=len(dict(mutations.variants()))+len(prior)+len(family):
        raise ValueError('Repeated name in replay')
    cases = [(line,mutations.oracle(line)) for line in pool]
    if any(answers[line]!=mutations.oracle(line) for line in base):
        raise ValueError('Changed baseline')
    return clients,suite,cases,dict(parent=record['digest'],budget=len(base),pool=pool,
                                  suiteHash=rooms.stamp(suite),oracle=[v for _,v in cases])


def observe(clients,suite,cases):
    outputs,failures = {},{}
    for name,files in clients.items():
        # These clients process independent lines. Run the audit after the probes.
        answers = cursor.responses(files,cases+suite)
        outputs[name] = answers[:len(cases)]
        for index,((line,expected),actual) in enumerate(zip(suite,answers[len(cases):])):
            if actual!=expected:
                failures[name] = dict(case=index,line=line,expected=expected,actual=actual)
                break
    return dict(sources={name:rooms.stamp(files) for name,files in clients.items()},
                outputs=outputs,failures=failures)


def replay():
    clients,suite,cases,meta = training()
    record = dict(**meta,**observe(clients,suite,cases))
    return dict(record,digest=rooms.stamp(record))


def validate(record,clients,suite,meta):
    data = dict(record)
    digest = data.pop('digest')
    if (digest!=rooms.stamp(data) or any(data[k]!=v for k,v in meta.items())
            or data['sources']!={name:rooms.stamp(files) for name,files in clients.items()}
            or set(data['outputs'])!=set(clients) or not set(data['failures'])<=set(clients)):
        raise ValueError('Stale probe measurements')
    for row in data['outputs'].values():
        if (not isinstance(row,list) or len(row)!=len(meta['pool'])
                or not all(type(v)==str for v in row)):
            raise ValueError('Incomplete probe responses')
    for failure in data['failures'].values():
        i = failure['case']
        if (type(i)!=int or not 0<=i<len(suite) or suite[i]!=(failure['line'],failure['expected'])
                or failure['actual']==failure['expected']):
            raise ValueError('Invalid audit failure')


def optimise(pool,budget,outputs,oracle):
    # Distinguish every pair of clients, including two different wrong answers.
    if not 0<budget<=len(pool):
        raise ValueError('Bad budget')
    rows = [oracle,*outputs.values()]
    pairs = list(combinations(range(len(rows)),2))
    separates = [{(a,b) for a,b in pairs if rows[a][i]!=rows[b][i]} for i in range(len(pool))]
    baseline = set().union(*separates[:budget])
    best = None
    examined = feasible = 0
    for indices in combinations(range(len(pool)),budget):
        examined += 1
        covered = set().union(*(separates[i] for i in indices))
        if not baseline<=covered:
            continue
        feasible += 1
        new = sum(i>=budget for i in indices)
        size = sum(len(pool[i].encode()) for i in indices)
        score = (sum(a==0 for a,b in covered),len(covered),-new,-size)
        if best is None or score>best[0]:
            best = score,indices
    score,indices = best
    return dict(indices=list(indices),examined=examined,feasible=feasible,
                priorPairs=len(baseline),retainedPairs=score[1],rejected=score[0],
                allPairs=len(set().union(*separates)))


def freeze():
    clients,suite,cases,meta = training()
    record = guarded.read('budget-replay.json')
    validate(record,clients,suite,meta)
    choice = optimise(meta['pool'],meta['budget'],record['outputs'],meta['oracle'])
    plan = dict(replay=record['digest'],**choice)
    return dict(plan,digest=rooms.stamp(plan))


def compare(record,plan):
    budget = record['budget']
    groups = dict(original=list(range(budget)),extended=list(range(len(record['pool']))),
                  replaced=plan['indices'])
    results = {}
    for group,indices in groups.items():
        matches = {name for name,row in record['outputs'].items()
                   if all(row[i]==record['oracle'][i] for i in indices)}
        results[group] = dict(probes=len(indices),matches=len(matches),
                              missed=sorted(matches.intersection(record['failures'])),
                              falseRejections=sorted(set(record['outputs'])-matches-set(record['failures'])))
    return results


def challenge():
    # Stress the frozen replacement with related corner cases, including dropped probes.
    import hybrid
    yield 'prefix3',hybrid.prefix_client(3)
    yield 'prefix7',hybrid.prefix_client(7)
    for name,condition in [
            ('skipLast','values.SkipLast(1).Any(v => v == "")'),
            ('skipMiddle','values.Length > 0 && (values.First() == "" || values.Last() == "")'),
            ('trimSpaces','values.Any(v => v.Trim().Length == 0)'),
            ('multiple','values.Count(v => v == "") % 2 != 0'),
            ('afterDuplicate','values.Any(v => v == "") && !(values.Length >= 2 && values[0] == values[1] && values[0] != "")'),
            ('lastAfterMatch','values.Any(v => v == "") && !(values.Length >= 3 && values[^1] == "" && values[0] == values[1] && values[0] != "")')]:
        files = hybrid.prefix_client(3)
        files['Program.cs'] = files['Program.cs'].replace('values.Any(value => value.Length == 0)',condition)
        yield name,files
    files = hybrid.prefix_client(3)
    files['Search.cs'] = files['Search.cs'].replace('StringComparison.Ordinal)',
        'values.Length == 2 ? StringComparison.OrdinalIgnoreCase : StringComparison.Ordinal)')
    yield 'foldTwo',files


def holdout_inputs():
    plan = guarded.read('budget-plan.json')
    if plan!=freeze():
        raise ValueError('Changed optimisation plan')
    previous,suite,cases,meta = training()
    clients = dict(challenge())
    known = {rooms.stamp(files) for files in previous.values()}
    hashes = {rooms.stamp(files) for files in clients.values()}
    if len(hashes)!=len(clients) or known & hashes or set(clients)&set(previous):
        raise ValueError('Expected new challenge sources')
    return clients,suite,cases,dict(meta,plan=plan['digest'])


def holdout():
    clients,suite,cases,meta = holdout_inputs()
    record = dict(**meta,**observe(clients,suite,cases))
    return dict(record,digest=rooms.stamp(record))


def minimum(rows,*,oracle_only=False):
    # Post-hoc lower bound within this pool. A singleton witness forces its probe.
    pairs = ((0,j) for j in range(1,len(rows))) if oracle_only else combinations(range(len(rows)),2)
    witnesses = {frozenset(k for k,(x,y) in enumerate(zip(rows[i],rows[j])) if x!=y)
                 for i,j in pairs}
    witnesses.discard(frozenset())
    required = {next(iter(w)) for w in witnesses if len(w)==1}
    optional = sorted(set(range(len(rows[0])))-required)
    for size in range(len(optional)+1):
        for additions in combinations(optional,size):
            indices = required.union(additions)
            if all(indices & w for w in witnesses):
                return sorted(indices)


def summary():
    clients,suite,_,meta = holdout_inputs()
    fresh = guarded.read('budget-challenge.json')
    validate(fresh,clients,suite,meta)
    plan = guarded.read('budget-plan.json')
    prior = guarded.read('budget-replay.json')
    rows = [meta['oracle'],*prior['outputs'].values(),*fresh['outputs'].values()]
    return dict(plan=plan,previous=compare(prior,plan),challenge=compare(fresh,plan),
                hindsight=dict(oracleOnly=minimum(rows,oracle_only=True),allPairs=minimum(rows)))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--replay',action='store_true')
    modes.add_argument('--freeze',action='store_true')
    modes.add_argument('--challenge',action='store_true')
    args = parser.parse_args()
    action = replay if args.replay else freeze if args.freeze else holdout if args.challenge else summary
    print(json.dumps(action(),indent=2))

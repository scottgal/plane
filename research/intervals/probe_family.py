"""Compare literal replay, renamed examples and moving one empty field."""
import argparse
from itertools import product
import json

import cursor
import evolve
import guarded
import mutations
import rooms


def witness(index,audit,matched,suite):
    data = dict(audit)
    digest = data.pop('digest')
    if (digest!=rooms.stamp(data) or data['index']!=index['digest']
            or data['suiteHash']!=rooms.stamp(suite) or data['examples']!=len(suite)):
        raise ValueError('Unlinked audit')
    misses = set(matched).intersection(data['failures'])
    if len(misses)!=1 or sorted(misses)!=data['fresh']['missed']:
        raise ValueError('Expected a single fresh collision')
    failure = data['failures'][misses.pop()]
    i = failure['case']
    if (type(i)!=int or not 0<=i<len(suite) or suite[i]!=(failure['line'],failure['expected'])
            or failure['actual']==failure['expected'] or failure['expected']!='invalid'
            or index['contract']['invalid']!='rejectEmptyField'):
        raise ValueError('Expected a verified empty-field counterexample')
    return failure['line']


def move_empty(line):
    empty,token = line.split('\t')
    if empty or not token:
        raise ValueError('Expected a leading empty field followed by one value')
    # Include a duplicate pair so rejection must take precedence over a match.
    for fields in ([token],[token,token]):
        for pos in range(len(fields)+1):
            yield '\t'.join(fields[:pos]+['']+fields[pos:])


def audit_suite(suite):
    # Different alphabet from the seed. Include multiple empties and valid whitespace.
    known = {line for line,_ in suite}
    additions = []
    for length in range(1,6):
        for fields in product(('','X','Y',' '),repeat=length):
            line = '\t'.join(fields)
            if line not in known:
                known.add(line)
                additions.append((line,mutations.oracle(line)))
    return suite+additions


def freeze():
    index = guarded.read('evolved.json')
    audit = guarded.read('evolved-audit.json')
    matched = evolve.lookup(index)['needsVerification']
    _,_,base,suite,_,_ = evolve.inputs()
    line = witness(index,audit,matched,suite)
    family = list(move_empty(line))
    renamed = [line]+['\tR'+str(i) for i in range(1,len(family))]
    groups = dict(original=[],literal=[line],renamed=renamed,positions=family)
    if any(mutations.oracle(x)!='invalid' for lines in groups.values() for x in lines):
        raise ValueError('Bad transformation')
    expanded = audit_suite(suite)
    data = dict(index=index['digest'],audit=audit['digest'],baseHash=rooms.stamp(base),
                groups=groups,examples=len(expanded),suiteHash=rooms.stamp(expanded))
    return dict(data,digest=rooms.stamp(data)),base,expanded


def candidates():
    import hybrid
    yield 'prefix2',hybrid.prefix_client(2)
    yield 'prefix8',hybrid.prefix_client(8)
    edits = {
        'skipFirst': 'values.Skip(1).Any(value => value.Length == 0)',
        'edgesOnly': 'values.Length > 0 && (values[0] == "" || values[^1] == "")',
        'firstTwoAndLast': 'values.Take(2).Any(v => v == "") || values.LastOrDefault() == ""',
        'onlyOne': 'values.Count(v => v == "") == 1',
        'rejectSpaces': 'values.Any(string.IsNullOrWhiteSpace)',
        'pairsOnly': 'values.Length == 2 && values.Any(v => v == "")',
        'ignoreEmptyBetweenMatches': 'values.Any(v => v == "") && !(values.Length > 2 && values[0] == values[^1])',
    }
    for name,condition in edits.items():
        files = hybrid.prefix_client(2)
        marker = 'values.Any(value => value.Length == 0)'
        if files['Program.cs'].count(marker)!=1:
            raise ValueError('Unknown validation site')
        files['Program.cs'] = files['Program.cs'].replace(marker,condition)
        yield name,files


def inputs():
    plan,base,suite = freeze()
    if plan!=guarded.read('family-plan.json'):
        raise ValueError('Changed probe plan')
    clients = dict(candidates())
    sources = {k:rooms.stamp(v) for k,v in clients.items()}
    seen = set(guarded.read('evolved.json')['sources'].values())
    seen.update(row['sourceHash'] for row in guarded.read('mutations.json')['variants'].values())
    if len(set(sources.values()))!=len(sources) or seen.intersection(sources.values()):
        raise ValueError('Expected fresh client sources')
    probes = dict(base)
    groups = {}
    for name,lines in plan['groups'].items():
        probes.update(dict.fromkeys(lines,'invalid'))
        groups[name] = list(dict(base))+lines
    return plan,clients,suite,probes,groups,sources


def classify(groups,probes,outputs,failures):
    results = {}
    for name,lines in groups.items():
        matches = sorted(k for k,row in outputs.items() if all(row[line]==probes[line] for line in lines))
        results[name] = dict(probes=len(lines),matches=matches,missed=sorted(set(matches)&set(failures)),
                             falseRejections=sorted(set(outputs)-set(matches)-set(failures)))
    return results


def experiment():
    plan,clients,suite,probes,groups,sources = inputs()
    # Collect probe answers first. The separate audit cannot affect the shortlist.
    outputs = {name:cursor.responses(files,list(probes.items())) for name,files in clients.items()}
    failures = {}
    for name,files in clients.items():
        failure = cursor.compare(files,suite)
        if failure:
            failures[name] = dict(failure,line=suite[failure['case']][0])
    record = dict(plan=plan['digest'],sources=sources,outputs=outputs,failures=failures)
    return dict(record,digest=rooms.stamp(record))


def checked(record):
    plan,_,suite,probes,groups,sources = inputs()
    data = dict(record)
    digest = data.pop('digest')
    if (digest!=rooms.stamp(data) or data['plan']!=plan['digest'] or data['sources']!=sources
            or set(data['outputs'])!=set(sources) or not set(data['failures'])<=set(sources)):
        raise ValueError('Stale family experiment')
    outputs = {}
    for name,answers in data['outputs'].items():
        if not isinstance(answers,list) or len(answers)!=len(probes) or not all(type(x)==str for x in answers):
            raise ValueError('Incomplete probe answers')
        outputs[name] = dict(zip(probes,answers))
    for failure in data['failures'].values():
        i = failure['case']
        if (type(i)!=int or not 0<=i<len(suite) or suite[i]!=(failure['line'],failure['expected'])
                or failure['actual']==failure['expected']):
            raise ValueError('Invalid audit discrepancy')
    return classify(groups,probes,outputs,data['failures'])


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--examples',action='store_true',help='Export the five positional probes for recheck.py')
    modes.add_argument('--run',action='store_true',help='Compile and exercise fresh clients')
    args = parser.parse_args()
    if args.examples:
        plan,*_ = inputs()
        result = dict.fromkeys(plan['groups']['positions'],'invalid')
    else:
        result = experiment() if args.run else checked(guarded.read('family-results.json'))
    print(json.dumps(result,indent=2))

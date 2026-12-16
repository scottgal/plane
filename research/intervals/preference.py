"""Optional, workload-specific ranking of two tested duplicate-search clients."""
import json

import cost
import cursor
import guarded
import hybrid
import paired
import prompt
import rooms


LABELS = {'alwaysDictionary':'dictionary','alwaysPrefix':'prefix9'}
BEHAVIOUR = cost.HERE/'qualified.json'


def candidates():
    dictionary = cost.assemble('dictionary')
    # Use the same shortcut calling the same dictionary as the timed replay.
    prefix = hybrid.prefix_client(9)['Search.cs']
    head,marker,_ = prefix.partition('        var first =')
    if not marker or not head.startswith('internal static class Search'):
        raise ValueError('Changed shortcut source')
    shortcut = head.replace('class Search','class PooledGuard').replace(' Find(', ' Shortcut(')
    shortcut += '        return Search.Find(values);\n    }\n}\n'
    files = dict(dictionary)
    files['PooledGuard.cs'] = shortcut
    files['Program.cs'] = files['Program.cs'].replace('Search.Find(values)','PooledGuard.Shortcut(values)')
    return dict(dictionary=dictionary,prefix9=files)


def qualification(clients,cases):
    return dict(contract=prompt.parse(prompt.REFERENCE_INTENT),examplesHash=rooms.stamp(cases),
                comparisons=len(cases),clients={k:rooms.stamp(v) for k,v in clients.items()})


def qualify():
    clients = candidates()
    cases = list(hybrid.cases())
    for name,files in clients.items():
        failure = cursor.compare(files,cases)
        if failure:
            raise ValueError((name,failure))
    record = qualification(clients,cases)
    return dict(record,digest=rooms.stamp(record))


def workload(name,seed,rows):
    return dict(name=name,size=128,imports=len(rows),seed=seed,positionsHash=rooms.stamp(rows))


def rank(scope,clients):
    request = scope['workload']
    positive = request['name']=='early'
    report = guarded.read('positive.json' if positive else 'paired.json')
    results = paired.checked_results(report,positive)
    files,_,parent = paired.inputs()
    shortcut = clients['prefix9']['PooledGuard.cs'].split('{',1)[1]
    if (not files['PooledGuard.cs'].endswith(shortcut) or
            files['Search.cs']!=clients['dictionary']['Search.cs'] or
            files['References.csproj']!=clients['dictionary']['References.csproj']):
        raise ValueError('Different measured source')
    evidence = dict(measurements=report['digest'],preferred=None)
    targets = {name:workload(name,seed,rows) for name,seed,rows,_ in paired.workloads(parent,positive)}
    if rooms.stamp(request)!=rooms.stamp(targets.get(request['name'])):
        return dict(evidence,reason='workloadMismatch')
    target = dict(report['environment'],tieredCompilation=report['tieredCompilation'])
    if rooms.stamp(scope['environment'])!=rooms.stamp(target):
        return dict(evidence,reason='environmentMismatch')
    trial = results[request['name']]
    decision = trial['comparisons']['alwaysPrefix vs alwaysDictionary']
    evidence.update(counts=decision['counts'],controlGaps=trial['medianAbsoluteGapPercent'])
    if trial['veto']:
        return dict(evidence,reason='noiseVeto')
    if decision['winner']=='inconclusive':
        return dict(evidence,reason='inconclusive')
    return dict(evidence,preferred=LABELS[decision['winner']],reason='pairedRounds')


def qualify_goal(goal):
    contract = dict(goal)
    scope = contract.pop('performanceScope')
    if contract!=prompt.parse(prompt.REFERENCE_INTENT):
        raise ValueError('Paired preference only supports the unbudgeted exact duplicate recipe')
    if (not isinstance(scope,dict) or set(scope)!={'workload','environment'} or
            not isinstance(scope['workload'],dict) or not isinstance(scope['workload'].get('name'),str)
            or not isinstance(scope['environment'],dict)):
        raise ValueError('Expected workload and environment in performance scope')
    return scope,*qualified_clients()


def qualified_clients():
    clients = candidates()
    checks = qualification(clients,list(hybrid.cases()))
    digest = rooms.stamp(checks)
    if json.loads(BEHAVIOUR.read_text())!=dict(checks,digest=digest):
        raise ValueError('Stale behavioural qualification')
    return clients,checks,digest


def optional_rank(ranker,*args):
    try:
        return ranker(*args)
    except FileNotFoundError:
        return dict(reason='missingEvidence',preferred=None)
    except (ValueError,KeyError,TypeError,IndexError,AttributeError,OverflowError):
        return dict(reason='invalidEvidence',preferred=None)



def select(goal):
    scope,clients,checks,digest = qualify_goal(goal)
    preference = optional_rank(rank,scope,clients)
    selected = preference['preferred'] or 'dictionary'
    return dict(contract=goal,route='retrieved',evidence='tested',qualification=digest,
                candidates=checks['clients'],preference=preference,implementation=selected,
                clientHash=checks['clients'][selected]),clients[selected]


if __name__ == '__main__':
    print(json.dumps(qualify(),indent=2))

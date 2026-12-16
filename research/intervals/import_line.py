"""Compose TSV parsing, a qualified duplicate search and result formatting."""
import argparse
import json

import cost
import cursor
import fallback
import guarded
import hybrid
import paired
import preference
import rooms


METHODS = {'prefix9':('PrefixLine','PooledGuard.Shortcut'),'dictionary':('DictionaryLine','Search.Find')}
SURFACE = 'importLine'


def compose(clients):
    template = (cost.HERE/'ImportLine.cs.txt').read_text()
    parents = {}
    for name,(entry,search) in METHODS.items():
        files = dict(clients[name])
        files[entry+'.cs'] = template.replace('CLASS',entry).replace('SEARCH',search)
        files['Program.cs'] = f'while (Console.ReadLine() is {{ }} line) Console.WriteLine({entry}.Process(line));\n'
        parents[name] = files
    return parents


def qualification(parents,child,cases):
    return dict(surface=SURFACE,childQualification=child,examplesHash=rooms.stamp(cases),
                comparisons=len(cases),clients={k:rooms.stamp(v) for k,v in parents.items()})


def qualify():
    clients,_,child = preference.qualified_clients()
    parents = compose(clients)
    cases = list(hybrid.cases())
    for name,files in parents.items():
        failure = cursor.compare(files,cases)
        if failure:
            raise ValueError((name,failure))
    record = qualification(parents,child,cases)
    return dict(record,digest=rooms.stamp(record))


def checked(parents,child):
    expected = qualification(parents,child,list(hybrid.cases()))
    digest = rooms.stamp(expected)
    if guarded.read('import-qualified.json')!=dict(expected,digest=digest):
        raise ValueError('Stale import composition qualification')
    return expected,digest


def workloads():
    name,seed,rows,_ = next(paired.workloads({},True))
    yield name,seed,rows
    yield from (w for w in fallback.streams() if w[0]=='frequent-high')


def timing_inputs(digest):
    setup,_ = (cost.HERE/'GuardStream.cs.txt').read_text().split('var policy = new Adaptive();')
    program = setup+(cost.HERE/'ImportTiming.cs.txt').read_text()
    metadata = dict(surface=SURFACE,qualification=digest,programHash=rooms.stamp(program),
                    rule=paired.RULE,tieredCompilation=False,
                    workloads={k:preference.workload(k,s,r) for k,s,r in workloads()})
    return program,metadata


def assess(runs):
    return paired.assess(runs,control_pair=('prefix9','replica'),pairs=(('prefix9','dictionary'),))


def experiment():
    clients,_,child = preference.qualified_clients()
    parents = compose(clients)
    _,digest = checked(parents,child)
    program,report = timing_inputs(digest)
    files = {k:v for parent in parents.values() for k,v in parent.items() if k!='Program.cs'}
    report['streams'] = {}
    for name,seed,rows in workloads():
        body = program.replace('START_ID',str(seed*1000)).replace('POSITIONS',','.join(map(str,rows)))
        runs = []
        for i in range(paired.RULE['runs']):
            trial = cost.measure(files,body.replace('SHUFFLE_SEED',str(seed+i)))
            runs.append(trial.pop('rounds'))
            if report.setdefault('environment',trial)!=trial:
                raise ValueError('Changed benchmark environment')
        report['streams'][name] = dict(runs=runs,**assess(runs))
    return dict(report,digest=rooms.stamp(report))


def rank(scope,qualification_digest):
    record = guarded.read('import-time.json')
    digest = record.pop('digest')
    _,metadata = timing_inputs(qualification_digest)
    if (digest!=rooms.stamp(record) or any(record[k]!=v for k,v in metadata.items())
            or set(record['streams'])!=set(metadata['workloads'])):
        raise ValueError('Stale import timings')
    evidence = dict(measurements=digest,preferred=None)
    name = scope['workload']['name']
    if rooms.stamp(scope['workload'])!=rooms.stamp(metadata['workloads'].get(name)):
        return dict(evidence,reason='workloadMismatch')
    target = dict(record['environment'],tieredCompilation=record['tieredCompilation'])
    if rooms.stamp(scope['environment'])!=rooms.stamp(target):
        return dict(evidence,reason='environmentMismatch')
    trial = record['streams'][name]
    result = assess(trial['runs'])
    if trial!=dict(runs=trial['runs'],**result):
        raise ValueError('Inconsistent import decision')
    comparison = result['comparisons']['prefix9 vs dictionary']
    evidence.update(counts=comparison['counts'],controlGaps=result['medianAbsoluteGapPercent'])
    if result['veto']:
        return dict(evidence,reason='noiseVeto')
    if comparison['winner']=='inconclusive':
        return dict(evidence,reason='inconclusive')
    return dict(evidence,reason='pairedRounds',preferred=comparison['winner'])


def select(goal):
    target = dict(goal['performanceScope'])
    if target.pop('surface')!=SURFACE:
        raise ValueError('Unsupported measurement surface')
    child_goal = dict(goal,performanceScope=target)
    scope,clients,checks,child_digest = preference.qualify_goal(child_goal)
    parents = compose(clients)
    qualification_record,digest = checked(parents,child_digest)
    decision = preference.optional_rank(rank,scope,digest)
    selected = decision['preferred'] or 'dictionary'
    child = dict(contract=checks['contract'],qualification=child_digest,evidence='tested',
                 implementation=selected,clientHash=checks['clients'][selected])
    return dict(contract=goal,route='composed',evidence='tested',children=[child],
                qualification=digest,candidates=qualification_record['clients'],
                implementation=selected,clientHash=qualification_record['clients'][selected],
                preference=decision),parents[selected]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measure',action='store_true')
    print(json.dumps(experiment() if parser.parse_args().measure else qualify(),indent=2))

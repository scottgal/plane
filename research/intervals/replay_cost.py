"""Separate the cost of recorded searches from scoring already known results."""
import json
from statistics import median

import cost
import fallback
import guarded
import rooms


def inputs():
    parent = guarded.read('fallback.json')
    files = fallback.checked_client(parent)
    _,controls,harness,*_ = fallback.inputs()
    files.update(controls)
    score = (cost.HERE/'Score.cs.txt').read_text()
    loops = []
    for name in ('Guarded','DictionaryGuard','PooledGuard'):
        key = name+'.cs'
        source = fallback.replace_once(files[key],'''    internal (int, int)? Find(string[] values)
    {
        var result = UsePrefix ? Shortcut(values) : Search.Find(values);''',
                                       '''    internal void Observe((int, int)? result)
    {''')
        source = fallback.replace_once(source,'        return result;','')
        files[key] = source.replace('private static (int, int)? Shortcut','internal static (int, int)? Shortcut')
        loops.append(score.replace('CLASS',name))
    del files['Program.cs']
    setup,_ = harness.split('var prefix = new Guarded();')
    program = setup+(cost.HERE/'Replay.cs.txt').read_text().replace('POLICY_LOOPS','\n'.join(loops))
    return files,program,parent


def summary(runs):
    if len(runs)!=3:
        raise ValueError('Expected three replay runs')
    ns = {key:median(run[key] for run in runs) for key in runs[0]}
    return dict(ns=ns,replicaGap=round(abs(ns['pooled']-ns['replica']),3),
                worstRunGap=round(max(abs(r['pooled']-r['replica']) for r in runs),3))


def experiment():
    files,program,parent = inputs()
    report = dict(parent=parent['digest'],filesHash=rooms.stamp(files),programHash=rooms.stamp(program),
                  tieredCompilation=False,streams={})
    for name,seed,rows in fallback.streams():
        saved = parent['streams'][name]
        body = program.replace('START_ID',str(seed*1000)).replace('POSITIONS',','.join(map(str,rows)))
        body = body.replace('TRACE',','.join(map(json.dumps,saved['trace'])))
        runs = []
        for i in range(3):
            trial = cost.measure(files,body.replace('SHUFFLE_SEED',str(seed+i)))
            runs.append(trial.pop('ns'))
            if report.setdefault('environment',trial)!=trial:
                raise ValueError('Changed benchmark environment')
        report['streams'][name] = dict(runs=runs,**summary(runs))
    report['digest'] = rooms.stamp(report)
    return report


if __name__ == '__main__':
    print(json.dumps(experiment(),indent=2))

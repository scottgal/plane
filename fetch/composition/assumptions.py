"""Change a file handoff requirement while keeping the verified assembly fixed."""
import hashlib
import json
from pathlib import Path
import sys
from threading import Thread

from incremental import affected
from run import (GROUPS, OriginWithPattern, ThreadingHTTPServer, aggregate, build,
                 pinned, prepare, verify)

# Each guarantee concerns this one observed handoff, never future filesystem state.
VERSIONS = {
    1: 'Target equals the payload at the first read after fetch exits',
    2: 'Target equals the payload at both the first read and the delayed consumer read'
}
DEPENDENTS = {
    'handoff': ('fetchDecision', 'fileObservation'),
    'importInput': ('handoff',),
    'archiveInput': ('handoff',),
    'publicationOnly': ('fetchDecision',)
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def requirement(version, assembly, trial, payload):
    return dict(version=version, contract=digest(VERSIONS[version].encode()),
                assembly=assembly, trial=trial, expected=digest(payload))


def assess(required, evidence):
    if not evidence or evidence['scope'] != required:
        return 'unknown'
    keys = {1: ('first',), 2: ('first','consumer')}[required['version']]
    if any(evidence.get(k) not in (None, required['expected']) for k in keys):
        return 'refuted'
    return 'supported' if all(evidence.get(k) for k in keys) else 'unknown'


def combine(children):
    if 'refuted' in children:
        return 'refuted'
    if any(s not in ('proved','supported') for s in children):
        return 'unknown'
    return 'supported' if 'supported' in children else 'proved'


def update(previous, required, evidence, checks):
    current = dict(previous or {})
    if not previous:
        current.update(aggregate(checks))
    current['fileObservation'] = assess(required, evidence)
    dirty = affected(['fileObservation'] if previous else ['fileObservation','fetchDecision'], DEPENDENTS)
    for parent in dirty:
        current[parent] = combine([current[k] for k in DEPENDENTS[parent]])
    return current, dirty


def clean(required, evidence, fresh):
    # Recompute every branch from leaves without using the invalidation list.
    states = dict(fresh, fileObservation=assess(required, evidence))
    for name, children in {**GROUPS, **DEPENDENTS}.items():
        states[name] = combine([states[c] for c in children])
    return {k:v for k,v in states.items() if k not in fresh}


def experiment(root, sdk, core, base):
    work = root/'original'
    prepare(work, None)
    dll = build(work, sdk)
    assembly = digest(dll.read_bytes())
    baseline, _ = verify(root, dll, core, set())
    payload = OriginWithPattern.payload
    steps = {}

    def step(name, required, evidence, expected):
        if digest(dll.read_bytes()) != assembly or required['assembly'] != assembly:
            raise ValueError('Assembly changed')
        previous = next(reversed(steps.values()))['states'] if steps else None
        states, invalidated = update(previous, required, evidence, baseline)
        fresh, _ = verify(root, dll, core, set())
        if (baseline != fresh or states != clean(required, evidence, fresh)
                or states['handoff'] != expected or states['publicationOnly'] != 'proved'):
            raise ValueError((name, states))
        steps[name] = dict(required=required, evidence=evidence, states=states,
                           recomputed=invalidated, reusedIL=len(baseline) if previous else 0,
                           matchesClean=True)

    def publish(trial):
        folder = root/trial
        folder.mkdir()
        result = pinned(folder, sdk, dll, base)
        return folder/'pinned/page', result['targetDigest']

    target, first = publish('shared')
    initial = requirement(1, assembly, 'shared', payload)
    old = dict(scope=initial, first=first)
    step('immediate', initial, old, 'supported')
    delayed = requirement(2, assembly, 'shared', payload)
    step('strongerRequirement', delayed, old, 'unknown')

    # A second writer in this temporary directory runs after fetch has exited.
    target.write_bytes(bytes(len(payload)))
    failed = dict(scope=delayed, first=first, consumer=digest(target.read_bytes()))
    step('changedBeforeRead', delayed, failed, 'refuted')

    target, first = publish('isolated')
    new = requirement(2, assembly, 'isolated', payload)
    step('differentTrial', new, failed, 'unknown')
    good = dict(scope=new, first=first, consumer=digest(target.read_bytes()))
    step('freshObservation', new, good, 'supported')
    step('withdrawn', new, None, 'unknown')
    return dict(contracts=VERSIONS, dependents=DEPENDENTS, checks=baseline, steps=steps)


if __name__ == '__main__':
    with ThreadingHTTPServer(('127.0.0.1',0), OriginWithPattern) as http:
        Thread(target=http.serve_forever,daemon=True).start()
        try:
            result = experiment(Path(sys.argv[1]), sys.argv[2], sys.argv[3],
                                f'http://127.0.0.1:{http.server_port}')
            print(json.dumps(result,indent=2))
        finally:
            http.shutdown()

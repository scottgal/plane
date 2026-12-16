"""Score frozen probes on controlled local mutations. Never load repository code from a search hit."""
import json
from pathlib import Path
import sys

from evidence import environment
from measure import load, measure
from probe_plan import HERE, plan

# Each replacement changes one operation in the trusted reader or its adapter.
def variants(source):
    changes = [
        ('strict', 'count > 10485760', 'count >= 10485760'),
        ('loose', 'count > 10485760', 'count > 10485761'),
        ('resetCount', 'count + size', 'size'),
        ('countChunks', 'count + size', 'count + 1'),
        ('rejectEmpty', 'return True', 'return count > 0'),
        ('stopAtLimit', 'write(chunk)', 'write(chunk)\n        if count == 10485760: break'),
        ('stopAtShortRead', 'write(chunk)', 'write(chunk)\n        if size < 8192: break'),
        ('dropLastByte', 'write(chunk)', 'write(chunk[:-1])'),
        ('zeroFill', 'write(chunk)', 'write(bytes(size))'),
        ('reverseChunk', 'write(chunk)', 'write(chunk[::-1])'),
        ('reverseStream', 'output.extend(pending)', 'output.extend(pending[::-1])'),
        ('publishOnRejection', 'if ok:', 'if pending:'),
        ('publishImmediately', 'pending = bytearray()', 'pending = output'),
        ('integerSignal', 'return ok', 'return int(ok)'),
    ]
    for kind in ('OSError', 'ValueError'):
        for label, action in [('replace', 'raise type(exc)(str(exc))'),
                              ('swallow', 'return False'),
                              ('retryBeforeFullChunk', 'if len(pending) < 8192: return False\n        raise'),
                              ('publishFullChunks', 'output.extend(pending[:len(pending)//8192*8192])\n        raise')]:
            changes.append((label + kind, '    ok = reader(chunks, pending.extend)',
                            f'    try:\n        ok = reader(chunks, pending.extend)\n    except {kind} as exc:\n        {action}'))
    for name, old, new in changes:
        assert source.count(old) == 1
        yield name, load(source.replace(old, new))


def run(reader, data, cap, limit, fault, layout):
    error = {'OSError': OSError, 'ValueError': ValueError}.get(fault)
    exception = error('limit') if error else None
    offered = 0

    def chunks():
        nonlocal offered
        while offered < len(data):
            width = 1 if layout == 'shortFirst' and offered == 0 else cap
            chunk = data[offered:offered + width]
            offered += len(chunk)
            yield chunk
        if exception:
            raise exception

    output = bytearray()
    accepted = len(data) <= limit and exception is None
    try:
        result = reader(chunks(), output)
    except Exception as exc:
        reason = None if exc is exception else 'unexpected or replaced ' + type(exc).__name__
    else:
        reason = 'lost interruption' if exception else 'wrong signal' if result is not accepted else None
    if reason is None and output != (data if accepted else b''):
        reason = 'wrong bytes' if accepted else 'partial publication'
    return reason, offered


def main(folder):
    frozen = json.loads((HERE / 'probes.json').read_text())
    assert plan(folder) == frozen, 'inputs drifted from the frozen probe plan'
    source = (folder / 'assembled.py').read_text()
    readers = dict(control=load(source), **dict(variants(source)))
    limit, cap = frozen['limit'], frozen['cap']
    pattern = bytes(range(251)) * (limit // 251 + 1)
    report = {}
    detected = {}
    for arm, (cases, payload, layout) in frozen['arms'].items():
        first = {}
        total = calls = 0
        for size, fault in frozen[cases]:
            data = bytes(size) if payload == 'zeros' else pattern[:size]
            assert len(data) == size
            for name, reader in readers.items():
                reason, offered = run(reader, data, cap, limit, fault, layout)
                if name == 'control':
                    assert reason is None and offered == size, (arm, size, reason)
                    continue
                total += offered
                calls += 1
                if reason:
                    first.setdefault(name, dict(size=size, fault=fault, reason=reason))
        detected[arm] = set(first)
        report[arm] = dict(calls=calls, bytesOffered=total, caught=len(first), first=first)
        print(arm, calls, total, len(first))
    all_detected = set.union(*detected.values())
    missed = sorted(set(readers) - {'control'} - all_detected)
    report['comparison'] = dict(variants=len(readers)-1, missedByAll=missed,
                                gained=sorted(detected['combined'] - detected['current']),
                                lost=sorted(detected['current'] - detected['combined']))
    print(report['comparison'])
    assert detected['payloadOnly'] == detected['current'] | {'reverseChunk', 'reverseStream', 'zeroFill'}
    # Exercise the adopted measurement separately from the four scored arms.
    for name in ('reverseChunk', 'reverseStream', 'zeroFill'):
        assert measure(readers[name], 'success', limit, environment()) == ('return True', 'corrupt')
    assert measure(readers['control'], 'success', limit, environment()) == ('return True', 'visible')
    (folder / 'probe_results.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    if not __debug__:
        sys.exit('run without -O')
    main(Path(sys.argv[1]))

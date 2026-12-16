"""Challenge each candidate with indistinguishable errors from different sites."""
import hashlib
import json
from pathlib import Path
import sys
from check_publication import check_http
from origin import candidates, reuse
from prove import prove
from reader_effects import infer

HERE = Path(__file__).parent
LIMIT = 10 * 1024 * 1024
BLOCK = bytes(8192)


def load(source):
    scope = {}
    exec(source, scope)
    return scope['read_checked']


def body(size, fault=None):
    for _ in range(size // len(BLOCK)):
        yield BLOCK
    if size % len(BLOCK):
        yield BLOCK[:size % len(BLOCK)]
    if fault is not None:
        raise fault


def run_one(reader, size, fault):
    output = bytearray(b'prior')
    try:
        result = reader(body(size, fault), output)
    except (ValueError, OSError) as exc:
        outcome = 'original error' if exc is fault else 'other error'
    else:
        assert type(result) is bool
        outcome = 'success' if result else 'rejected'
    if outcome == 'success':
        assert output == b'prior' + bytes(size)
    else:
        assert output == b'prior', 'partial publication'
    return outcome


def challenge(reader, message):
    trials = 0
    for size in (0, 3, LIMIT-1, LIMIT):
        assert run_one(reader, size, None) == 'success'
        trials += 1
        for kind in (OSError, ValueError):
            fault = kind(message)
            assert run_one(reader, size, fault) == 'original error'
            trials += 1
    assert run_one(reader, LIMIT+1, None) == 'rejected'
    # A late fault after the first invalid chunk must never be consumed.
    assert run_one(reader, LIMIT+1, OSError(message)) == 'rejected'
    # Outside the valid domain, do not disguise an invalid chunk as oversize.
    # Both errors originate in the reader, so tagging iterator faults alone fails.
    for bad in (b'', bytes(8193)):
        for size in (3, LIMIT):
            output = bytearray(b'prior')
            try:
                reader((*body(size),bad),output)
            except ValueError:
                assert output==b'prior'
            else:
                raise AssertionError('invalid chunk misclassified')
            trials += 1
    return trials + 2


def origin_only(reader, chunks, sink):
    """Negative control from the first experiment, with no budget tracking."""
    fault = None
    def track():
        nonlocal fault
        try:
            yield from chunks
        except ValueError as exc:
            fault = exc
            raise
    try:
        return reader(track(),sink)
    except ValueError as exc:
        if exc is fault:
            raise
        return False


def main(folder):
    base = (folder/'original.py').read_text()
    recipe = json.loads((HERE/'publication.recipe.json').read_text())
    callers = (HERE/'callers.py').read_text()
    assert base.count('return False') == 1
    summary = infer(base)
    contract = json.loads((folder/'trace.json').read_text())['original']['rule']['contract']
    assert (contract['rejectAbove'],contract['maxChunk']) == (summary.limit,summary.max_chunk)
    _,proof=prove(contract,recipe['domain']['limit'])
    assert proof==['unsat','unsat']
    assert prove(contract,LIMIT-1)[1]==['sat','sat']
    previous=(folder/'assembled.py').read_text()
    record=json.loads((folder/'publication.json').read_text())
    results = {}
    matches=0
    # Retain the failure of an earlier bridge: every reader ValueError was
    # treated as oversize once iterator errors had been excluded.
    report = {'budgetChecks':proof,'negativeControls': ['old handler swallowed an iterator ValueError',
        'iterator-only tagging swallowed the invalid-chunk ValueError'],
        'checksPerSource': {'validOrFaulting':14,'invalidChunks':4},'plans':results}
    for error in ('OSError', 'ValueError'):
        for message in ('limit', 'unrelated text'):
            code = base.replace('return False', f'raise {error}({message!r})')
            plans = candidates(code, callers, recipe)
            assert set(plans) == {'site', 'boundary'}
            for name, solution in plans.items():
                reusable=reuse(solution,previous,record,recipe)
                assert (reusable is not None)==(name=='site')
                if reusable is not None:
                    matches+=1
                reader = load(solution)
                passed = challenge(reader, message)
                row = results.setdefault(name, {'checks':0, 'sources':[]})
                row['checks'] += passed
                row['sources'].append(dict(error=error, message=message,
                    original=hashlib.sha256(code.encode()).hexdigest(),
                    assembled=hashlib.sha256(solution.encode()).hexdigest()))
                if error == 'OSError' and message == 'limit':
                    check_http(reader)
                    (folder/f'origin_{name}.py').write_text(solution)

    assert matches==4
    assert reuse(previous.replace('count > ', 'count >= '),previous,record,recipe) is None
    assert reuse(previous,previous+'\n',record,recipe) is None
    changed=dict(recipe,domain=dict(recipe['domain'],limit=LIMIT-1))
    assert reuse(previous,previous,record,changed) is None
    report['reuse']={'matches':matches,'priorSolution':record['solutionSha256'],
                     'additionalChecks':challenge(load(previous),'limit')}
    print('PASS: four syntax matches, previous assembly replayed, three mismatches refused')
    # The previous bridge consumes the very same ValueError as a size rejection.
    old = load((folder/'bridged.py').read_text())
    assert run_one(old, 3, ValueError('limit')) == 'rejected'
    scope={}
    exec(base.replace('return False','raise ValueError("limit")'),scope)
    assert origin_only(scope['copy_checked'],[b'abc',b''],bytearray().extend) is False
    fault=ValueError('limit')
    try:
        origin_only(scope['copy_checked'],body(3,fault),bytearray().extend)
    except ValueError as propagated:
        assert propagated is fault
    else:
        raise AssertionError('iterator error did not survive')
    assert len({case['assembled'] for case in results['site']['sources']}) == 1
    assert len({case['assembled'] for case in results['boundary']['sources']}) == 4
    for source in [base, base.replace('return False', 'raise LookupError("limit")'),
                   base.replace('return False', 'raise OSError("limit")').replace('count + size','size')]:
        assert not candidates(source, callers, recipe)
    print('PASS: same-type/same-message collision, previous bridge fails control, HTTP replays')
    print({key:value['checks'] for key,value in results.items()})
    (folder/'origin.json').write_text(json.dumps(report,indent=2)+'\n')


if __name__ == '__main__':
    if not __debug__:
        sys.exit('run without -O')
    main(Path(sys.argv[1]))

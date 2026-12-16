"""Compare incremental and clean measurements, including a false positive."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

import check_retrieval as checks
from evidence import GROUPS, environment
from retrieve import lookup


def main(folder):
    records = json.loads((folder / 'catalogue.json').read_text())
    recipe = json.loads((checks.HERE / 'publication.recipe.json').read_text())
    wide = deepcopy(recipe)
    wide['domain']['iteratorErrors'].append('ValueError')
    baseline = environment()
    all_checks = list(GROUPS)
    report = {}

    def compare(label, path, old, env, expected):
        with patch.object(checks, 'measure', wraps=checks.measure) as measure:
            incremental, rerun = checks.refresh(path, old, env)
            assert [call.args[1] for call in measure.call_args_list] == [
                key for key in expected if key != 'shape']
        clean, _ = checks.refresh(path, {}, env)
        assert rerun == expected and incremental == clean, label
        report[label] = dict(rerun=rerun, matchesClean=True)
        print(label, len(rerun), 'of', len(GROUPS))
        return incremental

    source = folder / 'assembled.py'
    old = records[source.name]
    compare('unchanged', source, old, baseline, [])
    compare('checkerRevision', source, old, dict(baseline, checker='changed'), all_checks[1:])
    compare('runtimeRevision', source, old, dict(baseline, runtime='changed'), all_checks)
    alternate = dict(baseline, sink='list')
    other = compare('listSink', source, old, alternate, all_checks[1:])
    assert not lookup(folder, recipe, {source.name: other}, alternate)['selected']
    missing = deepcopy(old)
    del missing['facts']['rejected.signal']
    compare('lostMeasurement', source, missing, baseline, ['rejected'])
    unknown = deepcopy(old)
    unknown['stamps']['unrecognised'] = 'unknown'
    assert not lookup(folder, recipe, {source.name: unknown})['selected']
    compare('unknownGroup', source, unknown, baseline, all_checks)
    try:
        lookup(folder, recipe, records, dict(baseline, unknown=True))
    except ValueError as exc:
        assert 'dependency' in str(exc)
    else:
        raise AssertionError('unknown dependency accepted')

    late = dict(baseline, ValueError=(3, 8192, 8193))
    assert lookup(folder, recipe, records, late)['selected'] == source.name
    assert not lookup(folder, wide, records, late)['selected']
    for name, record in records.items():
        compare('laterFault/' + name, folder / name, record, late, ['ValueError'])

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'mutant.py'
        path.write_text(source.read_text().replace('    ok = reader(chunks, pending.extend)', '''
    try:
        ok = reader(chunks, pending.extend)
    except ValueError:
        if len(pending) >= 8192:
            return False
        raise'''))
        early = dict(baseline, ValueError=(3,))
        first = compare('modifiedSource', path, old, early, all_checks)
        second = compare('mutantLaterFault', path, first, baseline, ['ValueError'])

        def verdict(record, env):
            result = lookup(path.parent, wide, {path.name: record}, env)
            return result['reasons'][path.name]

        outcomes = [verdict(first, early), verdict(first, baseline), verdict(second, baseline)]
        assert outcomes == [[], ['ValueError.identity: stale', 'ValueError.bytes: stale'],
                            ['ValueError.identity: mismatch']], outcomes
        report['mutantVerdicts'] = dict(zip(['shortPrefix', 'beforeRefresh', 'afterRefresh'], outcomes))
    (folder / 'refresh.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    if not __debug__:
        sys.exit('run without -O')
    main(Path(sys.argv[1]))

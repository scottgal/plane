"""Try finite prefixes of the first row of the pair cursor before dictionary lookup."""
import json
from itertools import combinations

import cost
import cursor
import references
import rooms

WIDTHS = {'prefix1':1,'prefix4':4,'prefix16':16}
NAMES = (*cost.NAMES,*WIDTHS)
RECORD = cost.HERE/'hybrid.json'


def assemble(name):
    if name in cost.NAMES:
        return cost.assemble(name)
    return prefix_client(None if name == 'slice' else WIDTHS[name])


def prefix_client(width):
    files = cost.assemble('dictionary')
    if width is None:
        # Negative control: a complete search of the first three items can return (1,2)
        # before checking whether the fourth item matches the first.
        prefix = """        for (int a = 0; a < 3; a++)
            for (int b = a + 1; b < 3 && b < values.Length; b++)
                if (values[a] == values[b]) return (a, b);
"""
    else:
        if type(width) is not int or not 1 <= width <= 127:
            raise ValueError('Expected between 1 and 127 pairs')
        prefix = f"""        for (int k = 1; k <= {width} && k < values.Length; k++)
            if (string.Equals(values[0], values[k], StringComparison.Ordinal)) return (0, k);
"""
    marker = '        var first = new Dictionary'
    if files['Search.cs'].count(marker) != 1:
        raise ValueError('Unexpected fallback shape')
    files['Search.cs'] = files['Search.cs'].replace(marker,prefix+marker)
    return files


def cases():
    yield from references.cases()
    # Exercise both sides of every cutover, including matches spanning the split.
    for width in WIDTHS.values():
        size = width+4
        for i,j in combinations(range(size),2):
            values = [str(k) for k in range(size)]
            values[j] = values[i]
            yield '\t'.join(values),f'{i},{j}'
        values = [str(k) for k in range(size)]
        values[2] = values[1]
        values[-1] = values[0]
        yield '\t'.join(values),f'0,{size-1}'


def mixed_harness():
    return (cost.HERE/'Mixed.cs.txt').read_text()


def experiment():
    examples = list(cases())
    failure = cursor.compare(assemble('slice'),examples)
    if not failure:
        raise ValueError('Unsafe item prefix survived')
    report = dict(rejected=dict(slice=failure),examplesHash=rooms.stamp(examples),
                  comparisons=len(examples),harnessHash=rooms.stamp(cost.harness()),
                  mixedHash=rooms.stamp(mixed_harness()),cursorEvidence=cursor.load(cursor.project())[1],
                  tieredCompilation=False,candidates={},batches=[])
    for name in NAMES:
        files = assemble(name)
        bad = cursor.compare(files,examples)
        if bad:
            raise ValueError((name,bad))
        timing = cost.measure(files)
        mixed = cost.measure(files,mixed_harness())
        environment = {k:timing[k] for k in ('os','architecture','runtime')}
        if report.setdefault('environment',environment) != environment or any(
                mixed[k] != v for k,v in environment.items()):
            raise ValueError('Incompatible environments')
        report['candidates'][name] = dict(clientHash=rooms.stamp(files),**timing)
        for index,row in enumerate(mixed['results']):
            counts = {k:row[k] for k in ('early','late','unique')}
            if name == NAMES[0]:
                report['batches'].append(dict(size=row['size'],counts=counts,observedNs={}))
            batch = report['batches'][index]
            if batch['counts'] != counts or batch['size'] != row['size']:
                raise ValueError('Mixed workload changed')
            batch['observedNs'][name] = row['medianBatchNsPerCall']
    report['digest'] = rooms.stamp(report)
    return report


if __name__ == '__main__':
    print(json.dumps(experiment(),indent=2))

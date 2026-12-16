"""Challenge the assumption that every early duplicate occurs at (0,1)."""
import json

import cost
import hybrid
import rooms


def experiment():
    harness = (cost.HERE/'Positions.cs.txt').read_text()
    prior = json.loads(hybrid.RECORD.read_text())
    digest = prior.pop('digest')
    if rooms.stamp(prior) != digest:
        raise ValueError('Changed hybrid evidence')
    rows = {}
    for name in hybrid.NAMES:
        files = hybrid.assemble(name)
        if rooms.stamp(files) != prior['candidates'][name]['clientHash']:
            raise ValueError('Changed hybrid source')
        measured = cost.measure(files,harness)
        if any(measured[k] != v for k,v in prior['environment'].items()):
            raise ValueError('Changed benchmark environment')
        for row in measured['results']:
            key = 'unique' if row['i'] == -1 else f"{row['i']},{row['j']}"
            rows.setdefault(key,{})[name] = row['medianBatchNsPerCall']
    return dict(measurements=digest,harnessHash=rooms.stamp(harness),size=128,observedNs=rows)


if __name__ == '__main__':
    print(json.dumps(experiment(),indent=2))

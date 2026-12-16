"""Compare weak-invariant reuse, including a reader that completes early."""
import json

from shared_proofs import SOURCE, experiment


def fixtures():
    parents = json.loads((SOURCE/'parents-observed.json').read_text())
    rows = {
        'remaining':json.loads((SOURCE/'predict-readers.json').read_text())['remaining'],
        'pendingOne':json.loads((SOURCE/'pending-observed.json').read_text()),
        'finalise':parents['children']['candidates']['finalise'],
    }
    return rows,parents['methods'],json.loads((SOURCE/'strategies.json').read_text())


if __name__ == '__main__':
    print(json.dumps(experiment(*fixtures()),indent=2))

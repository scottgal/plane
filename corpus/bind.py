"""Project a reader's constant call arguments into the existing recurrence check."""
import json
from pathlib import Path
import sys

WEB = Path(__file__).resolve().parents[1] / 'web'
sys.path.insert(0, str(WEB))
from prove import prove


def compare(result, domain):
    if result['status'] != 'symbolic':
        return []
    rule = result['contract']
    if rule['version'] != 2 or rule['rejectAbove'] != {'parameter': 1}:
        raise ValueError('unsupported parameter mapping')
    comparisons = []
    for site in result['evidence']['sites']:
        bound = site['rejectAbove']
        item = dict(site, recurrence='unknown', sameChunkBound=rule['maxChunk'] == domain['maxChunk'])
        if site['status'] == 'constant' and rule['maxChunk'] <= bound < 2**63 - rule['maxChunk']:
            closed = dict(rule, version=1, rejectAbove=bound)
            _, answers = prove(closed, domain['limit'])
            item.update(recurrence={'sat':'counterexample','unsat':'matches'}.get(answers[0], 'unknown'),
                        z3=answers)
            if item['recurrence'] == 'counterexample' and rule['update'] == 'accumulate':
                # Smallest common prefix where a one-byte read separates the two policies.
                count = min(bound, domain['limit'])
                item['witness'] = dict(previous=count, read=1, readerAccepts=count+1 <= bound,
                                       recipeAccepts=count+1 <= domain['limit'])
        comparisons.append(item)
    return comparisons


if __name__ == '__main__':
    domain = json.loads((WEB / 'publication.recipe.json').read_text())['domain']
    for line in sys.stdin:
        hit = json.loads(line)
        hit['callChecks'] = compare(hit['result'], domain)
        print(json.dumps(hit))

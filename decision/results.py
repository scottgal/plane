"""Pair complementary decisions. An always-visible answer gets 18 of 24 right."""
import hashlib
import json
from pathlib import Path
from statistics import median

here = Path(__file__).parent
fixture = hashlib.sha256((here/'../web/callers.py').read_bytes()).hexdigest()
print('model  visible  unchanged  both-right  contradictions  median-ms  VRAM-GiB')
for size in [2,4,9]:
    a, b = [json.loads((here / f'd3-{size}b{suffix}.json').read_text()) for suffix in ('','-inverse')]
    if a['digest'] != b['digest'] or a['fixtureHash'] != fixture or b['fixtureHash'] != fixture:
        raise ValueError('unpaired runs')
    both = contradictions = 0
    for run in (a,b):
        if len(run['rows']) != 24 or sum((r['score'] >= .5) == r['expected'] for r in run['rows']) != run['correct']:
            raise ValueError('inconsistent observations')
    for x, y in zip(a['rows'],b['rows']):
        if (x['adapter'], x['event'], x['expected']) != (y['adapter'], y['event'], not y['expected']):
            raise ValueError('different questions')
        px, py = x['score'] >= .5, y['score'] >= .5
        both += px == x['expected'] and py == y['expected']
        contradictions += px == py
    ms = median(row['ms'] for row in a['rows']+b['rows'])
    print(a['model'], a['correct'], b['correct'], both, contradictions, round(ms,1), round(a['vram']/2**30,2))

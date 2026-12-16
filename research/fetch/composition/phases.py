"""Separate the reader's first observation from the full history."""
import json
from pathlib import Path
import subprocess
import sys

from contracts import transition
from discover import DOMAIN
from induction import ask
from parents import compile_parents, infer
from retrieve import ALL, BOUNDS, REQUIREMENTS, SOURCE, classify, covers, fixtures, mask
from semantic import PATTERNS, TERMS, SemanticVocabulary
from strategies import build


def challenge(root,sdk,core):
    row = build(root,sdk,core,'laterEarly',extra_plans=[[4093,1,6],[4093,1,1,5],[4093,6,1]])
    row['interval'] = BOUNDS
    dll,methods = compile_parents(root,sdk,'Download')
    if methods != fixtures()[1]:
        raise ValueError('Consumer projections changed')
    for replay in row['replays']:
        counts = ','.join(str(s['counter']) for s in replay['steps'])
        replay['parents'] = {entry:subprocess.check_output(
            [sdk,dll,entry,replay['actual'],counts],text=True,timeout=20).splitlines()
            for entry in ('SingleCopy','History')}
    return row


def first_mask(row):
    # Non-overlapping prefix reads leave the counter at zero. This fixture
    # permits every prefix through start and every positive overlap.
    first = '(and (<= offset start) (= copied 0) (<= 1 size 4096) (> next start))'
    vocab = SemanticVocabulary(TERMS)
    after = f"(signed {transition(row['copySite'])})"
    possible = []
    for bits in PATTERNS:
        answer = ask(DOMAIN,first,vocab.relation([bits],'next',after))
        if answer == 'sat':
            possible.append(bits)
        elif answer != 'unsat':
            return None
    for replay in row['replays']:
        step = replay['steps'][0]
        if vocab.encode(step['length'],step['counter'],8) not in possible:
            return None
    return mask(possible) or None


def index_readers(rows):
    index = {}
    for name,row in rows.items():
        history = classify(row)
        if history is None:
            continue
        first = first_mask(row)
        if first and covers(first,history):
            index.setdefault((first,history),[]).append(name)
    return index


def lookup(index,methods,entries):
    first = history = ALL
    if not entries:
        return dict(status='unknown',matches=[])
    for entry in entries:
        goal = infer(methods,entry)['required']
        if goal not in REQUIREMENTS:
            return dict(status='unknown',matches=[])
        if goal == 'firstComplete':
            first &= REQUIREMENTS[goal]
            goal = 'finalOutput'
        history &= REQUIREMENTS[goal]
    matches = sorted(name for (initial,overall),names in index.items()
                     if covers(initial,first) and covers(overall,history) for name in names)
    return dict(status='resolved',matches=matches)


def experiment(rows,methods):
    index = index_readers(rows)
    previous = {}
    for (_,history),names in index.items():
        previous.setdefault((history,history),[]).extend(names)
    results = {}
    for entries in [['Download'],['SingleCopy'],['History'],['SingleCopy','History']]:
        old = lookup(previous,methods,entries)['matches']
        new = lookup(index,methods,entries)['matches']
        goals = [infer(methods,e)['required'] for e in entries]
        expected = sorted(name for name,row in rows.items()
                          if all(row['contracts'][g]['status'] == 'proved' for g in goals))
        if new != expected:
            raise ValueError('Disagreement with bounded reader checks')
        results['+'.join(entries)] = dict(previous=old,matches=new)
    return dict(classes=[dict(first=f,history=h,readers=names) for (f,h),names in index.items()],
                queries=results)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--build']:
        result = challenge(Path(sys.argv[2]),sys.argv[3],sys.argv[4])
    else:
        rows,methods = fixtures()
        rows['laterEarly'] = json.loads((SOURCE/'later-early.json').read_text())
        result = (lookup(index_readers(rows),methods,sys.argv[1:]) if sys.argv[1:]
                  else experiment(rows,methods))
    print(json.dumps(result,indent=2))

"""Retrieve reader candidates by inclusion of their proved accounting relations."""
import json
import sys

from contracts import CONTRACTS, OBLIGATIONS, transition
from discover import close
from induction import SOURCE
from parents import infer
from semantic import PATTERNS, TERMS, SemanticVocabulary, accepted_patterns

BOUNDS = [4092,4100]
ALL = (1 << len(PATTERNS))-1


def mask(patterns):
    return sum(1 << PATTERNS.index(bits) for bits in set(patterns))


# Columns are count == coverage, count == length, coverage == length.
REQUIREMENTS = {
    'finalOutput': mask(p for p in PATTERNS if p[2] == '0' or p[1] == '1'),
    'firstComplete': mask(p for p in PATTERNS if p[1] == p[2]),
    'perCopy': mask(p for p in PATTERNS if p[0] == '1'),
}


def covers(offered,required):
    # An empty relation would imply every contract vacuously.
    return 0 < offered <= ALL and 0 <= required <= ALL and offered & required == offered


def classify(row):
    if (not row.get('binary') or row.get('interval') != BOUNDS
            or row.get('proofs') != dict.fromkeys(OBLIGATIONS,'proved')):
        return None
    try:
        update = transition(row['copySite'])
        vocab = SemanticVocabulary(TERMS)
        sample, = [r for r in row['replays'] if r['plan'] == [4093,7]]
        proof = close(update,vocab.sample(sample,8),vocab.states,vocab.relation)
        if proof['status'] != 'inductive':
            return None
        states = set(proof['states'])
        if any(vocab.sample(r,8)-states for r in row['replays']):
            return None
        return mask(accepted_patterns(vocab.pairs,states)) or None
    except (KeyError,ValueError,IndexError,AttributeError,TypeError):
        return None


def build(rows):
    index = {}
    for name,row in rows.items():
        offered = classify(row)
        if offered is not None:
            index.setdefault(offered,[]).append(name)
    return index


def lookup(index,methods,entries):
    required = ALL
    if not entries:
        return dict(status='unknown',matches=[])
    for entry in entries:
        goal = infer(methods,entry)['required']
        if goal not in REQUIREMENTS:
            return dict(status='unknown',matches=[])
        required &= REQUIREMENTS[goal]
    matches = sorted(name for offered,names in index.items()
                     if covers(offered,required) for name in names)
    return dict(status='resolved',required=required,matches=matches)


def fixtures():
    report = json.loads((SOURCE/'parents-observed.json').read_text())
    rows = report['children']['candidates']
    # These two earlier experiments recorded the interval in their common
    # recipe rather than in each row. Bind only these known fixture files.
    recipe = json.loads((SOURCE/'contracts.json').read_text())
    extra = json.loads((SOURCE/'predict-readers.json').read_text())
    extra['pendingOne'] = json.loads((SOURCE/'pending-observed.json').read_text())
    for name,row in extra.items():
        row.setdefault('interval',recipe['range'])
        rows[name] = row
    return rows,report['methods']


def experiment(rows,methods):
    index = build(rows)
    # Independent bounded results are consulted only after the index exists.
    for goal in CONTRACTS:
        expected = {name for name,row in rows.items() if row['contracts'][goal]['status'] == 'proved'}
        found = {name for offered,names in index.items() if covers(offered,REQUIREMENTS[goal])
                 for name in names}
        if found != expected:
            raise ValueError(f'Bounded disagreement for {goal}: {found ^ expected}')
    entries = ['Download','SingleCopy','History','EitherWay','Unsupported','SingleCopy+History']
    return dict(bounds=BOUNDS,patterns=PATTERNS,classes={str(k):sorted(v) for k,v in index.items()},
                queries={key:lookup(index,methods,key.split('+')) for key in entries})


if __name__ == '__main__':
    rows,methods = fixtures()
    result = (lookup(build(rows),methods,sys.argv[1:]) if sys.argv[1:]
              else experiment(rows,methods))
    print(json.dumps(result,indent=2))

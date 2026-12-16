"""Small searchable catalogue over Khloe's IL checks. Descriptions are curated."""
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import sys
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
RECIPE = json.loads((HERE/'recipe.json').read_text())
NOTES = {
    'Reject': 'Guard allocation',
    'WithinDomain': 'Cumulative byte limit. Count in [0,10485760], length in [1,8192], fixed limit 10485760.',
    'PreservesBound': 'Accepted chunk preserves count bounds.',
    'Decisions': 'Event table coverage and exclusivity.',
    'StrictMutant': 'Cumulative limit. Rejecting equality fails.',
    'MissingInvariant': 'Cumulative limit. Unbounded nonnegative count exposes Int32 addition overflow.',
    'NoLeak': 'Output visibility on failed read.'
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inputs():
    return {name: digest((HERE/name).read_bytes()) for name in (
        'recipe.json', 'answers.json', 'small.json', 'Program.cs.txt', 'generate.py',
        'lookup.py', 'run.sh', 'record.py', '../il/Probe.csproj', '../il/observed.json')}


def search(query, status=None, history_only=False):
    report = json.loads((HERE.parent/'il/observed.json').read_text())
    db = sqlite3.connect(':memory:')
    try:
        db.execute('CREATE VIRTUAL TABLE checks USING fts5(method, note, status, detail, replay, assembly UNINDEXED)')
        for c in report['checks']:
            db.execute('INSERT INTO checks VALUES(?,?,?,?,?,?)',
                       (c['method'], NOTES[c['method']], c['status'], c['message'], ' '.join(c['replays']), report['assemblySha256']))
        if not history_only and (HERE/'observed.json').exists():
            current = json.loads((HERE/'observed.json').read_text())
            if current['inputs'] == inputs():
                for c in current['checks']:
                    db.execute('INSERT INTO checks VALUES(?,?,?,?,?,?)',
                               (c['method'], RECIPE['capability'] + '. ' + RECIPE['contract'],
                                c['status'], c['message'], ' '.join(c['replays']), current['assemblySha256']))
        terms = ' OR '.join('"' + t + '"' for t in re.findall('[a-z0-9]+', query.lower()))
        if not terms:
            return []
        db.row_factory = sqlite3.Row
        rows = db.execute('''SELECT * FROM checks WHERE checks MATCH ?
                             AND (? IS NULL OR status=?) ORDER BY rank, method''', (terms, status, status))
        return [dict(r) for r in rows]
    finally:
        db.close()


def prompt(rows):
    text = (RECIPE['signature'] + '\n' + RECIPE['contract'] +
            '\nWrite ONLY the C# boolean expression after =>. No markdown, comments or semicolon. '
            'Use only the parameters, comparisons, parentheses, &&, ||, +, -, 0 and optional (long) casts.')
    if rows:
        text += '\nHistorical evidence for a different, fixed-limit guard:'
        for r in rows:
            text += f"\n{r['status']}: {r['note']} {r['detail']} {r['replay']}"
    return text


def generate(model):
    endpoint = 'http://127.0.0.1:11434/api/'
    with urlopen(endpoint+'tags', timeout=10) as response:
        digest = next(m['digest'] for m in json.load(response)['models'] if m['name'] == model)
    runs = []
    for rows in ([], search(RECIPE['query'], history_only=True)):
        text = prompt(rows)
        body = dict(model=model, prompt=text, stream=False,
                    options=dict(temperature=0, seed=42, num_predict=180))
        if model.startswith('qwen3'):
            body['think'] = False
        with urlopen(Request(endpoint+'generate', json.dumps(body).encode(),
                             {'Content-Type':'application/json'}), timeout=120) as response:
            answer = json.load(response)['response']
        runs.append(dict(evidence=[r['method'] for r in rows],
                         promptSha256=hashlib.sha256(text.encode()).hexdigest(), answer=answer))
    return dict(model=model, digest=digest, runs=runs)


if __name__ == '__main__':
    if sys.argv[1:2] == ['--generate']:
        result = generate(sys.argv[2])
    else:
        result = search(*(sys.argv[1:] or [RECIPE['query']]))
    print(json.dumps(result, indent=2))

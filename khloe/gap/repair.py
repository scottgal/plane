"""Sample matched retries. Model responses are data until separately reviewed."""
import json
import re
from urllib.request import Request, urlopen
from lookup import HERE, RECIPE, digest, inputs, prompt, search

MODEL = json.loads((HERE/'small.json').read_text())
BASE = json.loads((HERE/'observed.json').read_text())
API = 'http://127.0.0.1:11434/api/'
OPTIONS = dict(temperature=0, seed=42, num_predict=180)


def witness(message):
    values = dict(re.findall(r'(count|length|limit) = (-?\d+)', message))
    return [int(values[k]) for k in ('count', 'length', 'limit')]


def pairs():
    if BASE['inputs'] != inputs():
        raise ValueError('Stale baseline')
    for old, name in zip(MODEL['runs'], ['SmallPlain', 'SmallEvidence']):
        row = next(r for r in BASE['checks'] if r['method'] == name)
        if row['status'] != 'refuted' or not row['replays']:
            raise ValueError('Expected a confirmed failure')
        text = prompt(search(RECIPE['query'], history_only=True) if old['evidence'] else [])
        if digest(text.encode()) != old['promptSha256']:
            raise ValueError('Original prompt changed')
        text += '\nYour previous answer was incorrect: ' + old['answer']
        point = witness(row['message'])
        for arm in ['Retry', 'Witness']:
            extra = ''
            if arm == 'Witness':
                extra = '\nFailed input: count={}, length={}, limit={}. Expected true, got false.'.format(*point)
            yield name + arm, point, text + extra + '\nRepair the expression for the entire contract. Return the expression only.'


def sample():
    with urlopen(API+'tags', timeout=10) as response:
        versions = json.load(response)['models']
    if not any(m['name'] == MODEL['model'] and m['digest'] == MODEL['digest'] for m in versions):
        raise ValueError('Original model unavailable')
    runs = {}
    for name, point, text in pairs():
        body = dict(model=MODEL['model'], prompt=text, stream=False, think=False, options=OPTIONS)
        with urlopen(Request(API+'generate', json.dumps(body).encode(),
                             {'Content-Type':'application/json'}), timeout=120) as response:
            answer = json.load(response)['response']
        runs[name] = dict(promptSha256=digest(text.encode()), answer=answer)
    return dict(model=MODEL['model'], digest=MODEL['digest'], options=OPTIONS, runs=runs)


if __name__ == '__main__':
    print(json.dumps(sample(), indent=2))

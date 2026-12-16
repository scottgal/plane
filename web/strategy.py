"""Extract the destination of each write, including transfers at reader exit."""
import ast
import hashlib
import json
from pathlib import Path

from publication import Effects, Raised, Returned, Unknown, compatible
from reader_effects import recognise

HERE = Path(__file__).parent


def strategy(fn, summary):
    # Recognise one sink or a single private buffer. Don't collapse double commits.
    routes = {}
    try:
        for event, outcome in summary.events().items():
            run = Effects(fn, outcome)
            try:
                run.block(fn.body)
            except (Returned, Raised) as result:
                if str(result) != outcome.signal:
                    return None
            else:
                return None
            if run.transfers == [('reader', 0)]:
                routes[event] = 'direct'
            elif run.transfers == [('reader', 1)]:
                routes[event] = 'discard'
            elif run.transfers == [('reader', 1), (1, 0)]:
                routes[event] = 'append'
            else:
                return None
    except Unknown:
        return None
    if routes['empty'] != routes['success'] or routes['early_interrupt'] != routes['interrupted']:
        return None
    direct = [action == 'direct' for action in routes.values()]
    if any(direct) and not all(direct):
        return None
    return dict(chunkDestination='output' if all(direct) else 'private byte buffer',
                onSuccess=routes['success'], onRejection=routes['rejected'],
                onInterruption=routes['interrupted'])


def extract(source, reader, recipe):
    summary = recognise(reader)
    module = ast.parse(source)
    eligible = compatible(module, summary, recipe)
    choices = {fn.name: strategy(fn, summary) for fn in module.body if isinstance(fn, ast.FunctionDef)}
    selected = {name: choices[name] for name in eligible if choices[name] is not None}
    unique = {json.dumps(value, sort_keys=True) for value in selected.values()}
    return dict(readerHash=hashlib.sha256(reader.encode()).hexdigest(),
                callersHash=hashlib.sha256(source.encode()).hexdigest(),
                strategies=choices, eligible=list(selected),
                selected=next(iter(selected.values())) if len(unique) == 1 else None)


if __name__ == '__main__':
    recipe = json.loads((HERE / 'publication.recipe.json').read_text())
    source = (HERE / 'callers.py').read_text()
    reader = (HERE / 'state' / recipe['reader']).read_text()
    print(json.dumps(extract(source, reader, recipe), indent=2))

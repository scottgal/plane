"""Exact recipe match after discovery. Only export a reviewed local expression."""
import json
from generate import candidates
from lookup import HERE, RECIPE, inputs, search


def resolve(request, report):
    if request != RECIPE or report.get('inputs') != inputs():
        return None
    hits = {r['method'] for r in search(request['query'], 'proved')
            if r['assembly'] == report['assemblySha256']}
    for name, model, expr in candidates():
        for row in report['checks']:
            if (name in hits and row['method'] == name and row['model'] == model
                    and row['expression'] == expr and row['status'] == 'proved'
                    and row['mismatches'] == 0):
                return f"static class {name} {{ {RECIPE['signature']} => {expr}; }}"
    return None


if __name__ == '__main__':
    source = resolve(RECIPE, json.loads((HERE/'observed.json').read_text()))
    if source is None:
        raise SystemExit('No matching checked expression')
    print(source)

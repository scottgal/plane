"""Rebuild only reviewed expression snapshots. No model output is executed live."""
import hashlib
import json
import re
from lookup import HERE, RECIPE, prompt, search

def candidates():
    for file, prefix in [('answers.json','Coder'), ('small.json','Small')]:
        model = json.loads((HERE/file).read_text())
        plain, augmented = model['runs']
        for name, run, rows in [('Plain',plain,[]), ('Evidence',augmented,search(RECIPE['query'], history_only=True))]:
            if (run['promptSha256'] != hashlib.sha256(prompt(rows).encode()).hexdigest()
                    or run['evidence'] != [r['method'] for r in rows]):
                raise ValueError('Stale generation context')
            expr = re.sub(r'^\s*=>\s*', '', run['answer']).strip()
            if len(expr) > 512 or not re.fullmatch(
                    r'(?:count|length|limit|true|false|\(long\)|[0()<>+ -]|&&|\|\||==|>=|<=)+', expr):
                raise ValueError('Unsupported expression')
            yield prefix+name, model['model'], expr


if __name__ == '__main__':
    if RECIPE['signature'] != 'public static bool Reject(int count, int length, int limit)':
        raise ValueError('Unsupported signature')
    for name, _, expr in candidates():
        print(f'static class {name} {{ {RECIPE["signature"]} => {expr}; }}')
        print(f'''static class Check{name}
{{
    [Prove]
    public static bool {name}(int count, int length, int limit) =>
        global::{name}.Reject(count, length, limit) == Oracle.Reject(count, length, limit);
}}''')

"""Extract a five-call experiment from one known reader and its challenge tests."""
import ast
import json
from pathlib import Path

from evidence import digest, environment
from reader_effects import recognise

HERE = Path(__file__).parent


def cases_from_test(text, limit):
    fn, = [n for n in ast.parse(text).body if isinstance(n, ast.FunctionDef) and n.name == 'challenge']
    loop, = [n for n in fn.body if isinstance(n, ast.For) and n.target.id == 'size']
    errors, = [n for n in loop.body if isinstance(n, ast.For)]
    kinds = [n.id for n in errors.iter.elts]

    def size(expr):
        if isinstance(expr, ast.Name) and expr.id == 'LIMIT':
            return limit
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, (ast.Add, ast.Sub)):
            return size(expr.left) + (1 if isinstance(expr.op, ast.Add) else -1) * size(expr.right)
        if isinstance(expr, ast.Constant) and type(expr.value) is int:
            return expr.value
        raise ValueError('unrecognised test size')

    accepted = sorted(size(n) for n in loop.iter.elts)
    rejected, = [size(n.test.left.args[1]) for n in fn.body if isinstance(n, ast.Assert)
                 and ast.unparse(n.test.left.func) == 'run_one'
                 and ast.unparse(n.test.left.args[2]) == 'None']
    assert kinds == ['OSError', 'ValueError'] and accepted[0] == 0
    assert accepted[-2:] == [limit - 1, limit] and rejected == limit + 1
    return accepted, rejected, kinds


def plan(folder):
    source = (folder / 'assembled.py').read_text()
    reader, = [n for n in ast.parse(source).body if getattr(n, 'name', '') == 'copy_checked']
    summary = recognise(ast.get_source_segment(source, reader))
    guard = json.loads((folder.parent / 'derived/guard.json').read_text())
    limit, cap = summary.limit, summary.max_chunk
    assert guard['contract']['condition'] == ['>', {'arg': 0}, limit]
    test = (HERE / 'check_origin.py').read_text()
    sizes, over, kinds = cases_from_test(test, limit)
    env = environment()
    current = [[limit, None], [over, None]] + [[s, k] for k in kinds for s in env[k]]
    derived = [[sizes[0], None], [sizes[-1], None], [over, None],
               [sizes[-2], kinds[0]], [sizes[-1], kinds[1]]]
    assert len(current) == len(derived) == 5
    return dict(readerHash=digest(source.encode()), testHash=digest(test.encode()), guard=guard['id'],
                limit=limit, cap=cap, current=current, derived=derived,
                arms={'current': ['current', 'zeros', 'full'],
                      'sizesOnly': ['derived', 'zeros', 'full'],
                      'payloadOnly': ['current', 'pattern', 'full'],
                      'combined': ['derived', 'pattern', 'shortFirst']})


if __name__ == '__main__':
    print(json.dumps(plan(HERE / 'state'), indent=2))

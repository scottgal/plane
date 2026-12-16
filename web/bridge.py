"""Small search space: one typed handler around a known caller."""
import ast
from copy import deepcopy
from publication import compatible


def bridge(module, summary, recipe):
    if not summary or compatible(module,summary,recipe):
        return {}
    choices={}
    for fn in module.body:
        if not isinstance(fn,ast.FunctionDef):
            continue
        for exc in ('ValueError','OSError'):
            variant=deepcopy(fn)
            wrapper=ast.parse(f'try:\n    pass\nexcept {exc}:\n    return False').body[0]
            wrapper.body=variant.body
            variant.body=[wrapper]
            candidate=ast.Module(body=[variant],type_ignores=[])
            if compatible(candidate,summary,recipe):
                choices[fn.name]=ast.unparse(variant)
    return choices

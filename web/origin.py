"""Two bounded alternatives to classifying a reader error by its type alone."""
import ast
from publication import compatible
from reader_effects import analyse_loop, infer


def candidates(source, callers, recipe):
    """Only the known generated synchronous reader grammar is supported."""
    summary = infer(source)
    if (not summary or summary.success != 'return True' or
            summary.rejected not in ('raise ValueError', 'raise OSError') or
            recipe['signals']['rejected'] != 'return False'):
        return {}

    # Only the validated size guard changes. Invalid input and iterator errors
    # must keep propagating, even when they have exactly the same exception type.
    _, tree, rejection = analyse_loop(source)
    reader = tree.body[0].name
    if reader != 'copy_checked':
        return {}

    class ChangeRejection(ast.NodeTransformer):
        def visit_Raise(self, node):
            if node is rejection:
                return ast.copy_location(ast.Return(value=ast.Constant(False)), node)
            return node

    local = ast.unparse(ChangeRejection().visit(tree))
    adapted = infer(local)
    if not adapted or adapted.rejected != 'return False':
        return {}
    module = ast.parse(callers)
    valid = compatible(module, adapted, recipe)
    if not valid:
        return {}
    options = [fn for fn in module.body if isinstance(fn,ast.FunctionDef) and fn.name in valid]
    chosen = min(options,key=lambda fn:len(ast.get_source_segment(callers,fn)))
    if chosen.name in ('read_checked','copy_checked','_adapt','OSError','ValueError'):
        return {}
    adapter = ast.get_source_segment(callers,chosen)

    # Preserve the source. Only the operation which receives the first valid
    # chunk crossing the budget can report oversize. The recognised loop checks
    # this chunk before any write or further read. Other errors propagate.
    error = summary.rejected.split()[1]
    boundary = source.rstrip()+f'''


def _adapt(chunks, write):
    remaining = {summary.limit}

    def tracked():
        nonlocal remaining
        for chunk in chunks:
            if type(chunk) is not bytes:
                raise TypeError('expected bytes')
            if 0 < len(chunk) <= {summary.max_chunk}:
                remaining -= len(chunk)
            yield chunk

    try:
        return copy_checked(tracked(), write)
    except {error}:
        if remaining >= 0:
            raise
        return False'''

    def bind(code, operation):
        return f'{code}\n\n\n{adapter}\n\n\ndef read_checked(chunks, output):\n    return {chosen.name}({operation}, chunks, output)\n'

    return {'site':bind(local,reader), 'boundary':bind(boundary,'_adapt')}


def reuse(candidate, previous, record, recipe):
    """Narrow syntactic reuse gate for these self-contained Python fixtures.

    Caller supplies a trusted record. Tests still have to be run for this recipe.
    """
    import hashlib
    if record.get('recipe') != recipe:
        return None
    if hashlib.sha256(previous.encode()).hexdigest() != record.get('solutionSha256'):
        return None
    if ast.dump(ast.parse(previous)) != ast.dump(ast.parse(candidate)):
        return None
    return previous

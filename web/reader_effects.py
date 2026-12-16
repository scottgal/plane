"""Recognise one streaming loop without executing source or loading a module.

The iterator and sink are the environment: positive byte chunks, OSError on
interruption, successful writes. Model only the simple generated loop.
"""
import ast
from dataclasses import dataclass


@dataclass(frozen=True)
class Exit:
    signal: str
    wrote: bool


@dataclass(frozen=True)
class Summary:
    max_chunk: int
    limit: int
    success: str
    rejected: str

    def events(self):
        # Rejection must follow at least one successful write when max_chunk <= limit.
        return {
            'success': Exit(self.success, True),
            'rejected': Exit(self.rejected, True),
            'interrupted': Exit('raise OSError', True),
            'empty': Exit(self.success, False),
            'early_interrupt': Exit('raise OSError', False),
        }


class Unsupported(Exception):
    pass


def require(condition):
    if not condition:
        raise Unsupported


def integer(expr):
    require(isinstance(expr, ast.Constant) and type(expr.value) is int)
    return expr.value


def assigned(stmt):
    require(isinstance(stmt, ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0], ast.Name))
    return stmt.targets[0].id, stmt.value


def named(expr, name):
    return isinstance(expr, ast.Name) and expr.id==name


def call(expr, function, argument):
    return (isinstance(expr, ast.Call) and named(expr.func, function) and not expr.keywords
            and len(expr.args)==1 and named(expr.args[0], argument))


def branch(stmt):
    require(isinstance(stmt, ast.If) and not stmt.orelse and len(stmt.body)==1)
    return stmt.test, stmt.body[0]


def signal(stmt):
    if isinstance(stmt, ast.Return) and isinstance(stmt.value, ast.Constant) and type(stmt.value.value) is bool:
        return 'return '+str(stmt.value.value)
    require(isinstance(stmt, ast.Raise) and stmt.cause is None and isinstance(stmt.exc, ast.Call))
    exc=stmt.exc
    require(isinstance(exc.func, ast.Name) and exc.func.id in ('OSError','ValueError'))
    require(not exc.keywords and len(exc.args)==1 and isinstance(exc.args[0], ast.Constant)
            and type(exc.args[0].value) is str)
    return 'raise '+exc.func.id


def analyse_loop(source):
    tree=ast.parse(source)
    require(len(tree.body)==1 and isinstance(tree.body[0], ast.FunctionDef))
    fn=tree.body[0]
    args=fn.args
    require(not (fn.decorator_list or args.defaults or args.posonlyargs or args.kwonlyargs or
                 args.vararg or args.kwarg or fn.returns or any(a.annotation for a in args.args)))
    require(len(args.args)==2 and len(fn.body)==3)
    chunks,write=(a.arg for a in args.args)
    initial,loop,done=fn.body
    count,zero=assigned(initial)
    require(integer(zero)==0 and isinstance(loop, ast.For) and named(loop.iter,chunks)
            and isinstance(loop.target,ast.Name) and not loop.orelse and len(loop.body)==5)
    chunk=loop.target.id
    measure,domain,update,guard,emit=loop.body
    size,expression=assigned(measure)
    names={chunks,write,count,chunk,size}
    require(len(names)==5 and not names.intersection({'len','ValueError','OSError',fn.name})
            and fn.name not in ('len','ValueError','OSError'))
    require(call(expression,'len',chunk))
    test,invalid=branch(domain)
    require(isinstance(test,ast.UnaryOp) and isinstance(test.op,ast.Not))
    cmp=test.operand
    require(isinstance(cmp,ast.Compare) and len(cmp.ops)==2 and isinstance(cmp.ops[0],ast.Lt)
            and isinstance(cmp.ops[1],ast.LtE) and integer(cmp.left)==0
            and named(cmp.comparators[0],size) and signal(invalid)=='raise ValueError')
    cap=integer(cmp.comparators[1])
    if isinstance(update,ast.AugAssign):
        require(named(update.target,count) and isinstance(update.op,ast.Add) and named(update.value,size))
    else:
        target,add=assigned(update)
        require(target==count and isinstance(add,ast.BinOp) and isinstance(add.op,ast.Add)
                and named(add.left,count) and named(add.right,size))
    test,oversize=branch(guard)
    require(isinstance(test,ast.Compare) and named(test.left,count) and len(test.ops)==1
            and isinstance(test.ops[0],(ast.Gt,ast.GtE)))
    limit=integer(test.comparators[0])-int(isinstance(test.ops[0],ast.GtE))
    require(0<cap<=limit and isinstance(emit,ast.Expr) and call(emit.value,write,chunk))
    return Summary(cap,limit,signal(done),signal(oversize)),tree,oversize


def recognise(source):
    summary,_,_=analyse_loop(source)
    return summary


def infer(source):
    try:
        return recognise(source)
    except (Unsupported,SyntaxError):
        return None

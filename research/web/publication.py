"""Static effect analysis for a small grammar of three-argument reader adapters.

Reader effects come from reader_effects.py. Input and output are distinct.
"""
import ast
from dataclasses import dataclass

class Unknown(Exception):
    pass

class Raised(Exception):
    pass

class Returned(Exception):
    pass

@dataclass(frozen=True)
class Buffer:
    slot: int

@dataclass(frozen=True)
class Extend:
    target: Buffer

READER, CHUNKS = object(), object()

class Effects:
    def __init__(self, fn, outcome):
        if len(fn.args.args)!=3 or fn.decorator_list or fn.args.posonlyargs or fn.args.kwonlyargs:
            raise Unknown
        self.public=Buffer(0)
        self.buffers=[False]
        self.env=dict(zip((a.arg for a in fn.args.args),(READER, CHUNKS, self.public)))
        self.outcome=outcome
        self.used=False
        self.transfers=[]
        self.active_error=None

    def expr(self,node):
        if isinstance(node,ast.Name):
            if node.id not in self.env:
                raise Unknown
            return self.env[node.id]
        if isinstance(node,ast.Constant) and type(node.value) is bool:
            return node.value
        if isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.Not):
            return not self.condition(node.operand)
        if isinstance(node,ast.Attribute) and node.attr=='extend':
            target=self.expr(node.value)
            if isinstance(target,Buffer):
                return Extend(target)
        if isinstance(node,ast.Call) and not node.keywords:
            if isinstance(node.func,ast.Name) and node.func.id=='bytearray' and not node.args and 'bytearray' not in self.env:
                self.buffers.append(False)
                return Buffer(len(self.buffers)-1)
            target=self.expr(node.func)
            args=[self.expr(arg) for arg in node.args]
            if target is READER and len(args)==2 and args[0] is CHUNKS and isinstance(args[1],Extend):
                if self.used:
                    raise Unknown
                self.used=True
                self.transfers.append(("reader", args[1].target.slot))
                self.buffers[args[1].target.slot] |= self.outcome.wrote
                if self.outcome.signal.startswith('raise '):
                    raise Raised(self.outcome.signal)
                if self.outcome.signal not in ('return True','return False'):
                    raise Unknown
                return self.outcome.signal=='return True'
            if isinstance(target,Extend) and len(args)==1 and isinstance(args[0],Buffer):
                self.transfers.append((args[0].slot, target.target.slot))
                self.buffers[target.target.slot] |= self.buffers[args[0].slot]
                return None
        raise Unknown

    def condition(self,node):
        value=self.expr(node)
        if type(value) is not bool:
            raise Unknown
        return value

    def block(self,statements):
        for stmt in statements:
            if isinstance(stmt,ast.Assign) and len(stmt.targets)==1 and isinstance(stmt.targets[0],ast.Name):
                self.env[stmt.targets[0].id]=self.expr(stmt.value)
            elif isinstance(stmt,ast.Expr):
                self.expr(stmt.value)
            elif isinstance(stmt,ast.Return):
                value=self.expr(stmt.value) if stmt.value is not None else None
                if type(value) is not bool:
                    raise Unknown
                raise Returned('return '+str(value))
            elif isinstance(stmt,ast.If):
                self.block(stmt.body if self.condition(stmt.test) else stmt.orelse)
            elif isinstance(stmt,ast.Try):
                if stmt.handlers and (len(stmt.handlers)!=1 or stmt.handlers[0].name or
                        not isinstance(stmt.handlers[0].type,ast.Name) or
                        stmt.handlers[0].type.id not in ('OSError','ValueError') or stmt.handlers[0].type.id in self.env):
                    raise Unknown
                # Unknown is an analysis failure, never a Python control-flow exit
                # that a return in finally can override.
                try:
                    try:
                        self.block(stmt.body)
                    except Raised as error:
                        if not stmt.handlers or str(error)!='raise '+stmt.handlers[0].type.id:
                            raise
                        previous=self.active_error
                        self.active_error=error
                        try:
                            self.block(stmt.handlers[0].body)
                        finally:
                            self.active_error=previous
                    else:
                        self.block(stmt.orelse)
                except (Raised, Returned):
                    self.block(stmt.finalbody)
                    raise
                self.block(stmt.finalbody)
            elif isinstance(stmt,ast.Raise) and stmt.exc is None:
                if self.active_error is None:
                    raise Unknown
                raise self.active_error
            else:
                raise Unknown

def trace(fn, exit_effect):
    if exit_effect is None:
        return 'unknown','unknown'
    try:
        analysis=Effects(fn,exit_effect)
        try:
            analysis.block(fn.body)
        except (Raised,Returned) as completed:
            if not analysis.used:
                raise Unknown
            return ('visible' if analysis.buffers[0] else 'withheld'),str(completed)
    except Unknown:
        pass
    return 'unknown','unknown'


def predict(fn,summary):
    outcomes=summary.events() if summary else {}
    return {event:trace(fn,outcomes.get(event))[0]
            for event in ('success','rejected','interrupted')}


def select(predictions, required):
    """No automatic admission on missing or unresolved evidence."""
    if set(required)!={'success','rejected','interrupted'} or not set(required.values())<={'visible','withheld'}:
        raise ValueError('expected a policy for every reader exit')
    return [name for name, facts in predictions.items()
            if all(facts.get(event)==value for event,value in required.items())]


def compatible(module,summary,recipe):
    required=recipe['publicBytes']
    signals=recipe['signals']
    if set(signals)!=set(required) or not set(signals.values())<={
            'return True','return False','raise ValueError','raise OSError'}:
        raise ValueError('expected a signal for each outcome')
    if not summary or recipe.get('domain')!=dict(maxChunk=summary.max_chunk,limit=summary.limit,
            iteratorErrors=['OSError'],sink='infallible-bytearray'):
        return []
    fns={fn.name:fn for fn in module.body if isinstance(fn,ast.FunctionDef)}
    candidates=select({name:predict(fn,summary) for name,fn in fns.items()},required)
    events=summary.events()
    return [name for name in candidates
            if all(trace(fns[name],events[key])[1]==value for key,value in signals.items())]

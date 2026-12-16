"""Static effect analysis for a small grammar of three-argument reader adapters.

The reader contract says at least one nonempty write precedes each modelled
outcome. Input and output are distinct. Only caller statements are interpreted.
"""
import ast
from dataclasses import dataclass

class Unknown(Exception):
    pass

class Interrupted(Exception):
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
                self.buffers[args[1].target.slot]=True
                if self.outcome=='interrupted':
                    raise Interrupted
                return self.outcome=='success'
            if isinstance(target,Extend) and len(args)==1 and isinstance(args[0],Buffer):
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
                if stmt.value is not None:
                    self.expr(stmt.value)
                raise Returned
            elif isinstance(stmt,ast.If):
                self.block(stmt.body if self.condition(stmt.test) else stmt.orelse)
            elif isinstance(stmt,ast.Try):
                if stmt.handlers and (len(stmt.handlers)!=1 or stmt.handlers[0].name or
                        not isinstance(stmt.handlers[0].type,ast.Name) or
                        stmt.handlers[0].type.id!='OSError' or 'OSError' in self.env):
                    raise Unknown
                # Unknown is an analysis failure, never a Python control-flow exit
                # that a return in finally can override.
                try:
                    try:
                        self.block(stmt.body)
                    except Interrupted:
                        if not stmt.handlers:
                            raise
                        self.block(stmt.handlers[0].body)
                    else:
                        self.block(stmt.orelse)
                except (Interrupted, Returned):
                    self.block(stmt.finalbody)
                    raise
                self.block(stmt.finalbody)
            elif isinstance(stmt,ast.Raise) and stmt.exc is None:
                raise Interrupted
            else:
                raise Unknown

def predict(fn):
    result={}
    for event in ('success','rejected','interrupted'):
        try:
            analysis=Effects(fn,event)
            try:
                analysis.block(fn.body)
            except (Interrupted,Returned):
                pass
            if not analysis.used:
                raise Unknown
            result[event]='visible' if analysis.buffers[0] else 'withheld'
        except Unknown:
            result[event]='unknown'
    return result

def select(predictions, required):
    """No automatic admission on missing or unresolved evidence."""
    if set(required)!={'success','rejected','interrupted'} or not set(required.values())<={'visible','withheld'}:
        raise ValueError('expected a policy for every reader exit')
    return [name for name, facts in predictions.items()
            if all(facts.get(event)==value for event,value in required.items())]

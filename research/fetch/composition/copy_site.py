"""Conservative fixture check for the reviewed eight-byte Release build."""
import hashlib
from pathlib import Path
import re
import subprocess

BASELINE = Path(__file__).parent/'stream/Read.il'


def listing(tool, dll):
    text = subprocess.check_output([tool,'--disable-updatecheck','-il','-t','Reader',dll],
                                   timeout=30,text=True)
    methods = re.findall(r'^\s*\.method\b(?:(?!\.method\b).)*?// end of method Reader::Read$',
                         text, re.MULTILINE | re.DOTALL)
    if len(methods) != 1:
        raise ValueError('Expected exactly one Reader.Read body')
    # Keep locals, branches, exception regions, call signatures and argument instructions.
    return '\n'.join(s.strip() for s in methods[0].splitlines()
                     if s.strip() and not s.strip().startswith('//')) + '\n'


# Only these exact signatures are modelled. All calls except CopyTo produce a value.
SPAN = 'call valuetype [System.Runtime]System.Span`1<!!0> [System.Memory]System.MemoryExtensions::AsSpan<uint8>'
COPY = ('call instance void valuetype [System.Runtime]System.Span`1<uint8>::'
        'CopyTo(valuetype [System.Runtime]System.Span`1<!0>)')
CALLS = {
    'call int32 Reader::Source(int32, int32)': ('source', 2),
    'call int32 Reader::Destination(int32, int32)': ('destination', 2),
    SPAN+'(!!0[], int32, int32)': ('slice', 3),
    SPAN+'(!!0[], int32)': ('tail', 2),
    COPY: ('copy', 2),
}


def copy_expression(ops, span):
    """Follow stack values through the one straight-line copy block."""
    if any(ops.count(call) != 1 for call in CALLS):
        raise ValueError('Expected each reviewed call exactly once')
    stack = []
    copied_span = None
    locals_ = {1:'buffer', 2:'result', 3:'offset', 4:'copied', 6:'size', 7:'first', 8:'last'}
    if ops[-1] != 'stloc.s 4':
        raise ValueError('Expected final counter store')
    for op in ops[:-1]:
        if op == COPY:
            if len(stack) != 2 or stack[0] != ('address',span):
                raise ValueError('Unexpected copy arguments')
            copied_span = (locals_[span], stack[1])
            stack.clear()
        elif op in CALLS:
            name, count = CALLS[op]
            args = [stack.pop() for _ in range(count)]
            stack.append((name, *reversed(args)))
        elif op in ('add','sub'):
            right = stack.pop()
            stack.append((op,stack.pop(),right))
        elif op == 'pop':
            stack.pop()
        elif re.fullmatch(r'ldc[.]i4[.][0-8]', op):
            stack.append(int(op[-1]))
        elif op.startswith('ldc.i4 '):
            stack.append(int(op.split()[1]))
        elif m := re.fullmatch(r'ldloc(?:\.s |\.)(\d+)', op):
            index = int(m[1])
            if index == span:
                raise ValueError(op)
            stack.append(locals_[index])
        elif op == f'ldloca.s {span}':
            stack.append(('address',span))
        elif op == f'stloc.s {span}':
            locals_[span] = stack.pop()
        elif span == 11 and op == 'stloc.s 10':
            locals_[10] = stack.pop()
        else:
            raise ValueError(op)
    if len(stack) != 1 or copied_span is None:
        raise ValueError('Unexpected counter update')
    return (*copied_span, stack[0])


def copy_paths(block):
    """Split one size, offset or overlap-end comparison into both paths, including the common suffix."""
    labels, ops = zip(*(line.split(': ',1) for line in block))
    if len(set(labels)) != len(labels):
        raise ValueError('Duplicate instruction')
    if not any(op.startswith(('bne.un','beq')) for op in ops):
        return {'direct': ops}
    # This fixture starts the block with an empty stack. The comparison consumes
    # exactly the two loads. No side effects or residual stack cross the guard.
    variable = {'ldloc.s 6':'size', 'ldloc.3':'offset', 'ldloc.s 8':'last'}[ops[0]]
    if not re.fullmatch(r'ldc.i4 [0-9]+',ops[1]):
        raise ValueError('Unknown guard operands')
    guard = re.fullmatch(r'(bne.un|beq)(?:\.s)? (IL_[0-9a-f]+)',ops[2])
    if not guard:
        raise ValueError('Unknown condition')
    alternate = labels.index(guard[2])
    jump = re.fullmatch(r'br(?:\.s)? (IL_[0-9a-f]+)',ops[alternate-1])
    if not jump:
        raise ValueError('Missing join')
    join = labels.index(jump[1])
    if not 4 < alternate < join:
        raise ValueError('Expected forward branches')
    left, right = ops[3:alternate-1] + ops[join:], ops[alternate:]
    if guard[1] == 'beq':
        left, right = right, left
    width = int(ops[1].split()[1])
    return {f'{variable} == {width}':left, f'{variable} != {width}':right}


def normalise(text):
    lines = text.splitlines()
    slot = lines.index('[9] uint8[],') + 1
    span = 10
    if lines[slot] == '[10] int32,':
        lines.pop(slot)
        span = 11
    if lines[slot] != f'[{span}] valuetype [System.Runtime]System.Span`1<uint8>':
        raise ValueError('Unknown local layout')
    lines[slot] = 'span local'
    start, = [i+1 for i,line in enumerate(lines) if ': bge.s ' in line]
    copy, = [i for i,line in enumerate(lines) if line.endswith(': '+COPY)]
    end, = [i+1 for i,line in enumerate(lines) if i > copy and line.endswith(': stloc.s 4')]
    if copy <= start:
        raise ValueError('Unexpected copy block')
    paths = copy_paths(lines[start:end])
    expressions = {guard:copy_expression(ops,span) for guard,ops in paths.items()}
    # Renumber only surviving labels. Any branch into the replaced block fails closed.
    lines[start:end] = ['copy block']
    labels = {line.split(':')[0]:str(i) for i,line in enumerate(lines) if line.startswith('IL_')}
    outer = re.sub(r'IL_[0-9a-f]+', lambda m: labels[m[0]], '\n'.join(lines))
    # Longer blocks may require a long branch to the same EOF instruction.
    return outer.replace(': brfalse.s ', ': brfalse '), expressions


def evidence(actual):
    baseline = BASELINE.read_text()
    try:
        reviewed, expected = normalise(baseline)
        outer, paths = normalise(actual)
        checks = {guard:expr == expected['direct'] for guard,expr in paths.items()}
        if outer != reviewed:
            raise ValueError('Surrounding code changed')
        equivalent = all(checks.values())
    except (ValueError, KeyError, IndexError, TypeError):
        equivalent, checks = False, {}
    result = dict(matches=actual == baseline, flowMatches=equivalent,
                  listingHash=hashlib.sha256(actual.encode()).hexdigest(),
                  destinationCalls=actual.count('Reader::Destination('))
    if len(checks) > 1:
        result['paths'] = checks
    if (equivalent or len(checks) > 1) and actual != baseline:
        result['listing'] = actual
    return result


def accepts(site):
    if not isinstance(site,dict) or not site.get('flowMatches'):
        return False
    text = site.get('listing', BASELINE.read_text())
    return isinstance(text,str) and site == evidence(text)


def inspect_copy(root, dll):
    return evidence(listing(root/'tools/ilspycmd', dll))


DESTINATION = ('destination','first','last')
ARGUMENTS = {
    'sourceIndex': ('source','first','offset'),
    'destination': DESTINATION,
    'copyLength': ('sub','last','first'),
}


def scalar(term, *, progress=False):
    # For unchecked add/sub the low 32 bits depend only on the low bits of
    # the operands. Reduce once at comparison, even when intermediates wrap.
    for name, reference in ARGUMENTS.items():
        if term == reference:
            return name
    if term == 'first' and progress:
        return 'first'
    if term in ('size','offset','copied'):
        return term
    if type(term) is int and 0 <= term <= 2147483647:
        return str(term)
    if isinstance(term, tuple) and len(term) == 3 and term[0] in ('add','sub'):
        op = '+' if term[0] == 'add' else '-'
        return f'({op} {scalar(term[1],progress=progress)} {scalar(term[2],progress=progress)})'
    raise ValueError('Unsupported copy expression')


def solve_path(guard, bounds, *, exclude=(), differing=None, argument="destination", expected=None):
    """Overapproximate reads entering the reviewed copy block under Stream.Read's contract."""
    match = re.fullmatch(r'(size|offset) (==|!=) ([0-9]+)', guard)
    start, end = bounds
    if (not match or type(start) != int or type(end) != int
            or not 0 <= start < end <= 10485760):
        return {'status':'unknown'}
    variable, relation, value = match.groups()
    op = '=' if relation == '==' else 'distinct'
    comparison = ''
    if differing is not None:
        try:
            candidate = scalar(differing,progress=expected is not None)
            reference = argument if expected is None else scalar(expected)
        except ValueError:
            return {'status':'unknown'}
        if argument not in ARGUMENTS:
            return {'status':'unknown'}
        # Each original argument is a shared symbol. No relationship between
        # the three is assumed, so identities hold even for arbitrary values.
        declarations = [f'(declare-const {name} Int)' for name in (*ARGUMENTS,'copied')]
        declarations.append(f'(define-fun first () Int (ite (> offset {start}) offset {start}))')
        comparison = '\n'.join(declarations + [
            f'(assert (distinct (mod (- {candidate} {reference}) 4294967296) 0))'])
    blocked = []
    for offset, size in exclude:
        if type(offset) != int or type(size) != int or offset < 0 or size < 1:
            raise ValueError('Invalid previous read')
        blocked.append(f'(assert (or (distinct offset {offset}) (distinct size {size})))')
    query = f"""(set-logic QF_LIA)
(declare-const offset Int)
(declare-const size Int)
(assert (and (<= 0 offset) (<= 1 size) (<= size 4096)
             (<= (+ offset size) 10485760)
             (< offset {end}) (> (+ offset size) {start})))
(assert ({op} {variable} {value}))
{comparison}
{' '.join(blocked)}
(minimize offset)
(minimize size)
(check-sat)
"""
    def run(script):
        return subprocess.check_output(['z3','-in'],input=script,text=True,timeout=3).strip()
    try:
        answer = run(query)
        if answer == 'unsat':
            return {'status':'unsat'}
        if answer == 'sat':
            response = run(query + '(get-value (offset size))')
            values = re.fullmatch(r'sat\s+\(\(offset (\d+)\)\s+\(size (\d+)\)\)',response)
            if values:
                return dict(status='sat',offset=int(values[1]),size=int(values[2]))
    except (OSError, subprocess.SubprocessError):
        pass
    return {'status':'unknown'}


def reachability(site, bounds):
    # Never drop an arm on the basis of a caller-supplied path summary.
    text = site.get('listing') if isinstance(site,dict) else None
    if not isinstance(text,str) or site != evidence(text) or 'paths' not in site:
        return {}
    return {guard:solve_path(guard,bounds) for guard,ok in site['paths'].items() if not ok}


def differences(site, bounds, paths, *, exclude=()):
    """Keep the arrays fixed and compare each scalar span argument independently."""
    if not paths:
        return {}
    _, expressions = normalise(site['listing'])
    _, reference = normalise(BASELINE.read_text())
    source, tail, _ = reference['direct']
    results = {}
    for guard, path in paths.items():
        if path['status'] != 'sat':
            continue
        src, dst, counter = expressions[guard]
        if (not isinstance(src,tuple) or len(src) != 4 or src[:2] != source[:2]
                or not isinstance(dst,tuple) or len(dst) != 3 or dst[:2] != tail[:2]):
            results[guard] = {'status':'unknown'}
            continue
        terms = dict(sourceIndex=src[2],destination=dst[2],copyLength=src[3])
        answers = {}
        for name, term in terms.items():
            if term == ARGUMENTS[name]:
                answers[name] = {'status':'identical'}
            else:
                answers[name] = solve_path(guard,bounds,differing=term,argument=name,exclude=exclude)
        # Relate the store to the actual length consumed by CopyTo, independently
        # of whether that length satisfies the recipe.
        expected = ('add','copied',src[3])
        if counter == expected:
            progress = {'status':'identical'}
        else:
            progress = solve_path(guard,bounds,exclude=exclude,differing=counter,expected=expected)
        obligations = [*answers.values(), progress]
        witnesses = [a for a in obligations if a['status'] == 'sat']
        if witnesses:
            verdict = min(witnesses,key=lambda a:(a['offset'],a['size']))
        elif any(a['status'] == 'unknown' for a in obligations):
            verdict = {'status':'unknown'}
        else:
            verdict = {'status':'unsat'}
        results[guard] = dict(verdict,arguments=answers,progress=progress)
    return results


def eligible_copy(site, bounds, recorded, comparison=None):
    if accepts(site):
        return True
    paths = reachability(site,bounds)
    if not paths or recorded != paths or any(p['status']=='unknown' for p in paths.values()):
        return False
    checks = differences(site,bounds,paths)
    return not checks or (comparison == checks and all(p['status']=='unsat' for p in checks.values()))


def int32(value):
    return (value + 2**31) % 2**32 - 2**31


def evaluate(term, values):
    """Evaluate the small unchecked arithmetic subset on a concrete read."""
    if type(term) is int:
        return term
    if term in values:
        return values[term]
    if isinstance(term, tuple) and len(term) == 3 and term[0] in ('add','sub'):
        left, right = (evaluate(arg,values) for arg in term[1:])
        return int32(left + right if term[0] == 'add' else left - right)
    raise ValueError('Unsupported state expression')


def predict_progress(site, bounds, plan, length):
    """Predict a complete, matching-pin fixture from the reviewed copy and release rules."""
    text = site.get('listing',BASELINE.read_text())
    if site != evidence(text) or not (site['flowMatches'] or site.get('paths')):
        raise ValueError('Unreviewed caller')
    _, paths = normalise(text)
    start, end = bounds
    if not 0 <= start < end <= length <= 10485760:
        raise ValueError('Expected complete fixture')
    offset = counter = total = 0
    steps = []
    widths = iter(plan)
    while offset < length:
        size = next(widths,min(4096,length-offset))
        if type(size) != int or not 1 <= size <= min(4096,length-offset):
            raise ValueError('Invalid read size')
        first, last = max(start,offset), min(end,offset+size)
        if first < last:
            values = {'offset':offset, 'size':size, 'first':first, 'last':last,
                      'copied':counter, ARGUMENTS['copyLength']:last-first}
            def taken(guard):
                if guard == 'direct':
                    return True
                name, op, constant = guard.split()
                return (values[name] == int(constant)) == (op == '==')
            (src,dst,store), = [expr for guard,expr in paths.items() if taken(guard)]
            if src[:3] != ('slice','buffer',ARGUMENTS['sourceIndex']) or dst != ('tail','result',DESTINATION):
                raise ValueError('Expected reviewed placement')
            copied = evaluate(src[3],values)
            if not 0 <= copied <= min(offset+size-first,end-first):
                raise ValueError('Copy outside fixture')
            previous = counter
            counter = evaluate(store,values)
            total += copied
            steps.append(dict(length=copied,counter=counter,total=total,
                              incrementMatches=counter == previous + copied))
        offset += size
    if list(widths):
        raise ValueError('Unused read sizes')
    return dict(steps=steps, release=counter == end-start)

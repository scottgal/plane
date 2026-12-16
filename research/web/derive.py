"""Project one bound guard to a name-free contract. Synthesize a Python decision."""
import ast, hashlib, json, subprocess, sys, tempfile, re
from pathlib import Path

def read(path,method,local):
    return json.loads(subprocess.check_output(['dotnet','bin/Release/net10.0/Plane.dll',
                                              'guard',path,method,local]))

def normalise(source):
    # Integers only. Canonicalise >= N to > N-1 without machine arithmetic.
    if source['op'] not in ('>','>=') or source['effect']!='throw':
        raise ValueError(source)
    return dict(version=1,inputs=['nonnegative-i64'],condition=['>',{'arg':0},source['limit']-int(source['op']=='>=')],
                whenTrue='reject',whenFalse='accept')

def python_contract(code):
    # An adapter supplies the input domain and maps False to rejection.
    fn, = ast.parse(code).body
    if not isinstance(fn,ast.FunctionDef) or fn.decorator_list or len(fn.args.args)!=1:
        raise ValueError('one predicate expected')
    ret, = fn.body
    if not isinstance(ret,ast.Return) or not isinstance(ret.value,ast.Compare):
        raise ValueError('expected comparison')
    cmp = ret.value
    op, = cmp.ops
    limit, = cmp.comparators
    if not (isinstance(cmp.left,ast.Name) and cmp.left.id==fn.args.args[0].arg and
            isinstance(limit,ast.Constant) and type(limit.value) is int and isinstance(op,(ast.Lt,ast.LtE))):
        raise ValueError('unsupported comparison')
    return dict(version=1,inputs=['nonnegative-i64'],condition=['>',{'arg':0},limit.value-int(isinstance(op,ast.Lt))],
                whenTrue='reject',whenFalse='accept')

def identity(contract):
    data=json.dumps(contract,sort_keys=True,separators=(',',':')).encode()
    return hashlib.sha256(data).hexdigest()

def derive(contract):
    # Seek an acceptance expression, the complement of the throwing guard.
    bound=contract['condition'][2]
    rejected=[]
    for op in ('<','<=','>','>='):
        smt=f'''(set-logic QF_LIA)
(declare-const x Int)
(assert (and (<= 0 x) (<= x 9223372036854775807)))
(assert (xor (not (> x {bound})) ({op} x {bound})))
(check-sat)
'''
        def run(text):
            return subprocess.check_output(['z3','-in'],input=text,text=True).strip()
        result=run(smt)
        if result=='unsat':
            return f'def accept_count(count):\n    return count {op} {bound}\n',rejected,smt
        if result!='sat':
            raise ValueError(result)
        rejected.append(dict(op=op,witness=run(smt+'(get-value (x))')))
    raise ValueError('no equivalent candidate')

def verify_names(path,source,contract):
    with tempfile.TemporaryDirectory() as tmp:
        file=Path(tmp)/path.name
        text=path.read_text()
        local=source['operand']
        renamed=re.sub(r'\b'+local+r'\b','accumulatedBytes',text)
        renamed=renamed.replace('MaxResponseBytes','UpperBound').replace(source['methodName'],'Consume')
        file.write_text(renamed)
        other=read(file,'Consume','accumulatedBytes')
        assert source['sha256']!=other['sha256']
        assert normalise(other)==contract
        file.write_text(renamed.replace('accumulatedBytes > UpperBound','accumulatedBytes >= UpperBound'))
        assert normalise(read(file,'Consume','accumulatedBytes'))!=contract
        file.write_text(renamed.replace('accumulatedBytes > UpperBound','accumulatedBytes >= UpperBound + 1'))
        assert normalise(read(file,'Consume','accumulatedBytes'))==contract

if __name__=='__main__':
    path=Path(sys.argv[1])
    source=read(path,'ReadContentWithLimitAsync','totalRead')
    contract=normalise(source)
    verify_names(path,source,contract)
    candidate,failures,smt=derive(contract)
    assert identity(python_contract(candidate))==identity(contract)
    assert python_contract(candidate.replace("count","n"))==contract
    assert python_contract(candidate.replace("<=","<"))!=contract
    out=Path(sys.argv[2])
    out.mkdir(exist_ok=True)
    (out/'policy.py').write_text(candidate)
    (out/'check.smt2').write_text(smt)
    record=dict(id=identity(contract),contract=contract,source=source,rejected=failures,
                revision='f4e48947db66dd5611c5053e2f1441435335d85b',role='cumulative response bytes',
                adapters={'csharp':'throw rejects, fallthrough passes guard','python':'False rejects'},
                domain='nonnegative signed 64-bit cumulative byte counts')
    (out/'guard.json').write_text(json.dumps(record,indent=2)+'\n')
    print(record,candidate)

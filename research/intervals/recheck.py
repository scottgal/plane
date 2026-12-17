"""Recheck only the components and import paths affected by a revision."""
import argparse
import json
import re
from pathlib import Path

import cost
import cursor
import guarded
import hybrid
import import_line
import preference
import prompt
import rooms


FORMATS = {'compact':'Compact','jsonl':'JsonLine'}
PARSER_TEST = r'''
while (Console.ReadLine() is { } line)
{
    var fields = ParseLine.Read(line);
    Console.WriteLine(fields == null ? "invalid" : fields.Length + ":" + string.Join("\t", fields));
}
'''
FORMAT_TEST = '''
while (Console.ReadLine() is { } line)
{
    var parts = line.Split(',');
    (int,int)? found = parts.Length == 2 ? (int.Parse(parts[0]), int.Parse(parts[1])) : null;
    Console.WriteLine(FormatLine.Render(line != "invalid", found));
}
'''
PROGRAM = '''
while (Console.ReadLine() is { } line)
{
    var fields = ParseLine.Read(line);
    Console.WriteLine(FormatLine.Render(fields != null, fields == null ? null : SEARCH(fields)));
}
'''


def answer(kind,value):
    if kind=='compact':
        return value
    if value in ('unique','invalid'):
        output = dict(status=value)
    else:
        first,second = map(int,value.split(','))
        output = dict(status='duplicate',first=first,second=second)
    return json.dumps(output,separators=(',',':'))


def parsed(line):
    fields = line.split('\t') if line else []
    return 'invalid' if '' in fields else f'{len(fields)}:{line}'


def tasks(kind,extra):
    clients = preference.candidates()
    project = {'References.csproj':cursor.project()}
    parser = (cost.HERE/'ParseLine.cs.txt').read_text()
    formatter = (cost.HERE/(FORMATS[kind]+'.cs.txt')).read_text()
    examples = list(hybrid.cases())
    if not isinstance(extra,dict):
        raise ValueError('Expected a mapping of input lines to expected answers')
    known = dict(examples)
    for line,result in sorted(extra.items()):
        if (not isinstance(line,str) or any(c in line for c in '\r\n') or
                not isinstance(result,str) or not re.fullmatch(r'invalid|unique|[0-9]+,[0-9]+',result)):
            raise ValueError('Invalid additional case')
        if line in known:
            if known[line]!=result:
                raise ValueError('Conflicting baseline answer')
            continue
        examples.append((line,result))
    outcomes = sorted({result for _,result in examples}|{'99,100','0,2147483647'})
    yield 'parse',{**project,'ParseLine.cs':parser,'Program.cs':PARSER_TEST},[
        (line,parsed(line)) for line,_ in examples],{}
    yield 'format',{**project,'FormatLine.cs':formatter,'Program.cs':FORMAT_TEST},[
        (value,answer(kind,value)) for value in outcomes],{'format':kind}
    for name,files in clients.items():
        yield 'search:'+name,files,examples,{'contract':prompt.parse(prompt.REFERENCE_INTENT)}
    cases = [(line,answer(kind,result)) for line,result in examples]
    for name,(_,search) in import_line.METHODS.items():
        files = dict(clients[name])
        files.update({'Program.cs':PROGRAM.replace('SEARCH',search),
                      'ParseLine.cs':parser,'FormatLine.cs':formatter})
        yield name,files,cases,{}


def graph(kind,extra):
    entries = {}
    for name,files,cases,deps in tasks(kind,extra):
        children = ('parse','format','search:'+name) if name in import_line.METHODS else ()
        deps.update({key:rooms.stamp(entries[key]) for key in children})
        entries[name] = dict(sourceHash=rooms.stamp(files),casesHash=rooms.stamp(cases),
                             comparisons=len(cases),dependencies=deps)
        yield name,files,cases,children,entries[name]


def evaluate(kind,prior=None,*,run=False,extra=None):
    cached,previous = {},{}
    if prior is not None:
        data = dict(prior)
        digest = data.pop('digest')
        if digest!=rooms.stamp(data):
            raise ValueError('Changed check record')
        cached = data['checks']
        previous = data.get('extra',{})
    additions = dict(previous)
    if extra is not None:
        if not isinstance(extra,dict):
            raise ValueError('Expected a mapping of input lines to expected answers')
        additions.update(extra)

    # Reconstruct the prior suite against today's sources and obligations. Only an
    # exact match can justify skipping earlier examples for this stateless client.
    old = {}
    if additions!=previous:
        for name,_,cases,children,entry in graph(kind,previous):
            if cached.get(name)==entry and all(child in old for child in children):
                old[name] = set(cases)
    checks,actions,clients = {},{},{}
    for name,files,cases,children,entry in graph(kind,additions):
        checks[name] = entry
        if cached.get(name)==entry and all(actions[key]=='reuse' for key in children):
            actions[name] = 'reuse'
        else:
            pending = cases
            if name in old:
                pending = [case for case in cases if case not in old[name]]
            actions[name] = 'extend' if len(pending)<len(cases) else 'check'
            if not run:
                continue
            if pending:
                failure = cursor.compare(files,pending)
                if failure:
                    raise ValueError((name,dict(failure,line=pending[failure['case']][0])))
        if children:
            clients[name] = files
    if not run and any(action!='reuse' for action in actions.values()):
        return actions,None,clients or None
    record = dict(format=kind,checks=checks)
    if additions:
        record['extra'] = additions
    return actions,dict(record,digest=rooms.stamp(record)),clients


def select(goal):
    contract = dict(goal)
    kind = contract.pop('outputFormat')
    if kind not in FORMATS or contract!=prompt.parse(prompt.REFERENCE_INTENT):
        raise ValueError('Output formats require the unbudgeted exact duplicate recipe without a timing scope')
    prior = guarded.read(kind+'-checks.json')
    actions,_,clients = evaluate(kind,prior)
    if clients is None:
        raise ValueError('Stale import checks. Recheck the changed components before emission.')
    # The split clients have no performance measurements of their own.
    selected = 'dictionary' if 'dictionary' in clients else 'prefix9'
    checks = prior['checks']
    return dict(contract=goal,route='composed',evidence='tested',qualification=rooms.stamp(checks[selected]),
                checks=actions,dependencies=checks[selected]['dependencies'],
                candidates={k:checks[k]['sourceHash'] for k in clients},
                implementation=selected,clientHash=checks[selected]['sourceHash'],
                preference=dict(reason='unmeasuredComposition',preferred=None)),clients[selected]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('format',choices=FORMATS)
    parser.add_argument('--prior',type=Path)
    parser.add_argument('--examples',type=Path,help='JSON map of extra TSV lines to compact expected answers')
    parser.add_argument('--check',action='store_true',help='Run outstanding checks and print the resulting record')
    parser.add_argument('--emit',type=Path)
    parser.add_argument('--implementation',choices=import_line.METHODS,default='dictionary')
    args = parser.parse_args()
    prior = json.loads(args.prior.read_text()) if args.prior else None
    extra = json.loads(args.examples.read_text()) if args.examples else {}
    if not isinstance(extra,dict):
        parser.error('Expected a JSON object of examples')
    actions,record,clients = evaluate(args.format,prior,run=args.check,extra=extra)
    if args.emit:
        if not clients or args.implementation not in clients:
            parser.error('Outstanding checks. Run with --check or supply matching evidence.')
        args.emit.mkdir(parents=True,exist_ok=False)
        rooms.write_client(clients[args.implementation],args.emit)
    print(json.dumps(record if args.check else actions,indent=2))


if __name__ == '__main__':
    main()

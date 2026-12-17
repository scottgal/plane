"""Recheck only the components and import paths affected by a revision."""
import argparse
import json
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


def tasks(kind):
    clients = preference.candidates()
    project = {'References.csproj':cursor.project()}
    parser = (cost.HERE/'ParseLine.cs.txt').read_text()
    formatter = (cost.HERE/(FORMATS[kind]+'.cs.txt')).read_text()
    examples = list(hybrid.cases())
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


def evaluate(kind,prior=None,*,run=False):
    cached = {}
    if prior is not None:
        data = dict(prior)
        digest = data.pop('digest')
        if digest!=rooms.stamp(data):
            raise ValueError('Changed check record')
        cached = data['checks']
    checks,actions,clients = {},{},{}
    for name,files,cases,deps in tasks(kind):
        children = ('parse','format','search:'+name) if name in import_line.METHODS else ()
        deps.update({key:rooms.stamp(checks[key]) for key in children})
        entry = dict(sourceHash=rooms.stamp(files),casesHash=rooms.stamp(cases),
                     comparisons=len(cases),dependencies=deps)
        checks[name] = entry
        # A new leaf obligation invalidates its callers even if their files are identical.
        reusable = cached.get(name)==entry and all(actions[key]=='reuse' for key in children)
        actions[name] = 'reuse' if reusable else 'check'
        if not reusable:
            if not run:
                continue
            failure = cursor.compare(files,cases)
            if failure:
                raise ValueError((name,failure))
        if children:
            clients[name] = files
    if not run and 'check' in actions.values():
        # Never issue a complete record for pending checks. A clean sibling can still emit.
        return actions,None,clients or None
    record = dict(format=kind,checks=checks)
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
    parser.add_argument('--check',action='store_true',help='Run outstanding checks and print the resulting record')
    parser.add_argument('--emit',type=Path)
    parser.add_argument('--implementation',choices=import_line.METHODS,default='dictionary')
    args = parser.parse_args()
    prior = json.loads(args.prior.read_text()) if args.prior else None
    actions,record,clients = evaluate(args.format,prior,run=args.check)
    if args.emit:
        if not clients or args.implementation not in clients:
            parser.error('Outstanding checks. Run with --check or supply matching evidence.')
        args.emit.mkdir(parents=True,exist_ok=False)
        rooms.write_client(clients[args.implementation],args.emit)
    print(json.dumps(record if args.check else actions,indent=2))


if __name__ == '__main__':
    main()

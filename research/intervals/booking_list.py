"""Select a traversal around a resolved pair recipe and test the emitted console."""
from datetime import datetime, timedelta, timezone
from itertools import combinations, product
from pathlib import Path
import subprocess
import tempfile

import catalogue
import cursor
import rooms
import turnaround

ORIGIN = datetime(2026,12,14,tzinfo=timezone.utc)
LOOPS = {
    'adjacent': 'for (int i = 0; i + 1 < bookings.Length; i++)\n        for (int j = i + 1; j == i + 1; j++)',
    'secondIndexFirst': 'for (int j = 1; j < bookings.Length; j++)\n        for (int i = 0; i < j; i++)',
    'firstIndexFirst': 'var found = PairCursor.Find(bookings.Length, (i, j) => Rooms.Clash(origin, bookings[i], bookings[j]));',
}


def assemble(files, traversal):
    evidence = None
    body = LOOPS[traversal]
    if traversal == 'firstIndexFirst':
        source, evidence = cursor.load(files['Rooms.csproj'])
        files = {**files,'PairCursor.cs':source}
        body += '\n    return found is { } pair ? $"{pair.Item1},{pair.Item2}" : "free";'
    else:
        body += """
        if (Rooms.Clash(origin, bookings[i], bookings[j]))
            return $"{i},{j}";
    return "free";"""
    program = (rooms.ROOMS/'List.cs.txt').read_text().replace('TRAVERSAL',body)
    return {**files,'Program.cs':program}, evidence


def cases(pair):
    gap,limit = pair['minimumGapSlots'],pair['windowSlots']
    def stamp(slot):
        return (ORIGIN+timedelta(minutes=5*slot)).isoformat()

    def row(items):
        return ';'.join(f'{room},{stamp(start)},{stamp(end)}' for room,start,end in items)

    def expected(items):
        conflicts = []
        for (i,(a,s,e)),(j,(b,t,u)) in combinations(enumerate(items),2):
            if a == b and max(t-e,s-u) < gap:
                conflicts.append((i,j))
        return '%d,%d' % min(conflicts) if conflicts else 'free'

    a,b = (0,0,1),(1,0,1)
    yield row([a,b,a]),'0,2'
    yield row([a,b,b,a]),'0,3'
    for bad in [(-1,0,1),(0,1,1),(0,limit,limit+1)]:
        yield row([bad]),'invalid'
        yield row([a,a,bad]),'invalid'
    for separation in (gap-1,gap,gap+1):
        start = separation+1
        if 0 <= start < limit:
            items = [a,(0,start,start+1)]
            yield row(items),expected(items)
    pool = list(product((0,1),((0,1),(1,2),(0,3),(limit-1,limit))))
    choices = [(room,s,e) for room,(s,e) in pool]
    for count in range(5):
        for items in product(choices,repeat=count):
            yield row(items),expected(items)


def compare(files, examples):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        rooms.write_client(files,root)
        subprocess.run(['dotnet','build','-c','Release','-p:NuGetAudit=false'],cwd=root,
                       stdout=subprocess.DEVNULL,check=True,timeout=90)
        run = subprocess.run(['dotnet','bin/Release/net10.0/Rooms.dll',ORIGIN.isoformat()],
                             input=''.join(line+'\n' for line,_ in examples),cwd=root,
                             text=True,capture_output=True,check=True,timeout=30)
    answers = run.stdout.splitlines()
    if len(answers) != len(examples):
        raise ValueError('Unexpected list response count')
    for index, ((_,expected),actual) in enumerate(zip(examples,answers)):
        if actual != expected:
            return dict(case=index,expected=expected,actual=actual)
    return None


def resolve(goal,path,build,visit):
    key = rooms.stamp(goal)
    pair = goal['pair']
    record = catalogue.read_data(path).get('parents',{}).get(key)
    if record:
        # Pin the original child even if another compatible recipe now ranks higher.
        gap,window = pair['minimumGapSlots'],pair['windowSlots']
        if record['childKind'] == 'rankRecipe':
            if gap:
                raise ValueError('Expected zero gap for ranked overlap')
            child,files = turnaround.assemble(0,window,None)
        else:
            entry = next((e for e in catalogue.read(path) if e['gapSlots'] == gap
                          and e['through'] >= window and e['proofHash'] == record['childProof']),None)
            if entry is None:
                raise ValueError('Missing pair evidence')
            catalogue.validate(entry)
            child,files = turnaround.assemble(gap,window,entry['source'])
            child['proofHash'] = entry['proofHash']
        if child['clientHash'] != record['childHash']:
            raise ValueError('Changed pair dependency')
        client, evidence = assemble(files,record['traversal'])
        if (not evidence or record.get('cursorEvidence') != evidence
                or record['childProof'] != child.get('proofHash',child['adapterProof'])
                or rooms.stamp(client) != record['clientHash']
                or rooms.stamp(list(cases(pair))) != record['examplesHash']):
            raise ValueError('Stale list evidence')
        return dict(contract=goal,route='retrieved',**record),client

    child,files = visit(pair,path,build)
    node = dict(contract=goal,children=[child])
    if files is None or not build:
        return dict(node,route='incomplete'),None
    examples = list(cases(pair))
    rejected = {}
    for name in LOOPS:
        client, evidence = assemble(files,name)
        failure = compare(client,examples)
        if failure:
            rejected[name] = failure
            continue
        if not evidence:
            raise ValueError('Passing examples require cursor evidence too')
        record = dict(traversal=name,childHash=child['clientHash'],
                      cursorEvidence=evidence,
                      childKind='pair' if 'proofHash' in child else 'rankRecipe',
                      childProof=child.get('proofHash',child['adapterProof']),
                      clientHash=rooms.stamp(client),examplesHash=rooms.stamp(examples),
                      comparisons=len(examples),evidence='tested',rejected=rejected)
        saved = catalogue.read_data(path)
        parents = saved.get('parents',{})
        parents[key] = record
        catalogue.save(path,saved['entries'],parents=parents)
        return dict(node,route='composed',**record),client
    raise ValueError(rejected)

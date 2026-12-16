"""Reuse the pair cursor with a text predicate and a separate test oracle."""
from itertools import product

import catalogue
import cursor
import rooms

COMPARISONS = {
    'ignoreCase': 'string.Equals(left, right, StringComparison.OrdinalIgnoreCase)',
    'trim': 'left.Trim() == right.Trim()',
    'ordinal': 'string.Equals(left, right, StringComparison.Ordinal)',
}


def cases():
    yield 'A\ta', 'unique'
    yield 'A\tA ', 'unique'
    yield 'é\te\u0301', 'unique'
    yield '001\t1', 'unique'
    yield 'A\tB\tB\tA', '0,3'
    yield 'A\tA\t', 'invalid'
    yield '\tB', 'invalid'
    for count in range(6):
        for values in product(('A','a','A ','001','1'),repeat=count):
            # Group positions by exact key and choose the smallest first occurrence.
            positions = {}
            for index,value in enumerate(values):
                positions.setdefault(value,[]).append(index)
            first = min((indices[:2] for indices in positions.values() if len(indices)>1),default=None)
            yield '\t'.join(values), f'{first[0]},{first[1]}' if first else 'unique'


def assemble(name,project,source):
    program = (rooms.ROOMS/'References.cs.txt').read_text()
    return {'References.csproj':project,'PairCursor.cs':source,
            'Program.cs':program.replace('COMPARISON',COMPARISONS[name])}


def resolve(goal,path,build):
    if goal['pair'] != dict(capability='equalText',comparison='ordinal') or goal['invalid'] != 'rejectEmptyField':
        raise ValueError('Unsupported reference contract')
    key = rooms.stamp(goal)
    project = cursor.project()
    source,proof = cursor.resolve(goal,project)
    parent = catalogue.read_data(path).get('parents',{}).get(key)
    node = dict(contract=goal,cursorEvidence=proof)
    if not parent and not build:
        return dict(node,route='incomplete',children=[
            dict(capability='firstMatchingPair',route='retrieved',proof=proof),
            dict(contract=goal['pair'],route='needsComparison')]),None
    examples = list(cases())
    if parent:
        files = assemble(parent['comparison'],project,source)
        if (parent['cursorEvidence'] != proof or parent['clientHash'] != rooms.stamp(files)
                or parent['examplesHash'] != rooms.stamp(examples)):
            raise ValueError('Stale duplicate reference evidence')
        return dict(contract=goal,route='retrieved',**parent),files

    rejected = {}
    for name in COMPARISONS:
        files = assemble(name,project,source)
        failure = cursor.compare(files,examples)
        if failure:
            rejected[name] = failure
            continue
        record = dict(cursorEvidence=proof,comparison=name,evidence='tested',rejected=rejected,
                      clientHash=rooms.stamp(files),examplesHash=rooms.stamp(examples),
                      comparisons=len(examples))
        catalogue.save_parent(path,key,record)
        return dict(contract=goal,route='composed',**record),files
    raise ValueError(rejected)

"""Ask the next question using only previously collected evidence."""
import argparse
from itertools import combinations
import json

from discover import identity
from test_recipe import HERE, matches


def choose(evidence, catalogue, decisions=()):
    recipe, index = evidence['recipe'], evidence['index']
    names = matches(recipe, index, distinct_origins=True)
    if index['sourceHash'] != catalogue['sourceHash']:
        raise ValueError('Different source revisions')
    for name in names:
        stamp = index['fingerprints'].get(name)
        if not stamp or stamp != catalogue['fingerprints'].get(name):
            raise ValueError(f'Missing or stale evidence for {name}')
    rows = {}
    for q in catalogue['questions']:
        key = identity(q['inputs'])
        if key in rows:
            raise ValueError('Duplicate question')
        if any(type(q['answers'].get(n)) is not bool for n in names):
            raise ValueError('Missing candidate answer')
        rows[key] = q
    for inputs, answer in decisions:
        q = rows.get(identity(inputs))
        if q is None or type(answer) is not bool:
            raise ValueError('Decision needs a known input and a Boolean answer')
        names = [n for n in names if q['answers'][n] == answer]
    if len(names) < 2:
        return dict(status='single' if names else 'noMatch', matches=names)
    proved = {frozenset(pair) for pair in catalogue['equivalent']}
    unresolved = [pair for pair in combinations(names, 2) if frozenset(pair) not in proved]
    if not unresolved:
        return dict(status='equivalent', matches=names)
    # Prefer the question separating the most still-undecided pairs.
    # Use the coordinates as a stable tie break, independent of row order.
    def score(key):
        answers = rows[key]['answers']
        return sum(answers[a] != answers[b] for a,b in unresolved)
    key = max(sorted(rows), key=score, default=None)
    if key is None or not score(key):
        return dict(status='unresolved', matches=names)
    q = rows[key]
    return dict(status='ask', matches=names, inputs=q['inputs'],
                collision=[n for n in names if q['answers'][n]],
                allowed=[n for n in names if not q['answers'][n]])


def fact(inputs, collision):
    if type(collision) is not bool:
        raise ValueError('An explicit decision is required')
    def box(parts):
        x,y,z,w,d,h = parts
        return f'new PlacedBox(new Box3D({w}, {d}, {h}), new Point3D({x}, {y}, {z}))'
    parts = identity(inputs)
    return f"""[Fact]
public void PlacementReports{collision}()
{{
    var a = {box(parts[:6])};
    var b = {box(parts[6:])};
    Assert.{collision}(BoxGeometry.Overlaps(a, b));
}}"""


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--answer', choices=['allow','collision'])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fact', action='store_true', help='emit xUnit source for an explicit answer')
    mode.add_argument('--json', action='store_true')
    args = parser.parse_args()
    if args.fact and not args.answer:
        parser.error('--fact needs --answer')
    evidence = json.loads((HERE/'recipe.json').read_text())
    catalogue = json.loads((HERE/'extended.json').read_text())
    result = choose(evidence, catalogue)
    if args.answer:
        if result['status'] != 'ask':
            parser.error('No outstanding cached question')
        collision = args.answer == 'collision'
        if args.fact:
            print(fact(result['inputs'], collision))
            raise SystemExit(0)
        result = choose(evidence, catalogue, [(result['inputs'], collision)])
    if args.json:
        print(json.dumps(result, indent=2))
    elif result['status'] == 'ask':
        parts = identity(result['inputs'])
        for name, box in [('A',parts[:6]), ('B',parts[6:])]:
            print(f'Box {name} starts at {box[:3]} and has size {box[3:]}.')
        print('Should these boxes count as a collision?')
        print('Allow placement:', *result['allowed'])
        print('Report collision:', *result['collision'])
    else:
        print(result['status'], *result['matches'])

"""Challenge the stateless reference search with controlled changes to C# source."""
import argparse
from itertools import combinations,product
import json

import cost
import cursor
import guarded
import hybrid
import rooms


def variants():
    original = cost.assemble('dictionary')
    source = original['Search.cs']
    yield 'original',original
    edits = {
        'ignoreCase':('StringComparer.Ordinal','StringComparer.OrdinalIgnoreCase',1),
        'trimStart':('values[j]','values[j].TrimStart()',2),
        'trimEnd':('values[j]','values[j].TrimEnd()',2),
        'normalize':('values[j]','values[j].Normalize()',2),
        'firstRepeat':('if (i == 0)','if (i >= 0)',1),
        'lastTie':('i < best.Value.Item1','i <= best.Value.Item1',1),
        'onlyFirst20':('j < values.Length','j < Math.Min(values.Length, 20)',1),
        'byteIndex':('first.TryAdd(values[j], j)','first.TryAdd(values[j], (byte)j)',1),
        'noPreallocation':('values.Length, StringComparer.Ordinal','StringComparer.Ordinal',1),
    }
    for width in (3,8,16):
        edits['key'+str(width)] = ('values[j]',f'values[j][..Math.Min({width}, values[j].Length)]',2)
    for name,(before,after,count) in edits.items():
        if source.count(before)!=count:
            raise ValueError('Changed mutation site '+name)
        yield name,{**original,'Search.cs':source.replace(before,after)}


def oracle(line):
    fields = line.split('\t') if line else []
    if '' in fields:
        return 'invalid'
    for i,j in combinations(range(len(fields)),2):
        if fields[i]==fields[j]:
            return f'{i},{j}'
    return 'unique'


def probes():
    # Explore equality, competing matches and index boundaries independently.
    tokens = ('A','a',' A','A ','\u00a0A','é','e\u0301','1','01')
    yield from ('\t'.join(pair) for pair in product(tokens,repeat=2))
    for width in (1,2,3,4,7,8,9,15,16,17,31,32,33):
        prefix = 'x'*width
        yield prefix+'0\t'+prefix+'1'
    for size in (4,5,6,7):
        yield from ('\t'.join(items) for items in product('abc',repeat=size))
    for size in (8,9,10,16,17,20,21,32,33,127,128,129,255,256,257,258):
        values = [str(i) for i in range(size)]
        for index in (0,1,size-2):
            yield '\t'.join(values[:-1]+[values[index]])


def corpus():
    baseline = list(hybrid.cases())
    invoice = list(guarded.read('invoice-cases.json').items())
    known = {line for line,_ in baseline+invoice}
    fresh = sorted(set(probes())-known,key=lambda s:(len(s),s))
    if any(oracle(line)!=expected for line,expected in baseline+invoice):
        raise ValueError('Reference examples disagree with pair enumeration')
    return baseline,invoice,[(line,oracle(line)) for line in fresh]


def cover(failures,remaining,examples):
    # Greedy set cover. Prefer shorter inputs when tied.
    selected = []
    while remaining:
        index = max(range(len(examples)),key=lambda i:len(failures.get(i,set()) & remaining))
        detected = failures.get(index,set()) & remaining
        if not detected:
            break
        line,expected = examples[index]
        selected.append(dict(line=line,expected=expected,detected=sorted(detected)))
        remaining = remaining-detected
    return selected,sorted(remaining)


def experiment():
    baseline,invoice,fresh = corpus()
    known = baseline+invoice
    examples = known+fresh
    failures,results = {},{}
    for name,files in variants():
        answers = cursor.responses(files,examples)
        wrong = [i for i,(_,expected) in enumerate(examples) if answers[i]!=expected]
        if name in ('original','noPreallocation') and wrong:
            raise ValueError('Unexpected control disagreement '+name)
        for i in wrong:
            if i>=len(known):
                failures.setdefault(i-len(known),set()).add(name)
        entry = dict(sourceHash=rooms.stamp(files),baseline=sum(i<len(baseline) for i in wrong),
                     invoice=sum(len(baseline)<=i<len(known) for i in wrong),
                     generated=sum(i>=len(known) for i in wrong))
        if wrong:
            i = wrong[0]
            entry['firstDifference'] = dict(index=i,expected=examples[i][1],actual=answers[i])
        results[name] = entry
    survivors = {name for name,r in results.items() if not r['baseline'] and not r['invoice']}
    selected,undistinguished = cover(failures,survivors-{'original'},fresh)
    report = dict(baseline=len(baseline),invoice=len(invoice),generated=len(fresh),
                  examplesHash=rooms.stamp(examples),variants=results,
                  selected=selected,undistinguished=undistinguished)
    return dict(report,digest=rooms.stamp(report))


def checked_examples(report):
    record = dict(report)
    digest = record.pop('digest')
    baseline,invoice,fresh = corpus()
    sources = {name:rooms.stamp(files) for name,files in variants()}
    if (digest!=rooms.stamp(record) or record['examplesHash']!=rooms.stamp(baseline+invoice+fresh)
            or sources!={name:v['sourceHash'] for name,v in record['variants'].items()}):
        raise ValueError('Stale mutation experiment')
    cases = dict(fresh)
    result = {}
    for row in record['selected']:
        if cases.get(row['line'])!=row['expected']:
            raise ValueError('Changed generated answer')
        result[row['line']] = row['expected']
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--examples',action='store_true',help='Export selected cases from the saved experiment')
    args = parser.parse_args()
    print(json.dumps(checked_examples(guarded.read('mutations.json')) if args.examples else experiment(),indent=2))

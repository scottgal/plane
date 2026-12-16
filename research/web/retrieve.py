"""Offline selection from local evidence. Lookup reads files but executes no candidates."""
import argparse
from evidence import GROUPS, digest, environment, pending, stamps
import json
from pathlib import Path


def requirements(recipe):
    public = recipe['publicBytes']
    signals = recipe['signals']
    domain = recipe['domain']
    if set(recipe)-{'reader','signals','publicBytes','domain','requireReaderSha256'}:
        raise ValueError('unknown recipe constraint')
    if set(domain)!={'limit','maxChunk','iteratorErrors','sink'} or domain['sink']!='infallible-bytearray':
        raise ValueError('unsupported sink or constraint')
    if set(public)!=set(signals) or set(signals)!={'success','rejected','interrupted'}:
        raise ValueError('incomplete exit policy')
    if signals['interrupted']!='raise OSError' or 'OSError' not in domain['iteratorErrors']:
        raise ValueError('expected OSError interruption policy')
    if not set(domain['iteratorErrors'])<={'OSError','ValueError'}:
        raise ValueError('unsupported iterator error')
    expected={'limit':domain['limit'],'maxChunk':domain['maxChunk']}
    for key in ('success','rejected','interrupted'):
        expected[key+'.bytes']=public[key]
        expected[key+'.signal']=signals[key]
    for kind in domain['iteratorErrors']:
        expected[kind+'.identity']=True
        expected[kind+'.bytes']=public['interrupted']
    if 'requireReaderSha256' in recipe:
        expected['readerSha256']=recipe['requireReaderSha256']
    return expected


def lookup(folder,recipe,records,env=None):
    env = environment() if env is None else env
    expected=requirements(recipe)
    reasons={}
    eligible=[]
    for name,record in records.items():
        if Path(name).name!=name or not name.endswith('.py'):
            raise ValueError('invalid candidate path')
        path=folder/name
        failures=[]
        if not path.is_file() or path.is_symlink():
            failures.append('source unavailable')
        else:
            source=path.read_bytes()
            if digest(source)!=record['hash']:
                failures.append('source drift')
            else:
                stale = pending(record, stamps(record['hash'], env), include_missing=False)
                invalid = {k for group in stale for k in GROUPS[group]}
                if env['sink'] != 'bytearray':
                    failures.append('incompatible sink')
                for key,value in expected.items():
                    if key not in record['facts']:
                        failures.append(key+': unknown')
                    elif key in invalid:
                        failures.append(key+': stale')
                    elif record['facts'][key]!=value:
                        failures.append(key+': mismatch')
        if not failures:
            eligible.append((len(source),name))
        reasons[name]=failures
    ordered=[name for _,name in sorted(eligible)]
    return dict(selected=ordered[0] if ordered else None, eligible=ordered, reasons=reasons)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recipe',type=Path)
    parser.add_argument('--folder',type=Path,default=Path(__file__).parent/'state')
    args=parser.parse_args()
    records=json.loads((args.folder/'catalogue.json').read_text())
    print(json.dumps(lookup(args.folder,json.loads(args.recipe.read_text()),records),indent=2))

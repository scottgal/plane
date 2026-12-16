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


def inspect_copy(root, dll):
    actual = listing(root/'tools/ilspycmd', dll)
    return dict(matches=actual == BASELINE.read_text(),
                listingHash=hashlib.sha256(actual.encode()).hexdigest(),
                destinationCalls=actual.count('Reader::Destination('))

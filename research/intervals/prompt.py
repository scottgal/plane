"""Compile a controlled pair or list request into a canonical recipe."""
import re
from decimal import Decimal

import turnaround

# Literal grammar terminals. A clause consumes one duration, including its unit.
INTENT = r'(?:check|detect) (?:room booking conflicts|room clashes)'
LIST_INTENT = 'find the first conflicting room booking pair in input order'
REFERENCE_INTENT = 'find the first duplicate reference pair in input order using exact text'
DURATION = r'([0-9]{1,7}) (minutes?|hours?|days?|weeks?)'
CLAUSES = {
    'window': rf'(?:over|for) {DURATION}',
    'gap': rf'with (?:at least )?{DURATION} (?:between bookings|turnaround)',
    'grid': r'in ([0-9]{1,7})[- ](minutes?) slots',
}
MINUTES = {'minute':1,'hour':60,'day':1440,'week':10080}


PERCENT = r'([0-9]{1,3}(?:\.[0-9]{1,2})?)%'
MIX = rf' with {PERCENT} early, {PERCENT} late and {PERCENT} unique'


def parse(text):
    remaining = ' '.join(text.lower().split()).removesuffix('.')
    reference = re.fullmatch(REFERENCE_INTENT +
        r'(?: for ([1-9][0-9]{0,6}) references within ([0-9]{1,10}) microseconds and ([0-9]{1,10}) allocated bytes'
        + r'(?:' + MIX + r')?( including hybrids)?)?',
        remaining)
    if reference:
        goal = dict(capability='firstDuplicate',order='lexicographic',indexBase=0,
                    invalid='rejectEmptyField',pair=dict(capability='equalText',comparison='ordinal'))
        if reference[1]:
            size, micros, allocated = map(int,reference.groups()[:3])
            goal['budget'] = dict(size=size,maxMedianNs=micros*1000,maxAllocatedBytes=allocated)
            if reference[7]:
                goal['budget']['includeHybrids'] = True
            if reference[4]:
                weights = [int(Decimal(v)*100) for v in reference.groups()[3:6]]
                if sum(weights) != 10000:
                    raise ValueError('Workload percentages must total 100%')
                goal['budget']['mixBasisPoints'] = dict(zip(('early','late','unique'),weights))
        return goal
    start = re.match(r'(?:'+INTENT+'|'+LIST_INTENT+r')(?= |$)',remaining)
    if not start:
        raise ValueError('Expected room conflicts or duplicate references with explicit order and comparison')
    remaining = remaining[start.end():].strip()
    values = {}
    while remaining:
        for key,rule in CLAUSES.items():
            match = re.match(rule+r'(?= |$)',remaining)
            if match:
                if key in values:
                    raise ValueError('Repeated requirement: '+key)
                number,unit = match.groups()
                values[key] = int(number)*MINUTES[unit.rstrip('s')]
                remaining = remaining[match.end():].strip()
                break
        else:
            raise ValueError('Unrecognised requirement: '+remaining)
    missing = [key for key in CLAUSES if key not in values]
    if missing:
        raise ValueError('Specify '+', '.join(missing))
    if values['grid'] != 5 or values['gap'] % 5 or values['window'] % 5:
        raise ValueError('Only a five-minute grid and exact multiples are supported')
    gap,window = values['gap']//5,values['window']//5
    turnaround.validate(gap,window)
    pair = dict(capability='sameRoomConflict',gridMinutes=5,windowSlots=window,
                minimumGapSlots=gap,interval='half-open')

    if start.group() == LIST_INTENT:
        return dict(capability='firstConflict',order='lexicographic',indexBase=0,
                    invalid='rejectWholeList',pair=pair)
    return pair

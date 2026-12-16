"""Reorder one reader's local predicate encoding while holding the IL fixed."""
import json
from unittest.mock import patch

import induction
from induction import CommonObligations, SOURCE
from reuse import verify
from shared_refinement import fixtures
from vocabulary import Vocabulary, render


class Reordered(Vocabulary):
    def __init__(self,terms,**kwargs):
        super().__init__(terms,**kwargs)
        # Change the local bit layout after selecting the same named
        # predicates. Strategy lookup and search order stay fixed.
        if 'omit' in kwargs:
            self.pairs = [(b,a) for a,b in reversed(self.pairs)]


class Raw(Reordered):
    def relation(self,states,position,counter):
        return render(self.pairs,sorted(states),position,counter)


def compare(rows,methods,records,encoding):
    common = CommonObligations()
    readers = {}
    with patch('induction.solve',wraps=induction.solve) as solver:
        for index,(name,row) in enumerate(rows.items()):
            before = solver.call_count
            hits = len(common.hits)
            with patch('refine.Vocabulary',encoding if index else Vocabulary):
                result = verify(row,methods,'SingleCopy',[4092,4100],records,reuse=True,common=common)
            if result['status'] != row['contracts']['firstComplete']['status']:
                raise ValueError('Verdict changed')
            readers[name] = dict(queries=solver.call_count-before,hits=len(common.hits)-hits,
                                 status=result['status'],failure=result.get('failure'))
        return dict(queries=solver.call_count,readers=readers)


def experiment():
    rows,methods,records = fixtures()
    rows['catchUp'] = json.loads((SOURCE/'parents-observed.json').read_text())['children']['candidates']['catchUp']
    return {key:compare(rows,methods,records,encoding) for key,encoding in
            [('same',Vocabulary),('reorderedRaw',Raw),('reorderedCanonical',Reordered)]}


if __name__ == '__main__':
    print(json.dumps(experiment(),indent=2))

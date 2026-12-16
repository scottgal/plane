"""Resolve whole recipes first. Only generate a missing adjustment on an explicit build."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

import catalogue
import booking_list
import cost
import hybrid
import references
import prompt
import rooms
import shifts
import turnaround


def children(goal):
    # The recursive rule strictly reduces a positive gap to zero.
    return [dict(goal,minimumGapSlots=0),
            dict(capability='extendEndpoints',minimumGapSlots=goal['minimumGapSlots'],
                 windowSlots=goal['windowSlots'],gridMinutes=goal['gridMinutes'])]


def visit(goal,path,build):
    if goal['capability'] == 'firstDuplicate':
        if 'outputFormat' in goal:
            import recheck
            return recheck.select(goal)
        if 'performanceScope' in goal:
            scope = goal['performanceScope']
            if isinstance(scope,dict) and scope.get('surface')=='importLine':
                import import_line
                return import_line.select(goal)
            import preference
            return preference.select(goal)
        if 'budget' in goal:
            return cost.select(goal,variants=hybrid if goal['budget'].get('includeHybrids') else None)
        return references.resolve(goal,path,build)
    if goal['capability'] == 'firstConflict':
        return booking_list.resolve(goal,path,build,visit)
    if goal['capability'] not in ('sameRoomConflict','extendEndpoints') or goal['gridMinutes'] != 5:
        raise ValueError('Unsupported capability or grid')
    gap,window = goal['minimumGapSlots'],goal['windowSlots']
    node = dict(contract=goal)
    if goal['capability'] == 'extendEndpoints':
        if not build:
            return dict(node,route='needsGeneration'),None
        search = shifts.derive(gap,window)
        source = shifts.render(search['outwardSlots'])
        return dict(node,route='generated',search=search,sourceHash=rooms.stamp(source)),source

    result,files = catalogue.resolve(gap,window,path,recheck_only=build)
    if files is not None:
        return dict(node,**result),files
    if gap == 0:
        # The checked-in rank recipe already implements zero-gap overlap.
        base,files = turnaround.assemble(0,window,None)
        return dict(node,route='rankRecipe',**base),files

    overlap,adjustment = children(goal)
    base,base_files = visit(overlap,path,build)
    leaf,source = visit(adjustment,path,build)
    node.update(children=[base,leaf],rechecks=result.get('rechecks',[]))
    if source is None:
        return dict(node,route='incomplete'),None

    client,files = turnaround.assemble(gap,window,source)
    for name in ('Calendar.cs','Rank.cs'):
        if base_files[name] != files[name]:
            raise ValueError('Child source changed during composition')
    evidence = turnaround.check(gap,window,source)
    entry = dict(gapSlots=gap,through=window,source=source,parent=client['parent'],
                 clientHash=client['clientHash'],proofHash=evidence['proofHash'],checks=evidence['checks'])
    entry['composition'] = dict(contractHash=rooms.stamp(goal),overlapProof=base['adapterProof'],
                                adjustmentHash=leaf['sourceHash'])
    catalogue.save(path,catalogue.read(path)+[entry])
    return dict(node,route='composed',**client,**evidence),files


def resolve(text,path=catalogue.DEFAULT,*,build=False,performance_scope=None,output_format=None):
    goal = prompt.parse(text)
    if output_format is not None:
        if goal['capability']!='firstDuplicate':
            raise ValueError('Output format requires duplicate search')
        goal['outputFormat'] = output_format
    if performance_scope is not None:
        if goal['capability']!='firstDuplicate':
            raise ValueError('Performance scope requires duplicate search')
        goal['performanceScope'] = deepcopy(performance_scope)
    node,files = visit(goal,path,build)
    return dict(recipeHash=rooms.stamp(goal),resolution=node),files


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request')
    parser.add_argument('--catalogue',type=Path,default=catalogue.DEFAULT)
    parser.add_argument('--build',action='store_true',help='allow proof checks, generation and catalogue updates')
    parser.add_argument('--performance-scope',type=Path,help='JSON workload and target environment for paired ranking')
    parser.add_argument('--output-format',choices=['compact','jsonl'],help='Use separately checked import components')
    parser.add_argument('--emit',type=Path)
    args = parser.parse_args()
    try:
        scope = None
        if args.performance_scope:
            scope = json.loads(args.performance_scope.read_text())
            if not isinstance(scope,dict):
                raise ValueError('Expected a performance scope object')
        result,files = resolve(args.request,args.catalogue,build=args.build,performance_scope=scope,
                               output_format=args.output_format)
    except (OSError,ValueError) as error:
        parser.error(str(error))
    print(json.dumps(result,indent=2))
    if files is None:
        raise SystemExit(1)
    if args.emit:
        args.emit.mkdir(parents=True,exist_ok=False)
        rooms.write_client(files,args.emit)

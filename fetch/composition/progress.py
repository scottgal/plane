"""One concrete read schedule for each partition of the eight requested bytes."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from copy_site import evidence, listing, predict_progress
from streaming import SOURCE, FIXTURE_LENGTH, compile_reader, replay_plan


def schedules():
    # Merge the prefix into the first read whenever it fits the 4096-byte buffer.
    for mask in range(128):
        cuts = [4092] + [4093+i for i in range(7) if mask & (1 << i)] + [4100]
        sizes = [right-left for left,right in zip(cuts,cuts[1:])]
        if cuts[1] <= 4096:
            yield [cuts[1], *sizes[1:]]
        else:
            yield [4092, *sizes]


def sweep(work, sdk, tool):
    recipe = json.loads((SOURCE/'crossing.json').read_text())
    if recipe['range'] != [4092,4100]:
        raise ValueError('Expected the eight-byte crossing fixture')
    cmd, binary = compile_reader(work/'original',sdk,'Streamed',recipe,mutation='catchUp')
    twin, instrumented = compile_reader(work/'probe',sdk,'Streamed',recipe,mutation='catchUp',observe=True)
    site = evidence(listing(tool,cmd[-1]))
    incorrect = []
    steps = 0
    for mask,plan in enumerate(schedules()):
        prediction = predict_progress(site,recipe['range'],plan,FIXTURE_LENGTH)
        result = replay_plan(work,cmd,recipe,plan,mask)
        probe = replay_plan(work,twin,recipe,plan,f'probe-{mask}',observe=True)
        observed = probe.pop('steps')
        if result != probe or not prediction['release'] or result['actual'] != result['expected']:
            raise ValueError(('Output mismatch',plan))
        if [(s['length'],s['counter']) for s in prediction['steps']] != [
                (s['length'],s['counter']) for s in observed]:
            raise ValueError(('Prediction mismatch',plan))
        steps += len(observed)
        if any(not step['incrementMatches'] for step in prediction['steps']):
            incorrect.append(mask)
    return dict(binary=binary,probe=instrumented,listingHash=site['listingHash'],
                correctOutputs=mask+1,observedSteps=steps,incorrectProgressMasks=incorrect)


if __name__ == '__main__':
    with TemporaryDirectory() as work:
        print(json.dumps(sweep(Path(work),sys.argv[1],sys.argv[2]),indent=2))

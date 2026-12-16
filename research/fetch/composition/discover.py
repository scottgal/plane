"""Learn a relation between completion and progress, then close it under the IL step."""
import json

from induction import SOURCE, ask, transition
from parents import infer

# Each state is a truth assignment to (covered == length, count == length,
# count == covered). Equality is transitive, leaving five possible states.
STATES = {
    'partialExact': (False,False,True),
    'partialInexact': (False,False,False),
    'early': (False,True,False),
    'late': (True,False,False),
    'complete': (True,True,True),
}


def observed(replay,length):
    progress = 0
    states = set()
    for step in replay['steps']:
        progress += step['length']
        count = step['counter']
        bits = (progress == length,count == length,count == progress)
        states.add(next(name for name,value in STATES.items() if value == bits))
    return states


def relation(states,position,counter):
    tests = [f'(>= {position} end)',f'(= {counter} (- end start))',
             f'(= {counter} (covered {position}))']
    arms = []
    for state in sorted(states):
        terms = [test if bit else f'(not {test})' for bit,test in zip(STATES[state],tests)]
        arms.append('(and '+' '.join(terms)+')')
    return '(or '+' '.join(arms)+')'


def discover(site,bounds,sample):
    if bounds != [4092,4100]:
        return dict(status='unknown')
    try:
        update = transition(site)
    except (ValueError,KeyError,TypeError,AttributeError,IndexError):
        return dict(status='unknown')
    return close(update,observed(sample,bounds[1]-bounds[0]) | {'partialExact'},STATES,relation)


DOMAIN = '(and (= start 4092) (= end 4100) (<= 0 offset 10485760) (<= (- 2147483648) copied 2147483647))'


def close(update,states,universe,relation,*,common=None):
    states = set(states)
    seed = sorted(states)
    domain = DOMAIN
    # The old induction model's "allowed" includes exact progress. Using it
    # here would silently assume the property we are trying to learn.
    guard = '(and (<= 1 size 4096) (<= size (- 10485760 offset)))'
    after = f'(ite (< first last) (signed {update}) copied)'
    rounds = []
    while True:
        before = relation(states,'offset','copied')
        additions = set()
        for name in sorted(set(universe)-states):
            answer = ask(domain,guard,before,relation({name},'next',after))
            if answer == 'sat':
                additions.add(name)
            elif answer != 'unsat':
                return dict(status='unknown')
        if not additions:
            break
        rounds.append(sorted(additions))
        states.update(additions)

    # Validate the resulting disjunction independently of the search.
    def shared(label,expected,*conditions):
        if common is None:
            return ask(*conditions)
        return common.check('relation.'+label,expected,*conditions)

    base = '(and (= offset 0) (= copied 0))'
    step = f'(and {before} {guard})'
    # A trial that drops the count predicate may depend only on coverage.
    # Keep every preservation query containing the actual update local.
    post = relation(states,'next',after)
    if (shared('base.premise','sat',domain,base) != 'sat'
            or shared('base.goal','unsat',domain,base,f'(not {before})') != 'unsat'
            or shared('step.premise','sat',domain,step) != 'sat'):
        return dict(status='unknown')
    conditions = (domain,step,f'(not {post})')
    preserved = (ask(*conditions) if after in post else
                 shared('coverage.goal','unsat',*conditions))
    if preserved != 'unsat':
        return dict(status='unknown')

    # Every exposed count is a post-step observation. The completion
    # equivalence at every step suffices for a test on the first step.
    full = '(= copied (- end start))'
    goals = {
        'finalOutput': f'(=> (>= offset end) {full})',
        'firstComplete': f'(= (>= offset end) {full})',
        'perCopy': '(= copied (covered offset))',
    }
    guarantees = []
    for key,goal in goals.items():
        result = shared(key,None,domain,before,f'(not {goal})')
        if result == 'unsat':
            guarantees.append(key)
        elif result != 'sat':
            return dict(status='unknown')
    return dict(status='inductive',seed=seed,added=rounds,states=sorted(states),
                guarantees=guarantees)


def experiment(report):
    recipe = report['children']['recipe']
    training = [4093,7]
    results = {}
    for name,row in report['children']['candidates'].items():
        sample, = [r for r in row['replays'] if r['plan'] == training]
        result = discover(row['copySite'],recipe['range'],sample)
        if result['status'] != 'inductive':
            raise ValueError(name)
        held = [r for r in row['replays'] if r['plan'] != training]
        result['heldOut'] = [dict(plan=r['plan'],states=sorted(observed(r,8))) for r in held]
        if any(set(r['states'])-set(result['states']) for r in result['heldOut']):
            raise ValueError('Observed state outside invariant')
        results[name] = result
    parents = {}
    for entry in ['Download','SingleCopy','History','Unsupported']:
        required = infer(report['methods'],entry)['required']
        parents[entry] = dict(required=required,compatible=[
            name for name in recipe['preference'] if required in results[name]['guarantees']])
    return dict(bounds=recipe['range'],training=training,readers=results,parents=parents)


if __name__ == '__main__':
    print(json.dumps(experiment(json.loads((SOURCE/'parents-observed.json').read_text())),indent=2))

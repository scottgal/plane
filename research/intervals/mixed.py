"""Compare offline predictions with separately timed batches of 1,000 distinct imports."""
import json

import cost
import prompt
import rooms


def experiment():
    harness = (cost.HERE/'Mixed.cs.txt').read_text()
    clients = {name:cost.assemble(name) for name in cost.NAMES}
    measured = {name:cost.measure(client,harness) for name,client in clients.items()}
    env = {k:measured['cursor'][k] for k in ('runtime','os','architecture')}
    batches = []
    for index,row in enumerate(measured['cursor']['results']):
        counts = {key:row[key] for key in ('early','late','unique')}
        request = (f"{prompt.REFERENCE_INTENT} for {row['size']} references within 5000 microseconds "
                   f"and 32768 allocated bytes with {counts['early']/10}% early, "
                   f"{counts['late']/10}% late and {counts['unique']/10}% unique")
        choice,_ = cost.select(prompt.parse(request),use_batches=False)
        observed = {}
        for name,report in measured.items():
            sample = report['results'][index]
            if (any(report[k] != env[k] for k in env) or sample['size'] != row['size']
                    or any(sample[k] != counts[k] for k in counts)):
                raise ValueError('Different benchmark inputs')
            observed[name] = sample['medianBatchNsPerCall']
        estimated = {k:v['weightedEstimateNs'] for k,v in choice['candidates'].items()}
        batches.append(dict(size=row['size'],counts=counts,estimatedNs=estimated,observedNs=observed,
                            predicted=choice['implementation'],fastest=min(observed,key=observed.get)))
    result = dict(environment=env,harnessHash=rooms.stamp(harness),measurements=choice['measurements'],
                  batches=batches)
    result['digest'] = rooms.stamp(result)
    return result


if __name__ == '__main__':
    print(json.dumps(experiment(),indent=2))

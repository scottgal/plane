"""Dependencies of the five measurements in the local reader experiment."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).parent
GROUPS = {
    'shape': ('readerSha256', 'limit', 'maxChunk'),
    'success': ('success.signal', 'success.bytes'),
    'rejected': ('rejected.signal', 'rejected.bytes'),
    'OSError': ('interrupted.signal', 'interrupted.bytes', 'OSError.identity', 'OSError.bytes'),
    'ValueError': ('ValueError.identity', 'ValueError.bytes'),
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def environment():
    def stamp(name):
        return digest((HERE / name).read_bytes())

    return dict(runtime=sys.version, plan=stamp('evidence.py'), index=stamp('check_retrieval.py'),
                analyser=stamp('reader_effects.py'), checker=stamp('measure.py'),
                sink='bytearray', OSError=(3,), ValueError=(3, 8192))


def stamps(source_hash, env):
    if set(env) != {'runtime', 'plan', 'index', 'analyser', 'checker', 'sink', 'OSError', 'ValueError'}:
        raise ValueError('unknown or missing measurement dependency')
    shared = ['runtime', 'plan', 'index', 'analyser']
    result = {}
    for group in GROUPS:
        keys = shared if group == 'shape' else shared + ['checker', 'sink']
        if group in ('OSError', 'ValueError'):
            keys = keys + [group]
        inputs = [source_hash, group, {key: env[key] for key in keys}]
        result[group] = digest(json.dumps(inputs, sort_keys=True).encode())
    return result


def pending(record, current, include_missing=True):
    saved = record.get('stamps', {})
    if saved.keys() - GROUPS.keys():
        return list(GROUPS)
    return [group for group, keys in GROUPS.items()
            if saved.get(group) != current[group] or (include_missing and any(k not in record['facts'] for k in keys))]

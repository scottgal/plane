"""Execute only the trusted, standalone fixtures from this spike."""


def load(source):
    scope = {}
    exec(source, scope)
    return scope['read_checked']


def measure(reader, group, limit, env):
    sizes = {'success': (limit,), 'rejected': (limit + 1,),
             'OSError': env['OSError'], 'ValueError': env['ValueError']}[group]
    assert sizes
    observations = [probe(reader, group, size, env['sink']) for size in sizes]
    # A mixed result cannot satisfy a uniform signal or visibility requirement.
    return tuple(values[0] if len(set(values)) == 1 else 'mixed' for values in zip(*observations))


def probe(reader, group, size, sink):
    fault = {'OSError': OSError, 'ValueError': ValueError}.get(group)
    error = fault('limit') if fault else None

    block = bytes(range(251))
    payload = (block * (size // len(block) + 1))[:size]

    def chunks():
        for offset in range(0, size, 8192):
            yield payload[offset:offset + 8192]
        if error:
            raise error

    if sink == 'bytearray':
        output = bytearray()
    elif sink == 'list':
        output = []
    else:
        raise ValueError('unsupported probe sink')
    identity = False
    try:
        result = reader(chunks(), output)
        assert type(result) is bool
        signal = 'return ' + str(result)
    except (OSError, ValueError) as exc:
        signal = 'raise ' + type(exc).__name__
        identity = exc is error
    visibility = 'visible' if output else 'withheld'
    if signal == 'return True' and bytes(output) != payload:
        visibility = 'corrupt'
    if group == 'OSError':
        return signal, visibility, identity, visibility
    if group == 'ValueError':
        return identity, visibility
    return signal, visibility

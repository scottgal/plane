def copy_checked(chunks, write):
    count = 0
    for chunk in chunks:
        size = len(chunk)
        if not 0 < size <= 8192:
            raise ValueError("outside read domain")
        count = count + size
        if count > 10485760:
            raise OSError('limit')
        write(chunk)
    return True


def _adapt(chunks, write):
    remaining = 10485760

    def tracked():
        nonlocal remaining
        for chunk in chunks:
            if type(chunk) is not bytes:
                raise TypeError('expected bytes')
            if 0 < len(chunk) <= 8192:
                remaining -= len(chunk)
            yield chunk

    try:
        return copy_checked(tracked(), write)
    except OSError:
        if remaining >= 0:
            raise
        return False


def second(reader, chunks, output):
    pending = bytearray()
    ok = reader(chunks, pending.extend)
    if ok:
        output.extend(pending)
    return ok


def read_checked(chunks, output):
    return second(_adapt, chunks, output)

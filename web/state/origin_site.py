def copy_checked(chunks, write):
    count = 0
    for chunk in chunks:
        size = len(chunk)
        if not 0 < size <= 8192:
            raise ValueError('outside read domain')
        count = count + size
        if count > 10485760:
            return False
        write(chunk)
    return True


def second(reader, chunks, output):
    pending = bytearray()
    ok = reader(chunks, pending.extend)
    if ok:
        output.extend(pending)
    return ok


def read_checked(chunks, output):
    return second(copy_checked, chunks, output)

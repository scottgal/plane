def copy_checked(chunks, write):
    count = 0
    for chunk in chunks:
        size = len(chunk)
        if not 0 < size <= 8192:
            raise ValueError("outside read domain")
        count = count + size
        if count > 10485760:
            raise ValueError("limit")
        write(chunk)
    return True

def third(reader, chunks, output):
    try:
        pending = bytearray()
        ok = reader(chunks, pending.extend)
        output.extend(pending)
        return ok
    except ValueError:
        return False

def read_checked(chunks, output):
    return third(copy_checked, chunks, output)

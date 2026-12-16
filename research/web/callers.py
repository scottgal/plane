"""Small calling programs for the shared generated reader. No labels here."""
def first(reader, chunks, output):
    return reader(chunks, output.extend)


def second(reader, chunks, output):
    pending = bytearray()
    ok = reader(chunks, pending.extend)
    if ok:
        output.extend(pending)
    return ok


def third(reader, chunks, output):
    pending = bytearray()
    ok = reader(chunks, pending.extend)
    output.extend(pending)
    return ok


def fourth(reader, chunks, output):
    pending = bytearray()
    try:
        return reader(chunks, pending.extend)
    finally:
        output.extend(pending)


def fifth(reader, chunks, output):
    pending = output
    emit = pending.extend
    return reader(chunks, emit)


def sixth(reader, chunks, output):
    pending = bytearray()
    emit = pending.extend
    if not reader(chunks, emit):
        return False
    output.extend(pending)
    return True


def seventh(reader, chunks, output):
    pending = bytearray()
    try:
        ok = reader(chunks, pending.extend)
    except OSError:
        output.extend(pending)
        raise
    if ok:
        output.extend(pending)
    return ok


def eighth(reader, chunks, output):
    # Dynamic dispatch is outside the grammar. The analyser must abstain.
    return reader(chunks, getattr(output, 'extend'))

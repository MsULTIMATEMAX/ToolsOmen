"""ALL.VAG / SMALL.VAG: varios VAGp concatenados en un solo archivo."""
import re


def split(data):
    offs = [m.start() for m in re.finditer(b"VAGp", data)]
    if not offs or offs[0] != 0:
        return None
    offs.append(len(data))
    pieces = []
    for a, b in zip(offs, offs[1:]):
        nm = data[a + 32:a + 48].split(b"\0")[0].decode("latin-1")
        pieces.append((a, nm, data[a:b]))
    return pieces

"""Hash de nombres de Blood Omen (CDHashGen / BloodOmenHash)."""


def bo_hash(name, prefix="GAME:"):
    s = (prefix + name.upper()).encode("latin-1", "replace")
    s += b"\0" * ((-len(s)) % 4)
    h = 0
    for i in range(0, len(s), 4):
        h ^= int.from_bytes(s[i:i + 4], "little")
    return h


def is_hex_hash(stem):
    return len(stem) == 8 and all(c in "0123456789abcdefABCDEF" for c in stem)

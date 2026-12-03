"""Pruebas con los PILL.BIG reales. Uso: python tests/test_roundtrip.py PS1_PILL.BIG PC_PILL.BIG"""
import sys, os, hashlib, shutil, tempfile, struct, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from toolsomen.core import bigfile as B, tim as T, meta


def entry_digests(path):
    """Resume cada entrada por hash, tamaño y SHA-256 de su contenido."""
    _platform, ents = B.read_header(path)
    result = {}
    with open(path, "rb") as f:
        for h, size, offset in ents:
            f.seek(offset)
            digest = hashlib.sha256()
            remaining = size
            while remaining:
                chunk = f.read(min(1 << 20, remaining))
                if not chunk:
                    raise IOError("Entrada truncada: %08X" % h)
                digest.update(chunk)
                remaining -= len(chunk)
            result[h] = (size, digest.hexdigest())
    return result


def has_signature(path):
    platform, ents = B.read_header(path)
    n = len(ents)
    if platform == "ps1":
        header_block_end = B._align(4 + 12 * n)
        signature = B.PS1_SIGNATURE
        signature_block_size = B._align(len(signature))
        with open(path, "rb") as f:
            f.seek(header_block_end)
            block = f.read(signature_block_size)
        return (len(block) == signature_block_size
                and block[:len(signature)] == signature
                and block[len(signature):] == b"\0" * (signature_block_size - len(signature)))
    signature_offset = 4 + 12 * n
    if B.has_terminator(ents):
        signature_offset += 12
    with open(path, "rb") as f:
        f.seek(signature_offset)
        return f.read(len(B.INTERNAL_SIGNATURE)) == B.INTERNAL_SIGNATURE


def main(ps1, pc):
    tmp = tempfile.mkdtemp(prefix="omen_")
    ok = True
    for plat, src in (("ps1", ps1), ("pc", pc)):
        for names in (False, True):
            out, nb = os.path.join(tmp, "x"), os.path.join(tmp, "x.BIG")
            shutil.rmtree(out, ignore_errors=True)
            B.unpack(src, out, B.Options(platform=plat, use_names=names))
            B.pack(out, nb, B.Options(platform=plat))
            same = entry_digests(src) == entry_digests(nb)
            signed = has_signature(nb)
            same &= signed
            ok &= same
            print("%s %-9s contenido preservado + firma interna: %s" % (plat.upper(), "Nombres" if names else "Hashnames", same))
        # con 'Convertir TIM a PNG': todo idéntico salvo los archivos de la lista de SÓLIDOS (0x0000 usado -> 0x8000)
        shutil.rmtree(out, ignore_errors=True)
        B.unpack(src, out, B.Options(platform=plat, convert_tim=True))
        B.pack(out, nb, B.Options(platform=plat))
        _p, e1 = B.read_header(src); _p, e2 = B.read_header(nb)
        d1 = {h: (s_, o) for h, s_, o in e1}; d2 = {h: (s_, o) for h, s_, o in e2}
        f1, f2 = open(src, "rb"), open(nb, "rb")
        def get(f, d, h):
            f.seek(d[h][1]); return f.read(d[h][0])
        diff = [h for h in d1 if h not in d2 or get(f1, d1, h) != get(f2, d2, h)]
        only_solid = all(h in meta.SOLID for h in diff)
        ok &= only_solid and [h for h, _, _ in e1] == [h for h, _, _ in e2]
        print("%s con PNG: entradas distintas %d, todas de la lista de solidos: %s" % (plat.upper(), len(diff), only_solid))
        # Borrar Basura
        B.pack(out, nb, B.Options(platform=plat, delete_trash=True))
        ok &= has_signature(nb)
        _p, ents = B.read_header(nb)
        tr = [e for e in ents if e[0] in B.TRASH]
        good = len(tr) == 51 and len({(e[1], e[2]) for e in tr}) == 1 and [e[0] for e in ents[-51:]] == [h for h in B.ORDER[plat] if h in B.TRASH]
        if plat == "ps1":
            good &= all(e[2] % 2048 == 0 for e in ents) and os.path.getsize(nb) % 2048 == 0
        ok &= good
        print("%s Borrar Basura: %s (tamaño %d)" % (plat.upper(), good, os.path.getsize(nb)))
    print("RESULTADO:", "TODO OK" if ok else "HAY FALLOS")
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))

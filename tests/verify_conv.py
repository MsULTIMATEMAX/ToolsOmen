"""Compara un PILL.BIG convertido con el original de la version destino.
Uso: python tests/verify_conv.py convertido.BIG original_destino.BIG"""
import sys, os, collections, struct
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from toolsomen.core import bigfile as B, tim as T, adpcm, wavefile, meta, convert


def main(conv, ref):
    pc, ec = B.read_header(conv); pr, er = B.read_header(ref)
    fc, fr = open(conv, "rb"), open(ref, "rb")
    dc = {h: (s, o) for h, s, o in ec}; dr = {h: (s, o) for h, s, o in er}
    def get(f, d, h):
        f.seek(d[h][1]); return f.read(d[h][0])
    print("version:", pc.upper(), "| entradas", len(ec), "(referencia", len(er), ") | mismo orden:", [h for h, _, _ in ec][:len(er)] == [h for h, _, _ in er] or [h for h, _, _ in ec if h in dr] == [h for h, _, _ in er])
    cat = collections.Counter(); bad = []
    for h in dr:
        if h not in dc:
            cat["falta"] += 1; continue
        a, b = get(fc, dc, h), get(fr, dr, h)
        ext = B.NAMES[h].rsplit(".", 1)[-1]
        if a == b:
            cat["identico:" + ext] += 1; continue
        if a[:4] == b"\x10\0\0\0" and b[:4] == b"\x10\0\0\0":
            try:
                ta, _ = T.parse_tim_bundle(a); tb, _ = T.parse_tim_bundle(b)
                same_dims = [(x.width, x.height, x.bpp) for x in ta] == [(x.width, x.height, x.bpp) for x in tb]
                cat["tim distinto, mismas dimensiones" if same_dims else "tim DIMENSIONES DISTINTAS"] += 1
                if not same_dims: bad.append((h, B.NAMES[h]))
            except Exception as e:
                cat["tim ilegible"] += 1; bad.append((h, "ilegible"))
        elif ext in ("fag", "vag"):
            try:
                kind = meta.audio_info(pc, h)
                ok = convert.audio_to_pcm(a, convert.detect_kind(a, pc, h)[0], pc)[0].size > 0
                cat["audio convertido y decodificable"] += 1 if ok else 0
            except Exception as e:
                cat["audio ilegible"] += 1; bad.append((h, str(e)[:30]))
        else:
            cat["otro distinto:" + ext] += 1
    for h in dc:
        if h not in dr: cat["sobra"] += 1
    for k, v in sorted(cat.items()): print("  %-38s %d" % (k, v))
    if bad: print("  problemas:", bad[:6])
    # WAV validos / ALL.VAG
    if pc == "pc":
        w = [wavefile.inspect_wav(get(fc, dc, h)) for h in dc if get(fc, dc, h)[:4] == b"RIFF"]
        print("  WAV PC validos:", sum(x["ok"] for x in w), "de", len(w))
    else:
        print("  ALL.VAG", dc[B.ALL_VAG][0], "(original", dr[B.ALL_VAG][0], ") SMALL.VAG", dc[B.SMALL_VAG][0], "(original", dr[B.SMALL_VAG][0], ")")
    for h in meta.ANTIGLITCH:
        if h in dc and h in dr: print("  Anti-Glitch %08X identico al original:" % h, get(fc, dc, h) == get(fr, dr, h))
    print("  protegidos (loading0/1, loconfig, looption) identicos al donante:", all(get(fc, dc, h) == get(fr, dr, h) for h in meta.PROTECTED if h in dc and h in dr))


if __name__ == "__main__":
    main(*sys.argv[1:3])

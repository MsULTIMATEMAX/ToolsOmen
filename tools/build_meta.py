"""Genera las tablas locales (JSON) a partir de PS1_PILL.BIG y PC_PILL.BIG.
No se necesita en tiempo de ejecucion: el resultado ya viene en toolsomen/data.
Uso: python tools/build_meta.py PS1_PILL.BIG PC_PILL.BIG"""
import sys, os, json, struct, zlib, base64
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from toolsomen.core import bigfile as B, tim as T, vagsplit, wavefile, lzss, sprite5

# tabla del usuario: .TIM (100 %, PS1) -> .HTM.TIM (200 %, solo PC)
HTM_TABLE = """6D09021C 6D141E1C|6C09021C 6C141E1C|6F14784C 7208784C|0C19732E 1105732E|vorttim 161A1E07
787B674A 6567674A|787B674B 6567674B|787B6740 65676740|787B6741 65676741|787B6742 65676742|787B6743 65676743
787B6744 65676744|787B6745 65676745|787B6746 65676746|787B6747 65676747|6F14784F 7208784F|6F14784E 7208784E
6F14784D 7208784D"""
# nombres que se corrigen en la base de datos (el hashname no cambia)
NAME_OVERRIDES = {0x0C19732E: "hioption.tim"}
PROTECTED_NAMES = ("loading0", "loading1", "loconfig", "hiconfig")      # se toman del PILL.BIG original destino
# archivos que se tratan siempre como SOLIDOS (opacos): sus .TIM, .HTM.TIM y los PNG que derivan de ellos
SOLID_TOKENS = ("1808091F 270B0C66 2E06026D 55226D6B 55226E6B 787B6740 787B6741 787B6742 787B6743 787B6744 "
                "787B6745 787B6746 787B6747 787B674A 787B674B atractns concept feature gameover hiconfig hioption "
                "hivideo hivolume kainlog2 loconfig looption lovideo lovolume mapnew0 mapnew1 newdel newload newsave "
                "startup2 startup3 status victory1 victory2 vorttim vp00000 vp00001 vp00002 vp00003 vp00004 vp00005 "
                "vp00006 vp00007 vp00008 vp00009 vp00010 vp00011 vp00012 vp00013").lower().split()
PIECE_PC_OVERRIDE = {"flay.11": 0x45572963, "maldeath3": 0x1C1B6736, "missile fire": 0x14091300}
ANTIGLITCH = (0x121B1310, 0x12060F10)


def main(ps1, pc, allvag=None):
    D = os.path.join(os.path.dirname(__file__), "..", "toolsomen", "data")
    for h, n in NAME_OVERRIDES.items():
        B.NAMES[h] = n
    for h, n in list(B.NAMES.items()):                  # songXX se tratan como .FAG (22050 Hz)
        if n.lower().startswith("song") and n.lower().endswith(".vag"):
            B.NAMES[h] = n[:-4] + ".fag"
    rev = {n.lower(): h for h, n in B.NAMES.items()}
    big = {}
    ents = {}
    for k, p in (("ps1", ps1), ("pc", pc)):
        _plat, e = B.read_header(p)
        ents[k] = {h: (s, o) for h, s, o in e}
        big[k] = open(p, "rb").read()
    get = lambda k, h: big[k][ents[k][h][1]:ents[k][h][1] + ents[k][h][0]]
    timdb, audiodb = {"ps1": {}, "pc": {}}, {"ps1": {}, "pc": {}}
    for k in ("ps1", "pc"):
        for h, (s, o) in ents[k].items():
            if s == 0:
                continue
            d = get(k, h)
            ext = B.NAMES[h].rsplit(".", 1)[-1]
            if ext in ("tim", "htm") and d[:4] == b"\x10\0\0\0":
                try:
                    tims, rest = T.parse_tim_bundle(d)
                    if not rest:
                        timdb[k]["%08X" % h] = [T.tim_row(t) for t in tims]
                except T.TimError:
                    pass
            if ext in ("fag", "vag"):
                rate = B.KLIST.get(h, {}).get("rate", 22050 if B.NAMES[h].lower().startswith("song") else 11025)
                other = "pc" if k == "ps1" else "ps1"
                if d[:4] == b"VAGp":
                    kind, rate, hdr = "vagp", struct.unpack(">I", d[16:20])[0], d[:48].hex()
                elif d[:4] == b"RIFF":
                    kind, hdr = "riff", ""
                    rate = wavefile.inspect_wav(d)["rate"] or rate
                elif h in ents[other] and get(other, h) == d:
                    kind, hdr = ("psfag" if ext == "fag" else "copy"), ""     # av0302/0303/0364: PS-ADPCM igual en ambos
                else:
                    kind = "psfag" if k == "ps1" else "ima"
                    hdr = ""
                audiodb[k]["%08X" % h] = [kind, rate, hdr]
    # piezas de ALL.VAG (PS1) y su WAV equivalente en PC
    allv = get("ps1", B.ALL_VAG); small = get("ps1", B.SMALL_VAG); start = allv.find(small)
    riff = {B.NAMES[h].lower(): h for h in ents["pc"] if get("pc", h)[:4] == b"RIFF"}
    pieces = []
    for off, nm, blob in vagsplit.split(allv):
        h = PIECE_PC_OVERRIDE.get(nm.lower()) or riff.get(nm.lower() + ".vag")
        pieces.append(dict(name=nm, pc_hash="%08X" % h, header=blob[:48].hex(), small=off >= start,
                           rate=struct.unpack(">I", blob[16:20])[0], size=len(blob)))
    common = set(ents["ps1"]) & set(ents["pc"])
    # parejas TIM (PS1, 100 %) <-> HTM.TIM (PC, 200 %): por nombre X.tim / X.htm.tim y la tabla del usuario
    def dims(k, h):
        try:
            t, _ = T.parse_tim_bundle(get(k, h))
            return t[0].width, t[0].height, t[0].bpp
        except Exception:
            return None
    cand = {}
    ps1_by_name = {B.NAMES[h].lower(): h for h in ents["ps1"]}
    for pair_line in ():                                 # (reservado)
        pass
    for h in ents["pc"]:
        nm = B.NAMES[h].lower()
        if nm.endswith(".htm.tim") and h not in ents["ps1"] and nm[:-8] + ".tim" in ps1_by_name:
            cand[ps1_by_name[nm[:-8] + ".tim"]] = h
    for pair in HTM_TABLE.replace("\n", "|").split("|"):
        a, b = pair.split()
        ha = int(a, 16) if len(a) == 8 and all(c in "0123456789abcdefABCDEF" for c in a) and int(a, 16) in ents["ps1"] else rev[a.lower() + ".tim"]
        cand[ha] = int(b, 16)
    rev = {n.lower(): h for h, n in B.NAMES.items()}
    protected = {rev[b + e]: b"" for b in PROTECTED_NAMES for e in (".tim", ".htm.tim")}
    htm_pairs = []
    for hp, hc in sorted(cand.items()):
        a, b = dims("ps1", hp), dims("pc", hc)
        if a and b and b[0] == 2 * a[0] and b[1] == 2 * a[1] and a[2] == b[2] and hp not in protected and hc not in protected \
                and hc in ents["pc"] and hc not in ents["ps1"]:
            htm_pairs.append(["%08X" % hp, "%08X" % hc])
    solid = set()
    for h, n in B.NAMES.items():                       # incluye X.tim y X.htm.tim (ya renombrados)
        low = n.lower()
        if low.endswith(".tim"):
            stem = low[:-8] if low.endswith(".htm.tim") else low[:-4]
            if stem in SOLID_TOKENS:
                solid.add(h)
    meta = dict(solid=sorted("%08X" % h for h in solid),
        pc_zero=sorted("%08X" % h for h, (s, o) in ents["pc"].items() if s == 0),
        htm_pairs=htm_pairs,
        protected=sorted("%08X" % h for h in protected),
        tim_diff=sorted("%08X" % h for h in common if B.NAMES[h].endswith((".tim", ".htm")) and
                        ents["ps1"][h][0] and get("ps1", h) != get("pc", h)),
    )
    # nombre de los .HTM.TIM = nombre base de su .TIM equivalente + ".htm.tim" (el hashname no cambia)
    names = {"%08X" % h: n for h, n in B.NAMES.items()}
    for hp, hc in htm_pairs:
        base = names[hp].rsplit(".", 1)[0]
        names[hc] = base + ".htm.tim"
    json.dump(names, open(os.path.join(D, "names.json"), "w"), separators=(",", ":"))
    # mascaras: plano de clases por capa (0 transparente, 1 opaco STP=0, 2 opaco STP=1) y paleta original
    maskdb = {"ps1": {}, "pc": {}}
    for k in ("ps1", "pc"):
        for h, (s_, o_) in ents[k].items():
            key = "%08X" % h
            if key not in timdb[k]:
                continue
            tims, _ = T.parse_tim_bundle(get(k, h))
            layers = []
            for t in tims:
                if t.bpp in (T.BPP_4, T.BPP_8):
                    idx = T.tim_indices(t); pal = t.clut[0]
                    cls = np.where(pal == 0, 0, np.where(pal >> 15, 2, 1)).astype(np.uint8)
                    plane = cls[idx.reshape(-1)] if False else cls[idx]
                    layers.append(["c", t.width, t.height, [int(x) for x in pal],
                                   base64.b64encode(zlib.compress(plane.astype(np.uint8).tobytes(), 9)).decode()])
                elif t.bpp == T.BPP_16:
                    w = np.frombuffer(t.data, "<u2")[:t.width * t.height]
                    cls = np.where(w == 0, 0, np.where(w >> 15, 2, 1)).astype(np.uint8)
                    u = np.unique(cls)
                    if len(u) == 1:
                        layers.append(["u", t.width, t.height, int(u[0])])
                    else:
                        layers.append(["m", t.width, t.height, base64.b64encode(zlib.compress(cls.tobytes(), 9)).decode()])
                else:
                    layers.append(["n", t.width, t.height, 0])
            maskdb[k][key] = layers
    for k in ("ps1", "pc"):                              # imagenes internas de los .ctm (grp00136/137/477)
        for h in B.CTM_IMG:
            if h in ents[k]:
                raw = lzss.decompress_ctm(get(k, h))
                t = T.parse_tim_bundle(raw)[0][0]
                idx = T.tim_indices(t); pal = t.clut[0]
                cls = np.where(pal == 0, 0, np.where(pal >> 15, 2, 1)).astype(np.uint8)
                maskdb[k]["%08X" % h] = [["c", t.width, t.height, [int(x) for x in pal],
                                          base64.b64encode(zlib.compress(cls[idx].astype(np.uint8).tobytes(), 9)).decode()]]
    json.dump(maskdb, open(os.path.join(D, "maskdb.json"), "w"), separators=(",", ":"))
    # huellas (tamano, CRC32) de cada entrada de los PILL.BIG originales: permiten saber que entradas del
    # origen no se han tocado y, al convertir, tomarlas tal cual del PILL.BIG original destino
    fing = {k: {"%08X" % h: [s_, zlib.crc32(get(k, h)) & 0xFFFFFFFF] for h, (s_, o_) in ents[k].items()} for k in ("ps1", "pc")}
    json.dump(fing, open(os.path.join(D, "fingerprints.json"), "w"), separators=(",", ":"))
    spr = {}
    for h in B.SPRITE5:
        if h in ents["ps1"]:
            spr["%08X" % h] = sprite5.decode(get("ps1", h))["palette"].hex()
    json.dump(spr, open(os.path.join(D, "sprites.json"), "w"), separators=(",", ":"))
    for n, obj in (("timdb", timdb), ("audiodb", audiodb), ("pieces", pieces), ("meta", meta)):
        json.dump(obj, open(os.path.join(D, n + ".json"), "w"), separators=(",", ":"))
    if allvag:
        assert open(allvag, "rb").read() == allv, "all.vag no coincide con el del BIG PS1"
        open(os.path.join(D, "all.vag"), "wb").write(allv)
    os.makedirs(os.path.join(D, "antiglitch"), exist_ok=True)
    for h in ANTIGLITCH:
        src = "pc" if h in ents["pc"] else "ps1"
        open(os.path.join(D, "antiglitch", "%08X.tim" % h), "wb").write(get(src, h))
    print("timdb", {k: len(v) for k, v in timdb.items()}, "| audio", {k: len(v) for k, v in audiodb.items()},
          "| piezas", len(pieces), "| pc_zero", len(meta["pc_zero"]), "| tim_diff", len(meta["tim_diff"]), "| htm_pairs", len(htm_pairs), "| protegidos", len(protected))


if __name__ == "__main__":
    main(*sys.argv[1:4])

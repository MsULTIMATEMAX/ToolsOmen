"""Conversion directa de PILL.BIG: PS1 <-> PC, siempre con el PILL.BIG ORIGINAL de la version destino
(su header define que entradas se construyen y en que orden).

Para ir rapido se comparan los indices (header) del origen y del original destino y se procesan SOLO los
recursos necesarios: cada entrada del origen se compara (tamano + CRC32) con la huella del PILL.BIG
original de su plataforma; si no se ha tocado, se toma directamente la entrada equivalente del PILL.BIG
original destino sin convertir nada. Solo lo modificado pasa por las conversiones (en varios nucleos).

Reglas:
- Audio: PS-ADPCM <-> IMA con frecuencia/cabecera del destino; tabla songXX PS1 <-> PC.
- PC -> PS1: cdtracks\\ (song00-song10 y mustest) NO se convierten: se conservan los del PS1 original.
- ALL.VAG/SMALL.VAG <-> wave\\: solo las piezas 27_VAE y 33_Torch1 (remuestreadas, mismo tono y duracion);
  el resto de wave\\ (PC) o de las piezas internas (PS1) sale intacto del PILL.BIG original destino y,
  en PS1, ningun archivo pasa de su tamano original.
- .TIM <-> .HTM.TIM: 50 % (PC -> PS1) / 200 % (PS1 -> PC) con vecino mas cercano; cada TIM generado
  adopta EXACTAMENTE la estructura del TIM homologo del original destino (modo de color, CLUT, VRAM, W/H).
- loading0, loading1, loconfig y hiconfig, y CONCEPT (Anti-Glitch): del original / inalterados."""
import re, zlib
from . import bigfile as B, meta, parallel, tasks, tim as T, psxtim, vagsplit
from ..i18n import tr

_noop = B._noop
SONG_PS1_TO_PC = {0: 10, 3: 5, 4: 9, 5: 7, 6: 0, 7: 4, 9: 3, 10: 6}
SONG_PC_TO_PS1 = {v: k for k, v in SONG_PS1_TO_PC.items()}
KEEP_PIECES = (27, 33)                                   # 27_VAE y 33_Torch1: unicas piezas que se convierten


def source_hash_for(h, tgt):
    """Entrada de origen que alimenta a h (las canciones cambian de numero)."""
    m = re.match(r"^song(\d\d)\.fag$", meta.name_of(h).lower())
    if not m:
        return h
    n = int(m.group(1))
    sn = SONG_PC_TO_PS1.get(n, n) if tgt == "pc" else SONG_PS1_TO_PC.get(n, n)
    return B.REV.get("song%02d.fag" % sn, h)


def _nm(h):
    return B.NAMES.get(h) or "%08X" % h


def convert_big(src_path, dst_path, opts=None, donor_path=None, progress=_noop, log=_noop, cancel=lambda: False):
    opts = opts or B.Options()
    if not donor_path:
        raise ValueError(tr("c.bc_need_donor"))
    src, ents = B.read_header(src_path)
    tgt = "pc" if src == "ps1" else "ps1"
    dplat, dents_l = B.read_header(donor_path)
    if dplat != tgt:
        raise ValueError(tr("c.bc_donor_plat", "PS1" if tgt == "ps1" else "PC"))
    log(tr("c.bc_start", "PS1" if src == "ps1" else "PC", "PC" if tgt == "pc" else "PS1"))
    sent = {h: (s, o) for h, s, o in ents}               # indices por hash: comparar origen y destino sin recorridos
    dent = {h: (s, o) for h, s, o in dents_l}
    order = [h for h, _s, _o in dents_l]                 # el header del original destino manda
    sf, df = open(src_path, "rb"), open(donor_path, "rb")

    def sread(h):
        s, o = sent[h]; sf.seek(o); return sf.read(s)

    def dread(h):
        s, o = dent[h]; df.seek(o); return df.read(s)

    # 1) huellas del origen: que entradas siguen siendo las originales (no hace falta convertirlas)
    unchanged, total = {}, max(len(sent), 1)
    for k, (sh, (s, o)) in enumerate(sent.items()):
        if cancel():
            raise B.Cancelled()
        fp = meta.FINGER.get(src, {}).get("%08X" % sh)
        if k % 40 == 0:
            progress(k * 100 // total, 1000, tr("a.analyze", _nm(sh)))
        if fp is None or fp[0] != s:
            unchanged[sh] = False
        elif s == 0:
            unchanged[sh] = True
        else:
            unchanged[sh] = (zlib.crc32(sread(sh)) & 0xFFFFFFFF) == fp[1]
    stat = dict(audio=0, resized=0, protected=0, copied=0, pieces=0, donor=0, same=0)
    plan, rtasks, atasks, rkeys, akeys = {}, [], [], [], []
    from_base = set()
    n = len(order)
    for k, h in enumerate(order):
        if cancel():
            raise B.Cancelled()
        if k % 40 == 0:
            progress(100 + k * 100 // max(n, 1), 1000, tr("a.analyze", _nm(h)))
        dsz = dent[h][0]
        base_has = dsz > 0
        pair = (meta.HTM_PC_TO_PS1.get(h) if tgt == "pc" else meta.HTM_PS1_TO_PC.get(h))
        sh = source_hash_for(h, tgt)

        def take_base(counter):
            plan[h] = ("data", dread(h) if base_has else b""); from_base.add(h); stat[counter] += 1

        if h in meta.PROTECTED:                                       # loading0/1, loconfig, hiconfig
            take_base("protected")
        elif h in (B.ALL_VAG, B.SMALL_VAG) or (tgt == "pc" and h in meta.PIECE_BY_HASH):
            continue                                                   # solo 27_VAE y 33_Torch1, al final
        elif tgt == "ps1" and meta.is_cdtrack(h):
            take_base("donor")                                         # cdtracks: nunca se tocan en PC -> PS1
        elif pair is not None and sent.get(pair, (0,))[0]:
            if base_has and unchanged.get(pair):
                take_base("same")                                      # TIM/HTM.TIM sin modificar: el del original
            else:
                tpl = T.parse_tim_bundle(dread(h))[0] if base_has else meta.tim_templates(tgt, h)
                rtasks.append((sread(pair), 2.0 if tgt == "pc" else 0.5, [(t.width, t.height) for t in tpl] or None,
                               tpl or None, tgt, h))
                rkeys.append(h)
        elif not base_has:
            plan[h] = ("data", b"")
        elif h in meta.TIM_DIFF:
            take_base("donor")
        elif sh in sent and sent[sh][0]:
            if unchanged.get(sh):
                take_base("same")                                      # entrada sin tocar: sin conversion
            elif meta.audio_info(tgt, h) is not None and meta.audio_info(src, sh) is not None:
                atasks.append((sread(sh), sh, h, src, tgt)); akeys.append(h)
            else:
                plan[h] = ("data", sread(sh)); stat["copied"] += 1
        else:
            take_base("donor")
    # 2) solo lo modificado se convierte (en varios nucleos)
    work = len(rtasks) + len(atasks)
    done_base = [0]

    def prog(kk, mm, lab=""):
        progress(200 + 700 * (done_base[0] + kk) // max(work, 1), 1000, lab)
    res_r = parallel.run(tasks.t_resize, rtasks, prog, cancel, labels=[tr("a.resize", _nm(h)) for h in rkeys]) if rtasks else []
    done_base[0] = len(rtasks)
    res_a = parallel.run(tasks.t_transcode, atasks, prog, cancel, labels=[tr("a.transcode", _nm(h)) for h in akeys]) if atasks else []
    for h, r in zip(rkeys, res_r):
        if r[0] == "ok":
            plan[h] = ("data", r[1]); stat["resized"] += 1
        else:
            log(B._w("c.conv_err", _nm(h), r[1]))
            plan[h] = ("data", dread(h) if dent[h][0] else b""); from_base.add(h)
    for h, r, t in zip(akeys, res_a, atasks):
        if r[0] == "err":
            log(B._w("c.conv_err", _nm(h), r[1]))
            plan[h] = ("data", dread(h) if dent[h][0] else b""); from_base.add(h)
        elif r[1] is None:
            plan[h] = ("data", t[0]); stat["copied"] += 1
        else:
            plan[h] = ("data", r[1]); stat["audio"] += 1
    items = {h: B._mem_item(v[1], "bigconv") for h, v in plan.items()}
    # 3) ALL.VAG / SMALL.VAG <-> wave\: solo 27_VAE y 33_Torch1
    progress(900, 1000, tr("a.pieces"))
    cands = {}
    if src == "pc":
        for i in KEEP_PIECES:
            ph = int(meta.PIECES[i]["pc_hash"], 16)
            if ph in sent and sent[ph][0]:
                d = sread(ph)
                if d[:4] == b"RIFF":
                    cands[i] = (0, "wav", d)
    elif B.ALL_VAG in sent and sent[B.ALL_VAG][0]:
        for i, (_off, _nm_, blob) in enumerate(vagsplit.split(sread(B.ALL_VAG)) or []):
            if i in KEEP_PIECES and i < len(meta.PIECES):
                cands[i] = (0, "vag", blob)
    if tgt == "ps1":
        base = {B.ALL_VAG: B._mem_item(dread(B.ALL_VAG), "base")} if dent.get(B.ALL_VAG, (0,))[0] else None
        B._assemble_pieces(items, cands, "ps1", log, base=base, fallback=True)
        for h in (B.ALL_VAG, B.SMALL_VAG):
            if h not in items and dent.get(h, (0,))[0]:
                items[h] = B._mem_item(dread(h), "base")
    else:
        B._assemble_pieces(items, cands, "pc", log, base=None, fallback=False)
        for p in meta.PIECES:
            ph = int(p["pc_hash"], 16)
            if ph not in items and ph in dent and dent[ph][0]:
                items[ph] = B._mem_item(dread(ph), "base")
        for h in (B.ALL_VAG, B.SMALL_VAG):
            if h in dent:
                items[h] = B._mem_item(b"", "pc")
    stat["pieces"] = len(cands)
    B._apply_antiglitch(items, tgt, opts, log, order=set(order))
    # 4) paridad de estructura: todo TIM que no viene del original debe coincidir con el TIM homologo de destino
    bad = []
    for h in order:
        if h in from_base or h not in items or not dent[h][0] or h in meta.ANTIGLITCH:
            continue
        if B.NAMES.get(h, "").lower().endswith(".tim"):
            new = items[h].read()
            if new and not psxtim.struct_matches(new, dread(h)):
                items[h] = B._mem_item(dread(h), "base"); bad.append(h)
    if bad:
        log(B._w("c.bc_parity", len(bad), ", ".join(_nm(h) for h in bad[:6])))
    log(tr("c.bc_stats", stat["audio"], stat["resized"], stat["protected"], stat["pieces"], stat["donor"], stat["copied"], stat["same"]))
    o2 = B.Options(platform=tgt, delete_trash=opts.delete_trash, antiglitch=opts.antiglitch)
    tail = None
    if tgt == "pc":                                       # cola del PC: la del original
        end = max(o + s for _h, s, o in dents_l)
        df.seek(end); tail = df.read()
    B.write_big(dst_path, tgt, items, order, o2, lambda i, t, m="": progress(900 + 100 * i // max(t, 1), 1000, m),
                log, tail=tail, cancel=cancel, terminator=B.has_terminator(dents_l))
    sf.close(); df.close()

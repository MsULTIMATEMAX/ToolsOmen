"""Lectura directa del header de PILL.BIG (PS1 / PC): desempaquetar,
empaquetar y parchear."""
import os, json, struct, re
import numpy as np
from . import pngtim, tim as timmod, lzss, adpcm, sprite5, vagsplit, convert, meta as dbmeta, pieces as pcs, wavefile, parallel, tasks
from .parallel import Cancelled
from .hashing import bo_hash, is_hex_hash
from ..i18n import tr


def _w(key, *a):
    return "%s: %s" % (tr("w.warn"), tr(key, *a))


def _e(key, *a):
    return "%s: %s" % (tr("w.err"), tr(key, *a))

_DATA = os.path.join(os.path.dirname(__file__), "..", "data")


def _load(n):
    with open(os.path.join(_DATA, n)) as f:
        return json.load(f)


NAMES = {int(k, 16): v for k, v in _load("names.json").items()}
KLIST = convert.KLIST
ORDER = {k: [int(x, 16) for x in _load("order_%s.json" % k)] for k in ("ps1", "pc")}
import collections as _c
_cnt = _c.Counter(n.lower() for n in NAMES.values())
AMBIGUOUS = {n for n, c in _cnt.items() if c > 1}      # nombres repetidos: solo por hash
REV = {n.lower(): h for h, n in NAMES.items() if n.lower() not in AMBIGUOUS}

BLOCK = 2048
PC_TAIL = bytes.fromhex("64000000")
INTERNAL_SIGNATURE = b"Built with ToolsOmen by MsULTIMATEMAX"  # PC
PS1_SIGNATURE = (
    b'This is a PILL.BIG (BIGFILE) archive built with ToolsOmen by MsULTIMATEMAX, compatible with "Blood Omen - Legacy of Kain" in its commercial release version for PS1 from November 1, 1996 and later. '
    b'This container packages core game assets, including maps, textures, audio streams, voice dialogue, and gameplay scripts structured specifically for the PlayStation CD-ROM filesystem architecture. '
    b'Built with precision by ToolsOmen, this BIGFILE preserves the exact internal directory table, entry count, and 2048-byte sector alignment required by the original PlayStation 1 executable (SLUS-00027 and subsequent retail revisions) to seek, stream, and decompress data smoothly without read errors or latency. '
    b'Every indexed asset inside PILL.BIG is referenced by its deterministic 32-bit hash identifier, byte size, and physical LBA sector offset, allowing the game engine to locate resources rapidly during gameplay across Nosgoth without directory overhead. '
    b'ToolsOmen by MsULTIMATEMAX reconstructs this archive with full structural integrity, ensuring seamless compatibility across both original PlayStation hardware and modern PS1 emulators. '
    b'Whether used for fan translations, audio restoration, asset modding, or archival preservation, every packed sub-file adheres strictly to the memory constraints and buffer limits of the retail console release. '
    b'All binary headers, lookup entries, and sector padding boundaries have been verified to prevent file table corruption during disc image injection or ISO rebuilding. '
    b'Supported editions include the initial North American launch release of November 1, 1996 as well as subsequent regional retail releases and budget reprints for the Sony PlayStation. '
    b'For optimal performance on optical media, ensure that the final disc image maintains standard Mode 2 Form 1 sector layout and proper LBA positioning after replacing PILL.BIG. '
    b'Generated with ToolsOmen by MsULTIMATEMAX for Blood Omen: Legacy of Kain (PS1) - dedicated to preserving and modding a timeless gothic dark fantasy classic [PS1].'
)
SOUND_PREFIX = "sound"     # BloodPill guarda las rutas del klist como sound/<x>

KEEP_VAG = {int(x, 16) for x in "4D492B6A 4E405653 5B687708 522E1970".split()}
TRASH = {int(x, 16) for x in """40267008 4026700C 4026700D 4026700E 4026700F 40267108 4026710C
4026710D 4026710E 4026710F 40267208 4026720C 4026720D 4026720E 4026720F 40267308 4026730C 4026730D
4026730E 4026730F 40267408 4026740C 4026740D 4026740E 4026740F 40267508 4026750C 4026750D 4026750E
4026750F 40267608 4026760C 4026760D 4026760E 4026760F 40267708 4026770C 4026770D 4026770E 4026770F
40267A0C 40267A0D 40267A0E 40267A0F 40267B0C 40267B0D 40267B0E 40267B0F 452D7D08 5B6E7108 5B6F7108""".split()}
SPRITE5 = {0x16071314}                          # mapglow.sdt
CTM_IMG = {0x726D1836, 0x726D1837, 0x76681837}  # grp00136/137/477.ctm
ALL_VAG, SMALL_VAG = 0x4E405653, 0x522E1970

RAW_EXT = {"tim", "fag", "vag", "cmp", "ctm", "sdr", "sha", "shd", "sdt", "htm", "bin"}


class Options:
    def __init__(self, platform="ps1", use_names=False, delete_trash=False,
                 convert_tim=False, convert_audio=False, antiglitch=True, origmask=False):
        self.platform = platform          # destino al empaquetar
        self.use_names = use_names        # False = hashnames con extension
        self.delete_trash = delete_trash  # "Borrar Basura"
        self.convert_tim = convert_tim    # al desempaquetar: BMP junto al TIM
        self.convert_audio = convert_audio  # al desempaquetar: WAV en lugar del audio original
        self.antiglitch = antiglitch      # al empaquetar: CONCEPT.tim / CONCEPT.HTM.TIM sin modificar
        self.origmask = origmask          # al empaquetar PNG: aplicar la transparencia original (mascaras)


def _noop(*a, **k):
    pass


# ------------------------------------------------------------------ header
def read_header(path):
    size = os.path.getsize(path)
    if size < 16:
        raise ValueError(tr("c.bad_big", 0))
    with open(path, "rb") as f:
        n = struct.unpack("<I", f.read(4))[0]
        if n == 0 or 4 + 12 * n > size:
            raise ValueError(tr("c.bad_big", n))
        raw = f.read(12 * n)
    ents = [struct.unpack_from("<III", raw, 12 * i) for i in range(n)]
    return detect_platform(ents, n), ents


def _decide(n, first, aligned, cont):
    """Regla unica de plataforma (ver detect_platform)."""
    # Aceptar tanto PILL.BIG tradicionales como los firmados por ToolsOmen,
    # cuya primera entrada comienza después de la firma insertada en el header.
    pc_header = first in (
        4 + 12 * (n + 1), 4 + 12 * n,
        4 + 12 * (n + 1) + len(INTERNAL_SIGNATURE),
        4 + 12 * n + len(INTERNAL_SIGNATURE),
    )
    ps_header = first in (
        _align(4 + 12 * n),
        _align(4 + 12 * (n + 1) + len(INTERNAL_SIGNATURE)),  # formato firmado anterior
        _align(4 + 12 * n) + _align(len(PS1_SIGNATURE)),  # header alineado + firma PS1
    )
    if aligned and ps_header and not (pc_header and first % BLOCK):
        return "ps1"
    if pc_header and (cont or not aligned):
        return "pc"
    return "ps1" if aligned else "pc"


def detect_platform(ents, n):
    """Plataforma por ESTRUCTURA BINARIA, sin mirar el nombre del archivo (PILL.BIG, PILL.SPA,
    Alpha_PILL.BIG...). PS1: header y cada archivo alineados a 2048 (relleno 00), primer offset =
    header redondeado a sector. PC: empaquetado continuo; el primer offset es justo el final del
    header (con su entrada nula de 12 bytes) y no hay relleno."""
    first = min(e[2] for e in ents)
    aligned = all(e[2] % BLOCK == 0 for e in ents)
    cont = all(ents[i][2] + ents[i][1] == ents[i + 1][2] for i in range(len(ents) - 1))
    return _decide(n, first, aligned, cont)


def iter_entries(path):
    """Recorre el header entrada a entrada SIN construir ninguna lista (desempaquetado)."""
    with open(path, "rb") as fh:
        n = struct.unpack("<I", fh.read(4))[0]
        for _ in range(n):
            yield struct.unpack("<III", fh.read(12))


def scan_platform(path):
    """(plataforma, n) con una pasada en streaming por el header (sin listas ni indices)."""
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        n = struct.unpack("<I", fh.read(4))[0]
    if n == 0 or 4 + 12 * n > size:
        raise ValueError(tr("c.bad_big", n))
    first, aligned, cont, prev_end = None, True, True, None
    for _h, s_, o in iter_entries(path):
        first = o if first is None or o < first else first
        aligned = aligned and o % BLOCK == 0
        if prev_end is not None and prev_end != o:
            cont = False
        prev_end = o + s_
    return _decide(n, first, aligned, cont), n


def find_entry(path, h):
    """(tamano, offset) de la entrada h recorriendo el header; None si no existe."""
    for hh, s_, o in iter_entries(path):
        if hh == h:
            return s_, o
    return None


def _ext_for(h, data):
    name = NAMES.get(h)
    if name and "." in name:
        return name.rsplit(".", 1)[1].lower()
    if data[:4] == b"\x10\0\0\0":
        return "tim"
    if data[:4] == b"VAGp":
        return "vag"
    return "bin"


def _dir_for(h, ext, opts):
    if h in KEEP_VAG:
        return "vag"
    if h in TRASH:
        return "trash" if opts.delete_trash else "vag"
    if dbmeta.is_cdtrack(h):
        return "cdtracks"                      # song00-song10 y mustest (song09 no esta en el klist)
    k = KLIST.get(h)
    if k:
        p = k["path"]
        return p if not p.startswith("sound/") else SOUND_PREFIX + p[5:]
    return {"tim": "graphics", "ctm": "tiles", "cmp": "maps", "sdr": "sprites",
            "sha": "sprites", "shd": "sprites", "sdt": "sprites", "htm": "sprites",
            "vag": "vag", "fag": "vag"}.get(ext, "unknown")


def _fname(h, ext, use_names, used=None):
    nm = NAMES.get(h)
    if use_names and nm and nm.lower() not in AMBIGUOUS:
        if "." in nm and nm.rsplit(".", 1)[1].lower() != ext:
            nm = nm.rsplit(".", 1)[0] + "." + ext
        if used is None or nm.lower() not in used:
            if used is not None:
                used.add(nm.lower())
            return nm
    return "%08X.%s" % (h, ext)


def _stem(fn):
    return os.path.splitext(fn)[0]


def _mk(p):
    os.makedirs(p, exist_ok=True)
    return p


# ------------------------------------------------------------------ BMP de sprites
def _pal_rgba(pal768):
    p = np.frombuffer(pal768, np.uint8).reshape(256, 3)
    a = np.full((256, 1), 255, np.uint8)
    a[0] = 0
    return np.concatenate([p, a], 1)


# ------------------------------------------------------------------ UNPACK
def unpack(big_path, out_dir, opts, progress=_noop, log=_noop, cancel=lambda: False):
    """Desempaqueta recorriendo el header entrada a entrada: NO se genera ninguna lista, cola, indice ni
    estructura auxiliar de listado (solo contadores). Las conversiones usan un Pipeline con una ventana
    acotada de tareas en vuelo."""
    platform, n = scan_platform(big_path)
    log(tr("c.detected", tr("c.ver_ps1") if platform == "ps1" else tr("c.ver_pc"), n))
    log("  " + ("%s: %s" % (os.path.basename(big_path), tr("c.struct_ps1") if platform == "ps1" else tr("c.struct_pc"))))
    f = open(big_path, "rb")

    def read(sz, off):
        f.seek(off); return f.read(sz)

    wstat = {"ok": 0, "size": 0, "bad": 0}
    pair_done = False
    ea, es = find_entry(big_path, ALL_VAG), find_entry(big_path, SMALL_VAG)
    if ea and es:                                       # ALL.VAG + SMALL.VAG: se dividen una sola vez
        progress(0, 1000, tr("a.pieces"))
        sub = _mk(os.path.join(out_dir, _dir_for(ALL_VAG, "vag", opts)))
        try:
            pair_done = _unpack_allvag(read(*ea), read(*es), sub, _fname(ALL_VAG, "vag", opts.use_names), log,
                                       opts.convert_audio)
        except Exception as ex:
            log(_w("c.allsmall_fail", ex))
    state = {"fails": 0}

    def on_result(label, r):
        if r[0] == "err" or r[1]:
            log(_w("c.conv_skip", label, r[1]))
    pipe = None
    if opts.convert_tim or opts.convert_audio:
        pipe = parallel.Pipeline(tasks.t_unpack_conv, on_result)
    try:
        for i, (h, size, off) in enumerate(iter_entries(big_path)):
            if cancel():
                raise Cancelled()
            if pair_done and h in (ALL_VAG, SMALL_VAG):
                continue
            data = read(size, off)
            if h in (ALL_VAG, SMALL_VAG) and not data and platform == "pc":
                continue                       # PC no tiene ALL.VAG/SMALL.VAG (0 bytes): no se crean archivos vacios
            riff = data[:4] == b"RIFF"                      # audio WAV de PC (piezas de ALL.VAG)
            ext = "wav" if riff else _ext_for(h, data)
            sub = _mk(os.path.join(out_dir, "wave" if riff else _dir_for(h, ext, opts)))   # BloodPill: wave/
            fn = _fname(h, ext, opts.use_names)
            progress(i * 1000 // max(n, 1), 1000, tr("a.unpack", fn))
            try:
                if opts.convert_tim and h in SPRITE5 and _unpack_sprite(data, h, sub, fn, log):
                    continue
                if opts.convert_tim and h in CTM_IMG and _unpack_ctm(data, h, sub, fn, log):
                    continue
            except Exception as ex:                    # cae a crudo si algo falla
                log(_w("c.special_fail", "%08X" % h, ex))
            if riff:
                wi = wavefile.inspect_wav(data)
                wstat["ok" if wi["ok"] and not wi["problems"] else "size" if wi["ok"] else "bad"] += 1
                if not wi["ok"]:
                    log(_w("c.wave_warn", "%08X" % h, ", ".join(wi["problems"]) or "?"))
            base = os.path.join(sub, _stem(fn))
            task = _conv_task(data, h, ext, platform, base, os.path.join(sub, fn), opts)
            if task:
                progress(i * 1000 // max(n, 1), 1000, tr("a.convert", fn))
                pipe.submit(task, fn)                  # solo se guarda el archivo convertido (en paralelo)
                continue
            with open(os.path.join(sub, fn), "wb") as o:
                o.write(data)
    except BaseException:
        if pipe:
            pipe.abort()
        raise
    finally:
        f.close()
    if pipe:
        progress(990, 1000, tr("a.finish"))
        pipe.finish()
    progress(1000, 1000, "")
    if sum(wstat.values()):
        log(tr("c.wave_summary", wstat["ok"], wstat["size"], wstat["bad"]))
    log(tr("c.unpack_done", out_dir))


def _conv_task(data, h, ext, platform, base, raw_path, opts):
    """Tarea de conversion TIM->PNG / audio->WAV (se ejecuta en paralelo) o None.
    Solo se convierte lo que se puede reconstruir con las tablas locales;
    CONCEPT.tim / CONCEPT.HTM.TIM tambien se convierten; al empaquetar, Anti-Glitch inyecta los originales."""
    if opts.convert_tim and ext in ("tim", "htm") and data[:4] == b"\x10\0\0\0" \
            and "%08X" % h in dbmeta.TIMDB.get(platform, {}):
        return (data, h, ext, platform, base, "tim", raw_path)
    if opts.convert_audio and ext in ("fag", "vag") and len(data) > 16:
        info = dbmeta.audio_info(platform, h)
        if info and info[0] in ("psfag", "psraw", "vagp", "ima"):
            return (data, h, ext, platform, base, "audio", raw_path)
    return None


def _write_info(folder, info):
    with open(os.path.join(folder, "info.json"), "w") as o:
        json.dump(info, o, indent=1)


def _unpack_sprite(data, h, sub, fn, log):
    sp = sprite5.decode(data)
    if sprite5.encode(sp) != data:
        return False
    folder = _mk(os.path.join(sub, _stem(fn)))
    for i, o in enumerate(sp["objs"]):
        pngtim.sprite_to_png(os.path.join(folder, "%02d.png" % i), o["w"], o["h"], o["px"], sp["palette"])
    _write_info(folder, dict(kind="sprite5", hash="%08X" % h, size_field=sp["size_field"],
                             pos=[[o["x"], o["y"]] for o in sp["objs"]], tail=sp["tail"].hex()))
    log(tr("c.sprite_ok", "%08X" % h, len(sp["objs"]), folder))
    return True


def _unpack_ctm(data, h, sub, fn, log):
    raw = lzss.decompress_ctm(data)
    tims, rest = timmod.parse_tim_bundle(raw)
    if any(t.has_clut and t.clut_h != 1 for t in tims) or lzss.compress_ctm(raw) != data:
        return False
    folder = _mk(os.path.join(sub, _stem(fn)))
    tmeta = []
    for i, t in enumerate(tims):
        pngtim.tim_to_png(t, os.path.join(folder, "%02d.png" % i))
        tmeta.append(dict(img_x=t.img_x, img_y=t.img_y, clut_x=t.clut_x, clut_y=t.clut_y))
    _write_info(folder, dict(kind="ctm", hash="%08X" % h, tims=tmeta, rest=rest.hex()))
    log(tr("c.tiles_ok", "%08X" % h, len(tims), folder))
    return True


def _clean_piece(nm):
    return re.sub(r'[<>:"/\\|?*]', "_", nm) or "vag"


def _unpack_allvag(all_data, small_data, sub, fn, log, to_wav=False):
    pieces = vagsplit.split(all_data)
    if not pieces or b"".join(p[2] for p in pieces) != all_data:
        return False
    start = all_data.find(small_data)
    if start < 0 or start + len(small_data) != len(all_data):
        return False
    folder = _mk(os.path.join(sub, _stem(fn)))
    sdir = None
    used = set()
    for i, (off, nm, blob) in enumerate(pieces):
        clean = _clean_piece(nm)
        ext = "wav" if to_wav else "vag"
        base = "%02d_%s.%s" % (i, clean, ext)
        while base.lower() in used:
            base = "%02d_%s_.%s" % (i, clean, ext)
        used.add(base.lower())
        if to_wav:
            blob = adpcm.wav_bytes(adpcm.ps_decode(blob, 48), adpcm.vag_info(blob)[0])
        if off >= start:
            sdir = sdir or _mk(os.path.join(folder, "small"))
            target = sdir
        else:
            target = folder
        with open(os.path.join(target, base), "wb") as o:
            o.write(blob)
    _write_info(folder, dict(kind="vagpack", all="%08X" % ALL_VAG, small="%08X" % SMALL_VAG))
    log(tr("c.allvag_ok", len(pieces), folder))
    return True


# ------------------------------------------------------------------ items
class Item:
    def __init__(self, size, reader, src=""):
        self.size, self.reader, self.src = size, reader, src

    def read(self):
        return self.reader()


def _file_item(path):
    return Item(os.path.getsize(path), lambda p=path: open(p, "rb").read(), path)


def _mem_item(b, src=""):
    return Item(len(b), lambda b=b: b, src)


# ------------------------------------------------------------------ COLLECT
def _scan_special(folder, items, log, cands, platform=None, opts=None):
    with open(os.path.join(folder, "info.json")) as f:
        info = json.load(f)
    kind = info.get("kind")
    if kind == "sprite5":
        imgs = sorted(x for x in os.listdir(folder) if x.lower().endswith((".png", ".bmp")))
        objs, pal = [], None
        fb = dbmeta.sprite_palette(int(info["hash"], 16))
        for i, b in enumerate(imgs):
            path = os.path.join(folder, b)
            if b.lower().endswith(".png"):
                idx, p = pngtim.png_to_sprite(path, pal or fb or bytes(768))
                hh, ww = idx.shape
                rows, pal_i = idx, p
            else:                                           # BMP heredado (solo lectura)
                bm = timmod.read_bmp(path)
                if bm["bpp"] != 8:
                    raise ValueError(tr("c.bmp8", b))
                ww, hh, rows = bm["width"], bm["height"], bm["rows"].astype(np.uint8)
                pal_i = bytes(np.ascontiguousarray(bm["palette"][:256, :3]).reshape(-1))
            if ww > 255 or hh > 255:
                raise ValueError(tr("c.bmp255", b))
            if pal is None:
                pal = pal_i
            x, y = info["pos"][i] if i < len(info["pos"]) else (0, 0)
            objs.append(dict(w=ww, h=hh, x=x, y=y, px=rows.tobytes()))
        data = sprite5.encode(dict(size_field=info.get("size_field", 0), palette=pal or fb, objs=objs,
                                   tail=bytes.fromhex(info.get("tail", ""))))
        items[int(info["hash"], 16)] = _mem_item(data, folder)
    elif kind == "ctm":
        imgs = sorted(x for x in os.listdir(folder) if x.lower().endswith((".png", ".bmp")))
        out = []
        for i, b in enumerate(imgs):
            m = info["tims"][i]
            tpl = timmod.Tim()
            tpl.bpp, tpl.has_clut = 1, True
            tpl.clut_x, tpl.clut_y, tpl.clut_w, tpl.clut_h = m["clut_x"], m["clut_y"], 256, 1
            tpl.clut = np.zeros((1, 256), np.uint16)
            tpl.img_x, tpl.img_y = m["img_x"], m["img_y"]
            path = os.path.join(folder, b)
            if b.lower().endswith(".png"):
                t = pngtim.png_to_tim(path, tpl, platform or "ps1", int(info["hash"], 16), i,
                                      bool(getattr(opts, "origmask", False)))
            else:
                t = timmod.bmp_to_tim(path, tpl)
            out.append(timmod.build_tim(t))
        raw = b"".join(out) + bytes.fromhex(info["rest"])
        items[int(info["hash"], 16)] = _mem_item(lzss.compress_ctm(raw), folder)
    elif kind == "vagpack":
        for root, _d, files in os.walk(folder):
            for x in files:
                e = x.rsplit(".", 1)[-1].lower()
                if e in ("vag", "wav"):
                    i = pcs.index_by_file(x)
                    p = os.path.join(root, x)
                    with open(p, "rb") as fh:
                        head = fh.read(12)
                    real = "wav" if wavefile.looks_like_wav(head) else "vag" if head[:4] == b"VAGp" else None
                    if i is None:
                        log(_w("c.skip_ext", p))
                    elif real is None:
                        log(_w("c.wave_invalid", x, head[:4]))         # ni WAV ni VAG: se usa la pieza original
                    else:
                        _add_cand(cands, i, real, p)
    else:
        log(_w("c.info_unknown", folder))


def _add_cand(cands, idx, kind, payload):
    """Candidato para una pieza de ALL.VAG; gana el archivo mas reciente."""
    mt = os.path.getmtime(payload) if isinstance(payload, str) else 0
    if idx not in cands or mt >= cands[idx][0]:
        cands[idx] = (mt, kind, payload)


def _cand_bytes(payload):
    if isinstance(payload, str):
        with open(payload, "rb") as f:
            return f.read()
    return payload


def _assemble_pieces(items, cands, platform, log, base=None, fallback=True):
    """Construye ALL.VAG/SMALL.VAG (PS1, obligatorios) o las 44 entradas WAV
    (PC) a partir de las piezas encontradas. Cada pieza PS1 conserva su
    tamano original; las que falten se toman del ALL.VAG original."""
    allitem = items.get(ALL_VAG)
    raw_all = allitem is not None and allitem.size > 0
    if not cands and not raw_all and base is None and not fallback:
        return
    if not cands and raw_all and platform == "ps1":
        return                                          # all.vag crudo del usuario: tal cual
    base_pieces = {}
    src_all = None
    if raw_all:
        src_all = allitem.read()
    elif base is not None and ALL_VAG in base and base[ALL_VAG].size:
        src_all = base[ALL_VAG].read()
    if src_all:
        for i, (_off, _nm, blob) in enumerate(vagsplit.split(src_all) or []):
            if i < len(dbmeta.PIECES):
                base_pieces[i] = blob
    n = len(dbmeta.PIECES)
    if platform == "ps1":
        if base is not None and not cands:
            return
        blobs = []
        for i in range(n):
            c = cands.get(i)
            blob = None
            if c:
                try:
                    data = _cand_bytes(c[2])
                    blob = pcs.fit_vag(i, data) if c[1] == "vag" else pcs.wave_to_piece(i, data)
                except Exception as ex:
                    log(_w("c.piece_fail", dbmeta.PIECES[i]["name"], ex))
            if blob is not None:
                blobs.append(blob)
            else:
                if base is None or i not in base_pieces:
                    log(_w("c.piece_missing", dbmeta.PIECES[i]["name"]))
                blobs.append(base_pieces.get(i) or pcs.original_blob(i))
        items[ALL_VAG] = _mem_item(b"".join(blobs), "ALL.VAG")
        items[SMALL_VAG] = _mem_item(b"".join(b for i, b in enumerate(blobs) if dbmeta.PIECES[i]["small"]), "SMALL.VAG")
    else:
        if not cands and not raw_all:
            return                                     # PC: ALL/SMALL no existen; sin WAV de piezas no se crea nada
        done = 0
        for i in range(n):
            h = int(dbmeta.PIECES[i]["pc_hash"], 16)
            c = cands.get(i)
            wav = None
            if c:
                try:
                    data = _cand_bytes(c[2])
                    wav = pcs.piece_to_wave(i, data) if c[1] == "vag" else pcs.normalize_wave(i, data)
                except Exception as ex:
                    log(_w("c.piece_fail", dbmeta.PIECES[i]["name"], ex))
            if wav is not None:
                pass
            elif i in base_pieces:
                wav = pcs.piece_to_wave(i, base_pieces[i])
            elif fallback and base is None and h not in items:
                wav = pcs.piece_to_wave(i, pcs.original_blob(i))
            else:
                continue
            items[h] = _mem_item(wav, "wave")
            done += 1
        if done or raw_all:
            items[ALL_VAG] = _mem_item(b"", "ALL.VAG")
            items[SMALL_VAG] = _mem_item(b"", "SMALL.VAG")


def _apply_antiglitch(items, platform, opts, log, order=None):
    """CONCEPT.tim (PS1 y PC) y CONCEPT.HTM.TIM (solo PC) se mantienen sin modificar."""
    if not getattr(opts, "antiglitch", False):
        return
    for h in dbmeta.ANTIGLITCH:
        if h in items:                                  # solo se sustituye: no se anade a contenedores que no lo tienen
            items[h] = _mem_item(dbmeta.antiglitch_bytes(h), "antiglitch")
            log(tr("c.antiglitch", NAMES.get(h, "%08X" % h)))


def _resolve(fn, ext):
    """Nombre de archivo -> hash. Primero por nombre equivalente (hay nombres
    del juego con forma de hash, p. ej. eff00000.sdr) y luego por hashname."""
    stem = _stem(fn)
    if ext in ("bmp", "png"):
        cands = [stem.lower() + ".tim"]
    elif ext == "wav":
        cands = [stem.lower() + ".fag", stem.lower() + ".vag"]
    else:
        cands = [fn.lower()]
    for c in cands:
        if c in REV:
            return REV[c]
    if is_hex_hash(stem):
        return int(stem, 16)
    return None


def collect(src_dir, platform, opts, log=_noop, ask=lambda path, h: False, cancel=lambda: False, base=None,
            progress=_noop):
    items = {}
    jobs, fallbacks = [], {}
    cands = {}
    groups = {}
    convs_found = []
    special = set()
    for root, dirs, files in os.walk(src_dir):
        if "info.json" in files:
            try:
                _scan_special(root, items, log, cands, platform, opts)
                special |= set(items)
            except Exception as ex:
                log(_e("c.special_err", root, ex))
            dirs[:] = []
            continue
        for x in files:
            if x.startswith((".", "_")):
                continue
            ext = x.rsplit(".", 1)[-1].lower() if "." in x else ""
            if ext not in RAW_EXT and ext not in ("bmp", "wav", "png"):
                log(_w("c.skip_ext", os.path.join(root, x)))
                continue
            if ext in RAW_EXT:
                groups[(root, x.lower())] = [(x, ext)]
            else:
                convs_found.append((root, x, ext))
    # asociar BMP/WAV a su original (mismo nombre base); BMP numerados stem_N.bmp
    # los BMP/PNG sin numerar primero, para que stem_1.png, stem_2.png ... se unan a stem.png
    convs_found.sort(key=lambda t: bool(re.match(r"^.*_\d+$", _stem(t[1]))))
    index = {}                                       # (carpeta, nombre base) -> clave de grupo: acelera la asociacion
    for key, lst in groups.items():
        index.setdefault((key[0], _stem(lst[0][0]).lower()), []).append((key, lst[0][1]))
    for root, x, ext in convs_found:
        stem = _stem(x).lower()
        want = ("tim", "bmp", "png") if ext in ("bmp", "png") else ("fag", "vag", "wav")
        m = re.match(r"^(.*)_(\d+)$", stem) if ext in ("bmp", "png") else None
        target = None
        for st in ([stem] + ([m.group(1)] if m else [])):
            for key, e2 in index.get((root, st), ()):
                if e2 in want:
                    target = key
                    break
            if target:
                break
        if target is None:
            target = (root, x.lower())
            groups.setdefault(target, [])
            index.setdefault((root, stem), []).append((target, ext))
        groups[target].append((x, ext))
    for (root, _key), lst in groups.items():
        if cancel():
            raise Cancelled()
        raws = [(x, e) for x, e in lst if e in RAW_EXT]
        convs = [(x, e) for x, e in lst if e in ("bmp", "wav", "png")]
        main = raws[0][0] if raws else sorted(convs)[0][0]
        mext = raws[0][1] if raws else sorted(convs)[0][1]
        h = _resolve(main, mext)
        if h is None:
            gen = bo_hash(main if raws else main)
            if ask(os.path.join(root, main), gen):
                h = gen
            else:
                log(_w("c.no_match", os.path.join(root, main)))
                continue
        if h in special:
            log(_w("c.special_dup", "%08X" % h, main))
            continue
        if h in dbmeta.PIECE_BY_HASH and mext == "wav":
            # WAV de wave\\ = pieza de ALL.VAG (PS1) / entrada WAV (PC) -- solo si de verdad es un WAV
            f0 = sorted(convs)[0][0] if not raws else raws[0][0]
            wp = os.path.join(root, f0)
            with open(wp, "rb") as fh:
                head = fh.read(12)
            if wavefile.looks_like_wav(head):
                _add_cand(cands, dbmeta.PIECE_BY_HASH[h], "wav", wp)
            else:                                           # .wav que no es RIFF: archivo normal, sin exigir WAV
                log(_w("c.wave_invalid", f0, head[:4]))
                items[h] = _file_item(wp)
            continue
        rawp = os.path.join(root, raws[0][0]) if raws else None
        use_conv = None
        if convs:
            cp = max((os.path.join(root, x) for x, _e in convs), key=os.path.getmtime)
            if rawp is None or os.path.getmtime(cp) > os.path.getmtime(rawp) + 1:
                use_conv = convs
        if use_conv:
            jobs.append((h, (root, use_conv, rawp, h, platform, mext if raws else None, bool(getattr(opts, "origmask", False)))))
            fallbacks[h] = (rawp, main)
        else:
            if h in items and h not in TRASH:
                log(_w("c.dup", "%08X" % h, rawp))
            items[h] = _file_item(rawp)
    if jobs:                                              # TIM/PNG y WAV: varios nucleos a la vez
        res = parallel.run(tasks.t_convert_item, [a for _h, a in jobs],
                           lambda k, m, lab="": progress(k, m, lab), cancel,
                           labels=[tr("a.convert", NAMES.get(h) or "%08X" % h) for h, _a in jobs])
        for (h, _a), r in zip(jobs, res):
            rawp, main = fallbacks[h]
            if r[0] == "ok":
                items[h] = _mem_item(r[1], "convertido")
            else:
                log(_e("c.conv_err", main, r[1]))
                if rawp:
                    items[h] = _file_item(rawp)
    _assemble_pieces(items, cands, platform, log, base=base, fallback=(base is None))
    return items


# ------------------------------------------------------------------ WRITE
def _align(n, a=BLOCK):
    return (n + a - 1) // a * a


def has_terminator(ents):
    """Detecta el terminador PC en archivos tradicionales y firmados por ToolsOmen."""
    n = len(ents)
    first = min(e[2] for e in ents)
    return first in (4 + 12 * (n + 1), 4 + 12 * (n + 1) + len(INTERNAL_SIGNATURE))


def write_big(out_path, platform, items, order, opts, progress=_noop, log=_noop, tail=None, cancel=lambda: False,
              action="a.pack", terminator=True):
    normal = [h for h in order if h in items and not (opts.delete_trash and h in TRASH)]
    extras = [h for h in items if h not in set(order)]
    normal += [h for h in extras if not (opts.delete_trash and h in TRASH)]
    missing = [h for h in order if h not in items and not (opts.delete_trash and h in TRASH)]
    if missing:
        log(_w("c.missing", len(missing), "%08X" % missing[0]))
    trash = [h for h in order if h in TRASH] if opts.delete_trash else []
    n = len(normal) + len(trash)
    # PC: la firma queda tras el header/terminador, como en la versión anterior.
    # PS1: primero se completa el header hasta un límite de 2048 bytes;
    # después se reserva un sector exclusivo para la firma y luego comienzan los datos.
    header_end = 4 + 12 * n
    if platform == "pc" and terminator:
        header_end += 12
    pc_header_signature_end = header_end + len(INTERNAL_SIGNATURE)
    hdr_len = _align(header_end) if platform == "ps1" else pc_header_signature_end
    data_start = hdr_len + _align(len(PS1_SIGNATURE)) if platform == "ps1" else hdr_len
    ents, pos = [], data_start
    for h in normal:
        sz = items[h].size
        ents.append((h, sz, pos))
        pos = _align(pos + sz) if platform == "ps1" else pos + sz
    sil = None
    if trash:
        sil = adpcm.silence_vag()
        sil_off = pos
        pos = _align(pos + len(sil)) if platform == "ps1" else pos + len(sil)
        ents += [(h, len(sil), sil_off) for h in trash]
        log(tr("c.trash_on", len(trash)))
    progress(0, max(len(normal), 1), tr("a.header", n))
    with open(out_path, "wb") as o:
        o.write(struct.pack("<I", n))
        for h, sz, off in ents:
            o.write(struct.pack("<III", h, sz, off))
        # Completar header/terminador hasta el límite de sector. En PS1,
        # colocar inmediatamente después un bloque exclusivo para la firma.
        o.write(b"\0" * (header_end - o.tell()))
        if platform == "pc":
            o.write(INTERNAL_SIGNATURE)
        o.write(b"\0" * (hdr_len - o.tell()))
        if platform == "ps1":
            # La firma descriptiva de PS1 ocupa un bloque sectorial propio.
            signature_size = _align(len(PS1_SIGNATURE))
            o.write(PS1_SIGNATURE)
            o.write(b"\0" * (signature_size - len(PS1_SIGNATURE)))
        total = len(normal)
        for i, h in enumerate(normal):
            if cancel():
                raise Cancelled()
            progress(i, total, tr(action, NAMES.get(h) or "%08X" % h))
            b = items[h].read()
            if len(b) != items[h].size:
                raise IOError(tr("c.size_changed", "%08X" % h))
            o.write(b)
            if platform == "ps1":
                o.write(b"\0" * (_align(len(b)) - len(b)))
        if sil is not None:
            o.write(sil)
            if platform == "ps1":
                o.write(b"\0" * (_align(len(sil)) - len(sil)))
        if platform == "pc":
            pc_tail = PC_TAIL if tail is None else tail
            # Compatibilidad con archivos que ya llevaban la firma al final.
            if pc_tail.endswith(INTERNAL_SIGNATURE):
                pc_tail = pc_tail[:-len(INTERNAL_SIGNATURE)]
            o.write(pc_tail)
    progress(1, 1, "listo")
    log(tr("c.written", out_path, "PS1" if platform == "ps1" else "PC", n))


def pack(src_dir, out_path, opts, progress=_noop, log=_noop, ask=lambda p, h: False, cancel=lambda: False):
    items = collect(src_dir, opts.platform, opts, log, ask, cancel, progress=progress)
    _apply_antiglitch(items, opts.platform, opts, log, order=set(ORDER[opts.platform]))
    write_big(out_path, opts.platform, items, ORDER[opts.platform], opts, progress, log, cancel=cancel)


def patch(base_path, src_dir, out_path, opts, progress=_noop, log=_noop, ask=lambda p, h: False, cancel=lambda: False):
    """Parchea un .BIG: los archivos de la carpeta reemplazan a los del base;
    el resto se copia tal cual. Conserva orden, version y cola del base."""
    platform, ents = read_header(base_path)
    log(tr("c.patch_base", "PS1" if platform == "ps1" else "PC"))
    items = {}
    for h, sz, off in ents:
        items[h] = Item(sz, lambda p=base_path, o=off, s=sz: _slice(p, o, s), base_path)
    mine = collect(src_dir, platform, opts, log, ask, cancel, base=items, progress=progress)
    replaced = 0
    for h, it in mine.items():
        if h in items:
            replaced += 1
        items[h] = it
    log(tr("c.patch_stats", replaced, len(mine) - replaced))
    _apply_antiglitch(items, platform, opts, log)
    tail = None
    if platform == "pc":
        end = max(o + s for _h, s, o in ents)
        with open(base_path, "rb") as f:
            f.seek(end); tail = f.read()
    order = [h for h, _s, _o in ents]
    write_big(out_path, platform, items, order, opts, progress, log, tail=tail, cancel=cancel, action="a.patch",
              terminator=has_terminator(ents))


def _slice(p, off, size):
    with open(p, "rb") as f:
        f.seek(off)
        return f.read(size)

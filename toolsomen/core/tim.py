"""PlayStation TIM <-> BMP (respeta CLUT y transparencia).

Un archivo de Blood Omen puede contener varios TIM consecutivos (capas); se
tratan como una lista. Todos los datos que no son pixeles se conservan para
que TIM -> BMP -> TIM sea exacto byte a byte.

Transparencia PSX: palabra de color 0x0000 = transparente. Bit 15 (STP) en un
color distinto de 0 = semitransparente. En el BMP se guarda en el canal
reservado (alpha) de cada entrada de paleta / pixel:
    0x0000 -> alpha 0,  STP=1 -> alpha 127,  resto -> alpha 255
"""
import struct
import numpy as np
from ..i18n import tr

BPP_4, BPP_8, BPP_16, BPP_24 = 0, 1, 2, 3


class TimError(Exception):
    pass


class Tim:
    def __init__(self):
        self.bpp = BPP_8          # 0,1,2,3
        self.has_clut = False
        self.clut_x = self.clut_y = 0
        self.clut_w = self.clut_h = 0
        self.clut = None          # np.uint16 (clut_h, clut_w)
        self.img_x = self.img_y = 0
        self.img_wwords = self.img_h = 0   # ancho en palabras de 16 bit
        self.data = b""           # datos de imagen crudos
        self.length = 0           # bytes que ocupa en el archivo origen
        self.clut_decl = None     # tamano declarado del bloque CLUT si no coincide con el real
        self.clut_hdr_wh = None   # (ancho, alto) escritos en el header del CLUT si no coinciden (p. ej. 0, 0)
        self.img_decl = None      # idem para el bloque de imagen (p. ej. 6F14784C)

    @property
    def width(self):
        w = self.img_wwords
        return {BPP_4: w * 4, BPP_8: w * 2, BPP_16: w, BPP_24: (w * 2) // 3}[self.bpp]

    @property
    def height(self):
        return self.img_h


def parse_tim(buf, pos=0):
    if len(buf) - pos < 12:
        raise TimError("TIM truncado")
    tag, flags = struct.unpack_from("<II", buf, pos)
    if tag != 0x10:
        raise TimError("firma TIM invalida")
    bpp = flags & 3
    if flags & ~0xB:
        raise TimError("flags TIM no soportados")
    t = Tim()
    t.bpp = bpp
    p = pos + 8
    if flags & 8:
        size, x, y, w, h = struct.unpack_from("<IHHHH", buf, p)
        hdr_wh = None
        if w * h == 0 and size >= 14 and (size - 12) % 2 == 0 and p + size <= len(buf):
            # CLUT con ancho/alto 0 en el header (lo escriben algunas herramientas): vale el tamano
            # declarado del bloque, como hace BloodPill; ancho y alto se deducen de el
            nwords = (size - 12) // 2
            hdr_wh = (w, h)
            w = min(nwords, 16 if bpp == BPP_4 else 256)
            h = max(1, nwords // w)
            if w * h != nwords:
                w, h = nwords, 1
        need = 12 + w * h * 2
        if w * h == 0 or size > need or p + need > len(buf):
            raise TimError("bloque CLUT invalido")
        t.has_clut = True
        t.clut_decl = size if size != need else None
        t.clut_hdr_wh = hdr_wh
        t.clut_x, t.clut_y, t.clut_w, t.clut_h = x, y, w, h
        t.clut = np.frombuffer(buf, "<u2", w * h, p + 12).reshape(h, w).copy()
        p += need
    elif bpp in (BPP_4, BPP_8):
        raise TimError("TIM indexado sin CLUT")
    size, x, y, w, h = struct.unpack_from("<IHHHH", buf, p)
    need = 12 + w * h * 2
    # el tamano declarado puede ser menor que el real (hay TIM asi en el juego);
    # se usa el calculado por las dimensiones y se conserva el declarado
    if w * h == 0 or size > need or p + need > len(buf):
        raise TimError("bloque de imagen invalido")
    t.img_decl = size if size != need else None
    t.img_x, t.img_y, t.img_wwords, t.img_h = x, y, w, h
    t.data = bytes(buf[p + 12:p + need])
    p += need
    t.length = p - pos
    return t


def parse_tim_bundle(buf):
    """Devuelve lista de TIM consecutivos (y bytes sobrantes)."""
    tims, pos = [], 0
    while len(buf) - pos >= 12 and struct.unpack_from("<I", buf, pos)[0] == 0x10:
        try:
            t = parse_tim(buf, pos)
        except TimError:
            break
        tims.append(t)
        pos += t.length
    if not tims:
        raise TimError("no es un TIM")
    return tims, bytes(buf[pos:])


def build_tim(t):
    flags = t.bpp | (8 if t.has_clut else 0)
    out = [struct.pack("<II", 0x10, flags)]
    if t.has_clut:
        out.append(struct.pack("<IHHHH", t.clut_decl if t.clut_decl is not None else 12 + t.clut_w * t.clut_h * 2,
                               t.clut_x, t.clut_y, *(t.clut_hdr_wh if t.clut_hdr_wh else (t.clut_w, t.clut_h))))
        out.append(t.clut.astype("<u2").tobytes())
    out.append(struct.pack("<IHHHH", t.img_decl if t.img_decl is not None else 12 + len(t.data),
                           t.img_x, t.img_y, t.img_wwords, t.img_h))
    out.append(t.data)
    return b"".join(out)


# ---------------------------------------------------------------- colores
def word_to_rgba(words):
    w = words.astype(np.uint16)
    r = (w & 31).astype(np.uint8)
    g = ((w >> 5) & 31).astype(np.uint8)
    b = ((w >> 10) & 31).astype(np.uint8)
    stp = (w >> 15) & 1
    a = np.where(w == 0, 0, np.where(stp == 1, 127, 255)).astype(np.uint8)
    return np.stack([(r << 3) | (r >> 2), (g << 3) | (g >> 2), (b << 3) | (b >> 2), a], -1)


def rgba_to_word(rgba):
    r = rgba[..., 0].astype(np.uint16) >> 3
    g = rgba[..., 1].astype(np.uint16) >> 3
    b = rgba[..., 2].astype(np.uint16) >> 3
    a = rgba[..., 3]
    w = r | (g << 5) | (b << 10)
    w = np.where(a < 255, w | 0x8000, w)
    w = np.where(a == 0, 0, w)
    return w.astype(np.uint16)


# ---------------------------------------------------------------- indices
def tim_indices(t):
    """(alto, ancho) uint8 de indices para 4/8 bit."""
    raw = np.frombuffer(t.data, np.uint8)
    h = t.height
    if t.bpp == BPP_8:
        return raw[:h * t.width].reshape(h, t.width).copy()
    lo = raw & 15
    hi = raw >> 4
    px = np.stack([lo, hi], -1).reshape(-1)
    return px[:h * t.width].reshape(h, t.width).copy()


def indices_to_data(idx, bpp):
    h, w = idx.shape
    if bpp == BPP_8:
        return idx.astype(np.uint8).tobytes()
    flat = idx.astype(np.uint8).reshape(-1)
    if flat.size % 2:
        flat = np.append(flat, 0)
    return ((flat[1::2] << 4) | (flat[0::2] & 15)).astype(np.uint8).tobytes()


# ---------------------------------------------------------------- BMP
def write_bmp(path, width, height, bpp, rows, palette=None):
    """rows: ndarray (h,w) de indices (bpp 4/8) o (h,w,4) BGRA/(h,w,3) BGR.
    palette: ndarray (n,4) en orden RGBA."""
    if bpp in (4, 8):
        rowbytes = ((width * bpp + 31) // 32) * 4
        pal = np.zeros((1 << bpp, 4), np.uint8)
        if palette is not None:
            n = min(len(palette), 1 << bpp)
            pal[:n, 0] = palette[:n, 2]; pal[:n, 1] = palette[:n, 1]
            pal[:n, 2] = palette[:n, 0]; pal[:n, 3] = palette[:n, 3]
        body = bytearray()
        for y in range(height - 1, -1, -1):
            r = rows[y].astype(np.uint8)
            if bpp == 4:
                if r.size % 2:
                    r = np.append(r, 0)
                r = (r[0::2] << 4) | (r[1::2] & 15)
            line = r.tobytes()
            body += line + b"\0" * (rowbytes - len(line))
        off = 14 + 40 + pal.size
        hdr = struct.pack("<2sIHHI", b"BM", off + len(body), 0, 0, off)
        info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, bpp, 0,
                           len(body), 2835, 2835, 1 << bpp, 0)
        data = hdr + info + pal.tobytes() + bytes(body)
    else:
        ch = 4 if bpp == 32 else 3
        rowbytes = ((width * bpp + 31) // 32) * 4
        body = bytearray()
        for y in range(height - 1, -1, -1):
            line = rows[y, :, :ch].tobytes()
            body += line + b"\0" * (rowbytes - len(line))
        hdr = struct.pack("<2sIHHI", b"BM", 54 + len(body), 0, 0, 54)
        info = struct.pack("<IiiHHIIiiII", 40, width, height, 1, bpp, 0,
                           len(body), 2835, 2835, 0, 0)
        data = hdr + info + bytes(body)
    with open(path, "wb") as f:
        f.write(data)


def read_bmp(path):
    """Devuelve dict(width,height,bpp,rows,palette(RGBA)|None)."""
    with open(path, "rb") as f:
        d = f.read()
    if d[:2] != b"BM":
        raise TimError(tr("t.not_bmp", path))
    off = struct.unpack_from("<I", d, 10)[0]
    hs, w, h, planes, bpp, comp, _, _, _, ncol, _ = struct.unpack_from("<IiiHHIIiiII", d, 14)
    if comp not in (0, 3) or hs < 40:
        raise TimError(tr("t.bmp_unsup", path))
    top_down = h < 0
    h = abs(h)
    pal = None
    if bpp <= 8:
        n = ncol or (1 << bpp)
        raw = np.frombuffer(d, np.uint8, n * 4, 14 + hs).reshape(n, 4)
        pal = np.stack([raw[:, 2], raw[:, 1], raw[:, 0], raw[:, 3]], -1).copy()
    rowbytes = ((w * bpp + 31) // 32) * 4
    rows = []
    for i in range(h):
        y = i if top_down else h - 1 - i
        line = np.frombuffer(d, np.uint8, rowbytes, off + i * rowbytes)
        if bpp == 8:
            r = line[:w]
        elif bpp == 4:
            r = np.stack([line >> 4, line & 15], -1).reshape(-1)[:w]
        elif bpp in (24, 32):
            c = bpp // 8
            r = line[:w * c].reshape(w, c)
        else:
            raise TimError(tr("t.bmp_bpp", bpp))
        rows.append((y, r))
    rows.sort(key=lambda x: x[0])
    arr = np.stack([r for _, r in rows])
    return dict(width=w, height=h, bpp=bpp, rows=arr, palette=pal)


# ---------------------------------------------------------------- TIM <-> BMP
def tim_to_bmp(t, path):
    if t.bpp in (BPP_4, BPP_8):
        idx = tim_indices(t)
        pal = word_to_rgba(t.clut[0])
        write_bmp(path, t.width, t.height, 4 if t.bpp == BPP_4 else 8, idx, pal)
    elif t.bpp == BPP_16:
        words = np.frombuffer(t.data, "<u2")[:t.width * t.height].reshape(t.height, t.width)
        rgba = word_to_rgba(words)
        bgra = rgba[..., [2, 1, 0, 3]]
        write_bmp(path, t.width, t.height, 32, bgra)
    else:
        raw = np.frombuffer(t.data, np.uint8)
        rowb = t.img_wwords * 2
        rows = raw[:rowb * t.height].reshape(t.height, rowb)[:, :t.width * 3].reshape(t.height, t.width, 3)
        write_bmp(path, t.width, t.height, 24, rows[..., ::-1])   # TIM guarda RGB, BMP guarda BGR
    return t


def bmp_to_tim(path, template):
    """Crea un TIM con los mismos parametros (bpp, posiciones VRAM, CLUT
    extra) que `template`, pero con la imagen del BMP."""
    bmp = read_bmp(path)
    t = Tim()
    t.bpp, t.has_clut = template.bpp, template.has_clut
    t.clut_x, t.clut_y = template.clut_x, template.clut_y
    t.img_x, t.img_y = template.img_x, template.img_y
    w, h = bmp["width"], bmp["height"]
    if template.bpp in (BPP_4, BPP_8):
        if bmp["bpp"] not in (4, 8):
            raise TimError(tr("t.not_indexed", path))
        idx = bmp["rows"]
        maxcolors = 16 if template.bpp == BPP_4 else 256
        if idx.max() >= maxcolors:
            raise TimError(tr("t.bad_index", path, maxcolors))
        pal = bmp["palette"][:maxcolors]
        row0 = rgba_to_word(pal)
        clut = template.clut.copy()
        clut = np.zeros((template.clut_h, maxcolors), np.uint16) if clut.shape[1] != maxcolors else clut
        clut[0, :len(row0)] = row0
        t.clut, t.clut_h, t.clut_w = clut, clut.shape[0], clut.shape[1]
        t.data = indices_to_data(idx, template.bpp)
        t.img_wwords = (w + 3) // 4 if template.bpp == BPP_4 else (w + 1) // 2
    elif template.bpp == BPP_16:
        if bmp["bpp"] == 32:
            rgba = bmp["rows"][..., [2, 1, 0, 3]]
        elif bmp["bpp"] == 24:
            bgr = bmp["rows"]
            rgba = np.concatenate([bgr[..., [2, 1, 0]], np.full((h, w, 1), 255, np.uint8)], -1)
        else:
            pal = bmp["palette"]
            rgba = pal[bmp["rows"]]
        t.data = rgba_to_word(rgba).astype("<u2").tobytes()
        t.img_wwords = w
    else:
        rows = bmp["rows"][..., :3][..., ::-1] if bmp["bpp"] in (24, 32) else bmp["palette"][bmp["rows"]][..., :3]
        flat = np.ascontiguousarray(rows).reshape(h, w * 3)
        pad = (-flat.shape[1]) % 2
        if pad:
            flat = np.concatenate([flat, np.zeros((h, pad), np.uint8)], 1)
        t.data = flat.tobytes()
        t.img_wwords = flat.shape[1] // 2
    t.img_h = h
    # conserva los tamanos declarados atipicos si las dimensiones no cambian
    if template.img_decl is not None and (t.img_wwords, t.img_h) == (template.img_wwords, template.img_h):
        t.img_decl = template.img_decl
    if template.clut_decl is not None and t.has_clut and (t.clut_w, t.clut_h) == (template.clut_w, template.clut_h):
        t.clut_decl = template.clut_decl
    return t


# ---------------------------------------------------------------- plantillas (base de datos local)
def tim_row(t):
    return [t.bpp, int(t.has_clut), t.clut_x, t.clut_y, t.clut_w, t.clut_h, t.img_x, t.img_y,
            t.img_wwords, t.img_h, -1 if t.clut_decl is None else t.clut_decl,
            -1 if t.img_decl is None else t.img_decl]


def tim_from_row(r):
    t = Tim()
    (t.bpp, hc, t.clut_x, t.clut_y, t.clut_w, t.clut_h, t.img_x, t.img_y, t.img_wwords, t.img_h, cd, idl) = r
    t.has_clut = bool(hc)
    if t.has_clut:
        t.clut = np.zeros((t.clut_h, t.clut_w), np.uint16)
    t.clut_decl = None if cd < 0 else cd
    t.img_decl = None if idl < 0 else idl
    return t

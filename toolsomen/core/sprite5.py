"""Sprites tipo 5 (p. ej. mapglow.sdt): n imagenes de 8 bit con paleta
compartida. Cada objeto se guarda comprimido (RLE de los indices 0 y 255) o,
si la compresion no ayuda, SIN comprimir (longitud del segmento == ancho*alto,
como el ultimo objeto de mapglow). Se reconstruyen byte a byte."""
import struct


class SpriteError(Exception):
    pass


def _rle_dec(seg, n):
    out = bytearray()
    pos = 0
    while len(out) < n:
        if pos >= len(seg):
            raise SpriteError("RLE truncado")
        p = seg[pos]; pos += 1
        if p == 0 or p == 255:
            if pos >= len(seg):
                raise SpriteError("RLE truncado")
            out += bytes([p]) * seg[pos]; pos += 1
        else:
            out.append(p)
    if len(out) != n or pos != len(seg):
        raise SpriteError("RLE desalineado")
    return bytes(out)


def _rle_enc(px):
    out = bytearray(); i = 0; n = len(px)
    while i < n:
        p = px[i]
        if p in (0, 255):
            j = i
            while j < n and px[j] == p and j - i < 255:
                j += 1
            out += bytes([p, j - i]); i = j
        else:
            out.append(p); i += 1
    return bytes(out)


def decode(d):
    if len(d) < 776:
        raise SpriteError("demasiado corto")
    n, size = struct.unpack_from("<II", d, 0)
    if not 0 < n < 256 or 776 + 8 * n > len(d):
        raise SpriteError("numero de objetos invalido")
    base = 776 + 8 * n
    end = base + size
    if size == 0 or end > len(d):
        end = len(d)
    hdr = []
    for i in range(n):
        off = struct.unpack_from("<I", d, 776 + 8 * i)[0]
        w, h, x, y = d[776 + 8 * i + 4:776 + 8 * i + 8]
        if w * h == 0:
            raise SpriteError("objeto vacio")
        hdr.append((off, w, h, x, y))
    objs = []
    for i, (off, w, h, x, y) in enumerate(hdr):
        a = base + off
        b = base + hdr[i + 1][0] if i + 1 < n else end
        if a > b or b > len(d):
            raise SpriteError("offsets invalidos")
        seg = bytes(d[a:b])
        raw = len(seg) == w * h
        px = seg if raw else _rle_dec(seg, w * h)
        objs.append(dict(w=w, h=h, x=x, y=y, px=px, raw=raw))
    return dict(size_field=size, palette=bytes(d[8:776]), objs=objs, tail=bytes(d[end:]))


def encode(sp):
    n = len(sp["objs"])
    streams = []
    for o in sp["objs"]:
        rle = _rle_enc(o["px"])
        streams.append(rle if len(rle) < len(o["px"]) else bytes(o["px"]))
    size = sum(len(s) for s in streams)
    out = bytearray(struct.pack("<II", n, size))
    out += sp["palette"]
    off = 0
    for o, s in zip(sp["objs"], streams):
        out += struct.pack("<I", off) + bytes([o["w"], o["h"], o["x"], o["y"]])
        off += len(s)
    for s in streams:
        out += s
    out += sp.get("tail", b"")
    return bytes(out)

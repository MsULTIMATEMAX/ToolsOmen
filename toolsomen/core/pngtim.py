"""TIM <-> PNG sin compresion (RGBA / indexado con tRNS).

Exportar:  0x0000 -> Alpha 0;  resto -> Alpha 255.
           TIM con CLUT -> PNG indexado (indices exactos) con tRNS; 16/24 bit -> RGBA.
Importar:  Alpha 0 (o < 128) -> 0x0000.  Negro puro opaco (a 5 bits) -> 0x8000
           (Negro STP) para que no se vuelva transparente.  El bit STP de los demas
           pixeles y la paleta original salen de las tablas locales (maskdb), de modo
           que un PNG sin editar vuelve a ser el mismo TIM.  Con `origmask` la zona
           transparente original se aplica ademas sobre la textura nueva."""
import base64, zlib
import numpy as np
from PIL import Image
from . import tim as T, meta
from ..i18n import tr

ALPHA_CUT = 128


def _plane(layer):
    """Plano de clases (0 transparente, 1 opaco, 2 opaco STP) de una capa, o None."""
    if not layer:
        return None
    kind, w, h, payload = layer[:4]
    if kind == "u":
        return np.full((h, w), payload, np.uint8)
    if kind == "m":
        return np.frombuffer(zlib.decompress(base64.b64decode(payload)), np.uint8).reshape(h, w)
    if kind == "c" and len(layer) > 4:
        return np.frombuffer(zlib.decompress(base64.b64decode(layer[4])), np.uint8).reshape(h, w)
    return None


def _layer(platform, h, i):
    ls = meta.mask_layers(platform, h) if h is not None else None
    return ls[i] if ls and i < len(ls) else None


# ------------------------------------------------------------------ TIM -> PNG
def tim_to_image(t, h=None):
    """Capa TIM -> imagen PIL: indexada 'P' (con info['transparency']) si tiene CLUT, RGBA (16 bit) o
    RGB (24 bit, sin alfa). Los archivos de la lista de solidos salen siempre opacos."""
    solid = h is not None and meta.is_solid(h)           # archivos de la lista de solidos: siempre opacos
    if t.bpp in (T.BPP_4, T.BPP_8):
        idx = T.tim_indices(t)
        pal = T.word_to_rgba(t.clut[0])
        n = 16 if t.bpp == T.BPP_4 else 256
        pal = pal[:n]
        im = Image.fromarray(idx.astype(np.uint8), "P")
        flat = np.zeros((256, 3), np.uint8)
        flat[:len(pal)] = pal[:, :3]
        im.putpalette(flat.reshape(-1).tolist())
        im.info["transparency"] = bytes(int(a) for a in (np.full(len(pal), 255) if solid else np.where(pal[:, 3] == 0, 0, 255)))
        return im
    if t.bpp == T.BPP_16:
        words = np.frombuffer(t.data, "<u2")[:t.width * t.height].reshape(t.height, t.width)
        rgba = T.word_to_rgba(words)
        rgba[..., 3] = 255 if solid else np.where(words == 0, 0, 255)
        rgba[words == 0, :3] = 0
        return Image.fromarray(np.ascontiguousarray(rgba), "RGBA")
    raw = np.frombuffer(t.data, np.uint8)             # 24 bit: RGB sin canal alfa = totalmente opaco
    rowb = t.img_wwords * 2
    rgb = raw[:rowb * t.height].reshape(t.height, rowb)[:, :t.width * 3].reshape(t.height, t.width, 3)
    return Image.fromarray(np.ascontiguousarray(rgb), "RGB")


def save_png(im, path):
    """PNG sin compresion (bloques 'stored'); conserva la transparencia tRNS de las indexadas."""
    if im.mode == "P" and im.info.get("transparency") is not None:
        im.save(path, "PNG", compress_level=0, transparency=im.info["transparency"])
    else:
        im.save(path, "PNG", compress_level=0)


def tim_to_png(t, path, h=None):
    save_png(tim_to_image(t, h), path)


# ------------------------------------------------------------------ PNG -> TIM
def _words(rgb, opaque, stp):
    """rgb uint8 (..,3), opaque bool, stp bool -> palabras TIM de 16 bit."""
    r = rgb[..., 0].astype(np.uint16) >> 3
    g = rgb[..., 1].astype(np.uint16) >> 3
    b = rgb[..., 2].astype(np.uint16) >> 3
    w = r | (g << 5) | (b << 10)
    black = w == 0
    w = np.where(stp, w | 0x8000, w)
    w = np.where(black, 0x8000, w)                 # negro puro opaco -> Negro STP (no transparente)
    return np.where(opaque, w, 0).astype(np.uint16)


def _load(path):
    im = Image.open(path)
    im.load()
    return im


def png_to_tim(path, template, platform=None, h=None, layer=0, origmask=False):
    """Crea un TIM con los parametros de `template` a partir de un PNG."""
    return image_to_tim(_load(path), template, platform, h, layer, origmask, path)


def image_to_tim(im, template, platform=None, h=None, layer=0, origmask=False, path="imagen"):
    """Imagen PIL -> TIM con el formato EXACTO de `template` (modo de color, VRAM, CLUT)."""
    w, hh = im.size
    if template.bpp in (T.BPP_4, T.BPP_8) and im.mode == "P":
        if int(np.asarray(im).max()) >= (16 if template.bpp == T.BPP_4 else 256):
            im = im.convert("RGBA")                    # mas colores de los que admite la CLUT: se cuantiza
    solid = h is not None and meta.is_solid(h)
    ly = _layer(platform, h, layer)
    plane = _plane(ly)
    same = plane is not None and plane.shape == (hh, w)
    n = T.Tim()
    n.bpp, n.has_clut = template.bpp, template.has_clut
    n.clut_x, n.clut_y = template.clut_x, template.clut_y
    n.img_x, n.img_y = template.img_x, template.img_y
    n.img_h = hh
    if template.bpp in (T.BPP_4, T.BPP_8):
        maxc = 16 if template.bpp == T.BPP_4 else 256
        orig = np.array(ly[3], np.uint16) if ly and ly[0] == "c" else None
        if im.mode == "P":
            idx = np.asarray(im, np.uint8)
            if idx.max() >= maxc:
                raise T.TimError(tr("t.bad_index", path, maxc))
            pal = np.array(im.getpalette() or [], np.uint8)
            pal = np.concatenate([pal, np.zeros(768 - len(pal), np.uint8)]).reshape(256, 3)[:maxc]
            tr_ = im.info.get("transparency")
            alpha = np.full(maxc, 255, np.uint8)
            if isinstance(tr_, (bytes, bytearray)):
                alpha[:len(tr_)] = np.frombuffer(bytes(tr_)[:maxc], np.uint8)
            elif isinstance(tr_, int) and tr_ < maxc:
                alpha[tr_] = 0
            opaque = np.ones(maxc, bool) if solid else alpha >= ALPHA_CUT
            stp = np.zeros(maxc, bool)
            if orig is not None:                     # STP de la paleta original si el color no cambio
                o = orig[:maxc]
                same_col = np.zeros(maxc, bool)
                same_col[:len(o)] = (T.word_to_rgba(o)[:, :3] >> 3 == pal[:len(o)] >> 3).all(1)
                stp[:len(o)] = ((o >> 15) == 1) & same_col[:len(o)]
            words = _words(pal, opaque, stp)
        else:
            rgba = np.asarray(im.convert("RGBA"), np.uint8)
            if orig is None:                        # sin paleta original: cuantizar
                q = im.convert("RGB").quantize(colors=maxc - 1)
                idx = np.asarray(q, np.uint8).astype(np.int32) + 1
                idx = (idx if solid else np.where(rgba[..., 3] < ALPHA_CUT, 0, idx)).astype(np.uint8)
                p = np.array(q.getpalette()[:3 * (maxc - 1)], np.uint8).reshape(-1, 3)
                pal = np.concatenate([np.zeros((1, 3), np.uint8), p]); pal = np.concatenate([pal, np.zeros((maxc - len(pal), 3), np.uint8)])
                opaque = np.ones(maxc, bool); opaque[0] = solid
                words = _words(pal, opaque, np.zeros(maxc, bool))
            else:                                   # respetar la CLUT original: color mas cercano
                words = np.zeros(maxc, np.uint16); words[:len(orig)] = orig[:maxc]
                prgba = T.word_to_rgba(words)
                op_idx = np.arange(len(words)) if solid else np.where(prgba[:, 3] > 0)[0]
                tr_idx = np.array([], int) if solid else np.where(prgba[:, 3] == 0)[0]
                flat = rgba.reshape(-1, 4)
                colors, inv = np.unique(flat[:, :3], axis=0, return_inverse=True)
                d = ((colors[:, None, :].astype(np.int32) - prgba[op_idx][None, :, :3].astype(np.int32)) ** 2).sum(-1)
                best = op_idx[d.argmin(1)].astype(np.uint8)
                idx = best[inv.reshape(-1)].reshape(hh, w)
                transp = rgba[..., 3] < ALPHA_CUT
                if len(tr_idx):
                    idx = np.where(transp, tr_idx[0], idx).astype(np.uint8)
        if solid:                                    # solido: lo usado nunca es transparente (0x0000 -> 0x8000);
            used = np.zeros(maxc, bool)              # las entradas sin usar conservan su palabra original
            used[np.unique(idx)] = True
            bw = np.zeros(maxc, np.uint16); bw[:len(words)] = words
            fixed = np.where(bw == 0, 0x8000, bw).astype(np.uint16)
            keep = fixed.copy()
            if orig is not None:
                keep[:] = 0; keep[:len(orig)] = orig[:maxc]
            words = np.where(used, fixed, keep).astype(np.uint16)
        words_full = np.zeros(maxc, np.uint16); words_full[:len(words)] = words
        if origmask and same and plane is not None and not solid:          # zona transparente original sobre la nueva
            tr_idx = np.where(words_full == 0)[0]
            if len(tr_idx):
                already = words_full[idx] == 0           # ya transparente (cualquier indice 0x0000)
                idx = np.where((plane == 0) & ~already, tr_idx[0], idx).astype(np.uint8)
        n.clut = np.zeros((max(1, template.clut_h), maxc), np.uint16)
        n.clut[0] = words_full
        n.clut_w, n.clut_h = maxc, n.clut.shape[0]
        pw = (w + 3) // 4 * 4 if template.bpp == T.BPP_4 else (w + 1) // 2 * 2     # el TIM guarda filas de palabras de 16 bit
        if pw != w:
            idx = np.pad(idx, ((0, 0), (0, pw - w)), mode="edge")
        n.data = T.indices_to_data(idx, template.bpp)
        n.img_wwords = pw // 4 if template.bpp == T.BPP_4 else pw // 2
    elif template.bpp == T.BPP_16:
        rgba = np.asarray(im.convert("RGBA"), np.uint8)
        opaque = np.ones(rgba.shape[:2], bool) if solid else rgba[..., 3] >= ALPHA_CUT
        if origmask and same and not solid:
            opaque &= plane != 0                       # la zona transparente original manda
        if same:
            stp = plane == 2
        elif ly and ly[0] == "u":
            stp = np.full((hh, w), ly[3] == 2)
        else:
            stp = np.zeros((hh, w), bool)
        n.data = _words(rgba[..., :3], opaque, stp).astype("<u2").tobytes()
        n.img_wwords = w
    else:
        rgb = np.asarray(im.convert("RGB"), np.uint8)
        flat = np.ascontiguousarray(rgb).reshape(hh, w * 3)
        if flat.shape[1] % 2:
            flat = np.concatenate([flat, np.zeros((hh, 1), np.uint8)], 1)
        n.data = flat.tobytes()
        n.img_wwords = flat.shape[1] // 2
    if template.img_decl is not None and (n.img_wwords, n.img_h) == (template.img_wwords, template.img_h):
        n.img_decl = template.img_decl
    if template.clut_decl is not None and n.has_clut and (n.clut_w, n.clut_h) == (template.clut_w, template.clut_h):
        n.clut_decl = template.clut_decl
    return n


# ------------------------------------------------------------------ sprites 8 bit (mapglow)
def sprite_to_png(path, w, h, px, palette768):
    """Objeto de sprite (indices) -> PNG indexado; el indice 0 es transparente (tRNS)."""
    im = Image.fromarray(np.frombuffer(px, np.uint8).reshape(h, w).copy(), "P")
    im.putpalette(list(palette768))
    alpha = bytes([0] + [255] * 255)
    im.save(path, "PNG", compress_level=0, transparency=alpha)


def png_to_sprite(path, fallback_palette768):
    """PNG -> (indices, paleta768). PNG indexado: indices y paleta exactos. RGBA/RGB:
    cada pixel pasa al color mas cercano de la paleta del sprite (alfa < 128 = indice 0)."""
    im = _load(path)
    if im.mode == "P":
        pal = bytes((im.getpalette() or [])[:768]).ljust(768, b"\0")
        return np.asarray(im, np.uint8).copy(), pal
    rgba = np.asarray(im.convert("RGBA"), np.uint8)
    pal = np.frombuffer(fallback_palette768, np.uint8).reshape(256, 3).astype(np.int32)
    flat = rgba.reshape(-1, 4)
    colors, inv = np.unique(flat[:, :3], axis=0, return_inverse=True)
    d = ((colors[:, None, :].astype(np.int32) - pal[None, 1:, :]) ** 2).sum(-1)
    best = (d.argmin(1) + 1).astype(np.uint8)
    idx = best[inv.reshape(-1)].reshape(rgba.shape[:2])
    idx = np.where(rgba[..., 3] < ALPHA_CUT, 0, idx).astype(np.uint8)
    return idx, bytes(fallback_palette768)

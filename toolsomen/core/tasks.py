"""Tareas que se ejecutan en procesos hijo (deben ser funciones de modulo)."""
import os, functools
from . import convert, meta, psxtim, tim as T
from .hashing import is_hex_hash


def _safe(f):
    @functools.wraps(f)                               # nombre de modulo: necesario para poder enviarla a otro proceso
    def w(args):
        try:
            return ("ok", f(args))
        except Exception as ex:                       # el proceso padre decide que hacer
            return ("err", "%s: %s" % (type(ex).__name__, ex))
    return w


@_safe
def t_transcode(a):
    data, src_h, tgt_h, src, tgt = a
    return convert.transcode_audio(data, src_h, tgt_h, src, tgt)


@_safe
def t_resize(a):
    data, factor, dims, tpl, platform, h = a
    return psxtim.resize_tim_bytes(data, factor, dims, tpl, platform, h)


@_safe
def t_unpack_conv(a):
    """Convierte (TIM->PNG / audio->WAV) y, si falla, deja el archivo crudo."""
    data, h, ext, platform, base, kind, raw_path = a
    try:
        if kind == "tim":
            convert.tim_bytes_to_pngs(data, base, h)
        else:
            convert.raw_audio_to_wav(data, base + ".wav", platform, h, ext)
        return None
    except Exception as ex:
        with open(raw_path, "wb") as f:
            f.write(data)
        return "%s: %s" % (type(ex).__name__, ex)


@_safe
def t_convert_item(a):
    """PNG/BMP -> TIM  o  WAV -> audio del juego (para Empaquetar / Parchear)."""
    root, convs, rawp, h, platform, rawext, origmask = a
    template = open(rawp, "rb").read() if rawp else None
    if any(e in ("png", "bmp") for _x, e in convs):
        imgs = sorted((x for x, e in convs if e in ("png", "bmp")), key=lambda s: (len(s), s))
        paths = [os.path.join(root, x) for x in imgs]
        if all(p.lower().endswith(".png") for p in paths):
            return convert.pngs_to_tim_bytes(paths, platform, h, template, origmask)
        return convert.bmps_to_tim_bytes(paths, platform, h, template)
    w = [x for x, e in convs if e == "wav"][0]
    ext = rawext or (meta.name_of(h).rsplit(".", 1)[-1] if meta.name_of(h) else "fag")
    return convert.wav_to_raw_audio(os.path.join(root, w), platform, h, ext, template, os.path.splitext(w)[0])


@_safe
def t_batch(a):
    mode, path, out_dir, platform, h, stem, rate, scale = a
    convert.convert_one(mode, path, out_dir, platform, h, stem, rate, scale)
    return None

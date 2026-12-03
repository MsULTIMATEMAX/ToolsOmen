"""Conversores: TIM<->BMP y audio<->WAV (PS1 y PC). Usan las tablas locales
(meta) para recuperar posiciones VRAM, formato y frecuencia sin necesitar el
archivo original."""
import os, json
import numpy as np
import struct
from . import tim as timmod, adpcm, meta, pngtim, psxtim
from .hashing import is_hex_hash
from ..i18n import tr

_DATA = os.path.join(os.path.dirname(__file__), "..", "data")
KLIST = {int(k, 16): v for k, v in json.load(open(os.path.join(_DATA, "klist.json"))).items()}


def guess_hash(path):
    stem = os.path.splitext(os.path.basename(path))[0]
    return int(stem, 16) if is_hex_hash(stem) else None


# ------------------------------------------------------------------ TIM <-> BMP
def tim_bytes_to_bmps(data, base_path):
    """Escribe base.bmp (+ base_1.bmp ...) y devuelve la lista de rutas."""
    tims, rest = timmod.parse_tim_bundle(data)
    out = []
    for i, t in enumerate(tims):
        p = base_path + (".bmp" if i == 0 else "_%d.bmp" % i)
        timmod.tim_to_bmp(t, p)
        out.append(p)
    return out


def tim_bytes_to_pngs(data, base_path, h=None, scale=1.0):
    """Escribe base.png (+ base_1.png ...) sin compresion y devuelve las rutas. `h` (hash) permite
    tratar como solidos (opacos) los archivos de la lista de solidos."""
    tims, rest = timmod.parse_tim_bundle(data)
    out = []
    for i, t in enumerate(tims):
        p = base_path + (".png" if i == 0 else "_%d.png" % i)
        im = pngtim.tim_to_image(t, h)
        if scale != 1.0:                                  # redimension opcional (vecino mas cercano en indexadas)
            im = psxtim.resize_image(im, *psxtim.scaled_size(im.width, im.height, scale))
        pngtim.save_png(im, p)
        out.append(p)
    return out


def pngs_to_tim_bytes(png_paths, platform=None, h=None, template_data=None, origmask=False, scale=1.0):
    """Reconstruye el(los) TIM desde PNG: plantilla (posiciones VRAM, tamanos
    declarados) del archivo original si se da, o de las tablas locales."""
    from PIL import Image
    templates, rest = [], b""
    if template_data:
        templates, rest = timmod.parse_tim_bundle(template_data)
    elif h is not None:
        templates = meta.tim_templates(platform or "ps1", h)
    out = []
    for i, p in enumerate(png_paths):
        if i < len(templates):
            tpl = templates[i]
        else:
            im = Image.open(p)
            tpl = timmod.Tim()
            tpl.bpp, tpl.has_clut = (1, True) if im.mode == "P" else (2, False)
            if tpl.has_clut:
                tpl.clut_w, tpl.clut_h = 256, 1
                tpl.clut = np.zeros((1, 256), np.uint16)
        if scale != 1.0:                                  # redimensionar el PNG antes: W y H del TIM se actualizan
            im = Image.open(p)
            im.load()
            im = psxtim.resize_image(im, *psxtim.scaled_size(im.width, im.height, scale))
            out.append(timmod.build_tim(pngtim.image_to_tim(im, tpl, platform, h, i, origmask, p)))
        else:
            out.append(timmod.build_tim(pngtim.png_to_tim(p, tpl, platform, h, i, origmask)))
    return b"".join(out) + rest


def bmps_to_tim_bytes(bmp_paths, platform=None, h=None, template_data=None):
    """Reconstruye el(los) TIM. La plantilla (posiciones VRAM, tamanos
    declarados) sale de template_data, o de la tabla local por plataforma y
    hash, o se infiere del BMP."""
    templates, rest = [], b""
    if template_data:
        templates, rest = timmod.parse_tim_bundle(template_data)
    elif h is not None:
        templates = meta.tim_templates(platform or "ps1", h)
    out = []
    for i, p in enumerate(bmp_paths):
        if i < len(templates):
            tpl = templates[i]
        else:
            bmp = timmod.read_bmp(p)
            tpl = timmod.Tim()
            tpl.bpp = {4: 0, 8: 1, 24: 3}.get(bmp["bpp"], 2)
            tpl.has_clut = bmp["bpp"] in (4, 8)
            if tpl.has_clut:
                n = 16 if bmp["bpp"] == 4 else 256
                tpl.clut_w, tpl.clut_h = n, 1
                tpl.clut = np.zeros((1, n), np.uint16)
        out.append(timmod.build_tim(timmod.bmp_to_tim(p, tpl)))
    return b"".join(out) + rest


# ------------------------------------------------------------------ audio
def target_info(platform, h):
    """(tipo, frecuencia, cabecera) del audio h en `platform` segun las tablas locales.
    songXX = FAG (22050 Hz fijos); mustest = VAG con su header; ambos igual que el resto de audios."""
    return meta.audio_info(platform, h)


def detect_kind(raw, platform, h=None, ext=None):
    """(tipo, frecuencia, cabecera_hex)."""
    info = meta.audio_info(platform, h) if h is not None else None
    if raw is not None:
        if raw[:4] == b"VAGp":
            return ("vagp", adpcm.vag_info(raw)[0], raw[:48].hex())
        if raw[:4] == b"RIFF":
            return ("riff", 11025, "")
    if info and info[0] != "copy":
        return info
    rate = KLIST.get(h, {}).get("rate", 11025) if h is not None else 11025
    if ext == "vag" and platform == "ps1" and raw is None:
        return ("vagp", rate, "")
    return ("psfag" if platform == "ps1" else "ima", rate, "")


def audio_to_pcm(raw, kind, platform):
    """-> (pcm int16, frecuencia propia o None)."""
    if kind == "vagp":
        return adpcm.ps_decode(raw, 48), adpcm.vag_info(raw)[0]
    if kind in ("psfag", "psraw"):
        return adpcm.ps_decode(raw), None
    if kind == "ima":
        return adpcm.ima_decode(raw), None
    if kind == "riff":
        return adpcm.read_wav_bytes(raw)
    raise ValueError("tipo de audio desconocido: %s" % kind)


def raw_audio_to_wav(raw, wav_path, platform, h=None, ext=None, rate=None):
    """Audio del juego -> WAV. `rate` (Hz) fuerza la frecuencia de salida; None = la nativa."""
    kind, krate, _hdr = detect_kind(raw, platform, h, ext)
    if kind == "riff" and not rate:
        with open(wav_path, "wb") as f:
            f.write(raw)
        return
    pcm, own = audio_to_pcm(raw, kind, platform)
    native = own or krate
    if rate and int(rate) != int(native):
        pcm = adpcm.resample(pcm, native, int(rate))
        native = int(rate)
    adpcm.write_wav(wav_path, pcm, native)


def encode_audio(pcm, src_rate, kind, rate, header_hex="", name=""):
    """pcm -> bytes del formato del juego. Remuestrea a `rate`."""
    pcm = adpcm.resample(pcm, src_rate, rate)
    if kind == "vagp":
        return adpcm.build_vag(pcm, rate, name, header=bytes.fromhex(header_hex) if header_hex else None)
    if kind in ("psfag", "psraw"):
        return adpcm.build_fag(pcm)
    if kind == "ima":
        return adpcm.ima_encode(pcm)
    if kind == "riff":
        return adpcm.wav_bytes(pcm, rate)
    raise ValueError("tipo de audio desconocido: %s" % kind)


def wav_to_raw_audio(wav_path, platform, h=None, ext=None, template=None, name="", rate_override=None):
    """Convierte un WAV al formato de audio del juego para `platform`. El
    formato (FAG/VAG/IMA/RIFF), la frecuencia y la cabecera VAGp salen de la
    tabla local segun el hash (o de `template` si se da)."""
    pcm, wrate = adpcm.read_wav(wav_path)
    kind, rate, hdr = detect_kind(template, platform, h, ext)
    if rate is None or (template is None and h is None):
        rate = wrate
    if rate_override:                                   # frecuencia elegida por el usuario
        rate = int(rate_override)
    return encode_audio(pcm, wrate, kind, rate or wrate, hdr, name)


# ------------------------------------------------------------------ lotes
MODES = {
    "tim2png": (("tim",), "png"), "png2tim": (("png",), "tim"),
    "tim2tim": (("tim",), "tim"), "png2png": (("png",), "png"),
    "tim2bmp": (("tim",), "bmp"), "bmp2tim": (("bmp",), "tim"),
    "fag2wav": (("fag",), "wav"), "wav2fag": (("wav",), "fag"),
    "vag2wav": (("vag",), "wav"), "wav2vag": (("wav",), "vag"),
}


def batch_convert(mode, src, dst_dir, platform="ps1", progress=lambda *a: None,
                  log=lambda *a: None, cancel=lambda: False, rate=None, scale=1.0):
    """Convierte un archivo o todos los de una carpeta (respetando subcarpetas)."""
    exts, out_ext = MODES[mode]
    jobs = []
    if os.path.isdir(src):
        for root, _d, files in os.walk(src):
            for f in sorted(files):
                if f.rsplit(".", 1)[-1].lower() in exts and not f.startswith((".", "_")):
                    jobs.append((os.path.join(root, f), os.path.relpath(root, src)))
    else:
        jobs.append((src, "."))
    if not jobs:
        raise ValueError(tr("c.no_files", "/".join(exts)))
    from . import parallel, tasks
    tl = []
    for path, rel in jobs:
        out_dir = os.path.normpath(os.path.join(dst_dir, rel))
        os.makedirs(out_dir, exist_ok=True)
        stem = os.path.splitext(os.path.basename(path))[0]
        h = guess_hash(path)
        if h is None:
            h = _name_hash(os.path.basename(path), out_ext if mode.startswith(("wav", "png", "bmp")) else exts[0])
        tl.append((mode, path, out_dir, platform, h, stem, rate, scale))
    try:
        verb = "a.resize" if (scale != 1.0 and mode in ("tim2tim", "png2png", "tim2png", "png2tim")) else (
            "a.resample" if (rate and mode in ("fag2wav", "vag2wav", "wav2fag", "wav2vag")) else "a.convert")
        res = parallel.run(tasks.t_batch, tl, lambda k, n, lab="": progress(k, n, lab), cancel,
                           labels=[tr(verb, os.path.basename(p_)) for p_, _r in jobs])
    except parallel.Cancelled:
        raise InterruptedError(tr("c.cancelled"))
    done = 0
    for (path, _rel), r in zip(jobs, res):
        if r[0] == "ok":
            done += 1
        else:
            log("%s: %s" % (tr("w.err"), tr("c.conv_err", os.path.basename(path), r[1])))
    progress(len(jobs), len(jobs), "listo")
    log(tr("c.conv_done", done, len(jobs), mode.upper()))
    return done


def transcode_audio(data, src_h, tgt_h, src, tgt):
    """Audio de `src` -> formato del audio tgt_h en `tgt`; None = copiar tal cual."""
    tk = target_info(tgt, tgt_h)
    sk = detect_kind(data, src, src_h)
    sinfo = meta.audio_info(src, src_h)
    if tk is None or tk[0] == "copy" or (sinfo and sinfo[0] == "copy"):
        return None
    if sk[0] == tk[0] and sk[0] in ("vagp", "riff", "psfag") and src_h == tgt_h:
        return None
    pcm, own = audio_to_pcm(data, sk[0], src)
    return encode_audio(pcm, own or sk[1], tk[0], tk[1], tk[2], meta.name_of(tgt_h).rsplit(".", 1)[0][:16])


def convert_one(mode, path, out_dir, platform, h, stem, rate=None, scale=1.0):
    exts, out_ext = MODES[mode]
    if mode == "tim2png":
        tim_bytes_to_pngs(open(path, "rb").read(), os.path.join(out_dir, stem), h, scale)
    elif mode == "png2tim":
        tpl = os.path.splitext(path)[0] + ".tim"
        data = pngs_to_tim_bytes([path], platform, h, open(tpl, "rb").read() if os.path.exists(tpl) else None, False, scale)
        open(os.path.join(out_dir, stem + ".tim"), "wb").write(data)
    elif mode == "tim2tim":                               # TIM -> TIM redimensionado (mismo formato de color)
        raw = open(path, "rb").read()
        tims, rest = timmod.parse_tim_bundle(raw)
        data = b"".join(timmod.build_tim(psxtim.resize_tim_layer(t, *psxtim.scaled_size(t.width, t.height, scale),
                                                                   None, platform, h, i)) for i, t in enumerate(tims)) + rest
        open(os.path.join(out_dir, stem + ".tim"), "wb").write(data)
    elif mode == "png2png":
        psxtim.resize_png_file(path, os.path.join(out_dir, stem + ".png"), scale)
    elif mode == "tim2bmp":
        tim_bytes_to_bmps(open(path, "rb").read(), os.path.join(out_dir, stem))
    elif mode == "bmp2tim":
        tpl = os.path.splitext(path)[0] + ".tim"
        data = bmps_to_tim_bytes([path], platform, h, open(tpl, "rb").read() if os.path.exists(tpl) else None)
        open(os.path.join(out_dir, stem + ".tim"), "wb").write(data)
    elif mode in ("fag2wav", "vag2wav"):
        raw_audio_to_wav(open(path, "rb").read(), os.path.join(out_dir, stem + ".wav"), platform, h, exts[0], rate)
    else:
        tpl = os.path.splitext(path)[0] + "." + out_ext
        template = open(tpl, "rb").read() if os.path.exists(tpl) else None
        data = wav_to_raw_audio(path, platform, h, out_ext, template, stem, rate)
        open(os.path.join(out_dir, stem + "." + out_ext), "wb").write(data)


def _name_hash(filename, ext):
    stem = os.path.splitext(filename)[0].lower()
    from . import bigfile
    return bigfile.REV.get(stem + "." + ext)

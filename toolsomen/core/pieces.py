"""Piezas de ALL.VAG / SMALL.VAG. Cada pieza modificada nunca puede superar
su tamano original (el juego direcciona ALL.VAG por posiciones fijas):
- mas corta  -> se rellena con bytes 00 hasta el tamano original;
- mas larga  -> se ajusta tempo y velocidad hasta que quepa."""
import struct
from . import adpcm, meta, vagsplit, wavefile

_ORIG = None


def originals():
    """Lista de (nombre, bytes) de las 44 piezas del ALL.VAG original."""
    global _ORIG
    if _ORIG is None:
        _ORIG = [(nm, blob) for _off, nm, blob in vagsplit.split(meta.all_vag_bytes())]
    return _ORIG


def original_blob(idx):
    return originals()[idx][1]


def max_samples(idx):
    size = meta.PIECES[idx]["size"]
    return ((size - 48) // 16 - 2) * 28


def _finish(idx, pcm):
    p = meta.PIECES[idx]
    size = p["size"]
    hdr = bytes.fromhex(p["header"])
    blob = adpcm.build_vag(pcm, p["rate"], p["name"], header=hdr)
    assert len(blob) <= size
    orig_field = struct.unpack_from("<I", hdr, 12)[0]
    # convencion del juego: tamano de datos = tamano de la pieza - 48 (salvo cabeceras atipicas)
    b = bytearray(blob)
    struct.pack_into("<I", b, 12, size - 48 if orig_field == size - 48 else orig_field)
    return bytes(b) + b"\0" * (size - len(blob))


def fit_pcm(idx, pcm, src_rate):
    """PCM (cualquier frecuencia) -> pieza VAG de exactamente el tamano original."""
    p = meta.PIECES[idx]
    pcm = adpcm.resample(pcm, src_rate, p["rate"])
    limit = max_samples(idx)
    if len(pcm) > limit:
        pcm = adpcm.resample_to_length(pcm, limit)
    return _finish(idx, pcm), len(pcm) != len(adpcm.resample(pcm, p["rate"], p["rate"]))


def fit_vag(idx, blob):
    """Pieza VAG ya codificada -> tamano original (rellena o reajusta)."""
    size = meta.PIECES[idx]["size"]
    if len(blob) == size:
        return blob
    if len(blob) < size:
        return blob + b"\0" * (size - len(blob))
    pcm = adpcm.ps_decode(blob, 48)
    rate = adpcm.vag_info(blob)[0] or meta.PIECES[idx]["rate"]
    return fit_pcm(idx, pcm, rate)[0]


def wave_to_piece(idx, wav_data):
    pcm, rate = adpcm.read_wav_bytes(wav_data)
    return fit_pcm(idx, pcm, rate)[0]


def pc_rate(idx):
    info = meta.audio_info("pc", int(meta.PIECES[idx]["pc_hash"], 16))
    return info[1] if info else 11025


def piece_to_wave(idx, blob):
    """Pieza VAG -> WAV (PCM16 mono) con la frecuencia que tiene en PC."""
    pcm = adpcm.ps_decode(blob, 48)
    rate = adpcm.vag_info(blob)[0] or meta.PIECES[idx]["rate"]
    r = pc_rate(idx)
    return adpcm.wav_bytes(adpcm.resample(pcm, rate, r), r)


def normalize_wave(idx, data):
    """WAV de entrada -> WAV para PC. Si ya es PCM16 mono se conserva tal cual."""
    info = wavefile.inspect_wav(data)
    if info["ok"] and info["channels"] == 1 and info["bits"] == 16:
        return data
    pcm, rate = adpcm.read_wav_bytes(data)
    r = pc_rate(idx)
    return adpcm.wav_bytes(adpcm.resample(pcm, rate, r), r)


def clean_name(nm):
    import re
    return re.sub(r'[<>:"/\\|?*]', "_", nm) or "vag"


def index_by_file(filename):
    """'27_VAE.vag' / 'vae.wav' / '27_VAE.wav' -> indice de pieza o None."""
    import os, re
    stem = os.path.splitext(os.path.basename(filename))[0]
    m = re.match(r"^(\d+)_(.*)$", stem)
    name = (m.group(2) if m else stem).lower()
    for i, p in enumerate(meta.PIECES):
        if name in (p["name"].lower(), clean_name(p["name"]).lower(), meta.PC_STEM.get(i)):
            return i
    if m:                                   # numeracion fiable si el nombre no coincide
        i = int(m.group(1))
        return i if 0 <= i < len(meta.PIECES) else None
    return None

"""Validacion del encabezado RIFF/WAVE (BloodPill solo comprueba la etiqueta
'RIFF'; aqui se verifica ademas WAVE, fmt y data)."""
import struct


def inspect_wav(data):
    """-> dict(ok, problems[], fmt, channels, rate, bits, data_len, riff_size).
    ok = cabecera utilizable como WAV PCM."""
    r = dict(ok=False, problems=[], fmt=None, channels=None, rate=None, bits=None, data_len=None, riff_size=None)
    P = r["problems"]
    if len(data) < 12 or data[:4] != b"RIFF":
        P.append("no RIFF")
        return r
    r["riff_size"] = struct.unpack_from("<I", data, 4)[0]
    if data[8:12] != b"WAVE":
        P.append("no WAVE")
        return r
    if r["riff_size"] + 8 != len(data):
        P.append("riff_size!=len-8")
    pos, have_fmt, have_data = 12, False, False
    while pos + 8 <= len(data):
        cid, size = data[pos:pos + 4], struct.unpack_from("<I", data, pos + 4)[0]
        body = pos + 8
        if cid == b"fmt " and size >= 16 and body + 16 <= len(data):
            r["fmt"], r["channels"], r["rate"], _br, _ba, r["bits"] = struct.unpack_from("<HHIIHH", data, body)
            have_fmt = True
        elif cid == b"data":
            r["data_len"] = size
            have_data = True
            if body + size > len(data):
                P.append("data excede el archivo")
            break
        pos = body + size + (size & 1)
    if not have_fmt:
        P.append("sin fmt")
    if not have_data:
        P.append("sin data")
    if have_fmt and r["fmt"] != 1:
        P.append("no PCM (fmt=%s)" % r["fmt"])
    r["ok"] = have_fmt and have_data and r["fmt"] == 1 and "data excede el archivo" not in P
    return r


def is_pcm16_mono(data, rate=None):
    r = inspect_wav(data)
    return bool(r["ok"] and r["channels"] == 1 and r["bits"] == 16 and (rate is None or r["rate"] == rate))


def looks_like_wav(head):
    """Cabecera minima de un WAV: 'RIFF' <tamano> 'WAVE' (se valida por contenido, no por extension)."""
    return len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE"

"""Codecs de audio: PS-ADPCM (PS1: .VAG con cabecera y .FAG sin cabecera) e
IMA ADPCM crudo (PC, equivalente a `sox -t ima`)."""
import struct, wave, io
import numpy as np

# --------------------------------------------------------------- WAV
def read_wav(path):
    """-> (int16 mono ndarray, rate). Acepta ruta o archivo abierto. Mezcla
    estereo y convierte a 16 bit."""
    with wave.open(path, "rb") as w:
        ch, sw, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw == 1:
        a = (np.frombuffer(raw, np.uint8).astype(np.int32) - 128) << 8
    elif sw == 2:
        a = np.frombuffer(raw, "<i2").astype(np.int32)
    elif sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3).astype(np.int32)
        a = ((b[:, 2] << 16 | b[:, 1] << 8 | b[:, 0]) << 8) >> 16
        a = np.where(a > 32767, a, a)
    elif sw == 4:
        a = np.frombuffer(raw, "<i4").astype(np.int64) >> 16
    else:
        raise ValueError("WAV de %d bytes por muestra no soportado" % sw)
    if ch > 1:
        a = a[: len(a) // ch * ch].reshape(-1, ch).mean(axis=1)
    return np.clip(np.rint(a), -32768, 32767).astype(np.int16), rate


def write_wav(path, pcm, rate):
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(int(rate))
        w.writeframes(np.asarray(pcm, "<i2").tobytes())


def resample(pcm, src, dst):
    if src == dst or len(pcm) == 0:
        return pcm
    n = max(1, int(round(len(pcm) * dst / src)))
    x = np.arange(n) * (src / dst)
    out = np.interp(x, np.arange(len(pcm)), pcm.astype(np.float64))
    return np.clip(np.rint(out), -32768, 32767).astype(np.int16)


def resample_to_length(pcm, n):
    """Ajusta el audio a exactamente n muestras (cambia tempo y velocidad)."""
    if len(pcm) == n or len(pcm) == 0:
        return pcm
    x = np.linspace(0, len(pcm) - 1, n)
    out = np.interp(x, np.arange(len(pcm)), pcm.astype(np.float64))
    return np.clip(np.rint(out), -32768, 32767).astype(np.int16)


# --------------------------------------------------------------- PS-ADPCM
FILTERS = ((0, 0), (60, 0), (115, -52), (98, -55), (122, -60))
END_FLAGS = (5, 7)


def _clamp(v):
    return -32768 if v < -32768 else 32767 if v > 32767 else v


def ps_decode(data, start=0):
    """Decodifica bloques de 16 bytes hasta el primer bloque con flag 5 o 7
    (o el final). Los flags 02/00/01 intermedios no detienen la lectura.
    El bloque inicial de silencio (todo ceros salvo el flag) se omite, ya que
    build_fag/build_vag lo vuelven a escribir. Devuelve int16 ndarray."""
    out = []
    s1 = s2 = 0
    n = (len(data) - start) // 16
    if n and not any(data[start:start + 2:2]) and not any(data[start + 2:start + 16]):
        start += 16
        n -= 1
    for b in range(n):
        o = start + b * 16
        flag = data[o + 1]
        if flag in END_FLAGS:
            break
        shift = data[o] & 15
        filt = min(data[o] >> 4, 4)
        f0, f1 = FILTERS[filt]
        if shift > 12:
            shift = 9
        for i in range(28):
            byte = data[o + 2 + (i >> 1)]
            nib = (byte >> 4) if (i & 1) else (byte & 15)
            v = ((nib << 12) & 0xFFFF)
            if v & 0x8000:
                v -= 0x10000
            v >>= shift
            v = _clamp(v + ((s1 * f0 + s2 * f1 + 32) >> 6))
            out.append(v)
            s2, s1 = s1, v
    return np.array(out, np.int16)


def _quant(block, s1, s2, filt, shift):
    f0, f1 = FILTERS[filt]
    step = 4096 >> shift
    a, b = s1, s2
    err = 0
    nibs = []
    for x in block:
        pred = (a * f0 + b * f1 + 32) >> 6
        q = int(round((x - pred) / step))
        q = -8 if q < -8 else 7 if q > 7 else q
        y = _clamp(pred + q * step)
        d = x - y
        err += d * d
        nibs.append(q & 15)
        b, a = a, y
    return err, nibs, a, b


def _best_frame(block, s1, s2):
    best = None
    for filt in range(5):
        f0, f1 = FILTERS[filt]
        a, b = s1, s2
        mx = 0
        for x in block:
            r = abs(x - ((a * f0 + b * f1 + 32) >> 6))
            if r > mx:
                mx = r
            b, a = a, x
        # menor shift cuyo paso (4096>>shift) cubra mx con 4 bit
        sh = 12
        for cand in range(0, 13):
            if (4096 >> cand) * 8 >= mx:
                sh = cand
        for shift in {sh, max(0, sh - 1), min(12, sh + 1)}:
            err, nibs, a2, b2 = _quant(block, s1, s2, filt, shift)
            if best is None or err < best[0]:
                best = (err, filt, shift, nibs, a2, b2)
    return best


def ps_encode(pcm, first_flag=0):
    """pcm int16 -> lista de bloques de 16 bytes (flag 0) SIN bloque final."""
    pcm = np.asarray(pcm, np.int32)
    pad = (-len(pcm)) % 28
    if pad:
        pcm = np.concatenate([pcm, np.zeros(pad, np.int32)])
    s1 = s2 = 0
    frames = []
    for i in range(0, len(pcm), 28):
        err, filt, shift, nibs, s1, s2 = _best_frame([int(v) for v in pcm[i:i + 28]], s1, s2)
        fr = bytearray(16)
        fr[0] = (filt << 4) | shift
        fr[1] = 0
        for k in range(14):
            fr[2 + k] = nibs[2 * k] | (nibs[2 * k + 1] << 4)
        frames.append(fr)
    return frames


def build_fag(pcm, align=2048, lead=1):
    """FAG PS1: bloque cero (flag 2) + audio (flag 2) + penultimo flag 01 +
    bloque final flag 05, relleno con ceros a multiplo de 2048."""
    frames = ps_encode(pcm)
    body = []
    for _ in range(max(1, lead)):          # bloque(s) inicial(es) de silencio (flag 2)
        z = bytearray(16)
        z[1] = 2
        body.append(z)
    for f in frames:
        f[1] = 2
        body.append(f)
    if len(body) > 1:
        body[-1][1] = 1
    end = bytearray(16)
    end[0] = body[-1][0]
    end[1] = 5
    body.append(end)
    data = b"".join(bytes(f) for f in body)
    pad = (-len(data)) % align
    return data + b"\0" * pad


def build_vag(pcm, rate, name="", align=0, header=None):
    """VAG con cabecera 'VAGp' al estilo Blood Omen (tamano LE en +12,
    frecuencia BE en +16). `header` (48 bytes) permite conservar la cabecera
    original; solo se actualizan tamano y frecuencia."""
    frames = ps_encode(pcm)
    first = bytearray(16)
    body = [first] + frames
    if len(body) > 1:
        body[-1][1] = 1
    end = bytearray(16)
    end[0] = body[-1][0]
    end[1] = 7
    body.append(end)
    data = b"".join(bytes(f) for f in body)
    hdr = bytearray(header[:48]) if header else bytearray(48)
    if len(hdr) < 48:
        hdr += b"\0" * (48 - len(hdr))
    if not header:
        hdr[0:4] = b"VAGp"
        hdr[32:48] = name.encode("latin-1", "replace")[:16].ljust(16, b"\0")
    # el campo de tamano es little endian en los VAG de Blood Omen y big endian en los VAG
    # estandar (mustest, coffee): se conserva la convencion del header original
    be, le = struct.unpack_from(">I", hdr, 12)[0], struct.unpack_from("<I", hdr, 12)[0]
    struct.pack_into(">I" if (header and be < le) else "<I", hdr, 12, len(data))
    struct.pack_into(">I", hdr, 16, int(rate))
    out = bytes(hdr) + data
    if align:
        out += b"\0" * ((-len(out)) % align)
    return out


def wav_bytes(pcm, rate):
    """WAV PCM 16 bit mono en memoria."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(int(rate))
        w.writeframes(np.asarray(pcm, "<i2").tobytes())
    return buf.getvalue()


def read_wav_bytes(data):
    """-> (int16 mono, rate) desde bytes de un WAV."""
    return read_wav(io.BytesIO(data))


def vag_info(data):
    """-> (rate, data_start) para un VAGp; para FAG (sin cabecera) (None, 0)."""
    if data[:4] == b"VAGp":
        return struct.unpack_from(">I", data, 16)[0], 48
    return None, 0


def silence_vag(rate=11025, seconds=1.0):
    """VAG de silencio de 1 s para el modo 'Borrar Basura'."""
    n = int(rate * seconds)
    frames = (n + 27) // 28
    body = bytearray(16 * (frames + 2))
    body[16 * frames + 1] = 1
    body[16 * (frames + 1) + 1] = 7
    hdr = bytearray(48)
    hdr[0:4] = b"VAGp"
    struct.pack_into("<I", hdr, 12, len(body))
    struct.pack_into(">I", hdr, 16, int(rate))
    hdr[32:40] = b"Silence\0"
    return bytes(hdr) + bytes(body)



# --------------------------------------------------------------- IMA (PC / SoX)
STEPS = (7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
         50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
         253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963,
         1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024,
         3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493,
         10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623,
         27086, 29794, 32767)
ADJ = (-1, -1, -1, -1, 2, 4, 6, 8)


def ima_decode(data):
    out = np.empty(len(data) * 2, np.int16)
    pred = idx = 0
    k = 0
    for byte in data:
        for code in (byte >> 4, byte & 15):      # SoX raw IMA: nibble alto primero
            step = STEPS[idx]
            d = (((code & 7) * 2 + 1) * step) >> 3
            pred = pred - d if code & 8 else pred + d
            pred = -32768 if pred < -32768 else 32767 if pred > 32767 else pred
            idx += ADJ[code & 7]
            idx = 0 if idx < 0 else 88 if idx > 88 else idx
            out[k] = pred; k += 1
    return out


def ima_encode(pcm):
    pred = idx = 0
    out = bytearray()
    cur = None
    for x in np.asarray(pcm, np.int32):
        x = int(x)
        step = STEPS[idx]
        diff = x - pred
        code = 0
        if diff < 0:
            code = 8; diff = -diff
        q = min(7, (diff * 4) // step) if step else 7
        code |= q
        d = (((code & 7) * 2 + 1) * step) >> 3
        pred = pred - d if code & 8 else pred + d
        pred = -32768 if pred < -32768 else 32767 if pred > 32767 else pred
        idx += ADJ[code & 7]
        idx = 0 if idx < 0 else 88 if idx > 88 else idx
        if cur is None:
            cur = code << 4
        else:
            out.append(cur | code); cur = None
    if cur is not None:
        out.append(cur)
    return bytes(out)

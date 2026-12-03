"""LZSS de Okumura (N=4096, F=18, umbral 2, relleno 0x20), el usado por los
.ctm de Blood Omen. Formato: u32 (tamano comprimido - 4) + flujo LZSS."""
import struct

N, F, THRESHOLD = 4096, 18, 2


def decompress_stream(src, pos=0):
    out = bytearray()
    buf = bytearray(b" " * N)
    r = N - F
    flags = 0
    n = len(src)
    while True:
        flags >>= 1
        if not (flags & 0x100):
            if pos >= n:
                break
            flags = src[pos] | 0xFF00
            pos += 1
        if flags & 1:
            if pos >= n:
                break
            c = src[pos]; pos += 1
            out.append(c)
            buf[r] = c
            r = (r + 1) & (N - 1)
        else:
            if pos + 1 >= n:
                break
            i = src[pos]; j = src[pos + 1]; pos += 2
            i |= (j & 0xF0) << 4
            j = (j & 0x0F) + THRESHOLD
            for k in range(j + 1):
                c = buf[(i + k) & (N - 1)]
                out.append(c)
                buf[r] = c
                r = (r + 1) & (N - 1)
    return bytes(out)


def decompress_ctm(data):
    size = struct.unpack_from("<I", data, 0)[0]
    return decompress_stream(data[4:4 + size])


class _Enc:
    NIL = N

    def __init__(self):
        self.lson = [0] * (N + 1)
        self.rson = [self.NIL] * (N + 257)
        self.dad = [self.NIL] * (N + 1)
        self.text = bytearray(b" " * (N + F - 1))
        self.match_pos = 0
        self.match_len = 0
        for i in range(N + 1, N + 257):
            self.rson[i] = self.NIL

    def insert(self, r):
        NIL = self.NIL
        text, lson, rson, dad = self.text, self.lson, self.rson, self.dad
        cmp_ = 1
        key = r
        p = N + 1 + text[key]
        rson[r] = lson[r] = NIL
        self.match_len = 0
        while True:
            if cmp_ >= 0:
                if rson[p] != NIL:
                    p = rson[p]
                else:
                    rson[p] = r; dad[r] = p
                    return
            else:
                if lson[p] != NIL:
                    p = lson[p]
                else:
                    lson[p] = r; dad[r] = p
                    return
            i = 1
            while i < F:
                cmp_ = text[key + i] - text[p + i]
                if cmp_:
                    break
                i += 1
            if i > self.match_len:
                self.match_pos = p
                self.match_len = i
                if i >= F:
                    break
        dad[r] = dad[p]; lson[r] = lson[p]; rson[r] = rson[p]
        dad[lson[p]] = r; dad[rson[p]] = r
        if rson[dad[p]] == p:
            rson[dad[p]] = r
        else:
            lson[dad[p]] = r
        dad[p] = NIL

    def delete(self, p):
        NIL = self.NIL
        lson, rson, dad = self.lson, self.rson, self.dad
        if dad[p] == NIL:
            return
        if rson[p] == NIL:
            q = lson[p]
        elif lson[p] == NIL:
            q = rson[p]
        else:
            q = lson[p]
            if rson[q] != NIL:
                while rson[q] != NIL:
                    q = rson[q]
                rson[dad[q]] = lson[q]
                dad[lson[q]] = dad[q]
                lson[q] = lson[p]
                dad[lson[p]] = q
            rson[q] = rson[p]
            dad[rson[p]] = q
        dad[q] = dad[p]
        if rson[dad[p]] == p:
            rson[dad[p]] = q
        else:
            lson[dad[p]] = q
        dad[p] = NIL


def compress_stream(src):
    e = _Enc()
    out = bytearray()
    code = bytearray(17)
    ptr = mask = 1
    s = 0
    r = N - F
    pos = 0
    n = len(src)
    ln = 0
    while ln < F and pos < n:
        e.text[r + ln] = src[pos]; pos += 1; ln += 1
    if ln == 0:
        return b""
    for i in range(1, F + 1):
        e.insert(r - i)
    e.insert(r)
    code[0] = 0
    while True:
        if e.match_len > ln:
            e.match_len = ln
        if e.match_len <= THRESHOLD:
            e.match_len = 1
            code[0] |= mask
            code[ptr] = e.text[r]; ptr += 1
        else:
            code[ptr] = e.match_pos & 0xFF; ptr += 1
            code[ptr] = ((e.match_pos >> 4) & 0xF0) | (e.match_len - (THRESHOLD + 1)); ptr += 1
        mask <<= 1
        if mask == 0x100:
            out += code[:ptr]
            code[0] = 0
            ptr = mask = 1
        last = e.match_len
        i = 0
        while i < last and pos < n:
            c = src[pos]; pos += 1
            e.delete(s)
            e.text[s] = c
            if s < F - 1:
                e.text[s + N] = c
            s = (s + 1) & (N - 1)
            r = (r + 1) & (N - 1)
            e.insert(r)
            i += 1
        while i < last:
            i += 1
            e.delete(s)
            s = (s + 1) & (N - 1)
            r = (r + 1) & (N - 1)
            ln -= 1
            if ln:
                e.insert(r)
        if ln <= 0:
            break
    if ptr > 1:
        out += code[:ptr]
    return bytes(out)


def compress_ctm(raw):
    body = compress_stream(raw)
    return struct.pack("<I", len(body)) + body

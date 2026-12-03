"""Cursor personalizado (Windows: archivo .cur con canal alfa) y efectos de
sonido (winsound, incluido en Python; solo Windows, en otros sistemas se omite)."""
import os, sys, struct, tempfile, time
from PIL import Image
from . import render as R

IS_WIN = sys.platform.startswith("win")
SOUND_FILES = {"over": "OverCursor.wav", "click": "ActivateClick.wav", "done": "ProcessComplete.wav"}


class Sounds:
    """over = hover sobre botones, click = clic, done = fin de cualquier procedimiento."""

    def __init__(self, muted=False):
        self.muted = muted
        self._last = (None, 0.0)
        self.ws = None
        if IS_WIN:
            try:
                import winsound
                self.ws = winsound
            except ImportError:
                self.ws = None

    def play(self, name, key=None):
        if self.muted or self.ws is None:
            return
        now = time.time()
        if name == "over":                                  # evita repetir al moverse dentro del mismo boton
            if key is not None and self._last[0] == key and now - self._last[1] < 0.4:
                return
            self._last = (key, now)
        path = os.path.join(R.ASSETS, SOUND_FILES[name])
        try:
            self.ws.PlaySound(path, self.ws.SND_FILENAME | self.ws.SND_ASYNC | self.ws.SND_NODEFAULT)
        except Exception:
            pass


def make_cursor_file(png_path, out_path, hotspot=(0, 2)):
    """Escribe un .cur (DIB 32 bit con alfa + mascara AND) a partir de un PNG 32x32."""
    im = Image.open(png_path).convert("RGBA").resize((32, 32), Image.NEAREST) if Image.open(png_path).size != (32, 32) \
        else Image.open(png_path).convert("RGBA")
    px = im.load()
    xor = bytearray()
    for y in range(31, -1, -1):
        for x in range(32):
            r, g, b, a = px[x, y]
            xor += bytes((b, g, r, a))
    andm = bytearray()
    for y in range(31, -1, -1):
        row = 0
        for x in range(32):
            row = (row << 1) | (1 if px[x, y][3] < 128 else 0)
        andm += struct.pack(">I", row)
    hdr = struct.pack("<IiiHHIIiiII", 40, 32, 64, 1, 32, 0, len(xor) + len(andm), 0, 0, 0, 0)
    body = hdr + bytes(xor) + bytes(andm)
    entry = struct.pack("<BBBBHHII", 32, 32, 0, 0, hotspot[0], hotspot[1], len(body), 22)
    with open(out_path, "wb") as f:
        f.write(struct.pack("<HHH", 0, 2, 1) + entry + body)


def cursor_spec():
    """Especificacion de cursor de Tk ('@ruta.cur') o None si no aplica."""
    if not IS_WIN:
        return None
    try:
        out = os.path.join(tempfile.gettempdir(), "toolsomen_cursor.cur")
        make_cursor_file(os.path.join(R.ASSETS, "Cursor.png"), out)
        try:                                                # Tk no admite espacios en la ruta del cursor
            if " " in out:
                import ctypes
                buf = ctypes.create_unicode_buffer(260)
                if ctypes.windll.kernel32.GetShortPathNameW(out, buf, 260):
                    out = buf.value
        except Exception:
            pass
        return "@" + out.replace("\\", "/")
    except Exception:
        return None

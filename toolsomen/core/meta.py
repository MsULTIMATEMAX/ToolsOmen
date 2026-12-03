"""Tablas locales (JSON, sin base de datos externa): plantillas TIM por
plataforma, formato/frecuencia de audio, piezas de ALL.VAG y originales
Anti-Glitch."""
import os, json
from . import tim as timmod

_D = os.path.join(os.path.dirname(__file__), "..", "data")


def _load(n):
    with open(os.path.join(_D, n)) as f:
        return json.load(f)


TIMDB = _load("timdb.json")
AUDIODB = _load("audiodb.json")
PIECES = _load("pieces.json")
META = _load("meta.json")
PC_ZERO = {int(x, 16) for x in META["pc_zero"]}
TIM_DIFF = {int(x, 16) for x in META["tim_diff"]}
PIECE_BY_NAME = {p["name"].lower(): i for i, p in enumerate(PIECES)}
PIECE_BY_HASH = {int(p["pc_hash"], 16): i for i, p in enumerate(PIECES)}
_NAMES = _load("names.json")
PC_STEM = {i: _NAMES.get(p["pc_hash"], "").rsplit(".", 1)[0].lower() for i, p in enumerate(PIECES)}
ANTIGLITCH = (0x121B1310, 0x12060F10)           # CONCEPT.tim y CONCEPT.HTM.TIM


def other(platform):
    return "pc" if platform == "ps1" else "ps1"


def tim_templates(platform, h):
    """Lista de Tim plantilla (sin pixeles) para el hash, o []."""
    rows = TIMDB.get(platform, {}).get("%08X" % h) or TIMDB.get(other(platform), {}).get("%08X" % h)
    return [timmod.tim_from_row(r) for r in rows] if rows else []


def audio_info(platform, h):
    """(tipo, frecuencia, cabecera_hex) o None. Tipos: psfag, psraw, vagp, ima, riff, copy."""
    r = AUDIODB.get(platform, {}).get("%08X" % h)
    return tuple(r) if r else None


def antiglitch_bytes(h):
    with open(os.path.join(_D, "antiglitch", "%08X.tim" % h), "rb") as f:
        return f.read()


# --- parejas .TIM (PS1, 100 %) <-> .HTM.TIM (PC, 200 %) y archivos protegidos (PS1 -> PC)
HTM_PS1_TO_PC = {int(a, 16): int(b, 16) for a, b in META["htm_pairs"]}
HTM_PC_TO_PS1 = {b: a for a, b in HTM_PS1_TO_PC.items()}
PROTECTED = {int(x, 16) for x in META["protected"]}


def all_vag_bytes():
    """ALL.VAG original (obligatorio para empaquetar PS1); SMALL.VAG es su cola."""
    with open(os.path.join(_D, "all.vag"), "rb") as f:
        return f.read()


# --- mascaras originales de transparencia / STP y paletas (por plataforma, hash y capa)
MASKDB = _load("maskdb.json")


def mask_layers(platform, h):
    return MASKDB.get(platform, {}).get("%08X" % h) or MASKDB.get(other(platform), {}).get("%08X" % h)


def name_of(h):
    return _NAMES.get("%08X" % h, "")


def is_cdtrack(h):
    """songXX y mustest (carpeta cdtracks\\)."""
    n = name_of(h).lower()
    return n.startswith("song") or n.startswith("mustest")


SPRITE_PAL = _load("sprites.json")


def sprite_palette(h):
    """Paleta original (768 bytes) de un sprite conocido (mapglow) o None."""
    v = SPRITE_PAL.get("%08X" % h)
    return bytes.fromhex(v) if v else None


# --- archivos tratados siempre como solidos (sin transparencia) y huellas de los PILL.BIG originales
SOLID = {int(x, 16) for x in META.get("solid", [])}          # .get: el generador de tablas arranca sin ellas
try:
    FINGER = _load("fingerprints.json")
except OSError:
    FINGER = {}


def is_solid(h):
    return h in SOLID


def is_original(platform, h, size, crc):
    """True si la entrada (tamano, CRC32) coincide con la del PILL.BIG original de esa plataforma."""
    f = FINGER.get(platform, {}).get("%08X" % h)
    return bool(f and f[0] == size and f[1] == crc)

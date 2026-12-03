"""Renderizado (solo PIL) del estilo grabado dorado, botones, casillas y la
barra de progreso rojo sangre. Separado de tkinter para poder probarlo."""
import os, functools
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

ASSETS = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "..", "assets"))
FONT_REG = os.path.join(ASSETS, "CharlemagneStd-Regular.otf")
FONT_BOLD = os.path.join(ASSETS, "CharlemagneStd-Bold.otf")

GOLD_TOP, GOLD_MID, GOLD_LOW = (255, 238, 160), (222, 172, 56), (128, 82, 16)
GOLD_DIM = (150, 118, 52)
WIN_W, WIN_H = 640, 480
# area de trabajo: 120 px izq/der, 150 px arriba, 35 px abajo -> 400 x 295
WORK_X, WORK_Y, WORK_W, WORK_H = 120, 150, 400, 295


@functools.lru_cache(maxsize=None)
def font(bold, size):
    path = FONT_BOLD if bold else FONT_REG
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def _gradient(w, h, stops):
    g = Image.new("RGB", (1, h))
    px = g.load()
    for y in range(h):
        t = y / max(1, h - 1)
        (c0, c1, u) = (stops[0], stops[1], t * 2) if t < 0.5 else (stops[1], stops[2], (t - 0.5) * 2)
        px[0, y] = tuple(int(c0[i] + (c1[i] - c0[i]) * u) for i in range(3))
    return g.resize((w, h))


def gold_text(text, size=12, bold=True, dim=False):
    """Texto dorado nitido: relleno degradado opaco, borde oscuro fino y un
    halo suave para dar contraste (sin copias desplazadas de la letra).
    Se dibuja a 3x y se reduce para suavizar el borde. Devuelve RGBA."""
    S = 3
    f = font(bold, size * S)
    l, t, r, b = f.getbbox(text)
    pad = 3 * S
    w = ((r - l + 2 * pad + S - 1) // S) * S
    h = ((b - t + 2 * pad + S - 1) // S) * S
    big = Image.new("L", (w, h), 0)
    ImageDraw.Draw(big).text((pad - l, pad - t), text, font=f, fill=255)
    mask = big.resize((w // S, h // S), Image.LANCZOS).point(lambda v: min(255, int(v * 1.4)))
    W, H = mask.size
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    halo = mask.filter(ImageFilter.GaussianBlur(1.3)).point(lambda v: min(255, int(v * 1.1)))
    out.paste(Image.new("RGBA", (W, H), (0, 0, 0, 200)), (0, 0), halo)
    if size >= 11:
        edge = mask.filter(ImageFilter.MaxFilter(3))
        out.paste(Image.new("RGBA", (W, H), (46, 24, 2, 255)), (0, 0), edge)
    if dim:
        stops = (GOLD_DIM, GOLD_DIM, GOLD_DIM)
    elif size <= 11:
        stops = ((255, 244, 176), (238, 192, 74), (198, 140, 38))
    else:
        stops = (GOLD_TOP, GOLD_MID, GOLD_LOW)
    out.paste(_gradient(W, H, stops).convert("RGBA"), (0, 0), mask)
    return out


def _plate(w, h, active=False, pressed=False, disabled=False):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    top, bot = ((6, 14, 16), (14, 30, 32)) if pressed else ((20, 40, 44), (7, 16, 18))
    for y in range(h):
        t = y / max(1, h - 1)
        d.line([(0, y), (w, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)) + (235,))
    border = GOLD_DIM if disabled else (GOLD_TOP if active else GOLD_MID)
    d.rectangle([0, 0, w - 1, h - 1], outline=border + (255,))
    d.rectangle([1, 1, w - 2, h - 2], outline=(0, 0, 0, 150))
    if active:
        d.line([(2, h - 3), (w - 3, h - 3)], fill=(180, 20, 20, 255), width=2)
    return img


def fit_size(text, maxw, size, bold=True):
    while size > 7 and font(bold, size).getbbox(text)[2] > maxw:
        size -= 1
    return size


def button(text, w, h, active=False, pressed=False, disabled=False, size=11):
    img = _plate(w, h, active, pressed, disabled)
    size = fit_size(text, w - 10, size)
    tx = gold_text(text, size, True, dim=disabled)
    img.alpha_composite(tx, ((w - tx.width) // 2, (h - tx.height) // 2 + (1 if pressed else 0)))
    return img


def toggle(checked, radio=False, s=14):
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    box = [0, 0, s - 1, s - 1]
    if radio:
        d.ellipse(box, fill=(8, 18, 20, 240), outline=GOLD_MID + (255,))
    else:
        d.rectangle(box, fill=(8, 18, 20, 240), outline=GOLD_MID + (255,))
    if checked:
        if radio:
            d.ellipse([3, 3, s - 4, s - 4], fill=(190, 14, 14, 255), outline=(255, 120, 120, 255))
        else:
            d.line([(3, s // 2), (s // 2 - 1, s - 4), (s - 3, 3)], fill=(205, 18, 18, 255), width=2)
    return img


def progress(w, h, frac, text=""):
    """Barra roja tipo sangre."""
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, w - 1, h - 1], fill=(5, 10, 11, 245), outline=GOLD_DIM + (255,))
    fw = int((w - 4) * max(0.0, min(1.0, frac)))
    if fw > 0:
        fill = _gradient(fw, h - 4, ((255, 70, 60), (170, 0, 0), (70, 0, 0))).convert("RGBA")
        gl = Image.new("RGBA", (fw, (h - 4) // 3), (255, 190, 180, 70))
        fill.alpha_composite(gl, (0, 1))
        img.paste(fill, (2, 2))
        d.line([(2 + fw - 1, 2), (2 + fw - 1, h - 3)], fill=(255, 110, 100, 255))
        for x in range(8, fw, 37):            # gotas de sangre
            d.ellipse([2 + x, h - 5, 2 + x + 3, h - 2], fill=(120, 0, 0, 255))
    if text:
        f = ImageFont.load_default(size=11) if hasattr(ImageFont, "load_default") else None
        try:
            f = ImageFont.load_default(size=11)
        except TypeError:
            f = ImageFont.load_default()
        tw = d.textbbox((0, 0), text, font=f)
        x, y = (w - (tw[2] - tw[0])) // 2, (h - (tw[3] - tw[1])) // 2 - tw[1]
        d.text((x + 1, y + 1), text, font=f, fill=(0, 0, 0, 255))
        d.text((x, y), text, font=f, fill=(255, 236, 170, 255))
    return img


def percent_label(frac):
    """El signo % de Charlemagne es ilegible: se compone con una fuente simple."""
    return "%d %%" % round(max(0.0, min(1.0, frac)) * 100)


@functools.lru_cache(maxsize=None)
def background():
    """Background.png ajustado a 640x480 respetando proporciones."""
    im = Image.open(os.path.join(ASSETS, "Background.png")).convert("RGBA")
    if im.size == (WIN_W, WIN_H):
        return im
    s = max(WIN_W / im.width, WIN_H / im.height)
    im = im.resize((max(WIN_W, round(im.width * s)), max(WIN_H, round(im.height * s))), Image.LANCZOS)
    x, y = (im.width - WIN_W) // 2, (im.height - WIN_H) // 2
    return im.crop((x, y, x + WIN_W, y + WIN_H))


def icon_images():
    im = Image.open(os.path.join(ASSETS, "Profile.png")).convert("RGBA")
    return {s: im.resize((s, s), Image.LANCZOS) for s in (16, 32, 48, 64, 128, 256)}


def save_ico(path):
    ims = icon_images()
    ims[256].save(path, format="ICO", sizes=[(s, s) for s in (16, 32, 48, 64, 128, 256)])

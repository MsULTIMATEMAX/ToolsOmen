"""Redimensionado de imagenes (.PNG y .TIM / .HTM.TIM) con paridad de formato.

- Indexadas (4/8 bit con CLUT) y cualquier imagen con transparencia binaria (0x0000 / 0x8000):
  interpolacion por VECINO MAS CERCANO, asi no aparecen colores intermedios que rompan la paleta
  CLUT ni el bit de transparencia. Imagenes opacas de 16/24 bit: promedio (reduccion) o bicubica.
- Un TIM redimensionado actualiza W y H en la cabecera y, si se da una plantilla (el TIM homologo del
  PILL.BIG original de destino), toma de ella EXACTAMENTE el modo de color, la bandera CLUT, las
  coordenadas VRAM de CLUT e imagen y el numero de entradas de paleta (16 / 256)."""
import numpy as np
from PIL import Image
from . import tim as T, pngtim

OPCIONES = (100, 50, 25, 200, 400)


def scaled_size(w, h, factor):
    return max(1, int(round(w * factor))), max(1, int(round(h * factor)))


def resize_image(im, nw, nh):
    """Imagen PIL -> nueva imagen de nw x nh (vecino mas cercano si es indexada o de alfa binario)."""
    if im.size == (nw, nh):
        return im
    if im.mode == "P":
        out = im.resize((nw, nh), Image.NEAREST)
        if im.info.get("transparency") is not None:
            out.info["transparency"] = im.info["transparency"]
        return out
    if im.mode == "RGBA":
        a = np.asarray(im)[..., 3]
        if set(np.unique(a).tolist()) <= {0, 255} and (a == 0).any():
            return im.resize((nw, nh), Image.NEAREST)           # transparencia binaria
    smaller = nw < im.width
    return im.resize((nw, nh), Image.BOX if smaller else Image.BICUBIC)


def resize_png_file(src, dst, factor):
    im = Image.open(src)
    im.load()
    nw, nh = scaled_size(im.width, im.height, factor)
    pngtim.save_png(resize_image(im, nw, nh), dst)


def tim_struct(t):
    """Campos que el motor del juego espera: modo de color, CLUT, coordenadas VRAM y dimensiones."""
    return (t.bpp, bool(t.has_clut), t.clut_x, t.clut_y, t.clut_w, t.clut_h, t.img_x, t.img_y, t.img_wwords, t.img_h)


def struct_matches(new_bytes, base_bytes):
    """True si ambos TIM tienen la misma estructura (capa a capa)."""
    try:
        b, _ = T.parse_tim_bundle(base_bytes)
    except T.TimError:
        return True                    # el homologo no es un TIM (p. ej. sprites con extension .tim): no aplica
    try:
        a, _ = T.parse_tim_bundle(new_bytes)
    except T.TimError:
        return False
    return len(a) == len(b) and all(tim_struct(x) == tim_struct(y) for x, y in zip(a, b))


def resize_tim_layer(t, nw, nh, template=None, platform=None, h=None, layer=0):
    """Capa TIM -> capa TIM de nw x nh. Con `template` el resultado adopta su formato exacto
    (convirtiendo o cuantizando los pixeles si la profundidad de color difiere)."""
    im = resize_image(pngtim.tim_to_image(t, h), nw, nh)
    return pngtim.image_to_tim(im, template if template is not None else t, platform, h, layer, False)


def resize_tim_bytes(data, factor, dims=None, template=None, platform=None, h=None):
    """Redimensiona TODAS las capas de un TIM por `factor`. `dims`: lista de (ancho, alto) finales
    (p. ej. las del TIM homologo de destino); `template`: lista de Tim de destino."""
    tims, rest = T.parse_tim_bundle(data)
    if dims is not None and not isinstance(dims, list):
        dims = [dims]
    if template is not None and not isinstance(template, list):
        template = [template]
    out = []
    for i, t in enumerate(tims):
        nw, nh = dims[i] if dims and i < len(dims) and dims[i] else scaled_size(t.width, t.height, factor)
        tpl = template[i] if template and i < len(template) else None
        out.append(T.build_tim(resize_tim_layer(t, nw, nh, tpl, platform, h, i)))
    return b"".join(out) + rest

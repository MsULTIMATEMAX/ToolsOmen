"""Pruebas de las funciones nuevas. Uso: python tests/test_features.py PS1_PILL.BIG PC_PILL.BIG [carpeta_mapglow_refs]"""
import sys, os, json, shutil, tempfile, struct, hashlib
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import numpy as np
from toolsomen.core import bigfile as B, tim as T, adpcm, pieces as pcs, meta, sprite5


def entry(path, h):
    plat, ents = B.read_header(path)
    for hh, s, o in ents:
        if hh == h:
            with open(path, "rb") as f:
                f.seek(o); return f.read(s)


def main(ps1, pc, refs=None, alpha=None, spa=None):
    tmp = tempfile.mkdtemp(prefix="omen_f_")
    ok = True
    def check(name, cond, extra=""):
        nonlocal ok
        ok &= bool(cond)
        print(("OK   " if cond else "FALLA"), name, extra)
    out = os.path.join(tmp, "ps1"); B.unpack(ps1, out, B.Options(platform="ps1"))
    check("sin 'Convertir TIM a PNG' mapglow y los 3 .ctm NO se convierten (quedan crudos)",
          os.path.isfile(os.path.join(out, "sprites", "16071314.sdt")) and os.path.isfile(os.path.join(out, "tiles", "726D1836.ctm"))
          and not os.path.isdir(os.path.join(out, "sprites", "16071314")))
    shutil.rmtree(out); B.unpack(ps1, out, B.Options(platform="ps1", convert_tim=True))
    # 1) mapglow frente a la referencia ideal
    if refs:
        mg = os.path.join(out, "sprites", "16071314")
        info = json.load(open(os.path.join(mg, "info.json"))); ref = json.load(open(os.path.join(refs, "MAPGLOW_ESP_CUSTOM", "info.json")))
        check("mapglow info.json igual al de referencia (claves, size_field, pos, tail)",
              all(info[k] == ref[k] for k in ("kind", "hash", "size_field", "pos", "tail")), "tail=%r" % info["tail"])
        for i in range(9):
            from toolsomen.core import pngtim
            a = pngtim.png_to_sprite(os.path.join(mg, "%02d.png" % i), meta.sprite_palette(0x16071314))[0]
            r = T.read_bmp(os.path.join(refs, "MAPGLOW_ENG_ORIGINAL", "08_FIXED.bmp" if i == 8 else "%02d.bmp" % i))["rows"]
            if i < 8:
                r2 = T.read_bmp(os.path.join(refs, "MAPGLOW_ESP_CUSTOM", "%02d.bmp" % i))["rows"]
                check("mapglow %02d.png == referencia" % i, np.array_equal(a, r) and np.array_equal(a, r2))
            else:
                check("mapglow 08.png == 08_FIXED.bmp", np.array_equal(a, r))
    # 2) TIM 6F14784C valido y reconstruible
    t = entry(ps1, 0x6F14784C); tims, rest = T.parse_tim_bundle(t)
    check("TIM 6F14784C valido", len(tims) == 1 and not rest, "%dx%d bpp%d" % (tims[0].width, tims[0].height, tims[0].bpp))
    # 3) ALL.VAG / SMALL.VAG: limite de tamano
    allp = os.path.join(out, "vag", "4E405653")
    vae = [f for f in os.listdir(allp) if f.startswith("27_")][0]
    blob = open(os.path.join(allp, vae), "rb").read(); check("pieza 27 VAE pesa 11856 bytes", len(blob) == 11856)
    pcm = adpcm.ps_decode(blob, 48)
    longer = adpcm.build_vag(np.tile(pcm, 3), 11025, "VAE", header=blob[:48])
    open(os.path.join(allp, vae), "wb").write(longer); check("pieza modificada es mas grande que la original", len(longer) > 11856)
    nb = os.path.join(tmp, "m.BIG"); B.pack(out, nb, B.Options(platform="ps1"))
    A = entry(nb, B.ALL_VAG); S = entry(nb, B.SMALL_VAG)
    check("ALL.VAG conserva 414576 bytes", len(A) == 414576, str(len(A)))
    check("SMALL.VAG conserva 113776 bytes y es la cola de ALL.VAG", len(S) == 113776 and A.endswith(S))
    check("la pieza reemplazada ocupa exactamente 11856 bytes", len(pcs.fit_vag(27, longer)) == 11856)
    # 4) wave\vae.wav (PC) sustituye a vag\all\27_VAE.vag
    shutil.rmtree(out); B.unpack(ps1, out, B.Options(platform="ps1"))
    os.makedirs(os.path.join(out, "wave"))
    adpcm.write_wav(os.path.join(out, "wave", "vae.wav"), np.tile(pcm, 2), 11025)
    B.pack(out, nb, B.Options(platform="ps1")); A2 = entry(nb, B.ALL_VAG); orig = entry(ps1, B.ALL_VAG)
    check("wave\\vae.wav reemplaza la pieza y ALL.VAG mantiene su tamano", len(A2) == len(orig) and A2 != orig)
    same = sum(1 for i in range(44) if A2[sum(p["size"] for p in meta.PIECES[:i]):][:meta.PIECES[i]["size"]] ==
               orig[sum(p["size"] for p in meta.PIECES[:i]):][:meta.PIECES[i]["size"]])
    check("las otras 43 piezas quedan intactas", same == 43, str(same))
    # 5) sin vag\all en la carpeta: ALL/SMALL siguen siendo obligatorios
    shutil.rmtree(os.path.join(out, "vag", "4E405653")); shutil.rmtree(os.path.join(out, "wave"))
    B.pack(out, nb, B.Options(platform="ps1"))
    check("sin piezas, ALL.VAG/SMALL.VAG se completan con los originales", entry(nb, B.ALL_VAG) == orig and entry(nb, B.SMALL_VAG) == entry(ps1, B.SMALL_VAG))
    # 6) Anti-Glitch
    shutil.rmtree(out); B.unpack(ps1, out, B.Options(platform="ps1"))
    cp = [os.path.join(r, f) for r, d, fs in os.walk(out) for f in fs if f.upper().startswith("121B1310")][0]
    d = bytearray(open(cp, "rb").read()); d[100:110] = b"\xff" * 10; open(cp, "wb").write(bytes(d))
    B.pack(out, nb, B.Options(platform="ps1", antiglitch=True)); a_on = entry(nb, 0x121B1310)
    B.pack(out, nb, B.Options(platform="ps1", antiglitch=False)); a_off = entry(nb, 0x121B1310)
    check("Anti-Glitch activado restaura CONCEPT.tim original", a_on == entry(ps1, 0x121B1310))
    check("Anti-Glitch desactivado respeta el archivo de la carpeta", a_off == bytes(d))
    # 7) conversion TIM->BMP sin conservar originales y de vuelta
    shutil.rmtree(out); B.unpack(ps1, out, B.Options(platform="ps1", convert_tim=True))
    def is_tim(p):
        try:
            T.parse_tim_bundle(open(p, "rb").read()); return True
        except Exception:
            return False
    tims_left = [f for r, d, fs in os.walk(out) for f in fs if f.lower().endswith(".tim") and is_tim(os.path.join(r, f))]
    check("con conversion no queda ningun .tim crudo (CONCEPT tambien va a PNG)", not tims_left, str(tims_left))
    check("no hay ningun .bmp en la salida", not [f for r, d, fs in os.walk(out) for f in fs if f.lower().endswith(".bmp")])
    from PIL import Image
    check("CONCEPT.tim (24 bit) se exporta como PNG RGB opaco (sin alfa)", Image.open(os.path.join(out, "graphics", "121B1310.png")).mode == "RGB")
    B.pack(out, nb, B.Options(platform="ps1"))
    _p, e1 = B.read_header(ps1); _p, e2 = B.read_header(nb)
    d1 = {h: (s, o) for h, s, o in e1}; d2 = {h: (s, o) for h, s, o in e2}
    f1, f2 = open(ps1, "rb"), open(nb, "rb")
    def get(f, e, h):
        f.seek(e[h][1]); return f.read(e[h][0])
    bad = [h for h in d1 if B.NAMES[h].endswith((".tim", ".htm")) and h not in meta.SOLID and get(f1, d1, h) != get(f2, d2, h)]
    check("todos los TIM reconstruidos desde PNG son identicos", not bad, str(["%08X" % h for h in bad[:5]]))
    # 8) PC: carpeta wave\ con WAV validos
    outc = os.path.join(tmp, "pc"); B.unpack(pc, outc, B.Options(platform="pc"))
    check("PC: 44 WAV en wave\\", len(os.listdir(os.path.join(outc, "wave"))) == 44)
    check("PC: sin all.vag/small.vag fantasma de 0 bytes", not [f for r, d, fs in os.walk(outc) for f in fs if f.lower() in ("4e405653.vag", "522e1970.vag", "all.vag", "small.vag")])
    check("PC: song09 en cdtracks\\ y ninguna cancion en vag\\", os.path.isfile(os.path.join(outc, "cdtracks", "257C636C.fag")) and not [f for f in os.listdir(os.path.join(outc, "vag")) if f.startswith(("257C636C", "050A1F07"))])
    # 9) textos del registro: ningun .BMP en los mensajes de PNG de ningun idioma
    from toolsomen import i18n
    check("registro: sprites/tiles dicen PNG (no BMP) en los 6 idiomas",
          all("PNG" in i18n.S[c]["c.sprite_ok"] and "BMP" not in i18n.S[c]["c.sprite_ok"] and "PNG" in i18n.S[c]["c.tiles_ok"] for c in i18n.S))
    # 10) archivos solidos: PNG totalmente opaco
    from toolsomen.core import pngtim
    from PIL import Image
    pl, ents = B.read_header(ps1); fh = open(ps1, "rb"); dd = {h: (s_, o) for h, s_, o in ents}
    h = B.REV["hioption.tim"]; fh.seek(dd[h][1]); t = T.parse_tim_bundle(fh.read(dd[h][0]))[0][0]
    pngtim.tim_to_png(t, os.path.join(tmp, "s.png"), h); im = Image.open(os.path.join(tmp, "s.png"))
    check("hioption.tim (solido) -> PNG sin transparencia", im.mode == "RGB" or bool((np.asarray(im.convert("RGBA"))[..., 3] == 255).all()))
    # 11) contenedores personalizados: plataforma por estructura, TIM con CLUT 0x0 legibles y sin error RIFF
    if alpha and os.path.exists(alpha):
        check("Alpha_PILL.BIG se reconoce como PS1 por estructura", B.read_header(alpha)[0] == "ps1")
        oa = os.path.join(tmp, "alpha"); lg = []
        B.unpack(alpha, oa, B.Options(platform="ps1"), log=lg.append); B.pack(oa, os.path.join(tmp, "a.BIG"), B.Options(platform="ps1"), log=lg.append)
        check("Alpha_PILL.BIG: reempaquetar sin conversion no exige RIFF", not [l for l in lg if "RIFF" in l and ("ERROR" in l or "Error" in l)])
    if spa and os.path.exists(spa):
        check("MsULTIMATEMAX.SPA se reconoce como PC por estructura", B.read_header(spa)[0] == "pc")
        pl, ents = B.read_header(spa); fh = open(spa, "rb"); dd = {h: (s_, o) for h, s_, o in ents}
        okc = True
        for nm in ("crdlarge.tim", "crdsmall.tim", "crdlarge.htm.tim", "crdsmall.htm.tim"):
            hh = B.REV[nm]
            if hh in dd and dd[hh][0]:
                fh.seek(dd[hh][1]); t = T.parse_tim_bundle(fh.read(dd[hh][0]))[0][0]
                pngtim.tim_to_png(t, os.path.join(tmp, "c.png"), hh); im = Image.open(os.path.join(tmp, "c.png"))
                tr_ = im.info.get("transparency"); okc &= tr_ is not None and (isinstance(tr_, int) or any(v == 0 for v in tr_))
        check("crdlarge/crdsmall del SPA conservan su transparencia en PNG", okc)
    shutil.rmtree(tmp, ignore_errors=True)
    print("RESULTADO:", "TODO OK" if ok else "HAY FALLOS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:6]))

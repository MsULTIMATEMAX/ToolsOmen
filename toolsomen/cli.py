"""Linea de comandos: python -m toolsomen.cli unpack|pack|patch|convert ..."""
import argparse, sys
from .core import bigfile as B, convert


def main(argv=None):
    ap = argparse.ArgumentParser(prog="toolsomen", description="Tools Omen By MsULTIMATEMAX")
    sub = ap.add_subparsers(dest="cmd", required=True)
    u = sub.add_parser("unpack"); u.add_argument("big"); u.add_argument("out")
    u.add_argument("--names", action="store_true"); u.add_argument("--delete-trash", action="store_true")
    u.add_argument("--png", action="store_true", help="convertir TIM a PNG"); u.add_argument("--wav", action="store_true")
    p = sub.add_parser("pack"); p.add_argument("folder"); p.add_argument("big")
    p.add_argument("--platform", choices=("ps1", "pc"), required=True); p.add_argument("--delete-trash", action="store_true")
    p.add_argument("--no-antiglitch", action="store_true"); p.add_argument("--origmask", action="store_true", help="aplicar la transparencia original a los PNG")
    p.add_argument("--add-unmatched", action="store_true", help="integrar archivos sin coincidencia con hashname generado")
    t = sub.add_parser("patch"); t.add_argument("base"); t.add_argument("folder"); t.add_argument("out")
    t.add_argument("--delete-trash", action="store_true"); t.add_argument("--add-unmatched", action="store_true")
    k = sub.add_parser("bigconv", help="convertir PILL.BIG PS1 <-> PC"); k.add_argument("src"); k.add_argument("dst")
    k.add_argument("--donor", required=True, help="PILL.BIG donante de la version destino (obligatorio)"); k.add_argument("--no-antiglitch", action="store_true"); k.add_argument("--delete-trash", action="store_true")
    c = sub.add_parser("convert"); c.add_argument("mode", choices=sorted(convert.MODES))
    c.add_argument("src"); c.add_argument("dst"); c.add_argument("--platform", choices=("ps1", "pc"), default="ps1")
    c.add_argument("--rate", type=int, help="frecuencia de salida del audio (Hz)"); c.add_argument("--scale", type=float, default=100.0, help="redimension de imagen en %% (100, 50, 25, 200, 400)")
    a = ap.parse_args(argv)
    log = print
    prog = lambda i, n, m="": None
    if a.cmd == "unpack":
        B.unpack(a.big, a.out, B.Options(use_names=a.names, delete_trash=a.delete_trash, convert_tim=a.png, convert_audio=a.wav), prog, log)
    elif a.cmd == "pack":
        B.pack(a.folder, a.big, B.Options(platform=a.platform, delete_trash=a.delete_trash, antiglitch=not a.no_antiglitch, origmask=a.origmask), prog, log, ask=lambda p, h: a.add_unmatched)
    elif a.cmd == "bigconv":
        from .core import bigconv
        bigconv.convert_big(a.src, a.dst, B.Options(antiglitch=not a.no_antiglitch, delete_trash=a.delete_trash), a.donor, prog, log)
    elif a.cmd == "patch":
        B.patch(a.base, a.folder, a.out, B.Options(delete_trash=a.delete_trash), prog, log, ask=lambda p, h: a.add_unmatched)
    else:
        convert.batch_convert(a.mode, a.src, a.dst, a.platform, prog, log, rate=a.rate, scale=a.scale / 100.0)


if __name__ == "__main__":
    main()

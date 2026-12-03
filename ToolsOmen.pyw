# -*- coding: utf-8 -*-
"""Lanzador de Tools Omen By MsULTIMATEMAX. Verifica que esten todos los
archivos antes de iniciar y explica el problema si falta alguno."""
import os, sys, traceback

FROZEN = bool(getattr(sys, "frozen", False))        # .exe de PyInstaller
# En el .exe el codigo va empaquetado (no hay .py sueltos) y los datos se extraen en _MEIPASS.
BASE = getattr(sys, "_MEIPASS", None) if FROZEN else os.path.dirname(os.path.abspath(__file__))
BASE = BASE or os.path.dirname(os.path.abspath(sys.argv[0]))
CODE = [
    "toolsomen/__init__.py", "toolsomen/i18n.py", "toolsomen/settings.py",
    "toolsomen/core/__init__.py", "toolsomen/core/bigfile.py", "toolsomen/core/convert.py",
    "toolsomen/core/tim.py", "toolsomen/core/adpcm.py", "toolsomen/core/lzss.py",
    "toolsomen/core/sprite5.py", "toolsomen/core/vagsplit.py", "toolsomen/core/hashing.py",
    "toolsomen/core/meta.py", "toolsomen/core/pieces.py", "toolsomen/core/psxtim.py",
    "toolsomen/core/wavefile.py", "toolsomen/core/bigconv.py", "toolsomen/core/pngtim.py",
    "toolsomen/core/parallel.py", "toolsomen/core/tasks.py", "toolsomen/gui/effects.py",
    "toolsomen/gui/__init__.py", "toolsomen/gui/app.py", "toolsomen/gui/render.py",
]
DATA = [
    "toolsomen/data/names.json", "toolsomen/data/klist.json",
    "toolsomen/data/order_ps1.json", "toolsomen/data/order_pc.json",
    "toolsomen/data/timdb.json", "toolsomen/data/audiodb.json", "toolsomen/data/pieces.json",
    "toolsomen/data/meta.json", "toolsomen/data/all.vag",
    "toolsomen/data/antiglitch/121B1310.tim", "toolsomen/data/antiglitch/12060F10.tim",
    "toolsomen/data/maskdb.json", "toolsomen/data/sprites.json", "toolsomen/data/fingerprints.json",
    "assets/Background.png", "assets/Profile.png", "assets/Cursor.png",
    "assets/ActivateClick.wav", "assets/OverCursor.wav", "assets/ProcessComplete.wav",
    "assets/CharlemagneStd-Regular.otf", "assets/CharlemagneStd-Bold.otf",
]
REQUIRED = DATA if FROZEN else CODE + DATA


def show(title, msg):
    try:
        import tkinter
        from tkinter import messagebox
        r = tkinter.Tk(); r.withdraw()
        messagebox.showerror(title, msg)
        r.destroy()
    except Exception:
        print(title + "\n" + msg)


def fail_text(kind, detail):
    """Mensaje bilingue sencillo (no depende de que i18n exista)."""
    zip_hint = ""
    if not FROZEN and ".zip" in BASE.lower():
        zip_hint = "\n\n(La carpeta parece temporal o un ZIP / The folder looks temporary or a ZIP)"
    if kind == "missing":
        return ("Faltan archivos / Missing files:\n\n" + detail +
                "\n\nExtrae TODO el ZIP en una carpeta y ejecuta desde ahi.\n"
                "Extract the WHOLE ZIP into a folder and run it from there." + zip_hint)
    return detail + "\n\nCarpeta / Folder: %s\nPython: %s" % (BASE, sys.version.split()[0]) + zip_hint


def main():
    if not FROZEN:
        os.chdir(BASE)
    missing = [p for p in REQUIRED if not os.path.isfile(os.path.join(BASE, p))]
    if missing:
        show("Tools Omen", fail_text("missing", "\n".join(missing)))
        return
    for name in [m for m in sys.modules if m == "toolsomen" or m.startswith("toolsomen.")]:
        del sys.modules[name]
    sys.path.insert(0, BASE)
    try:
        from toolsomen.gui.app import main as run
    except Exception:
        show("Tools Omen", fail_text("import", traceback.format_exc()))
        return
    run()


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()          # necesario en el .exe (procesos hijo)
    main()

import sys, os, runpy, shutil, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import fake_tk
MB = fake_tk.install()
from toolsomen import i18n, settings
settings._path = lambda: os.path.join(tempfile.gettempdir(), "omen_settings_test.json")
from toolsomen.gui import app as A, render as R

assert not i18n.check_catalogs()
app = A.App()
app.vars["a"].set("X:\\PILL.BIG"); app.flags["trash"] = True; app.log("hola log"); app.select_tab(2)
# menu de idioma: elegir cada uno
app._lang_menu(); labels = [l for l, _c in fake_tk.Menu.last.cmds]; print("menu:", labels)
for label, cmd in fake_tk.Menu.last.cmds:
    cmd()
    code = i18n.get_language()
    assert app.tab == 2 and app.vars["a"].get() == "X:\\PILL.BIG" and app.flags["trash"] is True
    assert "hola log" in app.log_w.get("1.0", "end"), "el log debe conservarse"
    app.select_tab(0); app.cv.snapshot(R.background()).save("/tmp/lang_%s.png" % code); app.select_tab(2)
print("idiomas OK; guardado:", settings.load())
# el idioma persiste
a2 = A.App(); print("reinicio ->", i18n.get_language()); assert i18n.get_language() == "it"
# mensajes del motor traducidos
from toolsomen.core import bigfile as B
for code in i18n.LANGS:
    i18n.set_language(code)
    logs = []
    try: B.read_header("/etc/hostname")
    except Exception as ex: logs.append(str(ex))
    print(code, "|", logs[0][:60])
# el lanzador: instalacion completa y con faltantes
i18n.set_language("es")
root = os.path.join(os.path.dirname(__file__), "..")
sys.argv = ["ToolsOmen.pyw"]
runpy.run_path(os.path.join(root, "ToolsOmen.pyw"), run_name="__main__"); print("lanzador completo: inicia sin errores:", not [c for c in MB.calls if c[0] == "error"])
tmp = tempfile.mkdtemp(); dst = os.path.join(tmp, "ToolsOmen"); shutil.copytree(root, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
os.remove(os.path.join(dst, "toolsomen", "gui", "app.py")); os.remove(os.path.join(dst, "toolsomen", "gui", "__init__.py"))
for m in [m for m in sys.modules if m.startswith("toolsomen")]: del sys.modules[m]
MB.calls.clear(); runpy.run_path(os.path.join(dst, "ToolsOmen.pyw"), run_name="__main__")
print("lanzador con faltantes ->", MB.calls[-1][1][:170].replace("\n", " | "))

# --- simulacion del .exe: sin .py sueltos (solo datos en _MEIPASS)
for m in [m for m in sys.modules if m.startswith("toolsomen")]: del sys.modules[m]
meip = tempfile.mkdtemp()
for sub in ("assets", os.path.join("toolsomen", "data")):
    shutil.copytree(os.path.join(root, sub), os.path.join(meip, sub))
sys.frozen, sys._MEIPASS = True, meip
MB.calls.clear(); runpy.run_path(os.path.join(root, "ToolsOmen.pyw"), run_name="__main__")
print("simulacion .exe (solo datos, sin .py):", "OK" if not MB.calls else MB.calls[-1][1][:120])
del sys.frozen

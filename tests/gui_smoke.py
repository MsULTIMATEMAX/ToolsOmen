import sys, os, time, shutil
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
import fake_tk
MB = fake_tk.install()
from toolsomen.gui import app as A, render as R

app = A.App()
bg = R.background()
for i in range(5):
    app.select_tab(i)
    if i == 0:
        app.vars["a"].set("D:\\Blood Omen\\PS1_PILL.BIG"); app.vars["b"].set("D:\\Blood Omen\\Extraido")
    app._set_progress(62, 100)
    app.cv.snapshot(bg).save("/tmp/gui_tab%d.png" % i)
print("maquetas generadas")

# --- simulacion de clics en casillas: Nombres + Borrar Basura
app.select_tab(0)
def toggle_by(group, value=None):
    return [t for t in app.toggles if t["group"] == group and (value is None or t["value"] == value)][0]
app.cv.fire(toggle_by("naming", "names")["id"], "<ButtonRelease-1>")
assert app.flags["naming"] == "names", app.flags
app.cv.fire(toggle_by("trash")["id"], "<ButtonRelease-1>")
assert app.flags["trash"] is True
print("casillas OK:", app.flags)

# --- flujo real: desempaquetar -> empaquetar con el motor, a traves de la GUI
def pump(timeout=600):
    t0 = time.time()
    while app.worker.is_alive() or not app.q.empty():
        app._poll(); time.sleep(0.02)
        assert time.time() - t0 < timeout
    app._poll()
shutil.rmtree("/tmp/gt", ignore_errors=True); os.makedirs("/tmp/gt")
app.flags.update(naming="hash", trash=False)
app.vars["a"].set("/mnt/user-data/uploads/PS1_PILL.BIG"); app.vars["b"].set("/tmp/gt/out")
app.select_tab(0); app.start(); pump()
print("unpack via GUI:", app.log_w.text.strip().splitlines()[-1])
app.select_tab(1); app.vars["a"].set("/tmp/gt/out"); app.vars["b"].set("/tmp/gt/new.BIG")
app.flags["version"] = "ps1"; app.start(); pump()
print("pack via GUI:", app.log_w.text.strip().splitlines()[-1])
import hashlib
sha = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
print("idéntico al original:", sha("/tmp/gt/new.BIG") == sha("/mnt/user-data/uploads/PS1_PILL.BIG"))
# archivo sin coincidencia -> dialogo de integracion
open("/tmp/gt/out/graphics/NUEVO.tim", "wb").write(open(next(os.path.join("/tmp/gt/out/graphics", f) for f in os.listdir("/tmp/gt/out/graphics") if f.endswith(".tim")), "rb").read())
MB.calls.clear(); app.vars["b"].set("/tmp/gt/new2.BIG"); app.start(); pump()
print("dialogos:", [c[1][:60].replace("\n", " ") for c in MB.calls])
n = os.path.getsize("/tmp/gt/new2.BIG"); print("con archivo nuevo integrado, tamaño:", n)
# cancelacion y validaciones
app.vars["a"].set(""); MB.calls.clear(); app.select_tab(0); app.start(); print("validación:", MB.calls[-1])

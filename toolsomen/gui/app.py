"""Ventana principal de Tools Omen By MsULTIMATEMAX (tkinter + Pillow)."""
import os, sys, time, queue, threading, tempfile
import tkinter as tk
from tkinter import filedialog, messagebox
from PIL import ImageTk

from . import render as R, effects
from .. import APP_NAME, i18n, settings
from ..i18n import tr
from ..core import bigfile as B, convert, bigconv

X0, Y0, W = R.WORK_X, R.WORK_Y, R.WORK_W
TABS = ("tab.unpack", "tab.pack", "tab.patch", "tab.convert", "tab.bigconv")
CONV_MODES = (("tim2png", "TIM2PNG"), ("png2tim", "PNG2TIM"), ("tim2tim", "TIM2TIM"), ("png2png", "PNG2PNG"),
              ("fag2wav", "FAG2WAV"), ("wav2fag", "WAV2FAG"), ("vag2wav", "VAG2WAV"), ("wav2vag", "WAV2VAG"))
RATES = ("auto", 8000, 11025, 16000, 22050, 32000, 44100, 48000)
SIZES = (100, 50, 25, 200, 400)                    # redimension de imagen (%)


class App:
    def __init__(self):
        cfg = settings.load()
        i18n.set_language(cfg.get("lang") or i18n.detect())
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self.root.geometry("%dx%d" % (R.WIN_W, R.WIN_H))
        self.root.resizable(False, False)
        self._set_icon()
        self.cv = tk.Canvas(self.root, width=R.WIN_W, height=R.WIN_H, highlightthickness=0, bd=0)
        self.cv.pack()
        self._imgs = []
        self.vars = {k: tk.StringVar(value="") for k in ("a", "b", "c")}
        self.flags = dict(naming="hash", version="ps1", trash=False, ctim=False, caud=False,
                          conv="tim2png", cplat="ps1", antiglitch=True, origmask=False, rate="auto", size=100)
        self.tab = 0
        self.q = queue.Queue()
        self.worker = None
        self._last_action = None
        self.running = False
        self.cancel_flag = False
        self.apply_all = None
        self.log_text = ""
        self._widgets = []
        self.sounds = effects.Sounds()
        spec = effects.cursor_spec()
        if spec:
            try:
                self.root.configure(cursor=spec)
            except Exception:
                pass
        self._build_all()
        self.root.after(60, self._poll)

    # ------------------------------------------------------------ utilidades
    def _photo(self, key, img):
        """Crea un PhotoImage y lo conserva mientras exista la ventana. Cada
        llamada guarda su propia referencia (nunca se sobrescribe una anterior):
        si Python libera un PhotoImage, Tk borra la imagen aunque un elemento
        del canvas todavia la use."""
        ph = ImageTk.PhotoImage(img)
        self._imgs.append(ph)
        return ph

    def _set_icon(self):
        try:
            ims = R.icon_images()
            self._icons = [ImageTk.PhotoImage(ims[s]) for s in (32, 64)]
            self.root.iconphoto(True, *self._icons)
            if sys.platform.startswith("win"):
                ico = os.path.join(tempfile.gettempdir(), "toolsomen.ico")
                R.save_ico(ico)
                self.root.iconbitmap(ico)
        except Exception:
            pass

    def _label(self, tab, x, y, text, size=10):
        img = self._photo("lb%d%d%s" % (x, y, text), R.gold_text(text, size, True))
        i = self.cv.create_image(x, y, image=img, anchor="nw")
        self.items.setdefault(tab, []).append(i)
        return i

    def _entry(self, tab, x, y, w, key):
        e = tk.Entry(self.root, textvariable=self.vars[key], bg="#0b1416", fg="#f0d27a",
                     insertbackground="#f0d27a", relief="flat", highlightthickness=1,
                     highlightbackground="#8a6a2a", highlightcolor="#e0b04a",
                     font=("Segoe UI", 9), disabledbackground="#0b1416")
        self._widgets.append(e)
        i = self.cv.create_window(x, y, window=e, anchor="nw", width=w, height=20)
        self.items.setdefault(tab, []).append(i)

    def _imgbutton(self, tab, x, y, w, h, text, command, size=11):
        keys = {s: self._photo("bt%s%d%d%s" % (text, x, y, s),
                               R.button(text, w, h, active=(s == "active"), pressed=(s == "down"),
                                        disabled=(s == "off"), size=size))
                for s in ("up", "down", "active", "off")}
        i = self.cv.create_image(x, y, image=keys["up"], anchor="nw")
        info = dict(id=i, keys=keys, enabled=True, active=False)

        def cur():
            return "off" if not info["enabled"] else ("active" if info["active"] else "up")

        def show(state=None):
            self.cv.itemconfigure(i, image=keys[state or cur()])
        def enter(e):
            if info["enabled"]:
                self.sounds.play("over", key=i)
                if not info["active"]:
                    show("active")

        def press(e):
            if info["enabled"]:
                self.sounds.play("click")
                show("down")
        self.cv.tag_bind(i, "<Enter>", enter)
        self.cv.tag_bind(i, "<Leave>", lambda e: show())
        self.cv.tag_bind(i, "<ButtonPress-1>", press)

        def release(e):
            if info["enabled"]:
                show()
                command()
        self.cv.tag_bind(i, "<ButtonRelease-1>", release)
        info["show"] = show
        if tab is not None:
            self.items.setdefault(tab, []).append(i)
        return info

    def _toggle(self, tab, x, y, text, group, value, radio=True):
        t = dict(group=group, value=value, radio=radio)

        def state():
            return (self.flags[group] == value) if radio else bool(self.flags[group])
        t["on"] = self._photo("tg1%s%s%s" % (group, value, radio), R.toggle(True, radio))
        t["off"] = self._photo("tg0%s%s%s" % (group, value, radio), R.toggle(False, radio))
        t["state"] = state
        t["id"] = self.cv.create_image(x, y, image=t["on"] if state() else t["off"], anchor="nw")
        lab = self._label(tab, x + 19, y - 2, text)

        def click(_e):
            self.flags[group] = value if radio else (not self.flags[group])
            self._refresh_toggles()
        for it in (t["id"], lab):
            self.cv.tag_bind(it, "<ButtonRelease-1>", click)
        self.items.setdefault(tab, []).append(t["id"])
        self.toggles.append(t)

    def _dropdown(self, tab, x, y, w, key, items):
        """Desplegable con el mismo estilo que el selector de idioma: boton + menu emergente."""
        cur = self.flags[key]
        label = next((lab for val, lab in items if val == cur), str(cur))
        short = label if len(label) <= 9 else ("%d%%" % cur if isinstance(cur, int) else label[:9])

        def popup():
            m = tk.Menu(self.root, tearoff=0, bg="#0b1416", fg="#f0d27a", activebackground="#7a1010", activeforeground="#ffe9a8")
            for val, lab in items:
                m.add_command(label=("\u2022 " if val == self.flags[key] else "   ") + lab,
                              command=lambda v=val: self._set_flag(key, v))
            try:
                m.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
            finally:
                m.grab_release()
        return self._imgbutton(tab, x, y, w, 20, short, popup, size=9)

    def _set_flag(self, key, value):
        self.flags[key] = value
        self.rebuild()

    def _refresh_toggles(self):
        for t in self.toggles:
            self.cv.itemconfigure(t["id"], image=t["on"] if t["state"]() else t["off"])

    # ------------------------------------------------------------ construccion
    def _build_all(self):
        self.items, self.toggles = {}, []
        self.bg = self._photo("bg", R.background())
        self.cv.create_image(0, 0, image=self.bg, anchor="nw")
        self.tabbtns = []
        for i, key in enumerate(TABS):
            self.tabbtns.append(self._imgbutton(None, X0 + 80 * i, Y0, 80, 24, tr(key),
                                                lambda i=i: self.select_tab(i), size=10))
        self._build_panels()
        self._build_footer()
        self.select_tab(self.tab)

    def rebuild(self):
        """Reconstruye la interfaz (cambio de idioma) conservando el estado."""
        try:
            self.log_text = self.log_w.get("1.0", "end").rstrip("\n")
        except Exception:
            pass
        self.cv.delete("all")
        for w in self._widgets:
            w.destroy()
        self._widgets = []
        self._imgs = []
        self._bar_img = None
        self._build_all()

    def _field(self, tab, y, label, key, kind):
        self._label(tab, X0, y, tr(label))
        w = 292 if kind == "any" else 366
        self._entry(tab, X0, y + 14, w, key)
        if kind == "any":
            self._browse(tab, X0 + 296, y + 14, key, "file_in", tr("b.file"))
            self._browse(tab, X0 + 350, y + 14, key, "dir_in", tr("b.folder"))
        else:
            self._browse(tab, X0 + 374, y + 14, key, kind, "...")

    def _browse(self, tab, x, y, key, kind, text):
        def go():
            if kind == "file_in":
                types = [(tr("d.t_big"), "*.BIG *.big *.SPA *.spa"), (tr("d.t_all"), "*.*")] if tab in (0, 2) else [(tr("d.t_all"), "*.*")]
                p = filedialog.askopenfilename(title=tr("d.pick_file"), filetypes=types)
            elif kind == "file_out":
                p = filedialog.asksaveasfilename(title=tr("d.save_as"), defaultextension=".BIG", initialfile="PILL.BIG",
                                                 filetypes=[(tr("d.t_big"), "*.BIG *.big *.SPA *.spa"), (tr("d.t_all"), "*.*")])
            else:
                p = filedialog.askdirectory(title=tr("d.pick_dir"))
            if p:
                self.vars[key].set(p)
        self._imgbutton(tab, x, y, 26 if text == "..." else 50, 20, text, go, size=10 if text == "..." else 9)

    def _build_panels(self):
        F, T = self._field, self._toggle
        F(0, 182, "f.big_src", "a", "file_in")
        F(0, 220, "f.out_dir", "b", "dir_in")
        T(0, X0 + 2, 264, tr("o.hash"), "naming", "hash")
        T(0, X0 + 202, 264, tr("o.names"), "naming", "names")
        T(0, X0 + 2, 282, tr("o.ctim"), "ctim", True, radio=False)
        T(0, X0 + 202, 282, tr("o.caud"), "caud", True, radio=False)
        T(0, X0 + 2, 300, tr("o.trash"), "trash", True, radio=False)
        F(1, 182, "f.in_dir", "a", "dir_in")
        F(1, 220, "f.save_big", "b", "file_out")
        T(1, X0 + 2, 264, tr("o.ps1"), "version", "ps1")
        T(1, X0 + 202, 264, tr("o.pc"), "version", "pc")
        T(1, X0 + 2, 282, tr("o.antiglitch"), "antiglitch", True, radio=False)
        T(1, X0 + 2, 300, tr("o.trash"), "trash", True, radio=False)
        T(1, X0 + 2, 318, tr("o.origmask"), "origmask", True, radio=False)
        F(2, 178, "f.base_big", "a", "file_in")
        F(2, 214, "f.patch_dir", "b", "dir_in")
        F(2, 250, "f.save_patched", "c", "file_out")
        T(2, X0 + 2, 300, tr("o.trash"), "trash", True, radio=False)
        F(3, 182, "f.in_any", "a", "any")
        F(3, 220, "f.out_dir", "b", "dir_in")
        for n, (mode, lab) in enumerate(CONV_MODES):
            T(3, X0 + 2 + 100 * (n % 4), 264 + 18 * (n // 4), lab, "conv", mode)
        T(3, X0 + 2, 300, tr("o.cps1"), "cplat", "ps1")
        T(3, X0 + 202, 300, tr("o.cpc"), "cplat", "pc")
        self._label(3, X0, 322, tr("o.rate"))
        self._dropdown(3, X0 + 70, 318, 62, "rate", [(r, tr("o.rate_auto") if r == "auto" else str(r)) for r in RATES])
        self._label(3, X0 + 138, 322, tr("o.size"))
        self._dropdown(3, X0 + 202, 318, 62, "size", [(z, tr("o.size_orig") if z == 100 else "%d%%" % z) for z in SIZES])
        F(4, 178, "f.bc_src", "a", "file_in")
        F(4, 214, "f.bc_dst", "b", "file_out")
        F(4, 250, "f.bc_donor", "c", "file_in")
        T(4, X0 + 2, 288, tr("o.trash"), "trash", True, radio=False)          # 6 px mas abajo
        T(4, X0 + 2, 306, tr("o.antiglitch"), "antiglitch", True, radio=False)

    def _build_footer(self):
        self.bar = self.cv.create_image(X0, 346, anchor="nw")
        self._set_progress(*getattr(self, "_prog", (0, 1)))
        self.lang_btn = self._imgbutton(None, X0, 368, 66, 26, i18n.LANGS[i18n.get_language()], self._lang_menu, size=9)
        self.run_btn = self._imgbutton(None, X0 + 74, 368, 108, 26, tr("b.run"), self.start, size=12)
        self.cancel_btn = self._imgbutton(None, X0 + 190, 368, 108, 26, tr("b.cancel"), self.cancel, size=12)
        self.run_btn["enabled"] = not self.running
        self.cancel_btn["enabled"] = self.running
        self.run_btn["show"](); self.cancel_btn["show"]()
        self.log_w = tk.Text(self.root, bg="#070d0f", fg="#d8bd7a", relief="flat", wrap="word",
                             font=("Consolas", 8), highlightthickness=1, highlightbackground="#8a6a2a",
                             insertbackground="#d8bd7a", state="normal")
        self._widgets.append(self.log_w)
        self.cv.create_window(X0, 398, window=self.log_w, anchor="nw", width=W, height=47)
        if self.log_text:
            self.log_w.insert("end", self.log_text + "\n")
            self.log_w.see("end")
        self.log_w.configure(state="disabled")

    def select_tab(self, i):
        self.tab = i
        for t, ids in self.items.items():
            for it in ids:
                self.cv.itemconfigure(it, state="normal" if t == i else "hidden")
        for n, b in enumerate(self.tabbtns):
            b["active"] = (n == i)
            b["show"]()
        self._refresh_toggles()

    # ------------------------------------------------------------ idioma
    def _lang_menu(self):
        m = tk.Menu(self.root, tearoff=0, bg="#0b1416", fg="#f0d27a",
                    activebackground="#7a1010", activeforeground="#ffe9a8")
        cur = i18n.get_language()
        for code, name in i18n.LANGS.items():
            m.add_command(label=("\u2022 " if code == cur else "   ") + name,
                          command=lambda c=code: self.set_language(c))
        try:
            m.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())
        finally:
            m.grab_release()

    def set_language(self, code):
        i18n.set_language(code)
        cfg = settings.load(); cfg["lang"] = code; settings.save(cfg)
        self.rebuild()

    # ------------------------------------------------------------ progreso / log
    def _set_progress(self, i, n, msg=""):
        self._prog = (i, n)
        frac = (i / n) if n else 0
        ph = ImageTk.PhotoImage(R.progress(W, 18, frac, R.percent_label(frac) if (i or n > 1) else ""))
        self.cv.itemconfigure(self.bar, image=ph)
        self._bar_img = ph          # la anterior se libera solo despues de asignar la nueva

    @staticmethod
    def _hms(t):
        return time.strftime("%H:%M:%S", time.localtime(t))

    @staticmethod
    def _dur(sec):
        s = int(round(sec))
        return "%02d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)

    def log(self, text, ts=None):
        """Linea del registro con marca de tiempo [HH:MM:SS]."""
        line = "[%s] %s\n" % (self._hms(ts or time.time()), text)
        self.log_w.configure(state="normal")
        self.log_w.insert("end", line)
        try:                                              # acota el cuadro: conserva las ultimas ~2000 lineas
            if int(self.log_w.index("end-1c").split(".")[0]) > 2400:
                self.log_w.delete("1.0", "401.0")
        except Exception:
            pass
        self.log_w.see("end")
        self.log_w.configure(state="disabled")

    # ------------------------------------------------------------ ejecucion
    def start(self):
        if self.worker and self.worker.is_alive():
            return
        a, b, c = (self.vars[k].get().strip() for k in ("a", "b", "c"))
        tab, f = self.tab, dict(self.flags)
        err = None
        if tab == 0:
            if not os.path.isfile(a): err = "v.src_big"
            elif not b: err = "v.dst_dir"
        elif tab == 1:
            if not os.path.isdir(a): err = "v.in_dir"
            elif not b: err = "v.dst_big"
        elif tab == 4:
            if not os.path.isfile(a): err = "v.src_big"
            elif not b: err = "v.dst_big"
            elif not os.path.isfile(c): err = "v.donor"
        elif tab == 2:
            if not os.path.isfile(a): err = "v.base_big"
            elif not os.path.isdir(b): err = "v.patch_dir"
            elif not c: err = "v.dst_patched"
        else:
            if not os.path.exists(a): err = "v.in_any"
            elif not b: err = "v.dst_dir"
        if err:
            messagebox.showwarning(APP_NAME, tr(err))
            return
        if tab in (1, 2, 4) and os.path.exists(c if tab == 2 else b):
            if not messagebox.askyesno(APP_NAME, tr("v.overwrite")):
                return
        self.cancel_flag = False
        self.apply_all = None
        self.running = True
        self.run_btn["enabled"] = False; self.run_btn["show"]()
        self.cancel_btn["enabled"] = True; self.cancel_btn["show"]()
        self._set_progress(0, 1)
        self.log("--- %s ---" % tr(TABS[tab]))
        self._last_action = None
        self.worker = threading.Thread(target=self._work, args=(tab, a, b, c, f), daemon=True)
        self.worker.start()

    def cancel(self):
        self.cancel_flag = True
        self.log(tr("l.cancelling"))

    def _opts(self, f, platform):
        return B.Options(platform=platform, use_names=(f["naming"] == "names"), delete_trash=f["trash"],
                         convert_tim=f["ctim"], convert_audio=f["caud"], antiglitch=f["antiglitch"], origmask=f["origmask"])

    def _ask(self, path, h):
        """Se llama desde el hilo de trabajo; la pregunta se hace en el hilo de la interfaz."""
        if self.apply_all is not None:
            return self.apply_all
        box = {"ev": threading.Event(), "res": False}
        self.q.put(("ask", path, h, box))
        box["ev"].wait()
        return box["res"]

    def _work(self, tab, a, b, c, f):
        put = self.q.put
        kw = dict(progress=lambda i, n, m="": put(("prog", i, n, m, time.time())), log=lambda t: put(("log", t, time.time())),
                  cancel=lambda: self.cancel_flag)
        t0 = time.time()
        put(("log", tr("l.start", self._hms(t0)), t0))
        try:
            if tab == 0:
                B.unpack(a, b, self._opts(f, "ps1"), **kw)
            elif tab == 1:
                B.pack(a, b, self._opts(f, f["version"]), ask=self._ask, **kw)
            elif tab == 2:
                B.patch(a, b, c, self._opts(f, "ps1"), ask=self._ask, **kw)
            elif tab == 4:
                bigconv.convert_big(a, b, self._opts(f, "ps1"), donor_path=c, **kw)
            else:
                convert.batch_convert(f["conv"], a, b, f["cplat"], rate=(None if f["rate"] == "auto" else int(f["rate"])),
                                      scale=f["size"] / 100.0, **kw)
            res = (True, tr("l.done"))
        except (B.Cancelled, InterruptedError):
            res = (False, tr("l.cancelled"))
        except Exception as ex:
            res = (False, tr("l.error", ex))
        t1 = time.time()
        put(("log", "%s · %s" % (tr("l.end", self._hms(t1)), tr("l.dur", self._dur(t1 - t0))), t1))   # fin - inicio
        put(("done", res[0], res[1]))

    def _poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "prog":
                    self._set_progress(m[1], m[2], m[3])
                    if m[3] and m[3] != self._last_action:             # accion concreta + archivo en curso
                        self._last_action = m[3]
                        self.log(m[3], m[4])
                elif m[0] == "log":
                    self.log(m[1], m[2])
                elif m[0] == "ask":
                    _k, path, h, box = m
                    box["res"] = messagebox.askyesno(APP_NAME, tr("q.unmatched", os.path.basename(path), "%08X" % h))
                    word = tr("q.integrate") if box["res"] else tr("q.skip")
                    if messagebox.askyesno(APP_NAME, tr("q.apply_all", word)):
                        self.apply_all = box["res"]
                    box["ev"].set()
                elif m[0] == "done":
                    self.sounds.play("done")
                    self.log(m[2])
                    if m[1]:
                        self._set_progress(1, 1)
                    self.running = False
                    self.run_btn["enabled"] = True; self.run_btn["show"]()
                    self.cancel_btn["enabled"] = False; self.cancel_btn["show"]()
        except queue.Empty:
            pass
        self.root.after(60, self._poll)

    def run(self):
        self.root.mainloop()


def main():
    App().run()

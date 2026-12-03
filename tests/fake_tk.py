"""tkinter simulado para probar la logica de la GUI sin pantalla y generar
maquetas fieles del diseno (compone las imagenes del Canvas con PIL)."""
import sys, types
from PIL import Image, ImageDraw


class TclError(Exception):
    pass


_LIVE = {}


class PhotoImage:
    _n = 0
    def __init__(self, img):
        PhotoImage._n += 1
        self.img = img; self.name = "pyimage%d" % PhotoImage._n; _LIVE[self.name] = img
    def __del__(self):
        _LIVE.pop(getattr(self, "name", None), None)


class Var:
    def __init__(self, value=""): self.v = value
    def get(self): return self.v
    def set(self, v): self.v = v


class Widget:
    def __init__(self, *a, **k): self.k = k; self.text = ""
    def pack(self, *a, **k): pass
    def configure(self, **k): self.k.update(k)
    def insert(self, _where, text): self.text += text
    def see(self, *_): pass
    def get(self, *_): return self.text
    def destroy(self): pass


class Menu(Widget):
    last = None
    def __init__(self, *a, **k): super().__init__(); self.cmds = []; Menu.last = self
    def add_command(self, label="", command=None): self.cmds.append((label, command))
    def tk_popup(self, x, y): pass
    def grab_release(self): pass


class Canvas(Widget):
    def __init__(self, root, **k):
        super().__init__(); self.items = {}; self.n = 0; self.binds = {}
    def _new(self, kind, **d):
        self.n += 1; d.update(kind=kind, state="normal"); self.items[self.n] = d; return self.n
    def _name(self, image): return None if image is None else image.name
    def create_image(self, x, y, image=None, anchor="nw"):
        return self._new("img", x=x, y=y, image=self._name(image))
    def create_window(self, x, y, window=None, anchor="nw", width=0, height=0):
        return self._new("win", x=x, y=y, window=window, w=width, h=height)
    def itemconfigure(self, i, **k):
        it = self.items[i]
        if it["kind"] == "img" and it["image"] is not None and it["image"] not in _LIVE:
            raise TclError('image "%s" doesn\'t exist' % it["image"])
        if "image" in k: k["image"] = self._name(k["image"])
        it.update(k)
    def delete(self, what): self.items.clear(); self.binds.clear()
    def tag_bind(self, i, ev, fn): self.binds[(i, ev)] = fn
    def fire(self, i, ev): self.binds[(i, ev)](None)
    def snapshot(self, bg):
        out = bg.copy(); d = ImageDraw.Draw(out)
        for it in self.items.values():
            if it["state"] != "normal": continue
            if it["kind"] == "img" and it["image"] is not None:
                if it["image"] not in _LIVE: raise TclError('image "%s" doesn\'t exist' % it["image"])
                im = _LIVE[it["image"]]
                if im.size == (640, 480): continue
                out.alpha_composite(im.convert("RGBA"), (it["x"], it["y"]))
            elif it["kind"] == "win":
                d.rectangle([it["x"], it["y"], it["x"] + it["w"] - 1, it["y"] + it["h"] - 1], fill=(11, 20, 22, 255), outline=(138, 106, 42, 255))
        return out


class Tk:
    def __init__(self): self.afters = []; self.title_ = ""
    def title(self, t): self.title_ = t
    def geometry(self, g): self.geom = g
    def resizable(self, *a): pass
    def iconphoto(self, *a): pass
    def iconbitmap(self, *a): pass
    def after(self, ms, fn): self.afters.append(fn)
    def mainloop(self): pass
    def configure(self, **k): pass
    config = configure
    def withdraw(self): pass
    def destroy(self): pass
    def winfo_pointerx(self): return 0
    def winfo_pointery(self): return 0


class _MB:
    calls = []
    answers = {}
    @classmethod
    def askyesno(cls, title, msg): cls.calls.append(("askyesno", msg)); return True
    @classmethod
    def showwarning(cls, title, msg): cls.calls.append(("warn", msg))
    @classmethod
    def showerror(cls, title, msg): cls.calls.append(("error", msg))


def install():
    tk = types.ModuleType("tkinter")
    tk.Tk, tk.Canvas, tk.Entry, tk.Text, tk.StringVar, tk.Menu = Tk, Canvas, Widget, Widget, Var, Menu
    fd = types.ModuleType("tkinter.filedialog")
    fd.askopenfilename = fd.asksaveasfilename = fd.askdirectory = lambda **k: ""
    mb = types.ModuleType("tkinter.messagebox")
    mb.askyesno, mb.showwarning, mb.showerror = _MB.askyesno, _MB.showwarning, _MB.showerror
    tk.filedialog, tk.messagebox = fd, mb
    sys.modules.update({"tkinter": tk, "tkinter.filedialog": fd, "tkinter.messagebox": mb})
    import PIL
    it = types.ModuleType("PIL.ImageTk"); it.PhotoImage = PhotoImage
    sys.modules["PIL.ImageTk"] = it; PIL.ImageTk = it
    return _MB

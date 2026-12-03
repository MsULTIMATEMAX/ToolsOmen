"""El multiproceso (spawn, como en Windows) debe dar la misma salida que el modo serie."""
import sys, os, time, shutil, hashlib, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from toolsomen.core import bigfile as B, convert


def main(ps1):
    tmp = tempfile.mkdtemp(prefix="omen_p_"); src = os.path.join(tmp, "in"); os.makedirs(src)
    pl, ents = B.read_header(ps1); f = open(ps1, "rb"); n = 0
    for h, s, o in ents:
        if B.NAMES[h].endswith(".fag") and n < 8:
            f.seek(o); open(os.path.join(src, "%08X.fag" % h), "wb").write(f.read(s)); n += 1
    res = {}
    for w in ("1", "2"):
        os.environ["TOOLSOMEN_WORKERS"] = w
        out = os.path.join(tmp, "o" + w); t = time.time(); lg = []
        convert.batch_convert("fag2wav", src, out, "ps1", log=lg.append)
        res[w] = {x: hashlib.md5(open(os.path.join(out, x), "rb").read()).hexdigest() for x in sorted(os.listdir(out))}
        print("procesos", w, "->", len(res[w]), "WAV en %.1fs" % (time.time() - t))
    ok = res["1"] == res["2"] and len(res["1"]) == n
    print("misma salida con 1 y con 2 procesos:", ok)
    shutil.rmtree(tmp, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))

"""Procesamiento en varios nucleos (multiprocessing, contexto 'spawn' como en
Windows). Cada tarea es independiente: conversiones de audio, TIM<->PNG,
redimensionados. Si solo hay un nucleo o una tarea, se ejecuta en serie."""
import os, threading
import multiprocessing as mp


class Cancelled(Exception):
    pass


def default_workers():
    try:
        env = int(os.environ.get("TOOLSOMEN_WORKERS", "0"))
    except ValueError:
        env = 0
    return env if env > 0 else max(1, min(os.cpu_count() or 1, 8))


def run(func, tasks, progress=None, cancel=None, workers=None, labels=None):
    """Aplica func a cada tarea y devuelve la lista de resultados EN ORDEN.
    progress(hechas, total[, etiqueta]); cancel() -> bool. Esta variante necesita la lista de tareas
    porque las agrupa por lotes entre procesos (acelera); el desempaquetado usa Pipeline (sin lista)."""
    n = len(tasks)
    out = [None] * n
    w = workers or default_workers()
    if w <= 1 or n <= 1:
        for i, t in enumerate(tasks):
            if cancel and cancel():
                raise Cancelled()
            out[i] = func(t)
            if progress:
                progress(i + 1, n, labels[i] if labels else "")
        return out
    pool = mp.get_context("spawn").Pool(min(w, n))
    try:
        for i, r in enumerate(pool.imap(func, tasks, 1)):
            out[i] = r
            if progress:
                progress(i + 1, n, labels[i] if labels else "")
            if cancel and cancel():
                raise Cancelled()
        pool.close()
        pool.join()
    except BaseException:
        pool.terminate()
        raise
    return out


class Pipeline:
    """Paralelismo en streaming: las tareas se envian segun se generan y como mucho `window` estan en
    vuelo a la vez, asi que no se acumula ninguna lista ni cola de tareas (desempaquetado)."""

    def __init__(self, func, on_result, workers=None, window=None):
        self.func, self.on_result = func, on_result
        w = workers or default_workers()
        self.serial = w <= 1
        if not self.serial:
            self.pool = mp.get_context("spawn").Pool(w)
            self.sem = threading.BoundedSemaphore(window or w * 2)

    def submit(self, task, label=""):
        if self.serial:
            self.on_result(label, self.func(task))
            return

        def ok(res):
            self.sem.release()
            self.on_result(label, res)

        def bad(exc):
            self.sem.release()
            self.on_result(label, ("err", str(exc)))
        self.sem.acquire()
        self.pool.apply_async(self.func, (task,), callback=ok, error_callback=bad)

    def finish(self):
        if not self.serial:
            self.pool.close()
            self.pool.join()

    def abort(self):
        if not self.serial:
            self.pool.terminate()

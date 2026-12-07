"""Ponto de entrada do GTIN Capture Pro v10."""
from __future__ import annotations

import ctypes
import multiprocessing
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

MUTEX_NAME = "GTINCaptureProV10"
ERROR_ALREADY_EXISTS = 183


def _single_instance() -> bool:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    globals()["_MUTEX"] = handle  # manter vivo
    return ctypes.get_last_error() != ERROR_ALREADY_EXISTS


def _bring_existing_to_front() -> None:
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, "Oriontax - GTIN")
    if hwnd:
        user32.ShowWindow(hwnd, 9)
        user32.SetForegroundWindow(hwnd)


def selftest(image: Path, out: Path, timeout: float = 60.0) -> int:
    """Verificação do build: lê uma imagem pelo processo do motor e grava o resultado em JSON.

    Uso: GTINCapturePro.exe --selftest foto.jpg resultado.json   (0 = leu, 1 = não leu, 2 = erro)
    """
    import io
    import json
    import time

    from PIL import Image

    from gtin_capture.engine.worker import EngineWorker

    def write(data: dict) -> None:
        Path(out).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    try:
        with Image.open(image) as im:
            buf = io.BytesIO()
            im.convert("RGB").save(buf, "PNG")
    except Exception as exc:
        write({"status": "error", "message": str(exc), "codes": []})
        return 2
    worker = EngineWorker()
    worker.start()
    try:
        worker.submit(1, buf.getvalue(), "full")
        end = time.time() + timeout
        while time.time() < end:
            got = worker.poll()
            if got:
                _, res = got
                write({"status": res.status, "codes": [r.code for r in res.reads],
                       "confidence": [r.confidence for r in res.reads], "elapsed": res.elapsed})
                return 0 if res.status == "ok" else 1
            time.sleep(0.05)
        write({"status": "error", "message": "tempo esgotado", "codes": []})
        return 2
    finally:
        worker.stop()


def main() -> None:
    multiprocessing.freeze_support()
    if len(sys.argv) == 4 and sys.argv[1] == "--selftest":
        sys.exit(selftest(Path(sys.argv[2]), Path(sys.argv[3])))
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # coordenadas do Tk = pixels reais da tela
    except Exception:
        pass
    if not _single_instance():
        _bring_existing_to_front()
        return

    from gtin_capture.platform.power import disable_power_throttling
    from gtin_capture.storage.logsetup import setup_logging

    disable_power_throttling()
    from gtin_capture.ui.app import GTINApp

    setup_logging()
    try:
        from tkinterdnd2 import TkinterDnD
        root = TkinterDnD.Tk()
    except Exception:
        import tkinter as tk
        root = tk.Tk()
    GTINApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()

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


def main() -> None:
    multiprocessing.freeze_support()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # coordenadas do Tk = pixels reais da tela
    except Exception:
        pass
    if not _single_instance():
        _bring_existing_to_front()
        return

    from gtin_capture.storage.logsetup import setup_logging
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

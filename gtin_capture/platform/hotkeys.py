"""Atalhos globais com RegisterHotKey (não é hook de teclado: não vê outras teclas)."""
from __future__ import annotations

import ctypes
import logging
import queue
import threading
from ctypes import wintypes

WM_HOTKEY = 0x0312
WM_QUIT = 0x0012
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_F7, VK_F8, VK_F9 = 0x76, 0x77, 0x78
ERROR_HOTKEY_ALREADY_REGISTERED = 1409

# id -> (modificadores, tecla, rótulo, evento)
HOTKEYS = {
    1: (0, VK_F7, "F7", "clipboard_image"),
    2: (0, VK_F8, "F8", "scan_screen"),
    3: (MOD_CONTROL, VK_F8, "Ctrl+F8", "scan_region"),
    4: (0, VK_F9, "F9", "cancel"),
}
log = logging.getLogger("gtin.hotkeys")


class HotkeyManager:
    def __init__(self, event_queue: "queue.Queue[str]") -> None:
        self.events = event_queue
        self._user32 = ctypes.WinDLL("user32", use_last_error=True)
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u = self._user32
        u.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
        u.RegisterHotKey.restype = wintypes.BOOL
        u.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        u.UnregisterHotKey.restype = wintypes.BOOL
        u.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
        u.GetMessageW.restype = wintypes.BOOL
        u.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.PostThreadMessageW.restype = wintypes.BOOL
        self._last_error = ctypes.get_last_error
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._ready = threading.Event()
        self._errors: list[str] = []
        self._registered: list[int] = []

    def _register(self, hotkey_id: int, modifiers: int, vk: int, label: str) -> str | None:
        ctypes.set_last_error(0)
        if self._user32.RegisterHotKey(None, hotkey_id, modifiers | MOD_NOREPEAT, vk):
            self._registered.append(hotkey_id)
            return None
        err = self._last_error()
        if err == ERROR_HOTKEY_ALREADY_REGISTERED:
            return f"{label} já está registrado por outro programa ou por outra instância do GTIN Capture."
        return f"Não foi possível registrar {label} (erro do Windows {err})."

    def _main(self) -> None:
        self._thread_id = self._kernel32.GetCurrentThreadId()
        for hid, (mods, vk, label, _event) in HOTKEYS.items():
            err = self._register(hid, mods, vk, label)
            if err:
                self._errors.append(err)
        self._ready.set()
        msg = wintypes.MSG()
        while self._user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_HOTKEY and int(msg.wParam) in HOTKEYS:
                self.events.put(HOTKEYS[int(msg.wParam)][3])
        for hid in self._registered:
            self._user32.UnregisterHotKey(None, hid)
        self._registered.clear()

    def start(self) -> list[str]:
        """Registra os atalhos numa thread própria. Devolve mensagens de erro (vazio = tudo certo)."""
        if self._thread and self._thread.is_alive():
            return list(self._errors)
        self._ready.clear()
        self._errors = []
        self._thread = threading.Thread(target=self._main, name="hotkeys", daemon=True)
        self._thread.start()
        self._ready.wait(3)
        return list(self._errors)

    def stop(self) -> None:
        if self._thread and self._thread.is_alive() and self._thread_id:
            self._user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            self._thread.join(2)

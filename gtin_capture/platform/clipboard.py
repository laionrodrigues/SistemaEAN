"""Área de transferência: texto (win32) e imagem (Pillow)."""
from __future__ import annotations

import ctypes
import logging
import os
import time
from ctypes import wintypes
from pathlib import Path

from PIL import Image, ImageGrab

from ..imageio import ImageTooLarge, load_image, normalize

SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff"}
log = logging.getLogger("gtin.clipboard")


CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_user32.OpenClipboard.argtypes = [wintypes.HWND]
_user32.OpenClipboard.restype = wintypes.BOOL
_user32.CloseClipboard.restype = wintypes.BOOL
_user32.EmptyClipboard.restype = wintypes.BOOL
_user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
_user32.IsClipboardFormatAvailable.restype = wintypes.BOOL
_user32.GetClipboardData.argtypes = [wintypes.UINT]
_user32.GetClipboardData.restype = wintypes.HANDLE
_user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
_user32.SetClipboardData.restype = wintypes.HANDLE
_kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
_kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
_kernel32.GlobalLock.restype = ctypes.c_void_p
_kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
_kernel32.GlobalUnlock.restype = wintypes.BOOL
_kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
_kernel32.GlobalFree.restype = wintypes.HGLOBAL
_user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
_user32.GetOpenClipboardWindow.restype = wintypes.HWND


def sequence_number() -> int:
    """Muda a cada cópia no Windows; permite checar o Ctrl+C sem abrir a área de transferência."""
    return int(_user32.GetClipboardSequenceNumber())


def _open() -> bool:
    for _ in range(60):  # até ~1,2 s: outros programas também abrem a área de transferência
        if _user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    _log_busy()
    return False


_last_busy_log = 0.0


def _log_busy() -> None:
    """Registra (no máximo 1x por minuto) quem está segurando a área de transferência."""
    global _last_busy_log
    now = time.monotonic()
    if now - _last_busy_log < 60 and _last_busy_log:
        return
    _last_busy_log = now
    err = ctypes.get_last_error()
    hwnd = _user32.GetOpenClipboardWindow()
    owner_pid = wintypes.DWORD(0)
    if hwnd:
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner_pid))
    log.warning("área de transferência ocupada há >1,2 s (erro %s, janela %s, pid %s, este pid %s)",
                err, hwnd or "nenhuma", owner_pid.value or "?", os.getpid())


def get_clipboard_text() -> str | None:
    if not _open():
        return None
    try:
        if not _user32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            return None
        handle = _user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return None
        ptr = _kernel32.GlobalLock(handle)
        if not ptr:
            return None
        try:
            return ctypes.wstring_at(ptr)
        finally:
            _kernel32.GlobalUnlock(handle)
    finally:
        _user32.CloseClipboard()


def set_clipboard_text(text: str) -> None:
    data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    handle = _kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
    if not handle:
        raise MemoryError("GlobalAlloc falhou")
    ptr = _kernel32.GlobalLock(handle)
    ctypes.memmove(ptr, data, size)
    _kernel32.GlobalUnlock(handle)
    if not _open():
        _kernel32.GlobalFree(handle)
        raise OSError("área de transferência ocupada")
    try:
        _user32.EmptyClipboard()
        if not _user32.SetClipboardData(CF_UNICODETEXT, handle):
            _kernel32.GlobalFree(handle)
            raise OSError("SetClipboardData falhou")
    finally:
        _user32.CloseClipboard()


def _grab():
    return ImageGrab.grabclipboard()


def get_clipboard_image() -> Image.Image | None:
    """Imagem copiada (ex.: 'Copiar imagem' no navegador) ou 1º arquivo de imagem copiado no Explorer.

    Já vem com a rotação do celular aplicada e reduzida a 40 MP. Levanta ImageTooLarge se o arquivo
    copiado for grande demais para abrir com segurança.
    """
    try:
        data = _grab()
    except Image.DecompressionBombError as exc:
        raise ImageTooLarge(str(exc)) from exc
    except Exception:
        log.exception("falha ao ler imagem da área de transferência")
        return None
    if isinstance(data, Image.Image):
        return normalize(data)
    if isinstance(data, list):
        for name in data:
            p = Path(name)
            if p.suffix.lower() in SUPPORTED_EXTENSIONS and p.is_file():
                try:
                    return load_image(p)
                except ImageTooLarge:
                    raise
                except Exception:
                    log.exception("arquivo copiado não pôde ser aberto")
    return None

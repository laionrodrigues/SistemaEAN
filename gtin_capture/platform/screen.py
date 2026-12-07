"""Captura do monitor sob o ponteiro (mss)."""
from __future__ import annotations

import ctypes
from ctypes import wintypes

import mss
from PIL import Image


def monitor_at(monitors: list[dict], x: int, y: int) -> dict:
    """Monitor que contém o ponto (aceita coordenadas negativas). Senão, o primeiro."""
    for m in monitors:
        if m["left"] <= x < m["left"] + m["width"] and m["top"] <= y < m["top"] + m["height"]:
            return m
    return monitors[0]


def pointer_position() -> tuple[int, int]:
    pt = wintypes.POINT()
    ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def grab_monitor_under_pointer() -> tuple[Image.Image, dict]:
    x, y = pointer_position()
    with mss.mss() as sct:
        mon = dict(monitor_at(sct.monitors[1:], x, y))
        shot = sct.grab(mon)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
    return img, {k: mon[k] for k in ("left", "top", "width", "height")}


class _MonitorInfo(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]


def work_area_at(x: int, y: int) -> tuple[int, int, int, int]:
    """Área útil (sem a barra de tarefas) do monitor que contém o ponto: (esq, topo, dir, baixo)."""
    user32 = ctypes.windll.user32
    user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
    user32.MonitorFromPoint.restype = wintypes.HMONITOR
    hmon = user32.MonitorFromPoint(wintypes.POINT(x, y), 2)  # MONITOR_DEFAULTTONEAREST
    info = _MonitorInfo()
    info.cbSize = ctypes.sizeof(_MonitorInfo)
    user32.GetMonitorInfoW(hmon, ctypes.byref(info))
    r = info.rcWork
    return r.left, r.top, r.right, r.bottom


def place_dialog(work: tuple[int, int, int, int], pointer: tuple[int, int], size: tuple[int, int]) -> tuple[int, int]:
    """Centraliza a janela no ponteiro, sem sair da área útil do monitor do ponteiro."""
    left, top, right, bottom = work
    w, h = size
    x = min(max(pointer[0] - w // 2, left), right - w)
    y = min(max(pointer[1] - h // 2, top), bottom - h)
    return max(x, left), max(y, top)

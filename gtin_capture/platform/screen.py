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

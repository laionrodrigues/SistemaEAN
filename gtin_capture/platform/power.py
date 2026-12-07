"""Impede o Windows de rebaixar o processo para o "modo de eficiência" (núcleos lentos).

Em CPUs híbridas (Intel 12ª geração em diante), um processo em segundo plano é jogado para os
núcleos de eficiência depois de alguns segundos; o OCR ficava 5–10x mais lento. O motor de leitura
sempre roda em segundo plano, então desligamos isso para ele e para a interface.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

PROCESS_POWER_THROTTLING_CURRENT_VERSION = 1
PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 0x1
ProcessPowerThrottling = 4


class _State(ctypes.Structure):
    _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]


def disable_power_throttling() -> bool:
    if sys.platform != "win32":
        return False
    try:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k.SetProcessInformation.restype = wintypes.BOOL
        k.GetCurrentProcess.restype = wintypes.HANDLE
        st = _State(PROCESS_POWER_THROTTLING_CURRENT_VERSION, PROCESS_POWER_THROTTLING_EXECUTION_SPEED, 0)
        return bool(k.SetProcessInformation(k.GetCurrentProcess(), ProcessPowerThrottling, ctypes.byref(st), ctypes.sizeof(st)))
    except Exception:
        return False

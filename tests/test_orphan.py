"""O processo do motor não pode ficar órfão se o app for encerrado à força."""
import ctypes
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")

PARENT = '''
import sys, time
sys.path.insert(0, {root!r})
import io
from PIL import Image
from gtin_capture.engine.worker import EngineWorker
if __name__ == "__main__":
    w = EngineWorker(); w.start()
    buf = io.BytesIO(); Image.new("RGB", (200, 100), "white").save(buf, "PNG")
    w.submit(1, buf.getvalue(), "full")
    while w.poll() is None:  # motor aquecido e parado esperando o próximo pedido
        time.sleep(0.1)
    print(w._proc.pid, flush=True)
    time.sleep(120)
'''


def _alive(pid: int) -> bool:
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x00100000 | 0x1000, False, pid)  # SYNCHRONIZE | QUERY_LIMITED
    if not h:
        return False
    try:
        return k.WaitForSingleObject(h, 0) == 0x102  # WAIT_TIMEOUT = ainda rodando
    finally:
        k.CloseHandle(h)


def test_engine_exits_when_app_is_killed(tmp_path):
    script = tmp_path / "parent.py"
    script.write_text(PARENT.format(root=str(Path(__file__).resolve().parents[1])), encoding="utf-8")
    parent = subprocess.Popen([sys.executable, str(script)], stdout=subprocess.PIPE, text=True)
    child = int(parent.stdout.readline())
    assert _alive(child)
    parent.kill()
    parent.wait()
    end = time.time() + 15
    while _alive(child) and time.time() < end:
        time.sleep(0.2)
    alive = _alive(child)
    if alive:
        subprocess.run(["taskkill", "/PID", str(child), "/F"], capture_output=True)
    assert not alive, "motor ficou órfão"

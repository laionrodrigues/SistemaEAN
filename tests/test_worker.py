import io
import time

import pytest

from gtin_capture.engine.worker import EngineWorker
from tests.helpers import scene


def _png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def _wait(worker, timeout):
    end = time.time() + timeout
    while time.time() < end:
        got = worker.poll()
        if got:
            return got
        time.sleep(0.05)
    return None


@pytest.fixture
def worker():
    w = EngineWorker()
    w.start()
    yield w
    w.stop()


def test_worker_reads(worker):
    worker.submit(1, _png(scene()), "full")
    assert worker.busy
    job, res = _wait(worker, 90)
    assert job == 1 and res.status == "ok" and res.reads[0].code == "7891000315507"
    assert not worker.busy


def test_worker_cancel_kills(monkeypatch):
    monkeypatch.setenv("GTIN_TEST_SLOW_SCAN", "60")
    w = EngineWorker()
    w.start()
    try:
        w.submit(7, _png(scene()), "full")
        time.sleep(0.5)
        t0 = time.time()
        w.cancel("timeout")
        job, res = _wait(w, 5)
        assert job == 7 and res.status == "timeout"
        assert time.time() - t0 < 3
        assert not w.busy
        monkeypatch.delenv("GTIN_TEST_SLOW_SCAN")
        w.cancel("cancelled")  # sem leitura em andamento: não faz nada
        w._restart()  # novo processo sem a variável de teste
        w.submit(8, _png(scene()), "full")
        job, res = _wait(w, 90)
        assert job == 8 and res.status == "ok"
    finally:
        w.stop()

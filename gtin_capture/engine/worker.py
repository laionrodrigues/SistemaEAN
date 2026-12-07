"""Processo do motor de leitura: pode ser encerrado de verdade (F9 / tempo limite)."""
from __future__ import annotations

import io
import logging
import multiprocessing as mp
import os
import queue
import time
from typing import Literal

from .types import ScanResult

log = logging.getLogger("gtin.worker")


def _child_main(jobs: "mp.Queue", results: "mp.Queue") -> None:
    from PIL import Image

    from ..platform.power import disable_power_throttling
    from .ocr import get_engine
    from .pipeline import scan

    disable_power_throttling()  # o motor roda em segundo plano: sem isto o Windows o põe nos núcleos lentos

    try:
        get_engine()  # aquecimento: a primeira leitura não paga o carregamento do OCR
    except Exception:
        pass
    slow = float(os.environ.get("GTIN_TEST_SLOW_SCAN", "0") or 0)
    parent = mp.parent_process()
    while True:
        try:
            job = jobs.get(timeout=1.0)
        except queue.Empty:
            if parent is not None and not parent.is_alive():
                return  # o app foi encerrado (até à força): o motor não pode ficar órfão
            continue
        if job is None:
            return
        job_id, png, mode = job
        results.put((job_id, "started"))  # o relógio do tempo limite começa aqui, depois do aquecimento
        try:
            if slow:
                time.sleep(slow)
            with Image.open(io.BytesIO(png)) as im:
                img = im.convert("RGB")
            result = scan(img, mode, lambda: False)
        except Exception as exc:  # noqa: BLE001
            result = ScanResult("error", [], 0.0, f"Erro na leitura: {exc}")
        results.put((job_id, result))


class EngineWorker:
    def __init__(self) -> None:
        self._ctx = mp.get_context("spawn")
        self._proc = None
        self._jobs = None
        self._results = None
        self._current: int | None = None
        self._started_at: float | None = None
        self._pending: list[tuple[int, ScanResult]] = []

    @property
    def busy(self) -> bool:
        return self._current is not None

    def running_for(self) -> float | None:
        """Segundos desde que o processo do motor começou a ler o job atual (None se ainda não começou)."""
        self._drain_started()
        if self._current is None or self._started_at is None:
            return None
        return time.monotonic() - self._started_at

    def _drain_started(self) -> None:
        """Consome avisos de início; guarda resultados em _pending para o poll()."""
        if self._results is None:
            return
        while True:
            try:
                job_id, payload = self._results.get_nowait()
            except queue.Empty:
                return
            if job_id != self._current:
                continue  # resposta de um job já cancelado
            if payload == "started":
                self._started_at = time.monotonic()
            else:
                self._current = None
                self._started_at = None
                self._pending.append((job_id, payload))

    def start(self) -> None:
        self._jobs = self._ctx.Queue()
        self._results = self._ctx.Queue()
        self._proc = self._ctx.Process(target=_child_main, args=(self._jobs, self._results),
                                       name="gtin-engine", daemon=True)
        self._proc.start()

    def _kill(self) -> None:
        if self._proc is not None and self._proc.is_alive():
            self._proc.terminate()
            self._proc.join(2)
        for q in (self._jobs, self._results):
            if q is not None:
                q.cancel_join_thread()
                q.close()
        self._proc = self._jobs = self._results = None

    def _restart(self) -> None:
        self._kill()
        self.start()

    def submit(self, job_id: int, image_png: bytes, mode: str) -> None:
        if self._proc is None or not self._proc.is_alive():
            self._restart()
        self._current = job_id
        self._started_at = None
        self._jobs.put((job_id, image_png, mode))

    def poll(self) -> tuple[int, ScanResult] | None:
        self._drain_started()
        if self._pending:
            return self._pending.pop(0)
        if self._current is not None and (self._proc is None or not self._proc.is_alive()):
            job_id = self._current
            self._current = None
            self._started_at = None
            log.error("processo do motor terminou inesperadamente")
            self._restart()
            return job_id, ScanResult("error", [], 0.0, "O motor de leitura parou; tente de novo.")
        return None

    def cancel(self, reason: Literal["cancelled", "timeout"]) -> None:
        if self._current is None:
            return
        job_id, self._current = self._current, None
        self._started_at = None
        self._restart()
        self._pending.append((job_id, ScanResult(reason, [], 0.0)))

    def stop(self) -> None:
        if self._jobs is not None and self._proc is not None and self._proc.is_alive():
            try:
                self._jobs.put(None)
                self._proc.join(1)
            except Exception:
                pass
        self._kill()
        self._current = None

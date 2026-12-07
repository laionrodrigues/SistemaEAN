"""Mede um leitor de GTIN num conjunto rotulado (pasta com labels.csv).

Uso: python tools/benchmark.py --data testdata/synthetic --engine v10|97 [--report saida.md]
"""
from __future__ import annotations

import argparse
import csv
import os
import platform
import statistics
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Callable

from PIL import Image

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gtin_capture.engine.gtin import normalize14  # noqa: E402
from gtin_capture.engine.types import ScanResult  # noqa: E402

CATEGORIES = ["correct_high", "correct_medium", "wrong_high", "wrong_medium",
              "not_found", "ambiguous", "correct_none"]


def _hardware() -> str:
    ram = ""
    try:
        import ctypes

        class _Mem(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = _Mem()
        m.dwLength = ctypes.sizeof(_Mem)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        ram = f", {m.ullTotalPhys / 2**30:.1f} GB RAM"
    except Exception:
        pass
    return f"{platform.processor() or platform.machine()}, {os.cpu_count()} núcleos lógicos{ram}"


def classify(expected: str, result: ScanResult | str | None) -> str:
    if isinstance(result, ScanResult):
        if result.status == "ambiguous":
            return "ambiguous"
        if result.status != "ok" or not result.reads:
            return "correct_none" if not expected else "not_found"
        code, conf = result.reads[0].code, result.reads[0].confidence
    elif result:
        code, conf = result, "high"
    else:
        return "correct_none" if not expected else "not_found"
    ok = bool(expected) and normalize14(code) == normalize14(expected)
    return f"{'correct' if ok else 'wrong'}_{conf}"


def _aggregate(rows: list[dict], outcomes: list[tuple[str, float]]) -> dict:
    total: Counter = Counter()
    by_diff: dict[str, Counter] = defaultdict(Counter)
    times = [dt for _, dt in outcomes]
    details = []
    for row, (cat, dt) in zip(rows, outcomes):
        total[cat] += 1
        by_diff[row.get("difficulty", "")][cat] += 1
        details.append((row["file"], row["gtin"], cat, dt))
    return {
        "n": len(rows),
        "total": {c: total.get(c, 0) for c in CATEGORIES},
        "by_difficulty": {d: {c: cnt.get(c, 0) for c in CATEGORIES} for d, cnt in by_diff.items()},
        "elapsed_mean": statistics.mean(times) if times else 0.0,
        "elapsed_p95": sorted(times)[int(0.95 * (len(times) - 1))] if times else 0.0,
        "hardware": _hardware(),
        "details": details,
    }


def _rows(dataset: Path) -> list[dict]:
    with open(Path(dataset) / "labels.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _measure(scanner, path: Path, expected: str) -> tuple[str, float]:
    with Image.open(path) as im:
        img = im.convert("RGB")
    t0 = time.perf_counter()
    result = scanner(img)
    return classify(expected, result), time.perf_counter() - t0


def run(dataset: Path, scanner: Callable[[Image.Image], ScanResult | str | None]) -> dict:
    rows = _rows(dataset)
    return _aggregate(rows, [_measure(scanner, Path(dataset) / r["file"], r["gtin"]) for r in rows])


_ENGINE_CACHE: dict = {}


def _scan_one(args: tuple[str, str, str]) -> tuple[str, float]:
    engine, path, expected = args
    if engine not in _ENGINE_CACHE:
        _ENGINE_CACHE[engine] = _scanner(engine)
    return _measure(_ENGINE_CACHE[engine], Path(path), expected)


def run_engine(dataset: Path, engine: str, jobs: int = 1) -> dict:
    """Roda um motor pelo nome; com jobs > 1 usa vários processos (o tempo por imagem fica menos fiel)."""
    rows = _rows(dataset)
    args = [(engine, str(Path(dataset) / r["file"]), r["gtin"]) for r in rows]
    if jobs <= 1:
        outcomes = [_scan_one(a) for a in args]
    else:
        import multiprocessing as mp
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(max_workers=jobs, mp_context=mp.get_context("spawn")) as ex:
            outcomes = list(ex.map(_scan_one, args, chunksize=4))
    return _aggregate(rows, outcomes)


def emit(md: str, path: Path | None) -> None:
    """Grava o relatório primeiro; depois imprime sem quebrar em consoles cp1252."""
    if path:
        Path(path).write_text(md, encoding="utf-8")
    enc = getattr(sys.stdout, "encoding", None) or "utf-8"
    sys.stdout.write(md.encode(enc, errors="replace").decode(enc))
    sys.stdout.flush()


def to_markdown(report: dict, title: str) -> str:
    lines = [f"# {title}", "", f"Imagens: {report['n']} · Hardware: {report['hardware']}",
             f"Tempo médio: {report['elapsed_mean']:.2f} s · p95: {report['elapsed_p95']:.2f} s", "",
             "| Grupo | " + " | ".join(CATEGORIES) + " | acerto % |",
             "|---|" + "---|" * (len(CATEGORIES) + 1)]
    groups = [("total", report["total"])] + sorted(report["by_difficulty"].items())
    for name, c in groups:
        n = sum(c.values())
        acc = 100 * (c["correct_high"] + c["correct_medium"] + c["correct_none"]) / n if n else 0
        lines.append(f"| {name} | " + " | ".join(str(c[k]) for k in CATEGORIES) + f" | {acc:.1f} |")
    wrong = [d for d in report["details"] if d[2].startswith("wrong")]
    if wrong:
        lines += ["", "## Leituras erradas", ""] + [f"- {f}: esperado `{g or '(nenhum)'}` → {c}" for f, g, c, _ in wrong]
    return "\n".join(lines) + "\n"


def _scanner(engine: str):
    if engine == "fake":
        return lambda img: None
    if engine == "97":
        from tools.baseline_97 import scan_97
        return scan_97
    from gtin_capture.engine.pipeline import scan
    from gtin_capture.platform.power import disable_power_throttling

    disable_power_throttling()  # igual ao processo do motor no app
    return lambda img: scan(img, "full", lambda: False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--engine", choices=["v10", "97"], default="v10")
    ap.add_argument("--report", type=Path)
    ap.add_argument("--jobs", type=int, default=1)
    args = ap.parse_args()
    report = run_engine(args.data, args.engine, args.jobs)
    title = f"Benchmark {args.engine} — {args.data.name}" + (f" ({args.jobs} processos em paralelo)" if args.jobs > 1 else "")
    emit(to_markdown(report, title), args.report)


if __name__ == "__main__":
    main()

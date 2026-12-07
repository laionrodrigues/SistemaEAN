"""Gera um conjunto rotulado de fotos sintéticas de códigos de barras.

Imita fotos de celular reenviadas pelo WhatsApp: rotação, perspectiva, curvatura,
desfoque, ruído, reflexo, baixa resolução e compressão JPEG, com números-isca.

Uso: python tools/make_synthetic.py --out testdata/synthetic --n 300 --seed 1234
"""
from __future__ import annotations

import argparse
import csv
import io
import random
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gtin_capture.engine.gtin import check_digit  # noqa: E402
from tools.barcode_render import _font, render_barcode  # noqa: E402

FIELDS = ["file", "gtin", "format", "difficulty", "decoys", "upside_down"]
_WORDS = ["Ingredientes", "Lote", "Validade", "Fabricado", "Peso", "Líquido", "Conservar",
          "Indústria", "Brasileira", "CNPJ", "SAC", "Contém", "glúten", "Embalado",
          "Produto", "Natural", "Origem", "Kcal", "Sódio", "Porção"]


def _random_gtin(rng: random.Random, length: int, prefix: str = "") -> str:
    body = prefix + "".join(str(rng.randint(0, 9)) for _ in range(length - 1 - len(prefix)))
    return body + str(check_digit(body))


def _decoy(rng: random.Random) -> str:
    length = rng.choice([8, 10, 12, 13, 14])
    if rng.random() < 0.5 and length in (8, 12, 13, 14):
        return _random_gtin(rng, length)
    return "".join(str(rng.randint(0, 9)) for _ in range(length))


def _background(rng: random.Random, w: int, h: int) -> Image.Image:
    c1 = np.array([rng.randint(120, 255) for _ in range(3)], dtype=np.float32)
    c2 = np.array([rng.randint(60, 255) for _ in range(3)], dtype=np.float32)
    t = np.linspace(0, 1, w, dtype=np.float32)[None, :, None]
    grad = (c1 * (1 - t) + c2 * t)
    arr = np.repeat(grad, h, axis=0).astype(np.uint8)
    img = Image.fromarray(arr, "RGB")
    draw = ImageDraw.Draw(img)
    for _ in range(rng.randint(6, 14)):
        font = _font(rng.randint(14, 38))
        words = " ".join(rng.choice(_WORDS) for _ in range(rng.randint(1, 4)))
        color = tuple(rng.randint(0, 90) for _ in range(3))
        draw.text((rng.randint(0, w - 50), rng.randint(0, h - 30)), words, fill=color, font=font)
    return img


def _perspective(arr: np.ndarray, rng: random.Random, strength: float) -> np.ndarray:
    h, w = arr.shape[:2]
    d = strength * min(w, h)
    src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
    dst = np.float32([[rng.uniform(0, d), rng.uniform(0, d)],
                      [w - rng.uniform(0, d), rng.uniform(0, d)],
                      [w - rng.uniform(0, d), h - rng.uniform(0, d)],
                      [rng.uniform(0, d), h - rng.uniform(0, d)]])
    m = cv2.getPerspectiveTransform(src, dst)
    return cv2.warpPerspective(arr, m, (w, h), borderMode=cv2.BORDER_REPLICATE)


def _curve(arr: np.ndarray, rng: random.Random) -> np.ndarray:
    h, w = arr.shape[:2]
    amp = rng.uniform(0.02, 0.06) * h
    xs, ys = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    map_y = ys + amp * np.sin(np.pi * xs / w)
    map_x = xs + (rng.uniform(0.02, 0.05) * w) * np.sin(np.pi * (xs / w - 0.5))
    return cv2.remap(arr, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)


def _glare(arr: np.ndarray, rng: random.Random) -> np.ndarray:
    h, w = arr.shape[:2]
    mask = np.zeros((h, w), np.float32)
    center = (rng.randint(0, w - 1), rng.randint(0, h - 1))
    axes = (rng.randint(w // 10, w // 3), rng.randint(h // 12, h // 4))
    cv2.ellipse(mask, center, axes, rng.uniform(0, 180), 0, 360, 1.0, -1)
    mask = cv2.GaussianBlur(mask, (0, 0), max(axes) / 3)
    strength = rng.uniform(0.4, 0.85)
    out = arr.astype(np.float32) + (255 - arr.astype(np.float32)) * (mask[..., None] * strength)
    return np.clip(out, 0, 255).astype(np.uint8)


def _jpeg(img: Image.Image, quality: int) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def _degrade(img: Image.Image, rng: random.Random, nprng: np.random.Generator, level: str) -> Image.Image:
    arr = np.asarray(img).copy()
    if level == "facil":
        angle = rng.uniform(-10, 10)
        blur = rng.uniform(0, 1.0)
        quality = rng.randint(70, 90)
    elif level == "medio":
        angle = rng.uniform(-180, 180)
        arr = _perspective(arr, rng, 0.12)
        blur = rng.uniform(0.8, 1.8)
        quality = rng.randint(40, 70)
    else:
        angle = rng.uniform(-180, 180)
        arr = _curve(arr, rng)
        arr = _perspective(arr, rng, 0.08)
        blur = rng.uniform(1.5, 2.6)
        quality = rng.randint(20, 40)

    h, w = arr.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    cos, sin = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * sin + w * cos), int(h * cos + w * sin)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    arr = cv2.warpAffine(arr, m, (nw, nh), borderMode=cv2.BORDER_REPLICATE)

    if level != "facil" and rng.random() < 0.6:
        arr = _glare(arr, rng)
    if blur > 0.05:
        arr = cv2.GaussianBlur(arr, (0, 0), blur)
    if level != "facil":
        noise = nprng.normal(0, rng.uniform(3, 10), arr.shape)
        arr = np.clip(arr.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    out = Image.fromarray(arr)
    if level == "dificil":
        side = rng.randint(300, 500)
        scale = side / max(out.size)
        small = out.resize((max(1, int(out.width * scale)), max(1, int(out.height * scale))), Image.Resampling.BILINEAR)
        out = small.resize(out.size, Image.Resampling.BILINEAR)
    return _jpeg(out, quality)


def _make_one(rng: random.Random, nprng: np.random.Generator) -> tuple[Image.Image, dict]:
    level = rng.choices(["facil", "medio", "dificil"], weights=[40, 35, 25])[0]
    has_code = rng.random() >= 0.05
    upside = has_code and rng.random() < 0.10
    fmt = rng.choices(["EAN13", "EAN8", "UPCA", "ITF14"], weights=[70, 10, 12, 8])[0]
    length = {"EAN13": 13, "EAN8": 8, "UPCA": 12, "ITF14": 14}[fmt]
    prefix = "789" if fmt == "EAN13" and rng.random() < 0.7 else ""
    gtin = _random_gtin(rng, length, prefix) if has_code else ""

    w, h = rng.randint(1000, 1600), rng.randint(800, 1200)
    canvas = _background(rng, w, h)
    draw = ImageDraw.Draw(canvas)
    n_decoys = rng.randint(0, 3)

    if has_code:
        bc = render_barcode(gtin, fmt, module_px=rng.randint(2, 4))
        target_w = int(w * rng.uniform(0.25, 0.5))
        scale = target_w / bc.width
        bc = bc.resize((target_w, max(1, int(bc.height * scale))), Image.Resampling.LANCZOS)
        if upside:
            bc = bc.rotate(180)
        x = rng.randint(20, max(21, w - bc.width - 20))
        y = rng.randint(20, max(21, h - bc.height - 20))
        canvas.paste(bc, (x, y))
        box = (x, y, x + bc.width, y + bc.height)
    else:
        box = (w // 3, h // 3, 2 * w // 3, 2 * h // 3)

    for _ in range(n_decoys):
        font = _font(rng.randint(18, 34))
        text = _decoy(rng)
        if rng.random() < 0.3:
            text = "R$ " + str(rng.randint(1, 99)) + "," + str(rng.randint(10, 99)) + " " + text
        side = rng.choice(["right", "left", "above"])
        if side == "right":
            pos = (min(w - 200, box[2] + rng.randint(10, 60)), rng.randint(box[1], max(box[1] + 1, box[3] - 30)))
        elif side == "left":
            pos = (max(0, box[0] - rng.randint(220, 320)), rng.randint(box[1], max(box[1] + 1, box[3] - 30)))
        else:
            pos = (rng.randint(box[0], max(box[0] + 1, box[2] - 150)), max(0, box[1] - rng.randint(40, 80)))
        draw.text(pos, text, fill=(0, 0, 0), font=font)

    img = _degrade(canvas, rng, nprng, level)
    return img, {"gtin": gtin, "format": fmt if has_code else "", "difficulty": level,
                 "decoys": n_decoys, "upside_down": int(upside)}


def make_dataset(out_dir: Path, n: int = 300, seed: int = 1234) -> None:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    nprng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        img, meta = _make_one(rng, nprng)
        name = f"{i:04d}.jpg"
        img.save(out_dir / name, "JPEG", quality=95)
        rows.append({"file": name, **meta})
    with open(out_dir / "labels.csv", "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("testdata/synthetic"))
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=1234)
    args = ap.parse_args()
    make_dataset(args.out, args.n, args.seed)
    print(f"{args.n} imagens em {args.out}")


if __name__ == "__main__":
    main()

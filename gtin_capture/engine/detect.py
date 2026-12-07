"""Localização de regiões com cara de código de barras e retificação do recorte."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import cv2
import numpy as np

MIN_SCORE = 0.45
WEAK_MIN_SCORE = 0.1  # segunda passada, só quando nada foi encontrado
OPENCV_MIN_SCORE = 0.6
_WORK_SIDE = 1200


@dataclass
class Candidate:
    quad: np.ndarray  # 4x2 float32 na imagem de entrada
    angle: float  # direção do gradiente (perpendicular às barras), em graus
    score: float


def _structure(gray: np.ndarray, sigma: float):
    g = gray.astype(np.float32) / 255.0
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    jxx = cv2.GaussianBlur(gx * gx, (0, 0), sigma)
    jyy = cv2.GaussianBlur(gy * gy, (0, 0), sigma)
    jxy = cv2.GaussianBlur(gx * gy, (0, 0), sigma)
    return jxx, jyy, jxy


def _orientation(jxx, jyy, jxy, mask) -> tuple[float, float]:
    """Ângulo dominante do gradiente (graus) e coerência média na máscara."""
    sxx, syy, sxy = float(jxx[mask].sum()), float(jyy[mask].sum()), float(jxy[mask].sum())
    theta = 0.5 * np.degrees(np.arctan2(2 * sxy, sxx - syy))
    coh = np.sqrt((sxx - syy) ** 2 + 4 * sxy ** 2) / (sxx + syy + 1e-9)
    return float(theta), float(coh)


def _transitions(gray: np.ndarray, quad: np.ndarray, theta: float) -> int:
    """Número de alternâncias claro/escuro ao longo da direção do gradiente no centro da região."""
    c = quad.mean(axis=0)
    u = np.array([np.cos(np.radians(theta)), np.sin(np.radians(theta))])
    proj = (quad - c) @ u
    length = proj.max() - proj.min()
    if length < 10:
        return 0
    ts = np.linspace(proj.min(), proj.max(), int(length))
    pts = c + ts[:, None] * u
    xs = np.clip(pts[:, 0], 0, gray.shape[1] - 1).astype(np.float32)
    ys = np.clip(pts[:, 1], 0, gray.shape[0] - 1).astype(np.float32)
    line = cv2.remap(gray, xs.reshape(1, -1), ys.reshape(1, -1), cv2.INTER_LINEAR).ravel().astype(np.float32)
    if line.size < 10 or line.max() - line.min() < 30:
        return 0
    binary = line > (line.max() + line.min()) / 2
    return int(np.count_nonzero(binary[1:] != binary[:-1]))


def _iou(a: np.ndarray, b: np.ndarray) -> float:
    ax1, ay1 = a.min(0)
    ax2, ay2 = a.max(0)
    bx1, by1 = b.min(0)
    bx2, by2 = b.max(0)
    iw = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    ih = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter = iw * ih
    union = (ax2 - ax1) * (ay2 - ay1) + (bx2 - bx1) * (by2 - by1) - inter
    return inter / union if union > 0 else 0.0


def _score_quad(gray_s, tensors, quad_s, base: float) -> tuple[float, float]:
    mask = np.zeros(gray_s.shape, np.uint8)
    cv2.fillConvexPoly(mask, quad_s.astype(np.int32), 1)
    mask = mask.astype(bool)
    if mask.sum() < 50:
        return 0.0, 0.0
    theta, coh = _orientation(*tensors, mask)
    trans = _transitions(gray_s, quad_s, theta)
    bar_factor = min(1.0, trans / 20.0)  # fotos borradas/reduzidas mostram ~15–25 alternâncias
    return theta, base * coh * bar_factor


def find_candidates(img: np.ndarray, cancel: Callable[[], bool], max_candidates: int = 6,
                    min_score: float = MIN_SCORE) -> list[Candidate]:
    if cancel():
        return []
    h, w = img.shape[:2]
    s = min(1.0, _WORK_SIDE / max(h, w))
    small = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else img
    gray_s = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    tensors = _structure(gray_s, 3.0)
    found: list[tuple[np.ndarray, float, float]] = []  # quad na escala reduzida, theta, score

    # 1) Detector do OpenCV
    try:
        ok, pts = cv2.barcode_BarcodeDetector().detectMulti(small)
    except Exception:
        ok, pts = False, None
    if ok and pts is not None:
        for quad in np.asarray(pts, np.float32).reshape(-1, 4, 2):
            theta, sc = _score_quad(gray_s, tensors, quad, 1.0)
            # o detector do OpenCV é treinado para códigos de barras: não descartar por foto borrada
            found.append((quad, theta, max(OPENCV_MIN_SCORE, min(1.0, sc * 1.2))))
    if cancel():
        return []

    # 2) Mapa de coerência do gradiente (barras: muita energia numa direção só)
    jxx, jyy, jxy = tensors
    energy = jxx + jyy
    coh = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / (energy + 1e-9)
    e_norm = energy / (np.percentile(energy, 99.5) + 1e-9)
    barness = (coh ** 2) * np.clip(e_norm, 0, 1)
    bmap = cv2.normalize(barness, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    _, th = cv2.threshold(bmap, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    k = max(5, int(min(gray_s.shape) / 60)) | 1
    th = cv2.morphologyEx(th, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
    th = cv2.morphologyEx(th, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k // 2 | 1, k // 2 | 1)))
    cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    min_area = 0.0015 * gray_s.shape[0] * gray_s.shape[1]
    for c in sorted(cnts, key=cv2.contourArea, reverse=True)[:12]:
        if cancel():
            return []
        area = cv2.contourArea(c)
        if area < min_area:
            continue
        rect = cv2.minAreaRect(c)
        quad = cv2.boxPoints(rect).astype(np.float32)
        rw, rh = rect[1]
        fill = area / (rw * rh + 1e-9)
        theta, sc = _score_quad(gray_s, tensors, quad, min(1.0, fill * 1.15))
        found.append((quad, theta, sc))

    found.sort(key=lambda f: -f[2])
    kept: list[Candidate] = []
    for quad, theta, sc in found:
        if sc < min_score:
            continue
        full = quad / s
        if all(_iou(full, k.quad) < 0.4 for k in kept):
            kept.append(Candidate(quad=full.astype(np.float32), angle=theta, score=float(sc)))
        if len(kept) >= max_candidates:
            break
    return kept


def rectify(img: np.ndarray, cand: Candidate, margin: float = 0.15) -> np.ndarray:
    """Recorte com barras na vertical, com margem lateral e faixas de texto acima e abaixo."""
    theta = np.radians(cand.angle)
    u = np.array([np.cos(theta), np.sin(theta)])  # atravessa as barras
    v = np.array([-np.sin(theta), np.cos(theta)])  # ao longo das barras
    c = cand.quad.mean(axis=0)
    pu = (cand.quad - c) @ u
    pv = (cand.quad - c) @ v
    width = pu.max() - pu.min()
    height = pv.max() - pv.min()
    u0, u1 = pu.min() - margin * width, pu.max() + margin * width
    v0, v1 = pv.min() - 0.45 * height, pv.max() + 0.45 * height
    out_w = int(max(20, u1 - u0))
    out_h = int(max(20, v1 - v0))
    src = np.float32([c + u0 * u + v0 * v, c + u1 * u + v0 * v, c + u0 * u + v1 * v])
    dst = np.float32([[0, 0], [out_w, 0], [0, out_h]])
    m = cv2.getAffineTransform(src, dst)
    crop = cv2.warpAffine(img, m, (out_w, out_h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    if out_w > 1600:
        f = 1600 / out_w
        crop = cv2.resize(crop, None, fx=f, fy=f, interpolation=cv2.INTER_AREA)
    return crop


def bars_box(rectified: np.ndarray) -> tuple[int, int, int, int]:
    """Caixa das barras dentro do recorte retificado (x1, y1, x2, y2)."""
    g = cv2.cvtColor(rectified, cv2.COLOR_BGR2GRAY) if rectified.ndim == 3 else rectified
    gx = np.abs(cv2.Sobel(g.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3))
    gy = np.abs(cv2.Sobel(g.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3))
    rows = gx.mean(axis=1) - gy.mean(axis=1)
    rows = cv2.GaussianBlur(rows.reshape(-1, 1), (1, 0), 3).ravel() if rows.size > 5 else rows
    thr = rows.max() * 0.35
    ys = np.where(rows > thr)[0]
    if ys.size == 0:
        return 0, 0, g.shape[1], g.shape[0]
    # maior trecho contínuo
    splits = np.split(ys, np.where(np.diff(ys) > 3)[0] + 1)
    run = max(splits, key=len)
    y1, y2 = int(run[0]), int(run[-1]) + 1
    cols = gx[y1:y2].mean(axis=0)
    xs = np.where(cols > cols.max() * 0.2)[0]
    x1, x2 = (int(xs[0]), int(xs[-1]) + 1) if xs.size else (0, g.shape[1])
    return x1, y1, x2, y2

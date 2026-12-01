"""AI 痘痘偵測 (U-Net，ONNX Runtime 在 CPU 推論，不需要 PyTorch)：畫出每顆發炎痘痘，給紅色區算 Hayashi 等級。

模型由 scripts/train_acne_seg.py 用 ACNE04 + Acne04-v2 (專家逐顆標註 32,443 顆) 訓練、scripts/export_acne_onnx.py 轉檔。
ACNE04 測試組：逐顆 F1 0.67 (找到率 0.65、正確率 0.69)；和紅色區原本的演算法 (局部紅點) 在同一測試組、同一分析範圍比，
F1 0.642 vs 0.222、正確率 61% vs 16% → 痘痘數改用 AI (有完整標註且實測較準才用 AI 的原則)。
沒有模型檔時 available() 回傳 False，紅色區退回演算法。
"""
from __future__ import annotations
import json
import threading
from pathlib import Path

import cv2
import numpy as np

from . import torch_backend

MODEL_DIR = Path(__file__).resolve().parent.parent.parent / "models"
ONNX_FILE, CONF_FILE = MODEL_DIR / "acne_seg.onnx", MODEL_DIR / "acne_seg.json"
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
MIN_AREA = 4          # 機率圖連通區塊至少幾個像素才算一顆 (訓練尺度)
_state = {"session": None, "conf": None}
_lock = threading.Lock()


def available() -> bool:
    return ONNX_FILE.exists() and CONF_FILE.exists()


def conf() -> dict:
    if _state["conf"] is None:
        _state["conf"] = json.loads(CONF_FILE.read_text(encoding="utf-8"))
    return _state["conf"]


def _session():
    with _lock:
        if _state["session"] is None:
            import onnxruntime as ort
            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 4
            _state["session"] = ort.InferenceSession(str(ONNX_FILE), opts, providers=["CPUExecutionProvider"])
    return _state["session"]


def detect(img_bgr: np.ndarray, px_per_mm: float):
    """影像 (BGR uint8) 與它的每公釐像素數 → [(x, y, 半徑)] (原影像座標)。
    先縮放到訓練時的尺度 (約每公釐 5.1 px)，痘痘的像素大小才和模型學過的一樣。"""
    c = conf()
    f = float(c["train_px_per_mm"]) / max(px_per_mm, 1e-6)
    small = cv2.resize(img_bgr, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_LINEAR)
    x = (small[..., ::-1].astype(np.float32) / 255.0 - MEAN) / STD
    h, w = x.shape[:2]
    H, W = (h + 31) // 32 * 32, (w + 31) // 32 * 32
    x = np.pad(x, ((0, H - h), (0, W - w), (0, 0)), mode="reflect").transpose(2, 0, 1)[None]
    if c.get("torch_weights") and torch_backend.device():   # 離線大量計算：GPU (同一組權重)
        logit = torch_backend.logits(c["torch_weights"], x)[0, 0, :h, :w]
    else:
        logit = _session().run(None, {"image": np.ascontiguousarray(x)})[0][0, 0, :h, :w]
    prob = 1.0 / (1.0 + np.exp(-logit))
    n, _, st, cen = cv2.connectedComponentsWithStats((prob > c["threshold"]).astype(np.uint8), connectivity=8)
    return [(float(cen[k][0] / f), float(cen[k][1] / f), float(np.sqrt(st[k, cv2.CC_STAT_AREA] / np.pi) / f))
            for k in range(1, n) if st[k, cv2.CC_STAT_AREA] >= MIN_AREA]


def hayashi_grade(count: int) -> int:
    """每半臉痘痘數 → 0 無、1 輕度、2 中度、3 重度、4 極重度。
    切點用 ACNE04 原始的 Hayashi 等級校正 (Acne04-v2 標得比原始等級細，文獻的 5 / 20 / 50 會高估)。"""
    if count <= 0:
        return 0
    return 1 + sum(count > t for t in conf()["hayashi_cuts"])


def hayashi_severity(count: int) -> float:
    """Hayashi 等級對齊網站的 5 級 (每 20 分一級)，等級內線性內插 → 0–100 嚴重度。"""
    if count <= 0:
        return 0.0
    edges = [0] + list(conf()["hayashi_cuts"])             # 各等級的痘痘數下界
    g = hayashi_grade(count)
    lo = edges[g - 1]
    hi = edges[g] if g < len(edges) else 2 * edges[-1]      # 極重度的上界取最後切點的兩倍
    frac = min(1.0, (count - lo) / max(hi - lo, 1))
    return round(min(100.0, 20.0 * g + 20.0 * frac), 1)

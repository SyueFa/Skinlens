"""離線大量計算 (族群常模、校準) 用的 GPU 推論：設環境變數 SKINLENS_DEVICE=cuda 時，
皺紋、痘痘 U-Net 改用 PyTorch 在 GPU 上跑 (和 ONNX 是同一組權重，輸出差異約 1e-5)。

網站不設這個變數，照常用 ONNX Runtime 在 CPU 推論 (不需要 PyTorch)。
權重檔由各模型設定檔 (models/<名稱>.json) 的 torch_weights 指定，要和同名的 .onnx 是同一次訓練匯出的。
"""
from __future__ import annotations
import os
import threading
from pathlib import Path

import numpy as np

MODEL_DIR = Path(__file__).resolve().parent.parent.parent / "models"
_models, _lock = {}, threading.Lock()


def device():
    """'cuda' (有設環境變數而且有 GPU) 或 None。"""
    if os.environ.get("SKINLENS_DEVICE") != "cuda":
        return None
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else None
    except ImportError:
        return None


def logits(weights: str, x: np.ndarray) -> np.ndarray:
    """x：(1, 3, H, W) float32 → logit (1, 1, H, W)，和 ONNX 的輸出格式相同。"""
    import torch
    import segmentation_models_pytorch as smp
    with _lock:
        if weights not in _models:
            ck = torch.load(MODEL_DIR / weights, map_location="cpu", weights_only=False)
            m = smp.Unet(ck["encoder"], encoder_weights=None, classes=1)
            m.load_state_dict(ck["state_dict"])
            _models[weights] = m.to("cuda").eval()
        m = _models[weights]
    with torch.no_grad():
        return m(torch.from_numpy(np.ascontiguousarray(x)).to("cuda")).float().cpu().numpy()

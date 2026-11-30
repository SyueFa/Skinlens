"""把痘痘偵測 U-Net 轉成 ONNX，網站用 onnxruntime 在 CPU 推論 (不需要 PyTorch)。

用法：uv run --extra train python scripts/export_acne_onnx.py
輸入 models/acne_seg.pt (train_acne_seg.py) → 輸出 models/acne_seg.onnx、models/acne_seg.json
acne_seg.json：門檻值、Hayashi 切點 (ACNE04 原始等級校正)、訓練時的尺度 (每公釐像素數)。
"""
import json
from pathlib import Path
import numpy as np
import torch
import segmentation_models_pytorch as smp

ROOT = Path(__file__).resolve().parent.parent
# ACNE04 縮小 0.35 倍後，用前處理量瞳距 (側臉依轉頭角度 cos 還原) 換算，中位數約每公釐 5.1 px
TRAIN_PX_PER_MM = 5.1

ckpt = torch.load(ROOT / "models" / "acne_seg.pt", map_location="cpu", weights_only=False)
model = smp.Unet(ckpt["encoder"], encoder_weights=None, classes=1)
model.load_state_dict(ckpt["state_dict"])
model.eval()
x = torch.randn(1, 3, 704, 640)
out = ROOT / "models" / "acne_seg.onnx"
torch.onnx.export(model, x, str(out), input_names=["image"], output_names=["logit"], opset_version=17,
                  dynamic_axes={"image": {2: "h", 3: "w"}, "logit": {2: "h", 3: "w"}}, dynamo=False)
with torch.no_grad():
    ref = model(x).numpy()
import onnxruntime as ort
got = ort.InferenceSession(str(out), providers=["CPUExecutionProvider"]).run(None, {"image": x.numpy()})[0]
diff = float(np.abs(ref - got).max())
metrics = json.loads((ROOT / "models" / "acne_seg_metrics.json").read_text(encoding="utf-8"))
(ROOT / "models" / "acne_seg.json").write_text(json.dumps(
    {"encoder": ckpt["encoder"], "threshold": ckpt["threshold"], "hayashi_cuts": ckpt["hayashi_cuts"],
     "train_px_per_mm": TRAIN_PX_PER_MM, "input": "RGB, ImageNet 標準化, 長寬補到 32 的倍數",
     "test_lesion_f1": metrics["test_lesion"]["f1"], "onnx_max_abs_diff_vs_torch": diff},
    indent=1, ensure_ascii=False), encoding="utf-8")
print(f"→ {out} ({out.stat().st_size / 1e6:.1f} MB)，與 PyTorch 輸出最大差異 {diff:.2e}")

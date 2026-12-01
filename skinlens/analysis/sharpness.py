"""毛孔的清晰度校正 (紋理有試、沒有採用)：同一張臉用比較清楚的相機拍，量到的凹凸 / 暗點會比較多，
不校正的話分數其實是在量相機。計分改用  log(量測值) − β × log(照片清晰度)，再做族群校準。

β 用 FFHQ 參考族群估計 (log 量測值對 log 清晰度的斜率)；校正後和清晰度的相關接近 0，
但和年齡的相關仍在 (年紀越大紋理越粗、毛孔越明顯)，代表量到的是皮膚本身。
FFHQ 成年人 1,200 張 (informations/tools/exp_btp.py)：
  毛孔  每 cm² 顆數       年齡 ρ 0.08、和清晰度 0.40 (扣清晰度後年齡 −0.02，主要在量清晰度)
        暗點訊號 (校正後) 年齡 ρ 0.21、和清晰度 0.03
  紋理  帶通起伏          年齡 ρ 0.30、和清晰度 0.61
        帶通起伏 (校正後) 年齡 ρ 0.21、和清晰度 0.01
紋理沒有採用：校正後成年人和年齡的相關 0.32 → 0.24、Kaggle 0.42 → 0.35 都變低 (清晰度是用臉部細節算的，
粗糙皮膚本身細節就多，校正會連真的紋理一起扣掉)；毛孔則是年齡相關 0.09 → 0.22 變高。
報告顯示的量測值 (毛孔數 / cm²) 不變，只有 0–100 分用校正後的值。
校準檔：models/sharpness_calib.json (scripts/calibrate_full.py，FFHQ 40,088 張)；沒有校準檔時退回原本的族群校準。
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np

CALIB_FILE = Path(__file__).resolve().parent.parent.parent / "models" / "sharpness_calib.json"
_calib = {"mtime": None, "data": None}


def calib():
    """{"texture": {"beta", "mid", "scale"}, "pores": {...}}；沒有校準檔回傳 None。"""
    if not CALIB_FILE.exists():
        return None
    mt = CALIB_FILE.stat().st_mtime
    if _calib["mtime"] != mt:
        _calib["data"], _calib["mtime"] = json.loads(CALIB_FILE.read_text(encoding="utf-8"))["calib"], mt
    return _calib["data"]


def corrected(value: float, blur: float, beta: float) -> float:
    """log(量測值) − β·log(清晰度)。量測值、清晰度太小時用下限避免 log(0)。"""
    return float(np.log(max(value, 1e-4)) - beta * np.log(max(blur, 1.0)))


def severity(key: str, value: float, blur: float, c=None):
    """校正後的值 → 族群校準嚴重度 0–100 (P65→50、P95→85)；沒有校準回傳 None。"""
    c = c if c is not None else calib()
    if not c or key not in c:
        return None
    k = c[key]
    x = corrected(value, blur, k["beta"])
    return round(float(100 / (1 + np.exp(-(x - k["mid"]) / k["scale"]))), 1)

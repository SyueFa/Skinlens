"""紅色區的混合計分：仿 RASI (Rosacea Area and Severity Index，Wienholtz et al., JEADV 2023)。

RASI 把紅色區的三種表現分開評分、權重相同，再依「占了多大面積」與「在臉上哪一區」加權合計：
  每一區 = (泛紅 E + 丘疹膿皰 P + 微血管 T) × 面積係數       E、P、T 各 0–4；面積係數 0–6
  總分   = 0.4 × 兩頰 + 0.3 × 額頭 + 0.2 × 鼻子 + 0.1 × 下巴   (0–72；原式的鼻贅我們不偵測)
分級 (原始驗證研究，後續研究沿用)：0 沒有、>0–<3 很輕微、3–<6 輕微、6–<11 中度、11–<20 重度、≥20 很嚴重
→ 對齊網站的 5 級 (每 20 分一級，級內線性)：0–3 優良、3–6 輕微、6–11 中等、11–20 明顯、20–72 嚴重。

E、P、T 原本是醫師目測的 0–4 分，這裡換成量測值：
  P  這一區的 AI 痘痘數換算成「整個半臉都這麼密會有幾顆」，再套 ACNE04 校正過的 Hayashi 等級 (0–4，已驗證)
  E  這一區泛紅處的強度 (平滑後的血紅素高出全臉基準幾個標準差)；T 這一區血管線條占的面積 %
     沒有醫師評分可以對照，所以用專案的族群校準規則 (FFHQ 第 65 百分位 → 嚴重度 50、第 95 → 85)
     換成嚴重度再每 20 分一級；這一區沒有泛紅 / 血管就是 0。校準檔：models/rasi_calib.json (scripts/calibrate_full.py，FFHQ 40,088 張)
  面積係數  這一區被影響的範圍 (泛紅 + 血管 + 每顆痘痘周圍 INVOLVE_MM 的範圍) 占該區的 %
"""
from __future__ import annotations
import json
from pathlib import Path

import cv2
import numpy as np

from . import acne_seg

# 區域權重依各區相對面積 (RASI 原始設定)。四區要涵蓋整張臉的皮膚 (RASI 的「兩頰」是整個側臉，含下顎)：
# VISIA 分析範圍的矩形分區只到嘴角高度，ACNE04 只有 41% 的痘痘落在裡面，所以 RASI 另外用特徵點分區 (rasi_regions)
REGIONS = {"cheeks": ((), 0.4), "forehead": ((), 0.3), "nose": (("nose",), 0.2), "chin": ((), 0.1)}
BROW_IPD = 0.35         # 眼睛中心往上 0.35 瞳距 ≈ 眉毛：以上是額頭
CHIN_HALF_IPD = 0.45    # 下巴與口周：鼻尖以下、離中線 0.45 瞳距內 (嘴巴寬度附近)
EXTENT_BANDS = (10, 30, 50, 70, 90)          # 面積 % 的級距 → 係數 1–6 (<10% = 1 … ≥90% = 6)
RASI_CUTS = (0.0, 3.0, 6.0, 11.0, 20.0, 72.0)   # 5 級的邊界 (優良 / 輕微 / 中等 / 明顯 / 嚴重)
INVOLVE_MM = 5.0                              # 醫師看痘痘的「影響範圍」是一片，不是痘痘本身那幾個像素
CALIB_FILE = Path(__file__).resolve().parent.parent.parent / "models" / "rasi_calib.json"
_calib = {"mtime": None, "data": None}


def calib():
    """E、T 的族群校準 {"erythema": [mid, scale, eps], "telangiectasia": [...]}；沒有校準檔回傳 None。"""
    if not CALIB_FILE.exists():
        return None
    mt = CALIB_FILE.stat().st_mtime
    if _calib["mtime"] != mt:
        _calib["data"], _calib["mtime"] = json.loads(CALIB_FILE.read_text(encoding="utf-8"))["calib"], mt
    return _calib["data"]


def extent_factor(pct: float) -> int:
    if pct <= 0:
        return 0
    return 1 + sum(pct >= b for b in EXTENT_BANDS)


def grade(value: float, c) -> int:
    """量測值 → 0–4 級：沒有 (≤ 0) 是 0；有的話用族群校準換成嚴重度，每 20 分一級。"""
    if value <= 0 or c is None:
        return 0
    mid, scale, eps = c
    sev = 100 / (1 + np.exp(-(np.log(value + eps) - mid) / scale))
    return int(min(4, sev // 20))


def severity(total: float) -> float:
    """RASI 總分 (0–72) → 嚴重度 0–100 (對齊 5 級，級內線性)。"""
    if total <= 0:
        return 0.0
    for g in range(5):
        lo, hi = RASI_CUTS[g], RASI_CUTS[g + 1]
        if total < hi or g == 4:
            return round(min(100.0, 20.0 * g + 20.0 * (min(total, hi) - lo) / (hi - lo)), 1)
    return 100.0


def rasi_regions(regions, valid, kp, ipd):
    """把整張臉的皮膚分成 RASI 四區：眉毛以上 = 額頭；鼻子用原本的分區；鼻尖以下的中間 = 下巴與口周；其餘 = 兩頰 (整個側臉)。"""
    H, W = valid.shape
    yy, xx = np.indices((H, W))
    ey = (kp["eye_l"][1] + kp["eye_r"][1]) / 2
    cx, ny = float(kp["nose"][0]), float(kp["nose"][1])
    forehead = valid & (yy < ey - BROW_IPD * ipd)
    if "glabella" in regions:
        forehead |= valid & (regions["glabella"] > 0)          # 兩眉之間算額頭
    nose = valid & (regions["nose"] > 0) & ~forehead if "nose" in regions else np.zeros_like(valid)
    chin = valid & (yy > ny) & (np.abs(xx - cx) < CHIN_HALF_IPD * ipd) & ~nose
    cheeks = valid & ~forehead & ~nose & ~chin
    return {"cheeks": cheeks, "forehead": forehead, "nose": nose, "chin": chin}


def measure(regions, valid, diffuse, vessels, z_smooth, acne_centers, px_mm, kp=None, ipd=None):
    """每一區的量測值 (不需要校準檔)：泛紅強度、血管面積 %、痘痘數與半臉等量顆數、被影響的面積 %。
    regions 是前處理的分區；kp、ipd 用來把整張臉分成 RASI 四區。"""
    half_face = max(float(valid.sum()) / 2, 1.0)
    zones = rasi_regions(regions, valid, kp, ipd)
    acne_zone = np.zeros(valid.shape, np.uint8)
    r = max(1, int(round(INVOLVE_MM * px_mm)))
    for x, y in acne_centers:
        cv2.circle(acne_zone, (int(round(x)), int(round(y))), r, 1, -1)
    involved = diffuse | vessels | (acne_zone > 0)
    out = {}
    for name in REGIONS:
        reg = zones[name]
        area = int(reg.sum())
        if area < 200:
            continue
        d = diffuse & reg
        n_acne = sum(1 for x, y in acne_centers if 0 <= int(y) < reg.shape[0] and 0 <= int(x) < reg.shape[1] and reg[int(y), int(x)])
        out[name] = {"erythema": float(z_smooth[d].mean()) if d.any() else 0.0,
                     "telangiectasia": float(100 * (vessels & reg).sum() / area),
                     "acne": n_acne, "acne_half_face": float(n_acne * half_face / area),
                     "involved_pct": float(100 * (involved & reg).sum() / area)}
    return out


def score(per_region, c=None):
    """量測值 → 每區 E / P / T / 面積係數、RASI 總分與嚴重度。c 是 E、T 的校準 (預設讀校準檔)。"""
    c = c if c is not None else calib()
    if c is None:
        return None
    regions, total = {}, 0.0
    for name, m in per_region.items():
        e = grade(m["erythema"], c["erythema"])
        t = grade(m["telangiectasia"], c["telangiectasia"])
        p = acne_seg.hayashi_grade(int(round(m["acne_half_face"])))
        ext = extent_factor(m["involved_pct"])
        sub = (e + p + t) * ext
        regions[name] = {"E": e, "P": p, "T": t, "extent": ext, "score": sub}
        total += REGIONS[name][1] * sub
    return {"total": round(total, 2), "severity": severity(total), "regions": regions}

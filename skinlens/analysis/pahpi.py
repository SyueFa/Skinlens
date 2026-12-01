"""斑點的混合計分：痘疤類仿 PAHPI、其他斑點 (雀斑等) 看數量，兩類各佔一半。

  痘疤類   仿 PAHPI (Postacne Hyperpigmentation Index，Savory et al., JAAD 2014；醫師間一致性 0.85–0.87)：
           數量、大小、深淺 (比周圍皮膚深多少) 三項，PAHPI 本來就是評痘疤色素沉澱的量表
  其他斑點 只看數量：雀斑量表是依密度分級 (photo-numeric freckling scale)，不看單顆的大小、深淺
           (Kaggle 人工評分上，其他斑點的大小 ρ −0.04、深淺 −0.08，數量 +0.26)
斑點分兩類：
  痘疤類   演算法找到的斑點中，和痘痘 AI 的偵測範圍距離 ≤ SCAR_NEAR_MM 的 (長在痘痘附近)
  其他斑點 其餘的 (雀斑、曬斑等)
分類規則是使用者決定的 (2026-11-30)；用 Roboflow 作者的標註驗證 (scripts/tune_spot_split.py)：
  距離 5 mm 時雀斑 99% 分對；痘疤只有約 1/4 被分進痘疤類 (痘痘 AI 學的是發炎痘痘，淡掉的舊痘疤抓不到)，
  所以第二類命名為「其他斑點」，不直接叫雀斑。距離放更寬分數會更高，但那是資料偏差
  (雀斑框多在沒長痘痘的人臉上)，不採用。

每一項用 FFHQ 族群校準 (P65→50、P95→85，只用「有這類斑點」的人) 換成嚴重度、每 20 分一級 (0–4)；沒有這類斑點就是 0。
嚴重度 = 50 × 痘疤類三項總分 ÷ 12 + 50 × 其他斑點數量級 ÷ 4 (兩類權重相同；PAHPI 的分級表沒有公開，不自訂切點，用線性)。
驗證 (Kaggle 斑點人工評分 195 張，ρ)：這個計法 0.305、舊的面積 0.247、三項全部平分 0.162 (scripts/eval_spots_kaggle.py)。
校準檔：models/pahpi_calib.json (scripts/calibrate_full.py，FFHQ 40,088 張)。
"""
from __future__ import annotations
import json
from pathlib import Path

import numpy as np

SCAR_NEAR_MM = 5.0          # 和痘痘 AI 偵測範圍的距離 ≤ 5 mm 算痘疤類 (同 RASI「一顆痘痘的影響範圍」)
CLASSES = ("scar", "other")
CLASS_NAMES = {"scar": "痘疤類 (靠近痘痘)", "other": "其他斑點 (雀斑等)"}
ITEMS = ("number", "size", "intensity")
CLASS_ITEMS = {"scar": ITEMS, "other": ("number",)}      # 痘疤類三項 (仿 PAHPI)；其他斑點只看數量 (密度)
CALIB_FILE = Path(__file__).resolve().parent.parent.parent / "models" / "pahpi_calib.json"
_calib = {"mtime": None, "data": None}


def calib():
    """{"scar": {"number": [mid, scale, eps], ...}, "other": {...}}；沒有校準檔回傳 None。"""
    if not CALIB_FILE.exists():
        return None
    mt = CALIB_FILE.stat().st_mtime
    if _calib["mtime"] != mt:
        _calib["data"], _calib["mtime"] = json.loads(CALIB_FILE.read_text(encoding="utf-8"))["calib"], mt
    return _calib["data"]


def grade(value: float, c) -> int:
    """量測值 → 0–4 級：沒有 (≤ 0) 是 0；有的話用族群校準換成嚴重度，每 20 分一級。"""
    if value <= 0 or c is None:
        return 0
    mid, scale, eps = c
    sev = 100 / (1 + np.exp(-(np.log(value + eps) - mid) / scale))
    return int(min(4, sev // 20))


def measure(spots):
    """spot_list (含 cls) → 每一類的數量、直徑中位數、深淺中位數。"""
    out = {}
    for c in CLASSES:
        sel = [s for s in spots if s.get("cls") == c]
        out[c] = {"number": float(len(sel)),
                  "size": float(np.median([s["d_mm"] for s in sel])) if sel else 0.0,
                  "intensity": float(np.median([s["z"] for s in sel])) if sel else 0.0}
    return out


def score(m, c=None):
    """量測值 → 每類每項的 0–4 級與嚴重度 (0–100；兩類各佔一半)。沒有校準檔回傳 None。"""
    c = c if c is not None else calib()
    if c is None:
        return None
    grades, sev = {}, 0.0
    for cls in CLASSES:
        items = CLASS_ITEMS[cls]
        grades[cls] = {k: (grade(m[cls][k], c[cls][k]) if m[cls]["number"] > 0 else 0) for k in items}
        sev += 50.0 * sum(grades[cls].values()) / (4 * len(items))
    return {"severity": round(sev, 1), "grades": grades}

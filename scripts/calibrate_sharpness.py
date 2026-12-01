"""紋理、毛孔的清晰度校正 (skinlens/analysis/sharpness.py) 的校準：FFHQ 參考族群 → models/sharpness_calib.json。

  1. β = log(量測值) 對 log(照片清晰度) 的斜率 (紋理：帶通起伏；毛孔：暗點訊號)
  2. 校正後的值 log(量測值) − β·log(清晰度) 用專案的族群規則換成嚴重度：第 65 百分位 → 50、第 95 → 85
同時印出校正前後和清晰度、年齡的相關 (年齡只用 FFHQ-Aging 的年齡層，當間接檢驗)。抽樣和其他校準相同。

用法：SKINLENS_DEVICE=cuda .venv/Scripts/python.exe scripts/calibrate_sharpness.py [--n 150] [--workers 10]
"""
import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from check_melasma_ffhq import FFHQ, AGES, sample  # noqa: E402

MID_PCT, HIGH_PCT, HIGH_SEV = 65, 95, 85


def _init():
    import cv2
    cv2.setNumThreads(1)


def one(job):
    from skinlens.analysis import indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    iid, age, gender = job
    f = FFHQ / f"{iid}.png"
    if not f.exists():
        return None
    try:
        pp = preprocess(load_image(f.read_bytes()))
    except ValueError:
        return None
    t, p = I.detect_texture(pp), I.detect_pores(pp)
    if "pore_signal" not in p or t["raw"] <= 0 or p["pore_signal"] <= 0:
        return None
    return {"age": AGES.index(age), "blur": pp["quality"]["blur"], "texture": t["raw"], "pores": p["pore_signal"],
            "pores_count": p["raw"], "sev_texture_old": t["severity"], "sev_pores_old": p["severity"]}


def main():
    from scipy.stats import spearmanr
    from skinlens.analysis import sharpness
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--workers", type=int, default=10)
    a = ap.parse_args()
    if sharpness.CALIB_FILE.exists():
        sys.exit(f"{sharpness.CALIB_FILE} 已存在：先移走再重算")
    with ProcessPoolExecutor(a.workers, initializer=_init) as ex:
        rows = [r for r in ex.map(one, sample(a.n), chunksize=4) if r]
    print(f"FFHQ 可用 {len(rows)} 張")
    blur = np.array([r["blur"] for r in rows]); age = np.array([r["age"] for r in rows])
    adult = age >= AGES.index("20-29")
    calib, summary = {}, {}
    k_high = math.log(HIGH_SEV / (100 - HIGH_SEV))
    for key in ("texture", "pores"):
        v = np.array([r[key] for r in rows])
        beta = float(np.polyfit(np.log(blur), np.log(v), 1)[0])
        x = np.array([sharpness.corrected(val, b, beta) for val, b in zip(v, blur)])
        mid, high = np.percentile(x, [MID_PCT, HIGH_PCT])
        calib[key] = {"beta": round(beta, 4), "mid": round(float(mid), 4), "scale": round(float(max((high - mid) / k_high, 1e-3)), 4)}
        sev = np.array([sharpness.severity(key, val, b, calib) for val, b in zip(v, blur)])
        old = np.array([r[f"sev_{key}_old"] for r in rows])
        lv = lambda s: [round(float(np.mean((s >= lo) & (s < hi))) * 100, 1) for lo, hi in [(0, 20), (20, 40), (40, 60), (60, 80), (80, 101)]]
        summary[key] = {
            "beta": calib[key]["beta"],
            "blur_rho_before": round(float(spearmanr(old, blur)[0]), 3), "blur_rho_after": round(float(spearmanr(sev, blur)[0]), 3),
            "adult_age_rho_before": round(float(spearmanr(old[adult], age[adult])[0]), 3),
            "adult_age_rho_after": round(float(spearmanr(sev[adult], age[adult])[0]), 3),
            "levels_pct": lv(sev), "levels_pct_old": lv(old)}
        s = summary[key]
        print(f"{key:8} β {s['beta']:.3f}｜和清晰度 ρ {s['blur_rho_before']:+.3f} → {s['blur_rho_after']:+.3f}｜"
              f"成年人和年齡 ρ {s['adult_age_rho_before']:+.3f} → {s['adult_age_rho_after']:+.3f}｜5 級 {s['levels_pct']} (舊 {s['levels_pct_old']})")
    sharpness.CALIB_FILE.write_text(json.dumps({
        "created_at": datetime.now().isoformat(timespec="seconds"), "source": "FFHQ (FFHQ-Aging 抽樣)", "n": len(rows),
        "rule": f"log(量測值) − β·log(清晰度)，P{MID_PCT}→50、P{HIGH_PCT}→{HIGH_SEV}", "calib": calib, "summary": summary},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print("→", sharpness.CALIB_FILE)


if __name__ == "__main__":
    main()

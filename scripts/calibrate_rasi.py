"""紅色區混合計分 (仿 RASI，skinlens/analysis/rasi.py) 的泛紅 E、微血管 T 校準：FFHQ 參考族群 → models/rasi_calib.json。

E、T 原本是醫師目測的 0–4 分，沒有評過分的照片可以對照，所以用專案的族群校準規則 (scripts/calibrate.py)：
在 log(量測值 + eps) 上，第 65 百分位 → 嚴重度 50、第 95 百分位 → 85，再每 20 分一級。
只用「這一區有泛紅 / 血管」的值校準 (沒有的就是 0 級，不參與)，四區合在一起算。
抽樣和肝斑檢驗相同 (FFHQ-Aging 標籤信心 ≥ 0.8、正臉、沒戴墨鏡，每個年齡層 × 性別最多 N 張)。

用法：.venv/Scripts/python.exe scripts/calibrate_rasi.py [--n 150] [--workers 8]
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
from check_melasma_ffhq import FFHQ, sample  # noqa: E402

MID_PCT, HIGH_PCT, HIGH_SEV = 65, 95, 85
FEATURES = ("erythema", "telangiectasia")


def _init():
    import cv2
    cv2.setNumThreads(1)


def one(job):
    from skinlens.analysis import indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    iid, age, gender = job
    try:
        pp = preprocess(load_image((FFHQ / f"{iid}.png").read_bytes()))
    except (ValueError, FileNotFoundError):
        return None
    r = I.detect_red_areas(pp)
    if "rasi_measure" not in r:
        return None
    return {"id": iid, "age": age, "gender": gender, "measure": r["rasi_measure"],
            "severity_area": r.get("severity_area"), "severity_hayashi": r.get("severity_hayashi")}


def fit(values):
    v = np.asarray(values, float)
    eps = max(float(np.percentile(v, 10)), 0.05 * float(np.median(v)), 1e-3)
    lv = np.log(v + eps)
    mid, high = np.percentile(lv, [MID_PCT, HIGH_PCT])
    scale = max((high - mid) / math.log(HIGH_SEV / (100 - HIGH_SEV)), 1e-3)
    return [round(float(mid), 4), round(float(scale), 4), round(eps, 4)]


def main():
    from skinlens.analysis import rasi
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    if rasi.CALIB_FILE.exists():
        sys.exit(f"{rasi.CALIB_FILE} 已存在：先移走再重算 (校準時嚴重度要用舊方法，量測值不受影響)")
    jobs = sample(a.n)
    with ProcessPoolExecutor(a.workers, initializer=_init) as ex:
        rows = [r for r in ex.map(one, jobs, chunksize=4) if r]
    print(f"FFHQ {len(jobs)} 張，可用 {len(rows)} 張")
    calib, summary = {}, {}
    for f in FEATURES:
        allv = [m[f] for r in rows for m in r["measure"].values()]
        nz = [v for v in allv if v > 0]
        calib[f] = fit(nz)
        g = [rasi.grade(v, calib[f]) for v in allv]
        summary[f] = {"regions": len(allv), "nonzero_pct": round(100 * len(nz) / max(len(allv), 1), 1),
                      "grade_pct": [round(100 * g.count(k) / len(g), 1) for k in range(5)]}
    res = [rasi.score(r["measure"], calib) for r in rows]
    tot = np.array([x["total"] for x in res])
    sev = np.array([x["severity"] for x in res])
    old = np.array([max(r["severity_area"], r["severity_hayashi"]) for r in rows])
    lv = lambda s: [round(float(np.mean((s >= lo) & (s < hi))) * 100, 1) for lo, hi in [(0, 20), (20, 40), (40, 60), (60, 80), (80, 101)]]
    summary["rasi_total_pct"] = {f"P{q}": round(float(np.percentile(tot, q)), 2) for q in (50, 75, 90, 95, 99)}
    summary["levels_pct_new"], summary["levels_pct_old"] = lv(sev), lv(old)
    rasi.CALIB_FILE.write_text(json.dumps({
        "created_at": datetime.now().isoformat(timespec="seconds"), "source": "FFHQ (FFHQ-Aging 抽樣)", "n": len(rows),
        "rule": f"只用有這項的區域，log 尺度 P{MID_PCT}→50、P{HIGH_PCT}→{HIGH_SEV}，每 20 分一級",
        "calib": calib, "summary": summary}, ensure_ascii=False, indent=1), encoding="utf-8")
    for f in FEATURES:
        print(f"{f:15} 有這項的區域 {summary[f]['nonzero_pct']}%｜0–4 級分布 (%) {summary[f]['grade_pct']}")
    print("RASI 總分分位數", summary["rasi_total_pct"])
    print("5 級分布 (優良/輕微/中等/明顯/嚴重 %)  新 (RASI)", summary["levels_pct_new"], "｜舊 (max)", summary["levels_pct_old"])
    print("→", rasi.CALIB_FILE)


if __name__ == "__main__":
    main()

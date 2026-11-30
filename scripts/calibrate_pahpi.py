"""斑點混合計分 (仿 PAHPI，skinlens/analysis/pahpi.py) 的校準：FFHQ 參考族群 → models/pahpi_calib.json。

每一類 (痘疤類 / 其他斑點) 的數量、大小、深淺 (其他斑點計分只用數量) 各自用專案的族群校準規則 (scripts/calibrate.py)：
在 log(量測值 + eps) 上，第 65 百分位 → 嚴重度 50、第 95 百分位 → 85，再每 20 分一級。
只用「有這類斑點」的臉校準 (沒有的就是 0 級)。抽樣和 RASI 校準相同。

用法：.venv/Scripts/python.exe scripts/calibrate_pahpi.py [--n 150] [--workers 8]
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
    r = I.detect_spots(pp)
    if "pahpi_measure" not in r:
        return None
    return {"id": iid, "measure": r["pahpi_measure"], "severity_area": r["severity"]}


def fit(values):
    v = np.asarray(values, float)
    eps = max(float(np.percentile(v, 10)), 0.05 * float(np.median(v)), 1e-3)
    lv = np.log(v + eps)
    mid, high = np.percentile(lv, [MID_PCT, HIGH_PCT])
    scale = max((high - mid) / math.log(HIGH_SEV / (100 - HIGH_SEV)), 1e-3)
    return [round(float(mid), 4), round(float(scale), 4), round(eps, 4)]


def main():
    from skinlens.analysis import pahpi
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    if pahpi.CALIB_FILE.exists():
        sys.exit(f"{pahpi.CALIB_FILE} 已存在：先移走再重算 (校準時嚴重度要用舊方法，量測值不受影響)")
    jobs = sample(a.n)
    with ProcessPoolExecutor(a.workers, initializer=_init) as ex:
        rows = [r for r in ex.map(one, jobs, chunksize=4) if r]
    print(f"FFHQ 抽樣 {len(jobs)} 張，有照片且偵測得到臉 {len(rows)} 張")
    calib, summary = {}, {}
    for c in pahpi.CLASSES:
        have = [r["measure"][c] for r in rows if r["measure"][c]["number"] > 0]
        calib[c] = {k: fit([m[k] for m in have]) for k in pahpi.ITEMS}
        summary[c] = {"faces_with": len(have), "faces_with_pct": round(100 * len(have) / len(rows), 1),
                      "median": {k: round(float(np.median([m[k] for m in have])), 3) for k in pahpi.ITEMS}}
    res = [pahpi.score(r["measure"], calib) for r in rows]
    sev = np.array([x["severity"] for x in res])
    old = np.array([r["severity_area"] for r in rows])
    lv = lambda s: [round(float(np.mean((s >= lo) & (s < hi))) * 100, 1) for lo, hi in [(0, 20), (20, 40), (40, 60), (60, 80), (80, 101)]]
    summary["severity_pct"] = {f"P{q}": round(float(np.percentile(sev, q)), 1) for q in (50, 75, 90, 95, 99)}
    summary["levels_pct_new"], summary["levels_pct_old"] = lv(sev), lv(old)
    pahpi.CALIB_FILE.write_text(json.dumps({
        "created_at": datetime.now().isoformat(timespec="seconds"), "source": "FFHQ (FFHQ-Aging 抽樣)", "n": len(rows),
        "rule": f"只用有這類斑點的臉，log 尺度 P{MID_PCT}→50、P{HIGH_PCT}→{HIGH_SEV}，每 20 分一級",
        "calib": calib, "summary": summary}, ensure_ascii=False, indent=1), encoding="utf-8")
    for c in pahpi.CLASSES:
        print(f"{pahpi.CLASS_NAMES[c]:14} 有這類斑點的臉 {summary[c]['faces_with_pct']}% ({summary[c]['faces_with']} 張)｜中位數 {summary[c]['median']}")
    print("嚴重度分位數", summary["severity_pct"])
    print("5 級分布 (優良/輕微/中等/明顯/嚴重 %)  新 (仿 PAHPI)", summary["levels_pct_new"], "｜舊 (面積)", summary["levels_pct_old"])
    print("→", pahpi.CALIB_FILE)


if __name__ == "__main__":
    main()

"""斑點混合計分 (仿 PAHPI) 的驗證：Kaggle 人工斑點評分 (killa92，195 張，0–5 分；只評估、不訓練)。

用原圖重跑網站的斑點偵測，比較新舊嚴重度和人工分數的排序相關 (Spearman ρ，bootstrap 95% 區間)：
  新  混合計分 (痘疤類仿 PAHPI：數量、大小、深淺；其他斑點：數量；兩類各佔一半)
  舊  斑點面積 % 的族群校準
Kaggle 是 640×640 模糊網路圖 (臉寬中位數約 270 px)，斑點常看不清楚，結果只當參考。

用法：.venv/Scripts/python.exe scripts/eval_spots_kaggle.py [--workers 8]
輸出：models/pahpi_kaggle_eval.json
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _init():
    import cv2
    cv2.setNumThreads(1)


def one(job):
    from skinlens.analysis import indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    path, human = job
    try:
        pp = preprocess(load_image(Path(path).read_bytes()))
    except (ValueError, FileNotFoundError):
        return None
    r = I.detect_spots(pp)
    if "pahpi" not in r:
        return None
    return {"new": r["severity"], "old": r["severity_area"], "human": human,
            "face_px": pp["quality"]["face_px"], "blur": pp["quality"]["blur"]}


def main():
    from scipy.stats import spearmanr
    from skinlens.db import images, annotations
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    by = {}
    for x in annotations.find({"indicator": "spots", "annotator": "kaggle_skin"}, {"image_id": 1, "score": 1}):
        by.setdefault(x["image_id"], []).append(x["score"])
    jobs = [(im["raw_path"], float(np.mean(by[im["_id"]])))
            for im in images.find({"_id": {"$in": list(by)}}, {"raw_path": 1})]
    with ProcessPoolExecutor(a.workers, initializer=_init) as ex:
        rows = [r for r in ex.map(one, jobs, chunksize=4) if r]
    hv = np.array([r["human"] for r in rows])
    rng = np.random.default_rng(0)
    out = {"n": len(rows), "of": len(jobs)}
    print(f"Kaggle 斑點評分 {len(jobs)} 張，偵測得到臉 {len(rows)} 張")
    for k, name in (("new", "新：仿 PAHPI"), ("old", "舊：面積族群校準")):
        v = np.array([r[k] for r in rows])
        rho = float(spearmanr(v, hv)[0])
        boots = [spearmanr(v[i], hv[i])[0] for i in (rng.integers(0, len(v), len(v)) for _ in range(2000))]
        out[k] = {"rho": round(rho, 4), "ci95": [round(float(np.nanpercentile(boots, q)), 4) for q in (2.5, 97.5)]}
        print(f"  {name:14} ρ {rho:.3f}  95% CI {out[k]['ci95']}")
    nv, ov = np.array([r["new"] for r in rows]), np.array([r["old"] for r in rows])
    diff = [spearmanr(nv[i], hv[i])[0] - spearmanr(ov[i], hv[i])[0] for i in (rng.integers(0, len(hv), len(hv)) for _ in range(2000))]
    out["new_minus_old"] = {"mean": round(float(np.nanmean(diff)), 4), "ci95": [round(float(np.nanpercentile(diff, q)), 4) for q in (2.5, 97.5)]}
    print(f"  新 − 舊 {out['new_minus_old']['mean']:+.3f}，95% CI {out['new_minus_old']['ci95']}")
    (ROOT / "models" / "pahpi_kaggle_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("→ models/pahpi_kaggle_eval.json")


if __name__ == "__main__":
    main()

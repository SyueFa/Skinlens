"""紅色區混合計分 (仿 RASI) 的驗證：ACNE04 測試組 (128 張，沒參與痘痘 AI 訓練) 的原始 Hayashi 等級 (皮膚科醫師評的)。

比較四種紅色區嚴重度和醫師等級的一致程度 (Spearman ρ)：
  新   仿 RASI 混合計分 (泛紅 + 痘痘 + 微血管，分區加權)
  舊   max(泛紅面積的族群校準分數, Hayashi 分數)
  只看 Hayashi 分數 / 只看泛紅面積分數
ACNE04 的照片多是約 45° 的側臉 (網站是正臉)，分區會比較不準，這份驗證偏保守。
沒有可用的泛紅標註資料，所以這裡只能驗證「加進泛紅、微血管之後，痘痘嚴重度的排序有沒有變差」。

用法：.venv/Scripts/python.exe scripts/eval_rasi_acne04.py [--workers 6]
輸出：models/rasi_acne04_eval.json
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
IMAGES = ROOT / "datasets/acne04/ACNE04/Classification/Classification/JPEGImages"
DATA = ROOT / "data" / "acne"


def _init():
    import cv2
    cv2.setNumThreads(1)


def one(pid):
    from skinlens.analysis import indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    try:
        pp = preprocess(load_image((IMAGES / f"{pid}.jpg").read_bytes()))
    except (ValueError, FileNotFoundError):
        return None
    r = I.detect_red_areas(pp)
    if "rasi" not in r:
        return None
    return {"id": pid, "new": r["severity"], "old": max(r["severity_area"], r["severity_hayashi"]),
            "hayashi": r["severity_hayashi"], "area": r["severity_area"], "rasi_total": r["rasi"]["total"],
            "yaw": abs((pp["quality"].get("pose") or {}).get("yaw", 0))}


def main():
    from scipy.stats import spearmanr
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    split = json.loads((DATA / "split.json").read_text(encoding="utf-8"))
    levels = json.loads((DATA / "levels.json").read_text(encoding="utf-8"))
    with ProcessPoolExecutor(a.workers, initializer=_init) as ex:
        rows = [r for r in ex.map(one, split["test"], chunksize=2) if r]
    for r in rows:
        r["level"] = levels[r["id"]]
    lv = np.array([r["level"] for r in rows])
    out = {"n": len(rows), "of": len(split["test"]), "spearman": {}}
    print(f"ACNE04 測試組 {len(split['test'])} 張，偵測得到臉 {len(rows)} 張；原始等級分布 {np.bincount(lv, minlength=4).tolist()}")
    rng = np.random.default_rng(0)
    for k, name in (("new", "新：仿 RASI 混合"), ("old", "舊：max(面積, Hayashi)"), ("hayashi", "只看 Hayashi"), ("area", "只看泛紅面積")):
        v = np.array([r[k] for r in rows])
        rho = float(spearmanr(v, lv)[0])
        boots = []
        for _ in range(2000):
            i = rng.integers(0, len(v), len(v))
            boots.append(spearmanr(v[i], lv[i])[0])
        ci = [float(np.nanpercentile(boots, 2.5)), float(np.nanpercentile(boots, 97.5))]
        out["spearman"][k] = {"rho": round(rho, 4), "ci95": [round(x, 4) for x in ci]}
        print(f"  {name:22} ρ {rho:.3f}  95% CI [{ci[0]:.3f}, {ci[1]:.3f}]")
    d = np.array([r["new"] for r in rows]), np.array([r["old"] for r in rows])
    diff = [spearmanr(d[0][i], lv[i])[0] - spearmanr(d[1][i], lv[i])[0] for i in (rng.integers(0, len(lv), len(lv)) for _ in range(2000))]
    out["new_minus_old"] = {"mean": round(float(np.nanmean(diff)), 4),
                            "ci95": [round(float(np.nanpercentile(diff, q)), 4) for q in (2.5, 97.5)]}
    print(f"  新 − 舊：{out['new_minus_old']['mean']:+.3f}，95% CI {out['new_minus_old']['ci95']}")
    out["rows"] = rows
    (ROOT / "models" / "rasi_acne04_eval.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("→ models/rasi_acne04_eval.json")


if __name__ == "__main__":
    main()

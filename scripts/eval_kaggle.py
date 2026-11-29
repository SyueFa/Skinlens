"""Kaggle 人工評分只拿來評估：演算法 (族群校準分數) 和人的判斷差多少。

Kaggle killa92 (195 張，0–5 分) 是 640×640 模糊網路圖，不拿來訓練 (trainer.EVAL_ONLY_SOURCES)。
這裡用資料庫裡存的原始量測值 (features 的 <指標>.raw)，套上和網站相同的校準曲線 (indicators.CALIB) 得到嚴重度，
再和人工分數 (0–5 → 0–100) 比較：
  排序相關 ρ    Spearman：演算法排的高低和人一不一致 (1 = 完全一致，0 = 沒關係)
  平均差         |嚴重度 − 人工分數| 的平均 (0–100 分制)
  等級一致       五級 (優良 / 輕微 / 中等 / 明顯 / 嚴重，每 20 分一級) 完全一樣、差一級以內的比例
另外列出「臉夠大、夠清楚」的子集，看照片品質對結果的影響 (Kaggle 多數照片看不清斑點與毛孔)。
演算法或校準改了以後要先 reextract_features.py 重算特徵。

用法：uv run python scripts/eval_kaggle.py [--source kaggle_skin] [--min-face 400] [--min-blur 10]
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from skinlens.db import images, annotations
from skinlens.analysis.indicators import CALIB, logistic
from skinlens.analysis.knowledge import INDICATORS as KB

INDICATORS = ("spots", "texture", "pores", "brown_spots", "red_areas")


def severity(ind, raw):
    """和 indicators._pack 相同的換算：原始量測值 →(可選對數)→ 校準曲線 → 0–100 嚴重度。"""
    mid, sc, *eps = CALIB[ind]
    x = np.log(raw + eps[0]) if eps else raw
    return logistic(x, mid, sc)


def level(v):
    return min(4, int(v // 20))


def stats(pairs):
    if len(pairs) < 5:
        return None
    s, h = np.array(pairs).T
    lv = np.array([level(a) - level(b) for a, b in pairs])
    return {"n": len(pairs), "rho": spearmanr(s, h).statistic, "mae": float(np.mean(np.abs(s - h))),
            "same": float(np.mean(lv == 0)), "within1": float(np.mean(np.abs(lv) <= 1))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="kaggle_skin")
    ap.add_argument("--min-face", type=int, default=400, help="「清楚子集」的臉寬下限 (px)")
    ap.add_argument("--min-blur", type=float, default=10, help="「清楚子集」的清晰度下限")
    a = ap.parse_args()

    docs = {d["_id"]: d for d in images.find({"source": a.source, "features": {"$ne": None}},
                                              {"features": 1, "quality.face_px": 1, "quality.blur": 1})}
    human = {}
    for r in annotations.find({"image_id": {"$in": list(docs)}}, {"image_id": 1, "indicator": 1, "score": 1}):
        human.setdefault((r["image_id"], r["indicator"]), []).append(r["score"])
    print(f"{a.source}：{len(docs)} 張；清楚子集 = 臉寬 ≥ {a.min_face} px 且清晰度 ≥ {a.min_blur}")
    print(f"{'指標':6} {'張數':>5} {'排序相關ρ':>9} {'平均差':>7} {'等級一致':>8} {'差一級內':>8}   清楚子集 (張數 / ρ / 差一級內)")
    for ind in INDICATORS:
        allp, clear = [], []
        for iid, d in docs.items():
            hs = human.get((iid, ind))
            raw = d["features"].get(f"{ind}.raw")
            if not hs or raw is None:
                continue
            pair = (severity(ind, float(raw)), float(np.mean(hs)))
            allp.append(pair)
            q = d.get("quality", {})
            if q.get("face_px", 0) >= a.min_face and q.get("blur", 0) >= a.min_blur:
                clear.append(pair)
        s, c = stats(allp), stats(clear)
        if not s:
            print(f"{KB[ind]['name']:6} 樣本不足"); continue
        tail = f"{c['n']} / {c['rho']:.2f} / {c['within1']:.0%}" if c else f"{len(clear)} 張 (太少)"
        print(f"{KB[ind]['name']:6} {s['n']:>5} {s['rho']:>9.2f} {s['mae']:>7.1f} {s['same']:>8.0%} {s['within1']:>8.0%}   {tail}")


if __name__ == "__main__":
    main()

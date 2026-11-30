"""斑點分類 (斑點混合計分用)：痘疤類 vs 雀斑，用 Roboflow 作者的標註比較幾種分法。

採用的規則 (使用者決定)：和痘痘 AI 偵測範圍距離 ≤ 5 mm 的斑點 = 痘疤類，其餘 = 其他斑點 (skinlens/analysis/pahpi.py)。
這支腳本同時列出：顏色 + 大小、成群程度、痘痘 AI 各距離的結果 (演算法特徵都接近亂猜 50%)。

演算法找到的每一顆斑點 (detect_spots 的 spot_list) 對到作者標的框 (中心落在框內)：
  akash_skin_problems  PIH (痘疤色素沉澱) → 痘疤類；freckles → 雀斑
  facial_skin          acne scar → 痘疤類；freckle → 雀斑
規則：紅色的 → 痘疤類 (痘疤紅印)；棕色的 → 直徑 ≤ T mm 是雀斑，> T 是痘疤類。
在 train 上挑平衡正確率 (兩類各自答對比例的平均) 最高的 T，valid 只評一次。框都沒標完整，只算有對到框的斑點。

用法：.venv/Scripts/python.exe scripts/tune_spot_split.py [--workers 8]
輸出：models/spot_split.json
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
RF = ROOT / "datasets" / "roboflow"
LABELS = {"akash_skin_problems": {"PIH": "scar", "freckles": "freckle"},
          "facial_skin": {"acne scar": "scar", "freckle": "freckle"}}
SPLIT_ROLE = {"train": "train", "valid": "valid", "test": "valid"}
T_GRID = np.round(np.arange(0.6, 6.01, 0.1), 2)


def jobs():
    out = []
    for ds, lab in LABELS.items():
        for split in ("train", "valid", "test"):
            f = RF / ds / split / "_annotations.coco.json"
            if not f.exists():
                continue
            a = json.loads(f.read_text(encoding="utf-8"))
            cats = {c["id"]: c["name"] for c in a["categories"]}
            by = {}
            for x in a["annotations"]:
                if cats[x["category_id"]] in lab:
                    by.setdefault(x["image_id"], []).append((lab[cats[x["category_id"]]], *x["bbox"]))
            for im in a["images"]:
                if im["id"] in by:
                    out.append((str(RF / ds / split / im["file_name"]), im["width"], im["height"], by[im["id"]], SPLIT_ROLE[split]))
    return out


def _init():
    import cv2
    cv2.setNumThreads(1)


def one(job):
    import cv2
    from skinlens.analysis import indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    path, aw, ah, boxes, role = job
    try:
        img = load_image(Path(path).read_bytes())
        if (img.shape[1] >= img.shape[0]) != (aw >= ah):
            return []
        pp = preprocess(img)
    except ValueError:
        return []
    sx, sy = img.shape[1] / aw, img.shape[0] / ah
    spots = I.detect_spots(pp).get("spot_list", [])
    acne = I._acne_ai(pp) if I.acne_seg.available() else None
    amask = acne[0].astype(np.uint8) if acne else None
    ai_dist = cv2.distanceTransform(1 - amask, cv2.DIST_L2, 3) if amask is not None and amask.any() else None
    fboxes = []
    for lab, x, y, w, h in boxes:
        pts = np.array([[x, y], [x + w, y], [x + w, y + h], [x, y + h]], np.float32) * [sx, sy]
        fp = cv2.transform(pts[None], pp["warp"])[0]
        fboxes.append((lab, *(fp.min(0) - 2), *(fp.max(0) + 2)))
    rows = []
    px_mm = pp["ipd"] / I.MM_PER_IPD
    xy = np.array([[s["x"], s["y"]] for s in spots]) if spots else np.zeros((0, 2))
    for k, s in enumerate(spots):
        hit = {lab for lab, x0, y0, x1, y1 in fboxes if x0 <= s["x"] <= x1 and y0 <= s["y"] <= y1}
        if len(hit) == 1:
            near = int((np.hypot(*(xy - xy[k]).T) <= 5 * px_mm).sum() - 1)     # 周圍 5 mm 內的其他斑點 (雀斑成群)
            yi, xi = min(int(s["y"]), amask.shape[0] - 1) if amask is not None else 0, min(int(s["x"]), amask.shape[1] - 1) if amask is not None else 0
            ai_mm = float(ai_dist[yi, xi]) / px_mm if ai_dist is not None else 99.0   # 離痘痘 AI 偵測範圍幾 mm (0 = 重疊)
            rows.append({"role": role, "label": hit.pop(), "d_mm": s["d_mm"], "color": s["color"], "z": s["z"],
                         "near": near, "ai_mm": ai_mm, "img": Path(path).name})
    return rows


def predict(rows, t):
    return ["scar" if r["color"] == "red" or r["d_mm"] > t else "freckle" for r in rows]


def balanced_acc(rows, t):
    pred = predict(rows, t)
    acc = []
    for c in ("scar", "freckle"):
        idx = [i for i, r in enumerate(rows) if r["label"] == c]
        acc.append(np.mean([pred[i] == c for i in idx]) if idx else np.nan)
    return float(np.nanmean(acc)), acc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    js = jobs()
    with ProcessPoolExecutor(a.workers, initializer=_init) as ex:
        rows = [r for rs in ex.map(one, js, chunksize=4) for r in rs]
    tr = [r for r in rows if r["role"] == "train"]
    va = [r for r in rows if r["role"] == "valid"]
    print(f"照片 {len(js)} 張；對到框的斑點 train {len(tr)} / valid {len(va)}")
    for c in ("scar", "freckle"):
        sel = [r for r in rows if r["label"] == c]
        d = np.array([r["d_mm"] for r in sel if r["color"] == "brown"])
        print(f"  {c:8} {len(sel)} 顆：紅色 {np.mean([r['color'] == 'red' for r in sel]):.0%}；"
              f"棕色直徑中位數 {np.median(d):.2f} mm (P25 {np.percentile(d, 25):.2f}、P75 {np.percentile(d, 75):.2f})；"
              f"深淺中位數 {np.median([r['z'] for r in sel]):.2f}")
    best = max(T_GRID, key=lambda t: balanced_acc(tr, t)[0])
    btr, acc_tr = balanced_acc(tr, best)
    bva, acc_va = balanced_acc(va, best)
    print(f"切點 T = {best} mm (train 挑)：train 平衡正確率 {btr:.1%} (痘疤類 {acc_tr[0]:.1%}、雀斑 {acc_tr[1]:.1%})；"
          f"valid {bva:.1%} (痘疤類 {acc_va[0]:.1%}、雀斑 {acc_va[1]:.1%})")
    base_va = balanced_acc(va, 99)[0]   # 對照：棕色全部當雀斑 (只用顏色分)
    print(f"對照：只用顏色分 (棕色都當雀斑) valid 平衡正確率 {base_va:.1%}")
    for c in ("scar", "freckle"):
        sel = [r["near"] for r in rows if r["label"] == c]
        print(f"  {c:8} 周圍 5 mm 內其他斑點數：中位數 {np.median(sel):.0f}、平均 {np.mean(sel):.1f}")
    def bacc_near(rs, k):
        acc = []
        for c in ("scar", "freckle"):
            sel = [r for r in rs if r["label"] == c]
            acc.append(np.mean([(("freckle" if r["near"] >= k else "scar") == c) for r in sel]))
        return float(np.mean(acc)), acc
    kbest = max(range(0, 15), key=lambda k: bacc_near(tr, k)[0])
    def bacc_ai(rs, m):
        acc = []
        for c in ("scar", "freckle"):
            sel = [r for r in rs if r["label"] == c]
            acc.append(np.mean([(("scar" if r["ai_mm"] <= m else "freckle") == c) for r in sel]))
        return float(np.mean(acc)), acc
    grid = [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 15.0]
    for m in grid:
        t_, v_ = bacc_ai(tr, m), bacc_ai(va, m)
        print(f"    重疊距離 ≤ {m:4} mm：train {t_[0]:.1%}｜valid {v_[0]:.1%} (痘疤類 {v_[1][0]:.1%}、雀斑 {v_[1][1]:.1%})")
    mbest = max(grid, key=lambda m: bacc_ai(tr, m)[0])
    for c in ("scar", "freckle"):
        sel = [r for r in rows if r["label"] == c]
        print(f"  {c:8} 和痘痘 AI 重疊 (≤ {mbest} mm) 的比例 {np.mean([r['ai_mm'] <= mbest for r in sel]):.1%}")
    va_ai = bacc_ai(va, mbest)
    print(f"痘痘 AI 重疊 → 痘疤類、其餘 → 雀斑 (距離 ≤ {mbest} mm 算重疊)：train {bacc_ai(tr, mbest)[0]:.1%}，"
          f"valid {va_ai[0]:.1%} (痘疤類 {va_ai[1][0]:.1%}、雀斑 {va_ai[1][1]:.1%})")
    print(f"只用成群程度 (周圍 ≥ {kbest} 顆 → 雀斑)：train {bacc_near(tr, kbest)[0]:.1%}，valid {bacc_near(va, kbest)[0]:.1%} {bacc_near(va, kbest)[1]}")
    ai_table = {str(m): {"train": round(bacc_ai(tr, m)[0], 4), "valid": round(bacc_ai(va, m)[0], 4),
                         "valid_scar_acc": round(float(bacc_ai(va, m)[1][0]), 4), "valid_freckle_acc": round(float(bacc_ai(va, m)[1][1]), 4)}
                for m in grid}
    (ROOT / "models" / "spot_split.json").write_text(json.dumps({
        "adopted_rule": "和痘痘 AI 偵測範圍距離 ≤ 5 mm → 痘疤類，其餘 → 其他斑點 (距離放更寬分數更高，但那是資料偏差：雀斑框多在沒長痘痘的人臉上)",
        "adopted_mm": 5.0, "ai_overlap_by_mm": ai_table,
        "size_rule": "紅色 → 痘疤類；棕色直徑 ≤ freckle_max_mm → 雀斑 (對照，接近亂猜)", "freckle_max_mm": float(best),
        "train": {"n": len(tr), "balanced_acc": round(btr, 4), "scar_acc": round(float(acc_tr[0]), 4), "freckle_acc": round(float(acc_tr[1]), 4)},
        "valid": {"n": len(va), "balanced_acc": round(bva, 4), "scar_acc": round(float(acc_va[0]), 4), "freckle_acc": round(float(acc_va[1]), 4)},
        "valid_color_only": round(base_va, 4), "source": "Roboflow akash_skin_problems (PIH, freckles) + facial_skin (acne scar, freckle)"},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print("→ models/spot_split.json")


if __name__ == "__main__":
    main()

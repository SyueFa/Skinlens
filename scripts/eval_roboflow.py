"""用 Roboflow 公開資料集的作者標註評估：斑點、紅色區的「找到率」，棕色斑能不能分開正常與色斑。

標註是資料集作者做的 (CC BY 4.0 / MIT)，這裡只拿來比對、不拿來訓練。下載：scripts/download_roboflow.py
  akash_skin_problems  PIH (痘疤色素沉澱) → 斑點、棕色斑；papule / pustule (發炎痘痘) → 紅色區；freckles → 斑點
  facial_skin          acne scar、freckle、dark spot → 斑點
  pigmentation_cls     整張分類：normal vs 色斑類 (melasma、dark spots、hyperpigmentation、pigmentation) → 棕色斑

找到率 = 作者標的框裡，有被我們的病灶遮罩碰到的比例 (框轉到臉部座標、外擴 2 px)。
只算框中心落在演算法分析範圍 (SPOT_ROI：額頭、眉間、鼻、兩頰的皮膚) 內的框。
這些資料集的框都沒標完整 (臉上明顯的病灶常常只標幾個)，所以不算正確率，改附兩個對照：
  覆蓋率      病灶遮罩佔分析範圍的比例 (把整張臉都標起來，找到率也會是 100%)
  隨機基準    同樣大小的框隨機放在分析範圍內的找到率 (= 亂猜的水準)；真正的找到率要明顯高於它才有意義
  集中度      框內被標成病灶的面積比例 ÷ 整個分析範圍的比例 (不受框大小影響)。1 = 和亂猜一樣，越大越集中在作者標的病灶上
有些資料集一個框框住一整片病灶 (例如一片雀斑)，框很大時找到率和隨機基準都會很高，這時看集中度。
主要結果只用「清楚的正臉」(臉寬 ≥ 400 px、清晰度 ≥ 10、左右轉 ≤ 20°)。

用法：uv run python scripts/eval_roboflow.py [--workers 8] [--all-quality]
"""
import argparse
import json
import sys
import zlib
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
RF = ROOT / "datasets" / "roboflow"
# 資料集 → {作者的類別: [對應我們的指標]}
DETECTION = {
    "akash_skin_problems": {"PIH": ["spots", "brown_spots"], "freckles": ["spots"], "Melasma": ["brown_spots"],
                            "papule": ["red_areas"], "pustule": ["red_areas"]},
    "facial_skin": {"acne scar": ["spots"], "freckle": ["spots"], "dark spot": ["spots"], "darkspot": ["spots"]},
}
PIGMENT = ("melasma", "dark spots", "hyperpigmentation", "pigmentation")
GOOD = {"face_px": 400, "blur": 10.0, "yaw": 20.0}
NAMES = {"spots": "斑點", "brown_spots": "棕色斑", "red_areas": "紅色區"}


def _init():
    import cv2
    cv2.setNumThreads(1)


def _good(q):
    return (q["face_px"] >= GOOD["face_px"] and q["blur"] >= GOOD["blur"]
            and abs((q.get("pose") or {}).get("yaw", 0)) <= GOOD["yaw"])


def eval_image(job):
    """一張照片：前處理 → 三個指標的遮罩 → 每個框有沒有被碰到 (含隨機基準)。"""
    import cv2
    from skinlens.analysis import indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    path, ann_w, ann_h, boxes = job                   # boxes: [(類別, x, y, w, h)] 原圖座標
    try:
        img = load_image(Path(path).read_bytes())
    except ValueError:
        return None
    h, w = img.shape[:2]
    if (w >= h) != (ann_w >= ann_h):                 # 方向和標註對不上 (EXIF 轉向)：不猜，略過
        return {"skip": "orientation"}
    sx, sy = w / ann_w, h / ann_h
    try:
        pp = preprocess(img)
    except ValueError:
        return {"skip": "no_face"}
    q = pp["quality"]
    roi = I._roi(pp["regions"], I.SPOT_ROI) & (pp["skin"] > 0)
    masks = {k: fn(pp)["mask"].astype(bool) for k, fn in
             (("spots", I.detect_spots), ("brown_spots", I.detect_brown_spots), ("red_areas", I.detect_red_areas))}
    M = pp["warp"]
    H, W = roi.shape
    rng = np.random.default_rng(zlib.crc32(Path(path).name.encode()))   # 固定種子：每次執行的隨機基準都一樣
    ys, xs = np.nonzero(roi)
    out = {"good": _good(q), "coverage": {k: float(m[roi].mean()) if roi.any() else 0.0 for k, m in masks.items()},
           "boxes": []}
    for cls, x, y, bw, bh in boxes:
        pts = np.array([[x, y], [x + bw, y], [x + bw, y + bh], [x, y + bh]], np.float32) * [sx, sy]
        fp = cv2.transform(pts[None], M)[0]          # 原圖 → 臉部座標
        cx, cy = fp.mean(0)
        if not (0 <= cx < W and 0 <= cy < H and roi[int(cy), int(cx)]):
            continue                                  # 框中心不在分析範圍：演算法本來就不看那裡
        x0, y0 = np.floor(fp.min(0)).astype(int) - 2
        x1, y1 = np.ceil(fp.max(0)).astype(int) + 2
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
        hit = {k: bool(m[y0:y1, x0:x1].any()) for k, m in masks.items()}
        dens = {k: float(m[y0:y1, x0:x1].mean()) if (y1 > y0 and x1 > x0) else 0.0 for k, m in masks.items()}
        # 隨機基準：同樣大小的框放到分析範圍內的隨機位置
        i = rng.integers(len(xs))
        bw2, bh2 = (x1 - x0) // 2, (y1 - y0) // 2
        rx0, ry0 = max(xs[i] - bw2, 0), max(ys[i] - bh2, 0)
        rnd = {k: bool(m[ry0:ry0 + (y1 - y0), rx0:rx0 + (x1 - x0)].any()) for k, m in masks.items()}
        out["boxes"].append({"cls": cls, "hit": hit, "rand": rnd, "dens": dens})
    return out


def eval_pigment(path):
    from skinlens.analysis import indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    try:
        pp = preprocess(load_image(Path(path).read_bytes()))
    except ValueError:
        return None
    return {"severity": I.detect_brown_spots(pp)["severity"], "good": _good(pp["quality"])}


def coco_jobs(ds):
    jobs = []
    for split in ("train", "valid", "test"):
        f = RF / ds / split / "_annotations.coco.json"
        if not f.exists():
            continue
        ann = json.loads(f.read_text(encoding="utf-8"))
        cats = {c["id"]: c["name"] for c in ann["categories"]}
        by = defaultdict(list)
        for a in ann["annotations"]:
            if cats[a["category_id"]] in DETECTION[ds]:
                by[a["image_id"]].append((cats[a["category_id"]], *a["bbox"]))
        for im in ann["images"]:
            if by.get(im["id"]):
                jobs.append((str(RF / ds / split / im["file_name"]), im["width"], im["height"], by[im["id"]]))
    return jobs


def auc(pos, neg):
    """Mann-Whitney AUC：隨機一張色斑照片的分數高於隨機一張正常照片的機率 (0.5 = 分不開)。"""
    pos, neg = np.asarray(pos), np.asarray(neg)
    if not len(pos) or not len(neg):
        return float("nan")
    gt = (pos[:, None] > neg[None, :]).mean()
    eq = (pos[:, None] == neg[None, :]).mean()
    return float(gt + eq / 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--all-quality", action="store_true", help="不限清楚正臉，全部照片都算")
    a = ap.parse_args()
    keep = (lambda r: True) if a.all_quality else (lambda r: r["good"])
    summary = {}
    with ProcessPoolExecutor(a.workers, initializer=_init) as pool:
        for ds, mapping in DETECTION.items():
            jobs = coco_jobs(ds)
            if not jobs:
                print(f"{ds}：沒有資料 (先跑 scripts/download_roboflow.py)"); continue
            res = [r for r in pool.map(eval_image, jobs, chunksize=2) if r]
            used = [r for r in res if "skip" not in r and keep(r)]
            skips = defaultdict(int)
            for r in res:
                if "skip" in r:
                    skips[r["skip"]] += 1
            print(f"\n=== {ds}：有相關框的照片 {len(jobs)} 張，使用 {len(used)} 張"
                  f"{'' if a.all_quality else ' (清楚正臉)'}；略過 {dict(skips)}")
            print(f"{'作者類別':10} {'→ 指標':6} {'框數':>5} {'找到率':>7} {'隨機基準':>8} {'覆蓋率':>7} {'集中度':>7}")
            for cls, inds in mapping.items():
                for ind in inds:
                    bx = [b for r in used for b in r["boxes"] if b["cls"] == cls]
                    if len(bx) < 5:
                        continue
                    rec = np.mean([b["hit"][ind] for b in bx])
                    rnd = np.mean([b["rand"][ind] for b in bx])
                    cov = np.mean([r["coverage"][ind] for r in used if any(b["cls"] == cls for b in r["boxes"])])
                    enr = np.mean([b["dens"][ind] for b in bx]) / max(cov, 1e-9)
                    print(f"{cls:10} {NAMES[ind]:6} {len(bx):>5} {rec:>7.0%} {rnd:>8.0%} {cov:>7.1%} {enr:>6.1f}×")
                    summary[f"{ds}/{cls}/{ind}"] = {"boxes": len(bx), "recall": round(float(rec), 3),
                                                    "random": round(float(rnd), 3), "coverage": round(float(cov), 4),
                                                    "enrichment": round(float(enr), 2)}

        # 棕色斑：正常 vs 色斑 (整張分類)
        root = RF / "pigmentation_cls"
        if root.exists():
            files = [(p, p.parent.name) for p in root.glob("*/*/*") if p.suffix.lower() in (".jpg", ".jpeg", ".png")]
            res = list(pool.map(eval_pigment, [str(p) for p, _ in files], chunksize=4))
            sev = defaultdict(list)
            for (p, cls), r in zip(files, res):
                if r and keep(r):
                    sev[cls].append(r["severity"])
            pos = [s for c in PIGMENT for s in sev.get(c, [])]
            print(f"\n=== pigmentation_cls：偵測到臉 {sum(1 for r in res if r)} / {len(files)} 張")
            for c in ("normal",) + PIGMENT:
                if sev.get(c):
                    print(f"  {c:18} {len(sev[c]):>4} 張  棕色斑嚴重度中位數 {np.median(sev[c]):5.1f}")
            a_ = auc(pos, sev.get("normal", []))
            print(f"  AUC (色斑類 vs normal) = {a_:.3f}  (0.5 = 分不開，1 = 完全分開)")
            summary["pigmentation_cls/auc"] = {"auc": round(a_, 3), "n_pigment": len(pos), "n_normal": len(sev.get("normal", []))}
    out = ROOT / "models" / ("roboflow_eval_all.json" if a.all_quality else "roboflow_eval.json")
    out.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n→ {out}")


if __name__ == "__main__":
    main()

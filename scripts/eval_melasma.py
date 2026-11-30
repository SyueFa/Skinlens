"""用 Roboflow「Melasma Segmentation」資料集作者畫的肝斑範圍，評估棕色斑演算法找的範圍準不準。

資料：datasets/roboflow/melasma_seg (scripts/download_roboflow.py --only melasma_seg)，539 張臨床照片，
COCO 格式、標註是壓縮 RLE。作者每張照片大多只圈一兩塊最明顯的肝斑，其他色素沒有標，
所以「正確率」會被低估；主要看不受這點影響的指標：
  像素 AUC    分析範圍內，隨機一個肝斑像素的黑色素 (平滑後 z 值) 高於隨機一個非肝斑像素的機率 (0.5 = 分不開)
  找到率      作者圈的每塊肝斑，有被棕色斑遮罩碰到的比例
  集中度      肝斑範圍內被標成棕色斑的比例 ÷ 整個分析範圍的比例 (1 = 和亂猜一樣)
  Dice        棕色斑遮罩和肝斑範圍的重疊 (標註只圈一部分，參考用)
  Spearman    每張照片：作者圈的肝斑面積 % vs 我們的棕色斑面積 % / 分數
只算演算法的分析範圍 (SPOT_ROI：額頭、眉間、鼻子、兩頰的皮膚)，肝斑在範圍內少於 50 px 的照片不算。

用法：.venv/Scripts/python.exe scripts/eval_melasma.py [--split test] [--workers 8]
結果寫到 models/melasma_eval.json (每張照片的數字也存，之後 AI 用同一份測試組比)。
"""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DS = ROOT / "datasets" / "roboflow" / "melasma_seg"
MIN_GT = 50


def rle_decode(seg):
    """COCO 壓縮 RLE → bool 遮罩 (h, w)。和 pycocotools 的 rleFrString 同一套規則 (欄優先)。"""
    h, w = seg["size"]
    s = seg["counts"]
    if isinstance(s, list):
        counts = s
    else:
        counts, p = [], 0
        while p < len(s):
            x = k = 0
            more = 1
            while more:
                c = ord(s[p]) - 48
                x |= (c & 0x1f) << (5 * k)
                more = c & 0x20
                p += 1
                k += 1
                if not more and (c & 0x10):
                    x |= -1 << (5 * k)
            if len(counts) > 2:
                x += counts[-2]
            counts.append(x)
    flat = np.zeros(h * w, np.uint8)
    pos, val = 0, 0
    for c in counts:
        flat[pos:pos + c] = val
        pos += c
        val ^= 1
    return flat.reshape((w, h)).T.astype(bool)


def load_split(split):
    a = json.loads((DS / split / "_annotations.coco.json").read_text(encoding="utf-8"))
    by = {}
    for x in a["annotations"]:
        if isinstance(x.get("segmentation"), dict):
            by.setdefault(x["image_id"], []).append(x["segmentation"])
    return [(str(DS / split / im["file_name"]), im["width"], im["height"], by.get(im["id"], []), split)
            for im in a["images"]]


def _init():
    import cv2
    cv2.setNumThreads(1)


def gt_mask(segs, h, w):
    m = np.zeros((h, w), bool)
    for s in segs:
        d = rle_decode(s)
        if d.shape == m.shape:
            m |= d
    return m


def pixel_auc(pos, neg, n=20000, seed=0):
    rng = np.random.default_rng(seed)
    pos = rng.choice(pos, min(n, len(pos)), replace=False)
    neg = rng.choice(neg, min(n, len(neg)), replace=False)
    r = np.argsort(np.argsort(np.concatenate([pos, neg]))) + 1
    return float((r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def eval_image(job):
    import cv2
    from skimage.measure import label
    from skinlens.analysis import chromophore, indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    path, aw, ah, segs, split = job
    if not segs:
        return None
    try:
        img = load_image(Path(path).read_bytes())
    except ValueError:
        return None
    h, w = img.shape[:2]
    if (w, h) != (aw, ah):
        return {"file": Path(path).name, "split": split, "skip": "size"}
    try:
        pp = preprocess(img)
    except ValueError:
        return {"file": Path(path).name, "split": split, "skip": "no_face"}
    res = I.detect_brown_spots(pp)
    pred = res["mask"].astype(bool)
    H, W = pred.shape
    gt = cv2.warpAffine(gt_mask(segs, ah, aw).astype(np.uint8), pp["warp"], (W, H), flags=cv2.INTER_NEAREST) > 0
    roi = I._roi(pp["regions"], I.SPOT_ROI) & (pp["skin"] > 0)
    g, p = gt & roi, pred & roi
    q = pp["quality"]
    out = {"file": Path(path).name, "split": split, "face_px": q["face_px"], "blur": q["blur"],
           "yaw": abs((q.get("pose") or {}).get("yaw", 0)), "gt_px": int(g.sum())}
    if g.sum() < MIN_GT:
        out["skip"] = "gt_outside_roi"
        return out
    lab, n = label(g, return_num=True)
    found = sum(bool(p[lab == i].any()) for i in range(1, n + 1))
    mh = chromophore.maps(pp)
    mel = cv2.GaussianBlur(mh[0], (0, 0), 1.2)
    valid = I._core(pp)
    base, sig = chromophore.robust_stats(mel[valid])
    zs = cv2.GaussianBlur((mel - base) / max(sig, I.SPOT_FLOOR[0]), (0, 0), 6)
    out.update({
        "gt_pct": float(100 * g.sum() / roi.sum()), "pred_pct": float(100 * p.sum() / roi.sum()),
        "raw": float(res["raw"]), "severity": float(res.get("severity", 0.0)),
        "dice": float(2 * (g & p).sum() / max(g.sum() + p.sum(), 1)),
        "dens_in": float(p[g].mean()), "dens_roi": float(p.mean()),
        "n_gt": int(n), "n_found": int(found),
        "auc": pixel_auc(zs[g], zs[roi & ~g]) if (roi & ~g).sum() > 100 else None,
    })
    return out


def summarize(rows, title):
    if not rows:
        print(f"{title}: 沒有可算的照片")
        return {}
    from scipy.stats import spearmanr
    f = lambda k: np.array([r[k] for r in rows if r.get(k) is not None], float)
    dens_in, dens_roi = f("dens_in"), f("dens_roi")
    s = {"n": len(rows),
         "auc": float(np.mean(f("auc"))),
         "recall": float(f("n_found").sum() / f("n_gt").sum()),
         "concentration": float(dens_in.mean() / max(dens_roi.mean(), 1e-9)),
         "dice": float(np.mean(f("dice"))),
         "coverage": float(dens_roi.mean()),
         "spearman_raw": float(spearmanr(f("gt_pct"), f("raw"))[0]),
         "spearman_severity": float(spearmanr(f("gt_pct"), f("severity"))[0])}
    print(f"{title}: {s['n']} 張｜像素 AUC {s['auc']:.3f}｜找到率 {s['recall']:.1%}｜集中度 {s['concentration']:.2f}｜"
          f"Dice {s['dice']:.3f}｜覆蓋率 {s['coverage']:.1%}｜Spearman 面積 {s['spearman_raw']:.2f} / 分數 {s['spearman_severity']:.2f}")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", nargs="*", default=["train", "valid", "test"])
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    jobs = [j for sp in a.split for j in load_split(sp)]
    with ProcessPoolExecutor(a.workers, initializer=_init) as ex:
        rows = [r for r in ex.map(eval_image, jobs, chunksize=4) if r]
    skips = {}
    for r in rows:
        if "skip" in r:
            skips[r["skip"]] = skips.get(r["skip"], 0) + 1
    ok = [r for r in rows if "skip" not in r]
    print(f"共 {len(jobs)} 張，可算 {len(ok)} 張，略過 {skips}")
    front = [r for r in ok if r["yaw"] <= 20]
    summary = {"all": summarize(ok, "全部"), "frontal": summarize(front, "正臉 (|yaw| ≤ 20°)")}
    for sp in a.split:
        summary[sp] = summarize([r for r in ok if r["split"] == sp], f"  {sp}")
    out = ROOT / "models" / "melasma_eval.json"
    out.write_text(json.dumps({"method": "algorithm", "summary": summary, "skips": skips, "rows": rows},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("→", out)


if __name__ == "__main__":
    main()

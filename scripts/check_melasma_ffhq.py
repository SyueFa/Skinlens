"""肝斑 AI vs 演算法：在 FFHQ 上用「肝斑好發在誰身上」做間接檢驗 (FFHQ 沒有肝斑標註，不能算準確度)。

醫學上的共識：肝斑多在 30–50 歲女性 (女:男約 9:1)，小孩幾乎沒有。所以一個可信的肝斑偵測器應該：
  1. 小孩 (3–14 歲) 幾乎不標                          → 看「小孩被標成有肝斑的比例」(越低越好，= 誤報)
  2. 30–49 歲女性明顯多於同齡男性、也多於小孩         → 看比值 (越大越好)
  3. 在 FFHQ (網路照片、膚色多半較淺) 上不會到處亂標   → 看整體覆蓋率
「有肝斑」= 肝斑範圍占分析範圍 (SPOT_ROI) ≥ HAS_PCT %。比較三種方法 (都在同一張 600 px 臉、同一個分析範圍)：
  AI              models/melasma_seg.pt (U-Net，門檻用訓練時 valid 決定的)
  演算法          detect_brown_spots 的「大片色素沉澱」(diffuse) 部分
  演算法調門檻    黑色素 z 值 > train_melasma_seg.py 在肝斑資料上挑的門檻
抽樣：FFHQ-Aging 標籤信心 ≥ 0.8、正臉 (|yaw| ≤ 20°)，每個年齡層 × 性別最多 N 張 (固定種子)。
用法：.venv/Scripts/python.exe scripts/check_melasma_ffhq.py [--n 150] [--workers 6] [--tag _neg]  (--tag 選 models/melasma_seg<tag>.pt)
輸出：models/melasma_ffhq_check.json；scratchpad 外的圖：data/melasma/ffhq_check_*.jpg (誤報最多的小孩、分數最高的女性)
"""
import argparse
import csv
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
FFHQ = ROOT / "datasets" / "ffhq_images1024"
LABELS = ROOT / "datasets" / "ffhq_aging" / "ffhq_aging_labels.csv"
AGES = ["3-6", "7-9", "10-14", "20-29", "30-39", "40-49", "50-69"]
KIDS = {"3-6", "7-9", "10-14"}
HAS_PCT = 1.0


def sample(n, seed=0):
    by = {}
    for r in csv.DictReader(open(LABELS, encoding="utf-8")):
        if (float(r["age_group_confidence"]) < 0.8 or float(r["gender_confidence"]) < 0.8 or r["age_group"] not in AGES
                or abs(float(r["head_yaw"])) > 20 or r["glasses"] == "Dark"):
            continue
        by.setdefault((r["age_group"], r["gender"]), []).append(r["image_number"].zfill(5))
    rng = random.Random(seed)
    return [(i, a, g) for (a, g), ids in sorted(by.items()) for i in rng.sample(ids, min(n, len(ids)))]


def _init():
    import cv2
    cv2.setNumThreads(1)


def one(job):
    import cv2
    from skinlens.analysis import chromophore, indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    iid, age, gender = job
    try:
        pp = preprocess(load_image((FFHQ / f"{iid}.png").read_bytes()))
    except (ValueError, FileNotFoundError):
        return None
    res = I.detect_brown_spots(pp)
    roi = I._roi(pp["regions"], I.SPOT_ROI) & (pp["skin"] > 0)
    if roi.sum() < 500:
        return None
    mel = cv2.GaussianBlur(chromophore.maps(pp)[0], (0, 0), 1.2)
    base, sig = chromophore.robust_stats(mel[I._core(pp)])
    zs = cv2.GaussianBlur((mel - base) / max(sig, I.SPOT_FLOOR[0]), (0, 0), 6)
    return {"id": iid, "age": age, "gender": gender, "face": pp["face"], "roi": roi, "zs": zs.astype(np.float16),
            "diffuse_pct": float(res.get("diffuse_pct", 0.0)), "tone": pp["quality"].get("skin_tone")}


def main():
    import cv2
    import torch
    import segmentation_models_pytorch as smp
    from train_melasma_seg import norm
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=150)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    ck = torch.load(ROOT / "models" / f"melasma_seg{a.tag}.pt", map_location="cpu", weights_only=False)
    zthr = json.loads((ROOT / "models" / f"melasma_seg{a.tag}_metrics.json").read_text(encoding="utf-8"))["algorithm_z_threshold"]
    model = smp.Unet(ck["encoder"], encoder_weights=None, classes=1)
    model.load_state_dict(ck["state_dict"])
    model = model.cuda().eval()
    jobs = sample(a.n)
    print(f"抽樣 {len(jobs)} 張 (每組最多 {a.n})", flush=True)
    rows, keep = [], []
    with ProcessPoolExecutor(a.workers, initializer=_init) as ex, torch.no_grad():
        for k, r in enumerate(ex.map(one, jobs, chunksize=4), 1):
            if r is None:
                continue
            x = norm(r["face"])
            h, w = x.shape[:2]
            H, W = (h + 31) // 32 * 32, (w + 31) // 32 * 32
            xt = torch.from_numpy(np.pad(x, ((0, H - h), (0, W - w), (0, 0)), mode="reflect").transpose(2, 0, 1).copy())[None].cuda()
            with torch.autocast("cuda", dtype=torch.bfloat16):
                p = (torch.sigmoid(model(xt).float()) + torch.sigmoid(model(xt.flip(3)).float()).flip(3)) / 2
            prob = p[0, 0, :h, :w].cpu().numpy()
            roi = r["roi"]
            ai = (prob > ck["threshold"]) & roi
            row = {"id": r["id"], "age": r["age"], "gender": r["gender"], "tone": r["tone"],
                   "ai_pct": float(100 * ai.sum() / roi.sum()),
                   "algo_pct": r["diffuse_pct"],
                   "tuned_pct": float(100 * ((r["zs"].astype(np.float32) > zthr) & roi).sum() / roi.sum())}
            rows.append(row)
            keep.append((row, r["face"], ai))
            if k % 200 == 0:
                print(f"  {k}/{len(jobs)}", flush=True)

    methods = {"ai_pct": "AI", "algo_pct": "演算法 (diffuse)", "tuned_pct": f"演算法調門檻 (z > {zthr})"}
    groups = [(ag, g) for ag in AGES for g in ("female", "male")]
    table = {}
    print(f"\n「有肝斑」= 範圍 ≥ 分析範圍的 {HAS_PCT}%；每格：有肝斑的比例 (平均覆蓋率)")
    print(f"{'年齡':7}{'性別':4}{'張數':>5}  " + "  ".join(f"{n:>22}" for n in methods.values()))
    for ag, g in groups:
        sel = [r for r in rows if r["age"] == ag and r["gender"] == g]
        if not sel:
            continue
        cells = {m: (float(np.mean([r[m] >= HAS_PCT for r in sel])), float(np.mean([r[m] for r in sel]))) for m in methods}
        table[f"{ag}|{g}"] = {"n": len(sel), **{m: {"has": c[0], "mean_pct": c[1]} for m, c in cells.items()}}
        print(f"{ag:7}{'女' if g == 'female' else '男':4}{len(sel):>5}  " +
              "  ".join(f"{cells[m][0]:>12.0%} ({cells[m][1]:5.1f}%)" for m in methods))

    def rate(m, cond):
        sel = [r for r in rows if cond(r)]
        return float(np.mean([r[m] >= HAS_PCT for r in sel])) if sel else float("nan")
    women = lambda r: r["gender"] == "female" and r["age"] in ("30-39", "40-49")
    men = lambda r: r["gender"] == "male" and r["age"] in ("30-39", "40-49")
    kids = lambda r: r["age"] in KIDS
    summary = {}
    print("\n檢驗 (越符合醫學共識越好)：")
    for m, n in methods.items():
        w, mm, kd = rate(m, women), rate(m, men), rate(m, kids)
        summary[m] = {"women_30_49": w, "men_30_49": mm, "kids": kd,
                      "women_over_men": w / mm if mm else None, "women_over_kids": w / kd if kd else None}
        print(f"  {n:24} 30–49 歲女性 {w:5.0%}｜同齡男性 {mm:5.0%}｜小孩 (誤報) {kd:5.0%}｜"
              f"女/男 {w / mm if mm else float('inf'):4.1f} 倍｜女/小孩 {w / kd if kd else float('inf'):4.1f} 倍")

    def sheet(items, path):
        tiles = []
        for row, face, m in items[:8]:
            v = face.copy()
            cnt, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cv2.drawContours(v, cnt, -1, (0, 255, 255), 2)
            v = cv2.resize(v, (240, int(240 * v.shape[0] / v.shape[1])))[:300]
            t = np.zeros((300, 240, 3), np.uint8)
            t[:v.shape[0]] = v
            cv2.putText(t, f"{row['age']} {row['gender'][0]} {row['ai_pct']:.0f}%", (5, 290), cv2.FONT_HERSHEY_SIMPLEX, .6, (255, 255, 255), 2)
            tiles.append(t)
        while len(tiles) < 8:
            tiles.append(np.zeros((300, 240, 3), np.uint8))
        cv2.imwrite(str(path), np.vstack([np.hstack(tiles[:4]), np.hstack(tiles[4:])]))
    by_ai = sorted(keep, key=lambda t: -t[0]["ai_pct"])
    sheet([t for t in by_ai if t[0]["age"] in KIDS], ROOT / "data" / "melasma" / f"ffhq_check{a.tag}_kids.jpg")
    sheet([t for t in by_ai if women(t[0])], ROOT / "data" / "melasma" / f"ffhq_check{a.tag}_women.jpg")
    (ROOT / "models" / f"melasma_ffhq_check{a.tag}.json").write_text(json.dumps(
        {"has_pct": HAS_PCT, "algorithm_z_threshold": zthr, "summary": summary, "table": table, "rows": rows},
        ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"→ models/melasma_ffhq_check{a.tag}.json、data/melasma/ffhq_check{a.tag}_kids.jpg、_women.jpg")


if __name__ == "__main__":
    main()

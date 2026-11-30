"""肝斑 AI：U-Net 在 600 px 臉部座標上畫出肝斑範圍 (棕色斑的「大片色素沉澱」用)，並和演算法在同一份測試組比較。

資料：scripts/prepare_melasma.py 產生的 data/melasma/ (Roboflow Melasma Segmentation，作者畫的肝斑範圍)
切分：data/melasma/split.json (prepare_melasma.py 依拍攝時間重新切，避免同一位病人跨 train / test)。
只用 valid 挑訓練回合與門檻值，test 最後評一次。
比較 (test，只算演算法的分析範圍 SPOT_ROI，三者用同一批像素)：
  AI          U-Net 機率 > 門檻
  演算法      detect_brown_spots 現在的棕色斑遮罩
  演算法調門檻 演算法的黑色素 z 值 (平滑後) > t，t 在 train + valid 上挑 Dice 最高的 (演算法能做到的最好)
指標：Dice (每張平均)、找到率 (作者圈的每塊肝斑有被碰到)、集中度、像素 AUC、面積 % 的 Spearman；
     AI − 演算法調門檻 的 Dice 差用 bootstrap (照片為單位) 算 95% 信賴區間。
--neg：加入負樣本 (prepare_melasma.py --negatives 做的 FFHQ 小孩，空遮罩)。valid 也放負樣本挑回合與門檻：
       負樣本那張「答對」= 標出的範圍 < 分析範圍的 NEG_PCT %，算 1 分，否則 0 分，和肝斑照片的 Dice 一起平均
用法：.venv/Scripts/python.exe scripts/train_melasma_seg.py [--epochs 60] [--neg] [--tag _neg]
輸出：models/melasma_seg<tag>.pt、models/melasma_seg<tag>_metrics.json
"""
import argparse
import json
import random
import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F
import segmentation_models_pytorch as smp
from torch.utils.data import Dataset, DataLoader

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "melasma"
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)


def norm(bgr):
    return (bgr[..., ::-1].astype(np.float32) / 255.0 - MEAN) / STD


def read(i, name, flag=cv2.IMREAD_GRAYSCALE):
    return cv2.imread(str(DATA / i / name), flag)


class Faces(Dataset):
    """整張臉 (600 px 寬)：隨機縮放 0.85–1.15、旋轉 ±10°、左右翻轉、亮度對比微調，切成 crop×crop。"""
    def __init__(self, ids, crop, repeat):
        self.items = [(read(i, "img.png", cv2.IMREAD_COLOR), read(i, "mask.png")) for i in ids]
        self.crop, self.repeat = crop, repeat

    def __len__(self):
        return len(self.items) * self.repeat

    def __getitem__(self, k):
        img, m = self.items[k % len(self.items)]
        h, w = m.shape
        A = cv2.getRotationMatrix2D((w / 2, h / 2), random.uniform(-10, 10), random.uniform(0.85, 1.15))
        img = cv2.warpAffine(img, A, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        m = cv2.warpAffine(m, A, (w, h), flags=cv2.INTER_NEAREST)
        c = self.crop
        if h < c or w < c:
            ph, pw = max(0, c - h), max(0, c - w)
            img = cv2.copyMakeBorder(img, 0, ph, 0, pw, cv2.BORDER_REFLECT)
            m = cv2.copyMakeBorder(m, 0, ph, 0, pw, cv2.BORDER_CONSTANT, value=0)
            h, w = m.shape
        r, q = random.randint(0, h - c), random.randint(0, w - c)
        img, m = img[r:r + c, q:q + c], m[r:r + c, q:q + c]
        if random.random() < 0.5:
            img, m = img[:, ::-1], m[:, ::-1]
        x = norm(np.ascontiguousarray(img)) * random.uniform(0.9, 1.1) + random.uniform(-0.1, 0.1)
        return (torch.from_numpy(np.ascontiguousarray(x.transpose(2, 0, 1))),
                torch.from_numpy((m > 127).astype(np.float32)[None].copy()))


@torch.no_grad()
def predict(model, ids, dev):
    model.eval()
    out = []
    for i in ids:
        x = norm(read(i, "img.png", cv2.IMREAD_COLOR))
        h, w = x.shape[:2]
        H, W = (h + 31) // 32 * 32, (w + 31) // 32 * 32
        xt = torch.from_numpy(np.pad(x, ((0, H - h), (0, W - w), (0, 0)), mode="reflect").transpose(2, 0, 1).copy())[None].to(dev)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            p = torch.sigmoid(model(xt).float()) + torch.sigmoid(model(xt.flip(3)).float()).flip(3)
        out.append((p / 2)[0, 0, :h, :w].cpu().numpy())
    return out


def truth(ids):
    return [(read(i, "mask.png") > 127, read(i, "roi.png") > 127) for i in ids]


NEG_PCT = 1.0


def dice(p, g, r=None):
    """肝斑照片：Dice。負樣本 (沒有肝斑)：標出範圍 < 分析範圍的 NEG_PCT % 算 1，否則 0。"""
    if not g.any() and r is not None:
        return float(100 * p.sum() / max(r.sum(), 1) < NEG_PCT)
    return float(2 * (p & g).sum() / max(p.sum() + g.sum(), 1))


def mean_dice(scores, gts, thr):
    return float(np.mean([dice((s > thr) & r, g & r, r) for s, (g, r) in zip(scores, gts)]))


def pixel_auc(pos, neg, n=20000, seed=0):
    rng = np.random.default_rng(seed)
    pos = rng.choice(pos, min(n, len(pos)), replace=False)
    neg = rng.choice(neg, min(n, len(neg)), replace=False)
    rk = np.argsort(np.argsort(np.concatenate([pos, neg]))) + 1
    return float((rk[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def evaluate(masks, scores, gts):
    """masks：每張的 bool 遮罩；scores：每張的連續分數 (算 AUC 用，可為 None)。"""
    from scipy.stats import spearmanr
    from skimage.measure import label
    d, found, ngt, din, droi, auc, ga, pa = [], 0, 0, [], [], [], [], []
    for k, (m, (g, r)) in enumerate(zip(masks, gts)):
        g, p = g & r, m & r
        d.append(dice(p, g))
        lab, n = label(g, return_num=True)
        found += sum(bool(p[lab == j].any()) for j in range(1, n + 1))
        ngt += n
        din.append(p[g].mean())
        droi.append(p[r].mean())
        if scores is not None and (r & ~g).sum() > 100:
            auc.append(pixel_auc(scores[k][g], scores[k][r & ~g]))
        ga.append(g.sum() / r.sum())
        pa.append(p.sum() / r.sum())
    return {"dice": float(np.mean(d)), "recall": found / max(ngt, 1),
            "concentration": float(np.mean(din) / max(np.mean(droi), 1e-9)), "coverage": float(np.mean(droi)),
            "auc": float(np.mean(auc)) if auc else None, "spearman_area": float(spearmanr(ga, pa)[0]),
            "per_image_dice": d}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=60)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--crop", type=int, default=512)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--neg", action="store_true")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    dev = "cuda"
    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    split = json.loads((DATA / "split.json").read_text(encoding="utf-8"))
    ids = {s: split[s] for s in ("train", "valid", "test")}
    keep = lambda L: [i for i in L if (read(i, "mask.png") > 127)[read(i, "roi.png") > 127].sum() >= 50]
    ids = {s: keep(v) for s, v in ids.items()}       # 肝斑在分析範圍內少於 50 px 的照片不評 (訓練也不用)
    neg_valid = split.get("neg_valid", []) if a.neg else []
    if a.neg:
        ids["train"] = ids["train"] + split["neg_train"]
        print(f"負樣本：train {len(split['neg_train'])} / valid {len(neg_valid)}")
    print(f"GPU: {torch.cuda.get_device_name(0)} | train {len(ids['train'])} / valid {len(ids['valid'])} / test {len(ids['test'])}")

    loader = DataLoader(Faces(ids["train"], a.crop, repeat=4), batch_size=a.batch, shuffle=True, num_workers=4,
                        persistent_workers=True, pin_memory=True, drop_last=True)
    model = smp.Unet("resnet34", encoder_weights="imagenet", classes=1).to(dev)
    dloss = smp.losses.DiceLoss(mode="binary", from_logits=True)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=a.epochs * len(loader), pct_start=0.1)
    vids = ids["valid"] + neg_valid
    vgt = truth(vids)
    best, best_state, t0 = -1.0, None, time.time()
    for ep in range(1, a.epochs + 1):
        model.train()
        tot = 0.0
        for x, y in loader:
            x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                lg = model(x)
            lg = lg.float()
            loss = dloss(lg, y) + F.binary_cross_entropy_with_logits(lg, y)
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step()
            tot += loss.item()
        if ep % 2 == 0 or ep == a.epochs:
            v = mean_dice(predict(model, vids, dev), vgt, 0.5)
            mark = ""
            if v > best:
                best, best_state, mark = v, {k: t.detach().cpu().clone() for k, t in model.state_dict().items()}, "*"
            print(f"epoch {ep:3d}  loss {tot / len(loader):.4f}  valid Dice {v:.3f} {mark}  ({time.time() - t0:.0f}s)", flush=True)

    model.load_state_dict(best_state)
    vp = predict(model, vids, dev)
    thr = float(max(np.arange(0.2, 0.85, 0.05), key=lambda t: mean_dice(vp, vgt, t)))

    # 演算法調門檻：在 train + valid 上挑 z 門檻
    fit = [i for i in ids["train"] if not i.startswith("neg/")] + ids["valid"]   # 演算法門檻只用肝斑照片挑 (和沒加負樣本時一樣)
    fz = [np.load(DATA / i / "zs.npy").astype(np.float32) for i in fit]
    zthr = float(max(np.arange(0.0, 3.01, 0.1), key=lambda t: mean_dice(fz, truth(fit), t)))

    test = ids["test"]
    tgt = truth(test)
    tp = predict(model, test, dev)
    tz = [np.load(DATA / i / "zs.npy").astype(np.float32) for i in test]
    res = {"ai": evaluate([p > thr for p in tp], tp, tgt),
           "algorithm": evaluate([read(i, "algo.png") > 127 for i in test], tz, tgt),
           "algorithm_tuned": evaluate([z > zthr for z in tz], tz, tgt)}
    diff = np.array(res["ai"]["per_image_dice"]) - np.array(res["algorithm_tuned"]["per_image_dice"])
    rng = np.random.default_rng(0)
    boots = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(5000)]
    ci = [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))]
    yaw = {r["id"]: r["yaw"] for r in meta}
    front = [k for k, i in enumerate(test) if yaw[i] <= 20]
    names = {"ai": "AI", "algorithm": "演算法", "algorithm_tuned": f"演算法調門檻 (z > {zthr:.1f})"}
    print(f"\n門檻值 (valid 決定) {thr:.2f}；測試組 {len(test)} 張 (正臉 {len(front)} 張)")
    for k, n in names.items():
        r = res[k]
        fd = np.mean([r["per_image_dice"][j] for j in front]) if front else float("nan")
        print(f"  {n:18} Dice {r['dice']:.3f} (正臉 {fd:.3f})｜找到率 {r['recall']:.1%}｜集中度 {r['concentration']:.2f}｜"
              f"覆蓋率 {r['coverage']:.1%}｜像素 AUC {r['auc']:.3f}｜面積 Spearman {r['spearman_area']:.2f}")
    print(f"  AI − 演算法調門檻 Dice 差 {diff.mean():+.3f}，95% CI [{ci[0]:+.3f}, {ci[1]:+.3f}]")
    if neg_valid:
        nv = vp[len(ids["valid"]):]
        fp = np.mean([100 * ((p > thr) & r).sum() / r.sum() >= NEG_PCT for p, (g, r) in zip(nv, vgt[len(ids["valid"]):])])
        res["neg_valid_false_positive"] = float(fp)
        print(f"  valid 負樣本 (FFHQ 小孩) 被標成有肝斑：{fp:.0%} (挑門檻用過，獨立檢驗看 check_melasma_ffhq.py)")
    torch.save({"state_dict": best_state, "encoder": "resnet34", "threshold": thr}, ROOT / "models" / f"melasma_seg{a.tag}.pt")
    for r in (v for v in res.values() if isinstance(v, dict)):
        r["per_image_dice"] = [round(x, 4) for x in r["per_image_dice"]]
    (ROOT / "models" / f"melasma_seg{a.tag}_metrics.json").write_text(json.dumps(
        {"created_at": datetime.now().isoformat(timespec="seconds"), "epochs": a.epochs, "lr": a.lr, "seed": a.seed,
         "negatives": {"train": len(split.get("neg_train", [])) if a.neg else 0, "valid": len(neg_valid)},
         "split": {k: len(v) for k, v in ids.items()}, "threshold": round(thr, 2), "best_valid_dice": round(best, 4),
         "algorithm_z_threshold": round(zthr, 2), "test": res, "test_ids": test,
         "ai_minus_tuned_dice": {"mean": round(float(diff.mean()), 4), "ci95": [round(x, 4) for x in ci]}},
        indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"→ models/melasma_seg{a.tag}.pt、models/melasma_seg{a.tag}_metrics.json")


if __name__ == "__main__":
    main()

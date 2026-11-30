"""痘痘偵測 AI：U-Net 在照片上畫出每顆發炎痘痘 (圓點)，再數圓點 → 痘痘數 → Hayashi 等級 (紅色區用)。

資料：scripts/prepare_acne.py 產生的 data/acne/ (ACNE04 照片縮小 0.35 倍 + Acne04-v2 逐顆標註)
切分：train / val / test (依檔名雜湊)。只用 val 挑訓練回合與門檻值，test 最後評一次。
評估 (test)：
  逐顆   預測的每個圓點中心離標註中心 ≤ max(標註半徑, 4 px) 算對到 (一對一)，算找到率、正確率、F1
  數量   預測痘痘數和標註痘痘數的相關
  等級   ACNE04 原始的 Hayashi 等級 (檔名 levle0–3)。v2 標得比原始等級細 (中度那組中位數 22 顆，文獻切點是 6–20)，
         所以「痘痘數 → 等級」的切點用 train 的標註數量重新校正，再套到 test 的預測數量；另附文獻切點 (5 / 20 / 50) 的結果
用法：uv run --extra train python scripts/train_acne_seg.py [--epochs 40]
輸出：models/acne_seg.pt、models/acne_seg_metrics.json (含校正後的 Hayashi 切點)
"""
import argparse
import json
import random
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import torch
import torch.nn.functional as F
import segmentation_models_pytorch as smp
from torch.utils.data import Dataset, DataLoader

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "acne"
ANN = ROOT / "datasets" / "acne04v2" / "Acne04-v2_annotations.json"
SCALE = 0.35
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
LIT_CUTS = (5, 20, 50)          # Hayashi：1–5 輕度、6–20 中度、21–50 重度、> 50 極重度 (每半臉)


def norm(bgr):
    return (bgr[..., ::-1].astype(np.float32) / 255.0 - MEAN) / STD


class Crops(Dataset):
    """隨機縮放 0.7–1.4 倍 (照片解析度不同) 後切 crop×crop，左右翻轉、輕微亮度對比變化。圖存 uint8 省記憶體。"""
    def __init__(self, ids, crop, repeat):
        self.items = [(cv2.imread(str(DATA / i / "img.png")), cv2.imread(str(DATA / i / "mask.png"), 0)) for i in ids]
        self.crop, self.repeat = crop, repeat

    def __len__(self):
        return len(self.items) * self.repeat

    def __getitem__(self, k):
        img, m = self.items[k % len(self.items)]
        s = random.uniform(0.7, 1.4)
        img = cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
        m = cv2.resize(m, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_NEAREST)
        c = self.crop
        h, w = m.shape
        if h < c or w < c:
            ph, pw = max(0, c - h), max(0, c - w)
            img = cv2.copyMakeBorder(img, 0, ph, 0, pw, cv2.BORDER_REFLECT); m = cv2.copyMakeBorder(m, 0, ph, 0, pw, cv2.BORDER_CONSTANT, value=0)
            h, w = m.shape
        r, q = random.randint(0, h - c), random.randint(0, w - c)
        img, m = img[r:r + c, q:q + c], m[r:r + c, q:q + c]
        if random.random() < 0.5:
            img, m = img[:, ::-1], m[:, ::-1]
        x = norm(np.ascontiguousarray(img)) * random.uniform(0.9, 1.1) + random.uniform(-0.1, 0.1)
        return torch.from_numpy(np.ascontiguousarray(x.transpose(2, 0, 1))), torch.from_numpy((m > 127).astype(np.float32)[None].copy())


@torch.no_grad()
def predict(model, ids, dev):
    model.eval()
    out = []
    for i in ids:
        x = norm(cv2.imread(str(DATA / i / "img.png")))
        h, w = x.shape[:2]
        H, W = (h + 31) // 32 * 32, (w + 31) // 32 * 32
        xt = torch.from_numpy(np.pad(x, ((0, H - h), (0, W - w), (0, 0)), mode="reflect").transpose(2, 0, 1).copy())[None].to(dev)
        with torch.autocast("cuda", dtype=torch.bfloat16):
            out.append(torch.sigmoid(model(xt).float())[0, 0, :h, :w].cpu().numpy())
    return out


def centers(prob, thr, min_area=4):
    """機率圖 → 每顆痘痘的中心 (連通區塊)。"""
    n, _, st, cen = cv2.connectedComponentsWithStats((prob > thr).astype(np.uint8), connectivity=8)
    return [tuple(cen[k]) for k in range(1, n) if st[k, cv2.CC_STAT_AREA] >= min_area]


def match(pred, gt):
    """一對一配對 (由近到遠)；gt = [(x, y, r)]。回傳配對數。"""
    pairs = sorted((np.hypot(p[0] - g[0], p[1] - g[1]), i, j) for i, p in enumerate(pred) for j, g in enumerate(gt)
                   if np.hypot(p[0] - g[0], p[1] - g[1]) <= max(g[2], 4.0))
    up, ug = set(), set()
    for _, i, j in pairs:
        if i not in up and j not in ug:
            up.add(i); ug.add(j)
    return len(up)


def lesion_scores(probs, ids, gts, thr):
    tp = npred = ngt = 0
    cnt = []
    for p, i in zip(probs, ids):
        c = centers(p, thr)
        tp += match(c, gts[i]); npred += len(c); ngt += len(gts[i]); cnt.append(len(c))
    P, R = tp / max(npred, 1), tp / max(ngt, 1)
    return {"precision": P, "recall": R, "f1": 2 * P * R / max(P + R, 1e-9), "counts": cnt}


def grade(count, cuts):
    return int(sum(count > c for c in cuts))


def fit_cuts(counts, levels):
    """在 train 上找三個切點 (t1 < t2 < t3)，讓「痘痘數 → 等級」和原始等級最一致。"""
    best, bc = -1, LIT_CUTS
    for t1 in range(2, 40):
        for t2 in range(t1 + 2, 90, 2):
            for t3 in range(t2 + 4, 200, 4):
                acc = np.mean([grade(c, (t1, t2, t3)) == l for c, l in zip(counts, levels)])
                if acc > best:
                    best, bc = acc, (t1, t2, t3)
    return bc, best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--crop", type=int, default=512)
    ap.add_argument("--lr", type=float, default=3e-4)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    dev = "cuda"
    random.seed(a.seed); np.random.seed(a.seed); torch.manual_seed(a.seed)
    split = json.loads((DATA / "split.json").read_text(encoding="utf-8"))
    levels = json.loads((DATA / "levels.json").read_text(encoding="utf-8"))
    ann = json.loads(ANN.read_text(encoding="utf-8"))
    name = {im["id"]: Path(im["file_name"]).stem for im in ann["images"]}
    gts = defaultdict(list)
    for x in ann["annotations"]:
        gts[name[x["image_id"]]].append((x["coordinates"][0] * SCALE, x["coordinates"][1] * SCALE, max(2.0, x["radius"] * SCALE)))
    print(f"GPU: {torch.cuda.get_device_name(0)} | train {len(split['train'])} / val {len(split['val'])} / test {len(split['test'])}")

    loader = DataLoader(Crops(split["train"], a.crop, repeat=2), batch_size=a.batch, shuffle=True, num_workers=4,
                        persistent_workers=True, pin_memory=True, drop_last=True)
    model = smp.Unet("resnet34", encoder_weights="imagenet", classes=1).to(dev)
    dice = smp.losses.DiceLoss(mode="binary", from_logits=True)
    pw = torch.tensor([5.0], device=dev)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=a.epochs * len(loader), pct_start=0.1)
    best, best_state, t0 = -1.0, None, time.time()
    for ep in range(1, a.epochs + 1):
        model.train(); tot = 0.0
        for x, y in loader:
            x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
            with torch.autocast("cuda", dtype=torch.bfloat16):
                lg = model(x)
            lg = lg.float()
            loss = dice(lg, y) + F.binary_cross_entropy_with_logits(lg, y, pos_weight=pw)
            opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); sched.step()
            tot += loss.item()
        if ep % 2 == 0 or ep == a.epochs:
            v = lesion_scores(predict(model, split["val"], dev), split["val"], gts, 0.5)
            mark = ""
            if v["f1"] > best:
                best, best_state, mark = v["f1"], {k: t.detach().cpu().clone() for k, t in model.state_dict().items()}, "*"
            print(f"epoch {ep:3d}  loss {tot / len(loader):.4f}  val 逐顆 F1 {v['f1']:.3f} (找到率 {v['recall']:.2f}、正確率 {v['precision']:.2f}) {mark}  ({time.time() - t0:.0f}s)", flush=True)
        else:
            print(f"epoch {ep:3d}  loss {tot / len(loader):.4f}  ({time.time() - t0:.0f}s)", flush=True)

    model.load_state_dict(best_state)
    vp = predict(model, split["val"], dev)
    thr = max(np.arange(0.2, 0.85, 0.05), key=lambda t: lesion_scores(vp, split["val"], gts, t)["f1"])
    tp = predict(model, split["test"], dev)
    t = lesion_scores(tp, split["test"], gts, thr)
    gt_cnt = [len(gts[i]) for i in split["test"]]
    cuts, train_acc = fit_cuts([len(gts[i]) for i in split["train"]], [levels[i] for i in split["train"]])
    lv = [levels[i] for i in split["test"]]
    g_fit = [grade(c, cuts) for c in t["counts"]]
    g_lit = [grade(c, LIT_CUTS) for c in t["counts"]]
    from scipy.stats import spearmanr
    res = {"threshold": round(float(thr), 2), "best_val_f1": round(best, 4),
           "test_lesion": {k: round(float(t[k]), 4) for k in ("precision", "recall", "f1")},
           "test_count_r": round(float(np.corrcoef(t["counts"], gt_cnt)[0, 1]), 4),
           "hayashi_cuts_fit": list(cuts), "hayashi_cuts_train_acc": round(float(train_acc), 4),
           "test_grade": {"fit_exact": round(float(np.mean(np.array(g_fit) == lv)), 4),
                          "fit_within1": round(float(np.mean(np.abs(np.array(g_fit) - lv) <= 1)), 4),
                          "lit_exact": round(float(np.mean(np.array(g_lit) == lv)), 4),
                          "count_vs_level_spearman": round(float(spearmanr(t["counts"], lv).statistic), 4)}}
    print(f"\n門檻值 (val 決定) {thr:.2f}")
    print(f"測試組 逐顆：找到率 {t['recall']:.3f}、正確率 {t['precision']:.3f}、F1 {t['f1']:.3f}；痘痘數和標註相關 r {res['test_count_r']:.3f}")
    print(f"Hayashi 切點 (train 校正) {cuts}，train 一致 {train_acc:.1%}；測試組等級：完全一致 {res['test_grade']['fit_exact']:.1%}、"
          f"差一級內 {res['test_grade']['fit_within1']:.1%} (文獻切點 5/20/50 完全一致 {res['test_grade']['lit_exact']:.1%})；"
          f"痘痘數和等級的排序相關 {res['test_grade']['count_vs_level_spearman']:.3f}")
    torch.save({"state_dict": best_state, "encoder": "resnet34", "threshold": float(thr), "scale": SCALE,
                "hayashi_cuts": list(cuts)}, ROOT / "models" / "acne_seg.pt")
    (ROOT / "models" / "acne_seg_metrics.json").write_text(json.dumps(
        {"created_at": datetime.now().isoformat(timespec="seconds"), "epochs": a.epochs, "lr": a.lr, "seed": a.seed,
         "split": {k: len(v) for k, v in split.items()}, **res}, indent=1, ensure_ascii=False), encoding="utf-8")
    print("→ models/acne_seg.pt、models/acne_seg_metrics.json")


if __name__ == "__main__":
    main()

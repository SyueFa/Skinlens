"""準備肝斑 AI 的訓練資料：Roboflow「Melasma Segmentation」照片 → 網站的前處理 → 600 px 臉部座標。

和網站分析時用同一張校色後的臉 (pp["face"])，作者畫的肝斑範圍用同一個仿射矩陣轉過來，
所以 AI 和演算法 (detect_brown_spots) 會在完全相同的像素上比較。每張照片輸出：
  data/melasma/<split>/<檔名>/img.png    校色後的臉部 (600 px 寬)
                              mask.png   作者畫的肝斑範圍
                              roi.png    演算法的分析範圍 (SPOT_ROI：額頭、眉間、鼻子、兩頰的皮膚)
                              algo.png   演算法的棕色斑遮罩
                              zs.npy     演算法的黑色素 z 值 (平滑後，float16)：用來調演算法的最佳門檻當對照
  data/melasma/meta.json      每張的 split、轉頭角度、臉寬、清晰度
  data/melasma/split.json     重新切的 train / valid / test (見下)
切分：作者的 train / valid / test 是隨機切的，同一位病人連拍的照片 (同一分鐘、相似度 0.95–0.99) 會同時出現在
train 和 test，測試分數會虛高。所以重新切：檔名是 WhatsApp 的拍攝時間 (全部同一天、一位接一位拍)，
依時間排序切成 20 段，第 3、13 段當 test、第 8、18 段當 valid，其餘 train；不同用途的段落交界
前後 GAP 秒內的照片丟掉 (避免同一位病人跨兩邊)。沒有時間戳記的少數照片放 train。
負樣本 (--negatives N)：肝斑資料每張都有肝斑，AI 學不到「沒有肝斑」。醫學共識是小孩幾乎沒有肝斑，
所以從 FFHQ 3–14 歲 (FFHQ-Aging 標籤信心 ≥ 0.8、正臉、沒戴墨鏡) 抽 N 張當「沒有肝斑」(空遮罩)，
避開 check_melasma_ffhq.py 檢驗用的那批 (檢驗才獨立)。輸出 data/melasma/neg/<FFHQ 編號>/ (img、mask 全黑、roi)，
切成 neg_train / neg_valid (每 8 張 1 張給 valid) 寫進 split.json。
用法：.venv/Scripts/python.exe scripts/prepare_melasma.py [--workers 8] [--split-only] [--negatives 450]
"""
import argparse
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from eval_melasma import gt_mask, load_split, _init  # noqa: E402

OUT = ROOT / "data" / "melasma"


def one(job):
    import cv2
    from skinlens.analysis import chromophore, indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    path, aw, ah, segs, split = job
    stem = Path(path).stem
    if not segs:
        return None
    try:
        img = load_image(Path(path).read_bytes())
        if img.shape[:2] != (ah, aw):
            return None
        pp = preprocess(img)
    except ValueError:
        return None
    res = I.detect_brown_spots(pp)
    H, W = pp["skin"].shape
    gt = cv2.warpAffine(gt_mask(segs, ah, aw).astype(np.uint8), pp["warp"], (W, H), flags=cv2.INTER_NEAREST)
    roi = I._roi(pp["regions"], I.SPOT_ROI) & (pp["skin"] > 0)
    mel = cv2.GaussianBlur(chromophore.maps(pp)[0], (0, 0), 1.2)
    base, sig = chromophore.robust_stats(mel[I._core(pp)])
    zs = cv2.GaussianBlur((mel - base) / max(sig, I.SPOT_FLOOR[0]), (0, 0), 6)
    d = OUT / split / stem
    d.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(d / "img.png"), pp["face"])
    cv2.imwrite(str(d / "mask.png"), gt * 255)
    cv2.imwrite(str(d / "roi.png"), roi.astype(np.uint8) * 255)
    cv2.imwrite(str(d / "algo.png"), res["mask"].astype(np.uint8) * 255)
    np.save(d / "zs.npy", zs.astype(np.float16))
    q = pp["quality"]
    return {"id": f"{split}/{stem}", "split": split, "yaw": abs((q.get("pose") or {}).get("yaw", 0)),
            "face_px": q["face_px"], "blur": q["blur"], "algo_raw": float(res["raw"]),
            "algo_severity": float(res["severity"])}


N_BLOCKS, TEST_BLOCKS, VALID_BLOCKS, GAP = 20, (3, 13), (8, 18), 40


def shot_time(i):
    """WhatsApp-Image-2025-08-17-at-6-40-02-PM-10- → 當天的秒數；沒有時間戳記回傳 None。"""
    m = re.search(r"-at-(\d+)-(\d+)-(\d+)-(AM|PM)", i)
    if not m:
        return None
    return (int(m[1]) % 12 + (12 if m[4] == "PM" else 0)) * 3600 + int(m[2]) * 60 + int(m[3])


def make_split(ids):
    timed = sorted((shot_time(i), i) for i in ids if shot_time(i) is not None)
    split = {"train": [i for i in ids if shot_time(i) is None], "valid": [], "test": [], "dropped": []}
    role = []
    for k, (t, i) in enumerate(timed):
        b = k * N_BLOCKS // len(timed)
        role.append("test" if b in TEST_BLOCKS else "valid" if b in VALID_BLOCKS else "train")
    for k, (t, i) in enumerate(timed):
        near_other = any(role[j] != role[k] and abs(timed[j][0] - t) <= GAP for j in range(len(timed)))
        split["dropped" if near_other else role[k]].append(i)
    return split


def one_negative(iid):
    import cv2
    from skinlens.analysis import indicators as I
    from skinlens.analysis.preprocess import load_image, preprocess
    from check_melasma_ffhq import FFHQ
    try:
        pp = preprocess(load_image((FFHQ / f"{iid}.png").read_bytes()))
    except (ValueError, FileNotFoundError):
        return None
    roi = I._roi(pp["regions"], I.SPOT_ROI) & (pp["skin"] > 0)
    if roi.sum() < 500:
        return None
    d = OUT / "neg" / iid
    d.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(d / "img.png"), pp["face"])
    cv2.imwrite(str(d / "mask.png"), np.zeros(roi.shape, np.uint8))
    cv2.imwrite(str(d / "roi.png"), roi.astype(np.uint8) * 255)
    return f"neg/{iid}"


def negatives(n, workers):
    import csv
    import random
    from check_melasma_ffhq import LABELS, KIDS, sample
    held = {i for i, _, _ in sample(150)}                  # 檢驗用的那批不拿來訓練
    pool = [r["image_number"].zfill(5) for r in csv.DictReader(open(LABELS, encoding="utf-8"))
            if r["age_group"] in KIDS and float(r["age_group_confidence"]) >= 0.8 and abs(float(r["head_yaw"])) <= 20
            and r["glasses"] != "Dark" and r["image_number"].zfill(5) not in held]
    ids = random.Random(1).sample(pool, min(int(n * 1.15), len(pool)))   # 多抽一點，偵測不到臉的會少掉
    with ProcessPoolExecutor(workers, initializer=_init) as ex:
        got = [r for r in ex.map(one_negative, ids, chunksize=4) if r][:n]
    return {"neg_train": [g for k, g in enumerate(got) if k % 8], "neg_valid": [g for k, g in enumerate(got) if not k % 8]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--negatives", type=int, default=0, help="FFHQ 小孩當「沒有肝斑」的張數 (0 = 不做)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--split-only", action="store_true", help="已經前處理過，只重新切分")
    a = ap.parse_args()
    if not a.split_only:
        jobs = [j for sp in ("train", "valid", "test") for j in load_split(sp)]
        with ProcessPoolExecutor(a.workers, initializer=_init) as ex:
            rows = [r for r in ex.map(one, jobs, chunksize=4) if r]
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "meta.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"前處理完成 {len(rows)} / {len(jobs)} 張 → {OUT}")
    rows = json.loads((OUT / "meta.json").read_text(encoding="utf-8"))
    split = make_split([r["id"] for r in rows])
    old = OUT / "split.json"
    if old.exists():                                        # 只重切肝斑時保留已做好的負樣本
        prev = json.loads(old.read_text(encoding="utf-8"))
        split.update({k: prev[k] for k in ("neg_train", "neg_valid") if k in prev})
    if a.negatives:
        split.update(negatives(a.negatives, a.workers))
    (OUT / "split.json").write_text(json.dumps(split, indent=1), encoding="utf-8")
    print("重新切分：" + "、".join(f"{k} {len(v)}" for k, v in split.items()))


if __name__ == "__main__":
    main()

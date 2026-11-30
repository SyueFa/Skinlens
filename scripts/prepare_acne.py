"""準備痘痘偵測 AI 的訓練資料：ACNE04 照片 + Acne04-v2 逐顆標註 (中心點 + 半徑)。

ACNE04 (Wu et al., ICCV 2019，學術用途免費)：https://github.com/xpwu95/LDL
Acne04-v2 (Gazeau et al., MICCAI 2024，專家重新標註 1,204 張、32,443 顆)：https://github.com/AIpourlapeau/acne04v2
檔名 levle0–3 = 原始的 Hayashi 等級 (輕度 / 中度 / 重度 / 極重度)，之後用來校正「痘痘數 → 等級」並驗證。

每張照片輸出 (縮小 SCALE 倍；照片多為 45° 側臉，約等於半張臉)：
  <id>/img.png    縮小後的照片
  <id>/mask.png   每顆痘痘畫成實心圓 (半徑 × SCALE，至少 MIN_R px)
  split.json      依檔名雜湊固定切成 train 80% / val 10% / test 10%；levels.json 原始等級、counts.json 痘痘數
用法：uv run python scripts/prepare_acne.py [--images <JPEGImages>] [--ann <Acne04-v2_annotations.json>] [--out data/acne]
"""
import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCALE = 0.35      # 3112×3456 → 約 1090×1210，臉寬約和網站的高解析度臉部 (600–1500 px) 同一個量級
MIN_R = 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--images", default=str(ROOT / "datasets/acne04/ACNE04/Classification/Classification/JPEGImages"))
    ap.add_argument("--ann", default=str(ROOT / "datasets/acne04v2/Acne04-v2_annotations.json"))
    ap.add_argument("--out", default=str(ROOT / "data/acne"))
    a = ap.parse_args()
    ann = json.loads(Path(a.ann).read_text(encoding="utf-8"))
    by = defaultdict(list)
    for x in ann["annotations"]:
        by[x["image_id"]].append(x)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    split, levels, counts = {"train": [], "val": [], "test": []}, {}, {}
    for im in ann["images"]:
        pid = Path(im["file_name"]).stem
        src = Path(a.images) / im["file_name"]
        if not src.exists():
            continue
        d = out / pid
        if not (d / "mask.png").exists():
            img = cv2.imread(str(src))
            if img is None or img.shape[:2] != (im["height"], im["width"]):
                continue                                   # 尺寸和標註對不上就不用，避免座標錯位
            small = cv2.resize(img, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_AREA)
            m = np.zeros(small.shape[:2], np.uint8)
            for x in by[im["id"]]:
                cx, cy = x["coordinates"]
                cv2.circle(m, (int(round(cx * SCALE)), int(round(cy * SCALE))), max(MIN_R, int(round(x["radius"] * SCALE))), 255, -1)
            d.mkdir(exist_ok=True)
            cv2.imwrite(str(d / "img.png"), small)
            cv2.imwrite(str(d / "mask.png"), m)
        h = int(hashlib.md5(pid.encode()).hexdigest()[:4], 16) % 10
        split["test" if h == 0 else "val" if h == 1 else "train"].append(pid)
        levels[pid] = int(pid.split("_")[0].replace("levle", ""))
        counts[pid] = len(by[im["id"]])
    for k, v in (("split", split), ("levels", levels), ("counts", counts)):
        (out / f"{k}.json").write_text(json.dumps(v, indent=1), encoding="utf-8")
    print(f"完成：train {len(split['train'])} / val {len(split['val'])} / test {len(split['test'])} → {out}")


if __name__ == "__main__":
    main()

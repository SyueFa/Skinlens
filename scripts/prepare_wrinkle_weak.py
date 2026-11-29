"""準備皺紋分割「預訓練」資料：FFHQ 原圖 + FFHQ-Wrinkle 自動遮罩 (weak wrinkle masks)，轉到臉部座標。

自動遮罩是用紋理圖自動產生的 (不是人工畫的)：0–150 左右的連續值，約 29% 的像素非零，
比人工遮罩 (0 / 255，約 1%) 粗糙很多，但有 5 萬張。先讓 U-Net 學會「臉上的細紋理長什麼樣子」，
再用 1,000 張人工遮罩微調 (train_wrinkle_seg.py --init)。

每張照片輸出 (和 prepare_wrinkle_seg.py 相同的前處理與轉換矩陣)：
  <id>/face.png   前處理後的臉部影像 (U-Net 輸入格式)
  <id>/weak.png   自動遮罩轉到臉部座標 (保留連續值，雙線性內插)
皺紋分割的驗證組、測試組 (data/wrinkle_seg/split.json 的 val、test) 一律排除，評分時才不會有任何資訊外洩。

用法：uv run python scripts/prepare_wrinkle_weak.py <FFHQ images 資料夾> <weak_wrinkle_masks 資料夾>
      [--out data/wrinkle_weak] [--split data/wrinkle_seg/split.json] [--workers 16]
"""
import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _init_worker():
    import cv2
    cv2.setNumThreads(1)


def _one(job):
    import cv2
    from skinlens.analysis.preprocess import load_image, preprocess
    pid, img_path, weak_path, out_dir = job
    d = Path(out_dir) / pid
    if (d / "weak.png").exists():
        return pid, "skip"
    try:
        pp = preprocess(load_image(Path(img_path).read_bytes()))
    except ValueError as e:
        return pid, f"fail: {e}"
    h, w = pp["face_unet"].shape[:2]
    m = cv2.imread(str(weak_path), cv2.IMREAD_GRAYSCALE)
    if m is None:
        return pid, "fail: 讀不到自動遮罩"
    m = cv2.warpAffine(m, pp["warp"], (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
    d.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(d / "face.png"), pp["face_unet"])
    cv2.imwrite(str(d / "weak.png"), m)
    return pid, "ok"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", help="FFHQ images1024x1024 (平的資料夾，檔名 00000.png)")
    ap.add_argument("weak", help="weak_wrinkle_masks (子資料夾 00000/、01000/ …)")
    ap.add_argument("--out", default=str(ROOT / "data" / "wrinkle_weak"))
    ap.add_argument("--split", default=str(ROOT / "data" / "wrinkle_seg" / "split.json"))
    ap.add_argument("--workers", type=int, default=16)
    a = ap.parse_args()

    split = json.loads(Path(a.split).read_text(encoding="utf-8"))
    held_out = set(split["val"]) | set(split["test"])
    weak = {p.stem: p for p in Path(a.weak).rglob("*.png")}
    jobs = [(p.stem, str(p), str(weak[p.stem]), a.out) for p in sorted(Path(a.images).glob("*.png"))
            if p.stem in weak and p.stem not in held_out]
    print(f"照片 {len(jobs)} 張 (已排除驗證 / 測試組 {len(held_out)} 張) → {a.out}", flush=True)

    counts = {"ok": 0, "skip": 0, "fail": 0}
    with ProcessPoolExecutor(a.workers, initializer=_init_worker) as pool:
        for i, (pid, r) in enumerate(pool.map(_one, jobs, chunksize=8), 1):
            key = r if r in counts else "fail"
            counts[key] += 1
            if key == "fail":
                print(f"✗ {pid}: {r[6:]}")
            if i % 500 == 0:
                print(f"  {i}/{len(jobs)}  {counts}", flush=True)
    ids = sorted(p.name for p in Path(a.out).iterdir() if (p / "weak.png").exists())
    (Path(a.out) / "ids.json").write_text(json.dumps(ids), encoding="utf-8")
    print(f"完成：新處理 {counts['ok']}、已存在 {counts['skip']}、失敗 {counts['fail']}；共 {len(ids)} 張 → ids.json")


if __name__ == "__main__":
    main()

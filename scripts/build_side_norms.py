"""側臉的評分標準 → models/side_norms.json (analyzer.score_sides 讀它)。只是統計，不是訓練。

正臉常模 (build_norms.py) 排除了轉頭的 FFHQ 照片，這裡反過來只用那些照片：跑和網站相同的側臉分析
(analyzer.analyze_sides)，轉得夠的才算，把各指標的側臉量測值整理成百分位表 (每 5%)。
換了偵測方法 (例如皺紋 AI 模型) 或重算 norms.json 後要重跑。

用法：uv run python scripts/build_side_norms.py <FFHQ images 資料夾>
      [--labels datasets/ffhq_aging/ffhq_aging_labels.csv] [--workers 16] [--limit N]
      [--out models/side_norms.json]
"""
import argparse
import csv
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
MIN_YAW = 15.0        # 標籤的頭部角度先粗篩，省時間；真正的門檻是 analyzer.side_usable
MIN_N = 300           # 少於這個張數，百分位不可靠，不輸出
QUANTILES = list(range(0, 101, 5))


def _init_worker():
    import cv2
    cv2.setNumThreads(1)


def _one(path):
    from skinlens.services.analyzer import SIDE_REGION, analyze_sides, side_usable
    s = analyze_sides([Path(path).read_bytes()])[0]
    if not side_usable(s):
        return None
    return {k: (s["metrics"][k][reg], s["metrics"][k]["method"]) for k, reg in SIDE_REGION.items()}


def pick(images, labels):
    """要算的照片：有標籤時只留轉頭、沒戴墨鏡的；沒有標籤就全部算 (比較慢)。"""
    paths = sorted(p for p in Path(images).rglob("*") if p.suffix.lower() in (".png", ".jpg"))
    if not Path(labels).exists():
        print(f"找不到標籤 {labels}，改成每張都算")
        return paths
    ok = {r["image_number"].zfill(5) for r in csv.DictReader(open(labels, encoding="utf-8"))
          if abs(float(r["head_yaw"])) >= MIN_YAW and r["glasses"] != "Dark"}
    return [p for p in paths if p.stem in ok]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images")
    ap.add_argument("--labels", default=str(ROOT / "datasets" / "ffhq_aging" / "ffhq_aging_labels.csv"))
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=str(ROOT / "models" / "side_norms.json"))
    a = ap.parse_args()

    paths = [str(p) for p in pick(a.images, a.labels)]
    paths = paths[:a.limit] if a.limit else paths
    print(f"要算 {len(paths)} 張", flush=True)
    rows = []
    with ProcessPoolExecutor(a.workers, initializer=_init_worker) as pool:
        for i, r in enumerate(pool.map(_one, paths, chunksize=8), 1):
            if r:
                rows.append(r)
            if i % 500 == 0:
                print(f"  {i}/{len(paths)}，可用 {len(rows)}", flush=True)
    q, method, n = {}, {}, {}
    for k in rows[0] if rows else ():
        vals = [r[k][0] for r in rows if r[k][0] is not None]
        methods = {r[k][1] for r in rows}
        n[k] = len(vals)
        if len(methods) > 1 or len(vals) < MIN_N:
            print(f"  {k} 不收錄：{len(vals)} 張 (至少 {MIN_N})、偵測方法 {methods}")
            continue
        q[k] = [round(float(v), 4) for v in np.percentile(vals, QUANTILES)]
        method[k] = methods.pop()
    if not q:
        raise SystemExit(f"可用的側臉只有 {len(rows)} 張，不夠訂標準，沒有輸出")
    Path(a.out).write_text(json.dumps({
        "created_at": datetime.now().isoformat(timespec="seconds"), "source": "FFHQ (轉頭的照片)",
        "n_images": len(paths), "n": n, "quantiles": QUANTILES, "method": method, "q": q},
        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"可用 {len(rows)} 張 → {a.out}")


if __name__ == "__main__":
    main()

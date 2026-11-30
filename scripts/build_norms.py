"""族群常模：和同年齡、同性別的人比，給「贏過百分之多少的人」(VISIA 的常模比對)。

資料：FFHQ 原圖 (scripts/download_ffhq.py) + FFHQ-Aging 標籤 (年齡層、性別，CC BY-NC-SA 4.0)
  https://raw.githubusercontent.com/royorel/FFHQ-Aging-Dataset/master/ffhq_aging_labels.csv
膚色 (VISIA 也分 Fitzpatrick 膚色) 這版不分組：沒校準的照片量 ITA° 受曝光影響太大 (見 color.skin_tone)，
分錯組就比錯對象。ITA° 仍記在快取裡，之後有可靠的量法再加。

流程：
  1. 每張照片跑一次完整分析 (和網站相同，含模型校正、皺紋 AI)，各指標嚴重度與膚色存到快取
     data/norms/samples.jsonl。已經算過的跳過，補新照片時只算新的
  2. 篩選：偵測得到臉、頭部左右轉 ≤ MAX_YAW 度、沒戴墨鏡；年齡、性別各自信心 ≥ MIN_CONF 才用在該條件的分組
  3. 分組：年齡層、性別兩個條件的所有組合 (含「全體」)，每組至少 MIN_N 張才收錄；
     每組存各指標嚴重度的百分位表 (每 5%)
  4. 輸出 models/norms.json (analyzer._percentiles 讀它)
注意：校準曲線 (calib.json) 或校正模型重訓後，嚴重度會變，要加 --recompute 重算。

用法：uv run python scripts/build_norms.py <FFHQ images 資料夾> [--labels datasets/ffhq_aging/ffhq_aging_labels.csv]
      [--workers 16] [--limit N] [--recompute]
"""
import argparse
import csv
import itertools
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
CACHE = ROOT / "data" / "norms" / "samples.jsonl"
OUT = ROOT / "models" / "norms.json"
INDICATORS = ("spots", "wrinkles", "texture", "pores", "brown_spots", "red_areas")   # UV 兩項沒有常模
MAX_YAW = 20.0
MIN_CONF = 0.8
MIN_N = 30
QUANTILES = list(range(0, 101, 5))
GROUP_KEYS = ("age", "gender")


def _init_worker():
    import cv2
    cv2.setNumThreads(1)


def _one(path):
    from skinlens.services.analyzer import extract
    try:
        pp, results, _ = extract(Path(path).read_bytes())
    except ValueError:
        return {"id": Path(path).stem, "error": "no_face"}
    q = pp["quality"]
    return {"id": Path(path).stem, "severity": {k: results[k]["severity"] for k in INDICATORS},
            "tone": q.get("skin_tone"), "pose": q.get("pose"), "blur": q.get("blur")}


def extract_all(images, workers, limit, recompute):
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    done = {}
    if CACHE.exists() and not recompute:
        for line in CACHE.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["id"]] = r
    paths = sorted(Path(images).glob("*.png"))
    if limit:
        paths = paths[:limit]
    todo = [str(p) for p in paths if p.stem not in done]
    print(f"照片 {len(paths)} 張，已算過 {len(paths) - len(todo)}，要算 {len(todo)}", flush=True)
    if todo:
        with open(CACHE, "w" if recompute else "a", encoding="utf-8") as f, \
                ProcessPoolExecutor(workers, initializer=_init_worker) as pool:
            for i, r in enumerate(pool.map(_one, todo, chunksize=8), 1):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                done[r["id"]] = r
                if i % 500 == 0:
                    f.flush()
                    print(f"  {i}/{len(todo)}", flush=True)
    return [done[p.stem] for p in paths if p.stem in done]


def load_labels(path):
    out = {}
    for r in csv.DictReader(open(path, encoding="utf-8")):
        out[r["image_number"].zfill(5)] = {
            "age": r["age_group"] if float(r["age_group_confidence"]) >= MIN_CONF else None,
            "gender": r["gender"] if float(r["gender_confidence"]) >= MIN_CONF else None,
            "dark_glasses": r["glasses"] == "Dark"}
    return out


def build(samples, labels):
    rows, dropped = [], {"no_face": 0, "pose": 0, "dark_glasses": 0, "no_label": 0}
    for s in samples:
        lab = labels.get(s["id"])
        if "error" in s:
            dropped["no_face"] += 1; continue
        if lab is None:
            dropped["no_label"] += 1; continue
        if lab["dark_glasses"]:
            dropped["dark_glasses"] += 1; continue
        if s.get("pose") and abs(s["pose"]["yaw"]) > MAX_YAW:
            dropped["pose"] += 1; continue
        rows.append({"age": lab["age"], "gender": lab["gender"],
                     "tone": (s.get("tone") or {}).get("group"), "severity": s["severity"]})
    groups = {}
    for keys in itertools.chain.from_iterable(itertools.combinations(GROUP_KEYS, n) for n in range(len(GROUP_KEYS) + 1)):
        buckets = {}
        for r in rows:
            vals = tuple(r[k] for k in keys)
            if None in vals:
                continue
            buckets.setdefault(vals, []).append(r)
        for vals, rs in buckets.items():
            if len(rs) < MIN_N:
                continue
            name = "|".join(f"{k}={v}" for k, v in zip(keys, vals)) or "all"
            groups[name] = {"n": len(rs), "q": {
                ind: [round(float(v), 1) for v in np.percentile([r["severity"][ind] for r in rs], QUANTILES)]
                for ind in INDICATORS}}
    return groups, rows, dropped


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images")
    ap.add_argument("--labels", default=str(ROOT / "datasets" / "ffhq_aging" / "ffhq_aging_labels.csv"))
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--recompute", action="store_true")
    a = ap.parse_args()

    samples = extract_all(a.images, a.workers, a.limit, a.recompute)
    groups, rows, dropped = build(samples, load_labels(a.labels))
    OUT.write_text(json.dumps({
        "created_at": datetime.now().isoformat(timespec="seconds"), "source": "FFHQ + FFHQ-Aging labels",
        "n_images": len(samples), "n_used": len(rows), "dropped": dropped, "min_n": MIN_N, "quantiles": QUANTILES,
        "groups": groups}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"使用 {len(rows)} 張 (排除 {dropped})")
    print(f"收錄 {len(groups)} 組 (每組至少 {MIN_N} 張) → {OUT}  ({OUT.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()

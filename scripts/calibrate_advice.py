"""用全部 FFHQ (和族群常模同一批約 4 萬張) 重算「個人化建議」的門檻 → models/advice_calib.json

個人化建議 (knowledge.personal_advice) 看分析結果的子量測：紅色區的發炎紅點數、大片泛紅與血管比例，
棕色斑的大片色素比例與局部色斑塊數，皺紋各區密度。門檻 = 參考族群的第 75 百分位，超過就算「比一般人明顯」。
只影響建議文字，不影響分數。

照片篩選和 calibrate_full.py 一樣：有 FFHQ-Aging 標籤、沒戴深色眼鏡、左右轉 ≤ 20°。

用法：SKINLENS_DEVICE=cuda .venv/Scripts/python.exe scripts/calibrate_advice.py [--workers 12] [--fit-only] [--limit N]
子量測存在 data/norms/advice_measures.jsonl (可中斷續跑；--fit-only 只重新計算門檻)。
"""
import argparse
import json
import math
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
IMAGES = ROOT / "datasets" / "ffhq_images1024"
CACHE = ROOT / "data" / "norms" / "advice_measures.jsonl"
OUT = ROOT / "models" / "advice_calib.json"
PCT = 75
NOISE_PCT = 10     # 正值最小的 10% 當成雜訊


def _init():
    import cv2
    cv2.setNumThreads(1)


def one(path):
    from skinlens.services.analyzer import extract
    iid = Path(path).stem
    try:
        pp, res, _ = extract(Path(path).read_bytes())
    except ValueError:
        return {"id": iid, "error": "no_face"}
    red, brown, wr = res["red_areas"], res["brown_spots"], res["wrinkles"]
    reg = wr.get("by_region", {})
    return {"id": iid, "pose": pp["quality"].get("pose"),
            "sub": {"inflamed": red.get("inflamed_spots", 0), "red_diffuse": float(red.get("diffuse_pct", 0)),
                    "vessel": float(red.get("vessel_pct", 0)), "brown_diffuse": float(brown.get("diffuse_pct", 0)),
                    "brown_focal": brown.get("count", 0)},
            "wrinkle": {"forehead": float(reg.get("forehead", 0)), "glabella": float(reg.get("glabella", 0)),
                        "crow": float(max(reg.get("crow_l", 0), reg.get("crow_r", 0))),
                        "under_eye": float(reg.get("under_eye", 0)), "nasolabial": float(reg.get("nasolabial", 0))}}


def extract_all(workers, cache, limit=0):
    done = {}
    if cache.exists():
        for line in cache.read_text(encoding="utf-8").splitlines():
            r = json.loads(line)
            done[r["id"]] = r
    paths = sorted(IMAGES.glob("*.png"))
    if limit:
        paths = paths[:limit]
    todo = [str(p) for p in paths if p.stem not in done]
    print(f"照片 {len(paths)} 張，已算過 {len(paths) - len(todo)}，要算 {len(todo)}", flush=True)
    if todo and workers:
        cache.parent.mkdir(parents=True, exist_ok=True)
        with open(cache, "a", encoding="utf-8") as f, ProcessPoolExecutor(workers, initializer=_init) as ex:
            for i, r in enumerate(ex.map(one, todo, chunksize=8), 1):
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
                done[r["id"]] = r
                if i % 1000 == 0:
                    f.flush()
                    print(f"  {i}/{len(todo)}", flush=True)
    return [done[p.stem] for p in paths if p.stem in done]


def sig_up(x):
    """無條件進位到 2~3 位有效數字，和原本手寫的門檻一樣好讀 (進位才不會讓觸發比例超過 25%)。"""
    x = float(x)
    step = 1 if x >= 10 else (0.1 if x >= 1 else 0.01)
    return round(math.ceil(x / step - 1e-9) * step, 2)


def threshold(v):
    """超過門檻的人不超過 (100 - PCT)% 的最小門檻。連續的量測就是第 PCT 百分位；
    很多人是 0 或小整數 (眉間皺紋、發炎紅點數) 時，直接取百分位會讓大半的人都觸發，所以往上找。
    門檻也不低於正值的第 NOISE_PCT 百分位：大多數人是 0 的量測 (眉間約 78% 是 0)，極小的正值多半是零星雜訊
    (眉間正值最小的 10% 都 < 5)，不算「皺紋明顯」。"""
    v = np.asarray(v, float)
    pos = v[v > 0]
    t = max(float(np.percentile(v, PCT)), float(np.percentile(pos, NOISE_PCT)) if len(pos) else 0.0)
    for u in np.unique(v[v >= t]):
        if u > 0 and np.mean(v >= sig_up(u)) <= (100 - PCT) / 100:
            return sig_up(u)
    return sig_up(v.max())


def main():
    from build_norms import load_labels
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--fit-only", action="store_true")
    ap.add_argument("--limit", type=int, default=0, help="只用前 N 張 (測試用)")
    ap.add_argument("--cache", default=str(CACHE))
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    samples = extract_all(0 if a.fit_only else a.workers, Path(a.cache), a.limit)
    labels = load_labels(ROOT / "datasets" / "ffhq_aging" / "ffhq_aging_labels.csv")
    use = [s for s in samples if "error" not in s and s["id"] in labels and not labels[s["id"]]["dark_glasses"]
           and not (s.get("pose") and abs(s["pose"]["yaw"]) > 20)]
    print(f"計算用 {len(use)} 張")
    out = {"n": len(use), "percentile": PCT, "created": datetime.now().isoformat(timespec="seconds")}
    for group in ("sub", "wrinkle"):
        th, rate = {}, {}
        for k in use[0][group]:
            v = np.array([s[group][k] for s in use], float)
            th[k] = threshold(v)
            rate[k] = round(float(np.mean(v >= th[k])) * 100, 1)      # 實際會觸發建議的比例
        out[group] = th
        out[group + "_trigger_pct"] = rate
        print(group, th, "觸發比例 %", rate)
    Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"寫入 {a.out}")


if __name__ == "__main__":
    main()

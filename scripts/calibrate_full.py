"""用全部 FFHQ (和族群常模同一批：49,800 張中排除偵測不到臉、側臉、深色眼鏡後約 4 萬張) 重新校準所有「族群校準」，並重算族群常模。

照片只跑一次 (存每張的量測值)，再從量測值擬合：
  models/calib.json            斑點、紋理、毛孔、棕色斑、紅色區的面積 / 量測值曲線 (皺紋那一條不動)
  models/rasi_calib.json       紅色區 RASI 的泛紅 E、微血管 T 分級
  models/pahpi_calib.json      斑點兩類 × 數量 / 大小 / 深淺分級
  models/sharpness_calib.json  毛孔的清晰度校正 β 與曲線
  models/norms.json            族群常模 (用新校準算出的嚴重度)
規則都和原本一樣：log 尺度上第 65 百分位 → 嚴重度 50、第 95 → 85。皺紋的換算對齊 FFHQ-Wrinkle 人工遮罩 (只有 1,000 張)，不在這裡改。
最後抽照片用網站實際流程 (analyzer.extract) 核對，分數要和這裡算的一樣。

用法：SKINLENS_DEVICE=cuda .venv/Scripts/python.exe scripts/calibrate_full.py [--workers 12] [--fit-only]
量測值存在 data/norms/measures.jsonl (可中斷續跑；--fit-only 只重新擬合)。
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
CACHE = ROOT / "data" / "norms" / "measures.jsonl"
MID_PCT, HIGH_PCT, HIGH_SEV = 65, 95, 85
K_HIGH = math.log(HIGH_SEV / (100 - HIGH_SEV))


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
    q = pp["quality"]
    return {"id": iid, "blur": q["blur"], "pose": q.get("pose"), "tone": q.get("skin_tone"),
            "raw": {k: res[k]["raw"] for k in ("spots", "wrinkles", "texture", "pores", "brown_spots", "red_areas")},
            "sev_wrinkles": res["wrinkles"]["severity"], "pore_signal": res["pores"].get("pore_signal"),
            "rasi": res["red_areas"].get("rasi_measure"), "pahpi": res["spots"].get("pahpi_measure")}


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


def fit_log(values):
    """calibrate.py 的規則：eps = max(P10, 中位數 × 0.05, 0.001)，log(值 + eps) 的 P65 → 50、P95 → 85。"""
    v = np.asarray(values, float)
    eps = max(float(np.percentile(v, 10)), 0.05 * float(np.median(v)), 1e-3)
    lv = np.log(v + eps)
    mid, high = np.percentile(lv, [MID_PCT, HIGH_PCT])
    return [round(float(mid), 4), round(float(max((high - mid) / K_HIGH, 1e-3)), 4), round(eps, 4)]


def levels(sev):
    s = np.asarray(sev, float)
    return [round(float(np.mean((s >= lo) & (s < hi))) * 100, 1) for lo, hi in [(0, 20), (20, 40), (40, 60), (60, 80), (80, 101)]]


def main():
    from build_norms import build, load_labels, OUT as NORMS_OUT, QUANTILES, MIN_N
    from skinlens.analysis import indicators as I, rasi, pahpi, sharpness
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--fit-only", action="store_true", help="不跑照片，只用已存的量測值重新擬合")
    ap.add_argument("--limit", type=int, default=0, help="只用前 N 張 (測試用)")
    ap.add_argument("--cache", default=str(CACHE))
    a = ap.parse_args()
    samples = extract_all(0 if a.fit_only else a.workers, Path(a.cache), a.limit)
    labels = load_labels(ROOT / "datasets" / "ffhq_aging" / "ffhq_aging_labels.csv")
    # 和族群常模同一批：有標籤、沒戴深色眼鏡、左右轉 ≤ 20°
    use = [s for s in samples if "error" not in s and s["id"] in labels and not labels[s["id"]]["dark_glasses"]
           and not (s.get("pose") and abs(s["pose"]["yaw"]) > 20)]
    print(f"校準用 {len(use)} 張")
    now = datetime.now().isoformat(timespec="seconds")

    # ---- calib.json：面積 / 量測值曲線 (皺紋保留人工答案那一條)
    old = json.loads((ROOT / "models" / "calib.json").read_text(encoding="utf-8"))
    calib, summary = dict(old["calib"]), {}
    blur = np.array([s["blur"] for s in use])
    for k in ("spots", "texture", "pores", "brown_spots", "red_areas"):
        ref = use
        if k == "pores":                     # 原本的規則：毛孔只用清晰度前 50% 的照片 (分數已改用 sharpness，這條是備援)
            ref = [s for s in use if s["blur"] >= np.percentile(blur, 50)]
        calib[k] = fit_log([s["raw"][k] for s in ref])
        summary[k] = {"n": len(ref), "median_raw": round(float(np.median([s["raw"][k] for s in ref])), 3)}
    (ROOT / "models" / "calib.json").write_text(json.dumps({
        "source": "FFHQ (和族群常模同一批)", "n": len(use), "created_at": now, "rule": f"P{MID_PCT}→50, P{HIGH_PCT}→{HIGH_SEV}",
        "calib": calib, "summary": summary, "note": "wrinkles 那一條是原本的 (分數改用 wrinkle_label.json 對齊人工遮罩)"},
        ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- RASI：有泛紅 / 血管的區域
    rc = {f: fit_log([m[f] for s in use if s.get("rasi") for m in s["rasi"].values() if m[f] > 0])
          for f in ("erythema", "telangiectasia")}
    rasi.CALIB_FILE.write_text(json.dumps({"created_at": now, "source": "FFHQ (和族群常模同一批)", "n": len(use),
        "rule": "只用有這項的區域，log 尺度 P65→50、P95→85，每 20 分一級", "calib": rc}, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- PAHPI：有這類斑點的臉
    pc = {c: {k: fit_log([s["pahpi"][c][k] for s in use if s.get("pahpi") and s["pahpi"][c]["number"] > 0]) for k in pahpi.ITEMS}
          for c in pahpi.CLASSES}
    pahpi.CALIB_FILE.write_text(json.dumps({"created_at": now, "source": "FFHQ (和族群常模同一批)", "n": len(use),
        "rule": "只用有這類斑點的臉，log 尺度 P65→50、P95→85，每 20 分一級", "calib": pc}, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- 清晰度校正 (毛孔)
    sc = {}
    for key, getv in (("pores", lambda s: s.get("pore_signal")), ("texture", lambda s: s["raw"]["texture"])):
        rs = [s for s in use if (getv(s) or 0) > 0]
        v = np.array([getv(s) for s in rs]); b = np.array([s["blur"] for s in rs])
        beta = float(np.polyfit(np.log(b), np.log(v), 1)[0])
        x = np.log(v) - beta * np.log(np.maximum(b, 1.0))
        mid, high = np.percentile(x, [MID_PCT, HIGH_PCT])
        sc[key] = {"beta": round(beta, 4), "mid": round(float(mid), 4), "scale": round(float(max((high - mid) / K_HIGH, 1e-3)), 4)}
    sharpness.CALIB_FILE.write_text(json.dumps({"created_at": now, "source": "FFHQ (和族群常模同一批)", "n": len(use),
        "rule": "log(量測值) − β·log(清晰度)，P65→50、P95→85 (只有毛孔用；texture 只記錄)", "calib": sc}, ensure_ascii=False, indent=1), encoding="utf-8")

    # ---- 用新校準算每張的嚴重度 → 族群常模
    def logi(k, raw):
        mid, scale, eps = calib[k]
        return round(I.logistic(np.log(raw + eps), mid, scale), 1)
    for s in samples:
        if "error" in s:
            continue
        sev = {"wrinkles": s["sev_wrinkles"], "texture": logi("texture", s["raw"]["texture"]),
               "brown_spots": logi("brown_spots", s["raw"]["brown_spots"])}
        ps = sharpness.severity("pores", s.get("pore_signal") or 0, s["blur"], sc)
        sev["pores"] = ps if ps is not None else logi("pores", s["raw"]["pores"])
        sev["spots"] = pahpi.score(s["pahpi"], pc)["severity"] if s.get("pahpi") else logi("spots", s["raw"]["spots"])
        sev["red_areas"] = rasi.score(s["rasi"], rc)["severity"] if s.get("rasi") else logi("red_areas", s["raw"]["red_areas"])
        s["severity"] = sev
    groups, rows, dropped = build([s for s in samples], labels)
    NORMS_OUT.write_text(json.dumps({
        "created_at": now, "source": "FFHQ + FFHQ-Aging labels", "n_images": len(samples), "n_used": len(rows), "dropped": dropped,
        "min_n": MIN_N, "quantiles": QUANTILES, "groups": groups}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"族群常模：{len(rows)} 張、{len(groups)} 組 → {NORMS_OUT}")
    for k in ("spots", "wrinkles", "texture", "pores", "brown_spots", "red_areas"):
        print(f"  {k:12} 5 級分布 (優良/輕微/中等/明顯/嚴重 %) {levels([r['severity'][k] for r in rows])}")

    # ---- 核對：網站實際流程算出的分數要和這裡一樣
    # indicators.CALIB 是啟動時讀 calib.json 的 (網站更新校準檔後要重新啟動)；這裡模擬重新啟動，重讀一次
    I.CALIB.update({k: tuple(v) for k, v in calib.items()})
    from skinlens.services.analyzer import extract
    check = [s for s in use[:: max(1, len(use) // 20)]][:20]
    bad = 0
    for s in check:
        pp, res, _ = extract((IMAGES / f"{s['id']}.png").read_bytes())
        for k, v in s["severity"].items():
            if abs(res[k]["severity"] - v) > 0.11:
                bad += 1
                print(f"  不一致 {s['id']} {k}: 網站 {res[k]['severity']} / 這裡 {v}")
    print(f"核對 {len(check)} 張 × 6 項：{'全部一致' if not bad else f'{bad} 個不一致'}")


if __name__ == "__main__":
    main()

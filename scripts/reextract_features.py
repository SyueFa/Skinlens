"""用原始照片重新計算訓練資料池 (images) 的特徵。演算法或特徵有改動後執行，再重新訓練。

用法：uv run python scripts/reextract_features.py [--source kaggle_skin] [--workers 12]
可中斷後重跑：--skip-done 會跳過已經有指定特徵的照片。
--workers：同時用幾個程序計算 (預設 1)。特徵計算幾乎都是 CPU 影像處理，多核心電腦開 8–16 個可快 10 倍左右。
"""
import argparse, os, sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _init_worker():
    import cv2
    cv2.setNumThreads(1)        # 平行時每個程序只用一個 OpenCV 執行緒，避免多個程序互搶核心


def _extract(job):
    """在子程序計算一張照片的特徵；資料庫只由主程序寫入。"""
    from skinlens.services.analyzer import extract
    from skinlens import storage
    _id, doc, lighting = job
    try:
        data = storage.read(doc, "raw")     # 匯入的公開資料集在本機 (raw_path)，網站同意提供的在資料庫 (raw_id)
        if data is None:
            raise FileNotFoundError("找不到照片檔")
        _, _, feats = extract(data, lighting or "standard")
        return _id, feats, None
    except (ValueError, FileNotFoundError) as e:
        return _id, None, str(e)


def main():
    from skinlens.db import images
    ap = argparse.ArgumentParser()
    ap.add_argument("--source")
    ap.add_argument("--skip-done", metavar="FEATURE", help="已經有這個特徵的照片就跳過，例如 chromo.hemoglobin_mean")
    ap.add_argument("--workers", type=int, default=1, help=f"同時計算的程序數 (這台有 {os.cpu_count()} 個邏輯核心)")
    a = ap.parse_args()

    q = {"source": a.source} if a.source else {}
    if a.skip_done:
        # 特徵名稱本身含有「.」(例如 chromo.hemoglobin_mean)，不能寫成 features.xxx 路徑查詢，要用 $getField
        q["$expr"] = {"$eq": [{"$type": {"$getField": {"field": a.skip_done, "input": "$features"}}}, "missing"]}
    jobs = [(d["_id"], {k: d.get(k) for k in ("raw_path", "raw_id")}, d.get("lighting"))
            for d in images.find(q, {"raw_path": 1, "raw_id": 1, "lighting": 1})]
    total = len(jobs)
    ok = fail = 0
    if a.workers > 1:
        pool = ProcessPoolExecutor(max_workers=a.workers, initializer=_init_worker)
        results = pool.map(_extract, jobs, chunksize=4)
    else:
        pool, results = None, map(_extract, jobs)
    try:
        for _id, feats, err in results:
            if err:
                print(f"✗ {_id}: {err}"); fail += 1; continue
            images.update_one({"_id": _id}, {"$set": {"features": feats}})
            ok += 1
            if ok % 100 == 0:
                print(f"  {ok}/{total}", flush=True)
    finally:
        if pool:
            pool.shutdown()
    print(f"完成：更新 {ok}、失敗 {fail} (共 {total})")


if __name__ == "__main__":
    main()

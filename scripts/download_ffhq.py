"""下載 FFHQ 原圖 (images1024x1024)，給皺紋分割的預訓練用 (FFHQ-Wrinkle 的自動遮罩對應 00000–49999)。

照官方 download_ffhq.py 的做法：讀 ffhq-dataset-v2.json 拿每張照片的 Google Drive 連結與 MD5，逐張下載、逐張驗證。
  - 已經存在且 MD5 正確的跳過，中斷後重跑會接著下載
  - 多執行緒同時下載；Google Drive 回配額限制 (不是圖片) 時退避重試，連續失敗太多次就停下來
  - --exclude 的編號不下載 (例如皺紋分割的驗證組、測試組，預訓練不要碰)

用法：
  uv run python scripts/download_ffhq.py --meta datasets/ffhq_meta/ffhq-dataset-v2.json \
      --out datasets/ffhq_images1024 --start 0 --end 10000 [--exclude data/wrinkle_seg/split.json] [--workers 8]
清單 (約 268MB，MD5 425ae20f06a4da1d4dc0f46d40ba5fd6)：https://drive.google.com/uc?id=16N0RV4fHI6joBuKbQAoG34V_cQk7vxSA
授權：FFHQ 為 CC BY-NC-SA 4.0，個別照片依 Flickr 原作者授權 (清單 metadata 有記錄)，僅限非商業用途。
"""
import argparse
import hashlib
import html
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.cookiejar import CookieJar
from pathlib import Path

MAX_FAIL_STREAK = 30          # 連續這麼多張失敗就停 (多半是配額用完，要等一段時間)
_streak = 0
_lock = threading.Lock()


def md5_of(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest()


def _get(opener, url):
    with opener.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as res:
        return res.headers.get("Content-Type", ""), res.read()


def fetch(opener, url):
    """Google Drive 單檔下載。大檔或掃毒警告會先回一個確認頁，照頁面裡的表單再要一次。"""
    ctype, data = _get(opener, url)
    if ctype.startswith("text/html"):
        page = data.decode("utf-8", "replace")
        m = re.search(r'action="([^"]+)"', page)
        if not m:
            raise RuntimeError("Google Drive 回傳網頁而不是圖片 (可能是配額限制)")
        params = dict(re.findall(r'name="([^"]+)" value="([^"]*)"', page))
        ctype, data = _get(opener, html.unescape(m.group(1)) + "?" + urllib.parse.urlencode(params))
        if ctype.startswith("text/html"):
            raise RuntimeError("Google Drive 回傳網頁而不是圖片 (可能是配額限制)")
    return data


def download_one(spec, out_dir: Path, retries=4):
    global _streak
    dst = out_dir / Path(spec["file_path"]).name
    if dst.exists() and dst.stat().st_size == spec["file_size"] and md5_of(dst) == spec["file_md5"]:
        return "skip"
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    for attempt in range(retries):
        try:
            data = fetch(opener, spec["file_url"])
            if len(data) != spec["file_size"] or hashlib.md5(data).hexdigest() != spec["file_md5"]:
                raise RuntimeError("大小或 MD5 不符")
            tmp = dst.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(dst)
            with _lock:
                _streak = 0
            return "ok"
        except (urllib.error.URLError, OSError, RuntimeError) as e:
            err = e
            time.sleep(5 * 2 ** attempt)      # 5、10、20、40 秒
    with _lock:
        _streak += 1
    return f"fail: {err}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--meta", required=True, help="ffhq-dataset-v2.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--end", type=int, default=10000, help="不含")
    ap.add_argument("--exclude", nargs="*", default=[],
                    help="不下載的編號：JSON 檔 (list，或 {名稱: list}，例如 data/wrinkle_seg/split.json 只排除 val、test)")
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()

    meta = json.loads(Path(a.meta).read_text(encoding="utf-8"))
    skip_ids = set()
    for f in a.exclude:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        if isinstance(d, dict):     # 皺紋分割的切分檔：訓練組可以用，驗證 / 測試組不碰
            d = [x for k, v in d.items() if k != "train" for x in v]
        skip_ids |= {str(x).zfill(5) for x in d}
    specs = [meta[str(i)]["image"] for i in range(a.start, a.end) if f"{i:05d}" not in skip_ids]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    print(f"要下載 {len(specs)} 張 (編號 {a.start}–{a.end - 1}，排除 {len(skip_ids)} 張) → {out}", flush=True)

    counts = {"ok": 0, "skip": 0, "fail": 0}
    t0 = time.time()
    with ThreadPoolExecutor(a.workers) as pool:
        futs = {pool.submit(download_one, s, out): s for s in specs}
        for i, fut in enumerate(as_completed(futs), 1):
            r = fut.result()
            key = r if r in counts else "fail"
            counts[key] += 1
            if key == "fail":
                print(f"✗ {Path(futs[fut]['file_path']).name}: {r[6:]}", flush=True)
            if i % 200 == 0 or i == len(specs):
                rate = (counts["ok"] + counts["skip"]) / max(time.time() - t0, 1e-6)
                print(f"  {i}/{len(specs)}  新下載 {counts['ok']}、已存在 {counts['skip']}、失敗 {counts['fail']}  "
                      f"({rate:.1f} 張/秒)", flush=True)
            if _streak >= MAX_FAIL_STREAK:
                print(f"連續 {MAX_FAIL_STREAK} 張失敗，先停止 (多半是 Google Drive 配額限制，過幾小時再重跑會接著下載)")
                pool.shutdown(wait=False, cancel_futures=True)
                break
    print(f"完成：新下載 {counts['ok']}、已存在 {counts['skip']}、失敗 {counts['fail']}")
    sys.exit(1 if counts["fail"] else 0)


if __name__ == "__main__":
    main()

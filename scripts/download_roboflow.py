"""下載 Roboflow Universe 上的公開皮膚資料集 (只拿來評估，不拿來訓練)。

需要 Roboflow 免費帳號的 Private API Key，放在 .env：ROBOFLOW_API_KEY=...
(Roboflow → Settings → 你的 workspace → API Keys)。金鑰不會被印出來。

用法：
  uv run python scripts/download_roboflow.py --info                 # 只查每個資料集的版本、張數、尺寸、前處理、類別
  uv run python scripts/download_roboflow.py [--only 名稱 ...]       # 下載到 datasets/roboflow/<名稱>/ (COCO 或分類資料夾格式)
資料集清單在 DATASETS；每個都記下授權。下載的檔案在 datasets/ (不進 git)。
"""
import argparse
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "datasets" / "roboflow"
API = "https://api.roboflow.com"

# 名稱: (workspace, project, 用途)。版本自動選最新的
DATASETS = {
    # 原作者 (akash-6ybc7/skin-problems-detection-jp4jv-8smaj) 沒有建立版本、API 無法下載，
    # 所以 fork 到自己的 workspace 再產生版本 1 (不做前處理、不做增強)
    "akash_skin_problems": ("jwiw-euw", "skin-problems-detection-jp4jv-8smaj-w6mnn",
                            "斑點 / 色素：雀斑、肝斑、PIH、毛孔等偵測框"),
    "facial_skin": ("goruntu-isleme-zu9xa", "facial-skin-hgtm5", "斑點：雀斑、暗斑等"),
    "pigmentation_cls": ("alirho", "pigmentation-melasma-dark-spots-436l2-cybdd", "棕色斑：整張分類 (色素沉澱、肝斑、暗斑)"),
    "enlarged_pores": ("test-itme1", "enlarged-pores", "毛孔：毛孔粗大偵測框"),
    "face_skin_problems": ("dental-caries-mlx7r", "face-skin-problems", "毛孔等多類別偵測框"),
    "skin_data": ("skin-tjdtw", "skin-data-rqqqz", "毛孔、肝斑、乾燥、油性 (小)"),
    "face_skin_diseases": ("facial-skin-dataset", "face-skin-diseases", "紅色區：整張分類 (痤瘡、酒糟…)"),
    # 原作者 (melasma-ne9vc/melasma-segmentation-z3raq) 最新版被拉伸成 640×640 + 對比拉伸 (會改變顏色)，
    # 所以 fork 後產生版本 1 (不做前處理、不做增強)
    "melasma_seg": ("jwiw-euw", "melasma-segmentation-z3raq-a6neh", "棕色斑：肝斑範圍分割 (539 張、551 個肝斑)"),
}


def api_key():
    key = os.environ.get("ROBOFLOW_API_KEY")
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("ROBOFLOW_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("找不到 ROBOFLOW_API_KEY (.env 或環境變數)")
    return key


def get_json(url, key):
    try:
        with urllib.request.urlopen(url + ("&" if "?" in url else "?") + "api_key=" + key, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace").replace(key, "***")
        raise RuntimeError(f"HTTP {e.code}: {body[:300]}") from None


def info(name, key):
    ws, proj, use = DATASETS[name]
    d = get_json(f"{API}/{ws}/{proj}", key)
    p, vers = d.get("project", {}), d.get("versions", [])
    v = max(vers, key=lambda x: int(str(x["id"]).split("/")[-1])) if vers else {}
    return {"name": name, "use": use, "type": p.get("type"), "license": p.get("license"),
            "images": p.get("images"), "classes": p.get("classes"), "version": str(v.get("id", "")).split("/")[-1],
            "version_images": v.get("images"), "splits": v.get("splits"),
            "preprocessing": v.get("preprocessing"), "augmentation": v.get("augmentation"),
            "exports": v.get("exports")}


def download(name, key):
    meta = info(name, key)
    ws, proj, _ = DATASETS[name]
    fmt = "folder" if "classification" in str(meta["type"]) else "coco"
    dst = OUT / name
    if (dst / "_meta.json").exists():
        return f"{name}: 已存在，略過"
    url = f"{API}/{ws}/{proj}/{meta['version']}/{fmt}"
    for _ in range(60):                         # 版本或這個格式還在產生時 Roboflow 會回 progress / 400，等它產生
        try:
            d = get_json(url, key)
        except RuntimeError as e:
            if "still generating" not in str(e):
                raise
            time.sleep(10)
            continue
        link = d.get("export", {}).get("link")
        if link:
            break
        time.sleep(5)
    else:
        return f"{name}: 等太久，Roboflow 還沒產生下載檔"
    with urllib.request.urlopen(link, timeout=600) as r:
        data = r.read()
    dst.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for m in z.infolist():                  # 只解壓到目的地資料夾內 (避免 ../ 路徑)
            target = (dst / m.filename).resolve()
            if not str(target).startswith(str(dst.resolve())):
                continue
            z.extract(m, dst)
    (dst / "_meta.json").write_text(json.dumps({**meta, "format": fmt, "workspace": ws, "project": proj,
                                                "downloaded_at": time.strftime("%Y-%m-%d %H:%M")},
                                               ensure_ascii=False, indent=1), encoding="utf-8")
    return f"{name}: 下載完成 {len(data) / 1e6:.1f} MB → {dst}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--info", action="store_true")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    key = api_key()
    names = a.only or list(DATASETS)
    for n in names:
        try:
            if a.info:
                m = info(n, key)
                pre = {k: v for k, v in (m["preprocessing"] or {}).items()}
                print(json.dumps({k: m[k] for k in ("name", "use", "type", "license", "images", "version", "version_images", "splits")},
                                 ensure_ascii=False))
                print("   前處理:", json.dumps(pre, ensure_ascii=False)[:300])
                print("   增強:", json.dumps(m["augmentation"] or {}, ensure_ascii=False)[:200])
                print("   類別:", json.dumps(m["classes"] or {}, ensure_ascii=False)[:400])
            else:
                print(download(n, key), flush=True)
        except Exception as e:                  # 一個失敗不影響其他
            print(f"{n}: 失敗 {re.sub(r'api_key=[^&\\s]+', 'api_key=***', str(e))}")


if __name__ == "__main__":
    main()

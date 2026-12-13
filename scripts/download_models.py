"""下載 MediaPipe 臉部模型與網頁版偵測程式

1. models/face_landmarker.task (約 3.7MB)：後端偵測臉部一定要有 (OpenCV 5 已移除 Haar 偵測，只有 OpenCV 4 環境才有備援)。
2. design/web-prototype/src/js/vendor/mediapipe/ (約 19MB，不進 git)：前端拍照引導用，在手機上即時判斷
   臉有沒有正對、有沒有閉眼、有沒有轉到位，做對了才開始倒數。放在自己的網站上，沒有網路也能用；
   沒有這個資料夾時，拍照流程照時間倒數 (和以前一樣)。
3. models/wrinkle_seg.onnx、models/acne_seg.onnx (各約 98MB，不進 git)：皺紋、痘痘 AI 模型，
   從 GitHub Release (models-v1) 下載並核對 SHA-256。沒有時網站改用傳統演算法。
   授權：皺紋 CC BY-NC-SA 4.0、痘痘只限學術與非商業用途 (LICENSE-DATA.md)。

用法：uv run python scripts/download_models.py
"""
import hashlib
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASK_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
WEB_VERSION = "1.2.3"           # 和後端 Python mediapipe 同一版
WEB_URL = f"https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@{WEB_VERSION}/"
WEB_FILES = ["vision_bundle.mjs", "wasm/vision_wasm_internal.js", "wasm/vision_wasm_internal.wasm"]
WEB_DIR = ROOT / "design" / "web-prototype" / "src" / "js" / "vendor" / "mediapipe"
AI_RELEASE = "models-v1"
AI_URL = f"https://github.com/SyueFa/Skinlens/releases/download/{AI_RELEASE}/"
AI_MODELS = {   # 檔名 → SHA-256 (和 Release 上的檔案一致)
    "wrinkle_seg.onnx": "03543a77e7d60bfbbf1cbb1226feadfc05eaba90f82c3ba8fa8c2a562bfb15e4",
    "acne_seg.onnx": "413d97eb95e832c0cd41f28b166dfa3893272c2054a675ef29eb3f30d6d44d08",
}


def fetch(url, out, min_size):
    if out.exists() and out.stat().st_size >= min_size:
        print(f"已經存在，不用下載：{out.relative_to(ROOT)}")
        return
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    print(f"下載 {url}")
    urllib.request.urlretrieve(url, tmp)
    tmp.replace(out)
    print(f"完成：{out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB)")


def get_task():
    fetch(TASK_URL, ROOT / "models" / "face_landmarker.task", 1_000_000)


def get_web():
    for name in WEB_FILES:
        fetch(WEB_URL + name, WEB_DIR / name, 10_000)
    model = WEB_DIR / "face_landmarker.task"
    if not model.exists():
        shutil.copyfile(ROOT / "models" / "face_landmarker.task", model)
        print(f"完成：{model.relative_to(ROOT)} (從 models/ 複製)")
    (WEB_DIR / "VERSION").write_text(f"@mediapipe/tasks-vision {WEB_VERSION}\n", encoding="utf-8")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def get_ai():
    """皺紋、痘痘 AI 模型。已經有同一個檔案就跳過；有但內容不同 (例如自己重新訓練過) 就不覆蓋，只提醒。"""
    for name, want in AI_MODELS.items():
        out = ROOT / "models" / name
        if out.exists():
            if sha256(out) == want:
                print(f"已經存在，不用下載：{out.relative_to(ROOT)}")
            else:
                print(f"保留現有的 {out.relative_to(ROOT)} (和 {AI_RELEASE} 版不同，可能是自己訓練的)；要換成發布版請先刪掉它再執行")
            continue
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".part")
        print(f"下載 {AI_URL + name} (約 98 MB)")
        urllib.request.urlretrieve(AI_URL + name, tmp)
        if sha256(tmp) != want:
            tmp.unlink(missing_ok=True)
            raise OSError(f"{name} 下載不完整 (SHA-256 不符)，請再執行一次")
        tmp.replace(out)
        print(f"完成：{out.relative_to(ROOT)} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    get_task()
    get_web()
    get_ai()

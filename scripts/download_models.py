"""下載 MediaPipe 臉部模型與網頁版偵測程式

1. models/face_landmarker.task (約 3.7MB)：後端偵測臉部一定要有 (OpenCV 5 已移除 Haar 偵測，只有 OpenCV 4 環境才有備援)。
2. design/web-prototype/src/js/vendor/mediapipe/ (約 19MB，不進 git)：前端拍照引導用，在手機上即時判斷
   臉有沒有正對、有沒有閉眼、有沒有轉到位，做對了才開始倒數。放在自己的網站上，沒有網路也能用；
   沒有這個資料夾時，拍照流程照時間倒數 (和以前一樣)。

用法：uv run python scripts/download_models.py
"""
import shutil
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASK_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
WEB_VERSION = "1.2.3"           # 和後端 Python mediapipe 同一版
WEB_URL = f"https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@{WEB_VERSION}/"
WEB_FILES = ["vision_bundle.mjs", "wasm/vision_wasm_internal.js", "wasm/vision_wasm_internal.wasm"]
WEB_DIR = ROOT / "design" / "web-prototype" / "src" / "js" / "vendor" / "mediapipe"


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


if __name__ == "__main__":
    get_task()
    get_web()

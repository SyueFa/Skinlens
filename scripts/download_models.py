"""下載 MediaPipe 臉部模型 face_landmarker.task (約 3.7MB) → models/

後端必須有這個模型才能偵測臉部 (OpenCV 5 已移除 Haar 偵測，只有 OpenCV 4 環境才有備援)。

用法：uv run python scripts/download_models.py
"""
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASK_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"


def get_task():
    out = ROOT / "models" / "face_landmarker.task"
    if out.exists() and out.stat().st_size > 1_000_000:
        print(f"已經存在，不用下載：{out}")
        return
    out.parent.mkdir(exist_ok=True)
    tmp = out.with_suffix(".part")
    print(f"下載 {TASK_URL}")
    urllib.request.urlretrieve(TASK_URL, tmp)
    tmp.replace(out)
    print(f"完成：{out} ({out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    get_task()

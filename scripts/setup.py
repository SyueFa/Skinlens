"""第一次在自己的電腦上執行前跑一次 (Windows / macOS / Linux 都可以)，重複執行也沒關係。

1. 沒有 .env 就從 .env.example 建立，自動產生 SECRET_KEY 與管理員密碼
2. 下載臉部偵測模型 (scripts/download_models.py)
3. 檢查 MongoDB、AI 模型、Ollama 有沒有準備好

用法：uv run python scripts/setup.py
"""
import json
import os
import secrets
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")        # 有些 Windows 終端機顯示不了中文時，不要因此中斷


def make_env():
    env = ROOT / ".env"
    if env.exists():
        print("[OK] .env 已經存在，不改動")
        return
    password = secrets.token_urlsafe(9)
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    text = text.replace("請改成一串隨機字元", secrets.token_hex(32)).replace("請設定管理員密碼", password)
    env.write_text(text, encoding="utf-8")
    print(f"[OK] 已建立 .env。管理員密碼：{password} (寫在 .env 的 ADMIN_PASSWORD，可以自己改)")


def download():
    import download_models
    try:
        download_models.get_task()
    except OSError as e:
        print(f"[!!] 臉部模型下載失敗，沒有它不能分析照片。請確認網路後再跑一次：{e}")
        return False
    try:
        download_models.get_web()
    except OSError as e:
        print(f"[--] 拍照引導的檔案下載失敗，拍照時會改成照時間倒數：{e}")
    try:
        download_models.get_ai()
    except OSError as e:
        print(f"[--] 皺紋、痘痘 AI 模型下載失敗，會改用傳統演算法：{e}")
    print("[OK] 臉部模型")
    return True


def check_mongo():
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError
    uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
    try:
        MongoClient(uri, serverSelectionTimeoutMS=3000).admin.command("ping")
    except PyMongoError:
        print("[!!] 連不上 MongoDB。請先安裝並啟動 (看 README「快速開始」)，或檢查 .env 的 MONGO_URI")
        return False
    print("[OK] MongoDB")
    return True


def check_optional():
    for name, what in (("wrinkle_seg.onnx", "皺紋"), ("acne_seg.onnx", "痘痘")):
        if (ROOT / "models" / name).exists():
            print(f"[OK] {what} AI 模型")
        else:
            print(f"[--] 沒有 models/{name}，{what}會改用傳統演算法，準確度較低 (執行 uv run python scripts/download_models.py 下載)")
    url, model = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/"), os.environ.get("AGENT_MODEL", "qwen3.5:4b")
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"{url}/api/tags", timeout=3) as r:
            names = [m["name"] for m in json.load(r)["models"]]
    except (OSError, ValueError, KeyError):
        print("[--] 沒有 Ollama，AI 小幫手不能用，其他功能照常 (可以不裝)")
        return
    print("[OK] AI 小幫手" if model in names else f"[--] 還沒下載 AI 小幫手的模型，請執行：ollama pull {model}")


if __name__ == "__main__":
    make_env()
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    ok = all([download(), check_mongo()])
    check_optional()
    print("\n準備好了，執行 uv run python app.py 後打開 http://localhost:5000" if ok else "\n上面標 [!!] 的處理好，再跑一次這個指令。")
    sys.exit(0 if ok else 1)

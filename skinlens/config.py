"""路徑與設定。敏感設定 (資料庫連線、密碼) 從 .env 讀取，不寫在程式裡。"""
import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

MONGO_URI = os.environ.get("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.environ.get("MONGO_DB", "skinlens")
SECRET_KEY = os.environ.get("SECRET_KEY", "")
if len(SECRET_KEY) < 16 or SECRET_KEY.startswith("請改成"):
    # 沒設定 (或還是 .env.example 的範例文字) 時不用固定的預設值，否則別人能偽造登入和「存到我的紀錄」的簽章。
    # 改用每次啟動隨機產生的金鑰：安全，但重新啟動後要重新登入。執行 scripts/setup.py 會寫一組到 .env
    import secrets
    import warnings
    SECRET_KEY = secrets.token_hex(32)
    warnings.warn(".env 沒有設定 SECRET_KEY，暫時用隨機金鑰 (重新啟動後要重新登入)。請執行 uv run python scripts/setup.py")
ADMIN_EMAIL = os.environ.get("ADMIN_EMAIL")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")

# AI 小幫手：用 Ollama 在本機跑的模型 (也可以指到同一個網路裡的另一台電腦)
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
AGENT_MODEL = os.environ.get("AGENT_MODEL", "qwen3.5:4b")

# 側臉算進分數 (預設關閉)：還要有 models/side_norms.json (scripts/build_side_norms.py 產生)
SIDE_SCORE = os.environ.get("SIDE_SCORE") == "1"
# app.py 用 HTTPS=1 啟動時，登入 cookie 加上 Secure (只走加密連線)
HTTPS = os.environ.get("HTTPS") == "1"
# 架在雲端 (Render 等) 時，使用者先連到平台的轉送伺服器，再轉給我們：
# TRUST_PROXY = 前面有幾層轉送伺服器 (Render 會自動設 RENDER=true，預設 1 層)，才讀得到使用者真正的 IP、知道是不是 HTTPS。
# 本機直接連線時一定要是 0，不然別人可以自己填 X-Forwarded-For 假裝成別的 IP，躲過次數限制
ON_RENDER = os.environ.get("RENDER") == "true"
TRUST_PROXY = int(os.environ.get("TRUST_PROXY") or (1 if ON_RENDER else 0))
# 登入 cookie 只走加密連線：HTTPS=1 或雲端 (平台負責 HTTPS) 時開；SECURE_COOKIE=0/1 可以強制關/開
SECURE_COOKIE = os.environ.get("SECURE_COOKIE", "1" if (HTTPS or TRUST_PROXY) else "0") == "1"

DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"        # 原始照片 (同意用於訓練者)
PROC_DIR = DATA_DIR / "processed"        # 前處理後 (對齊/校色) 照片
HISTORY_DIR = DATA_DIR / "history"       # 舊版會員紀錄照片 (現在存資料庫 GridFS，見 storage.py；只讀舊檔)
AVATAR_DIR = DATA_DIR / "avatars"        # 舊版會員頭像 (現在存資料庫 GridFS；只讀舊檔)
MODEL_DIR = BASE_DIR / "models"          # 臉部偵測模型 + 訓練好的模型
# 本機測試用：有設定時，勾選「同意」的照片改存到這個資料夾 (原圖、睜眼影格、側臉、分數)，不進資料庫。
# app.py 的 HTTPS=1 (手機測試) 模式預設存到 informations/ (不進 git)
CONSENT_SAVE_DIR = os.environ.get("CONSENT_SAVE_DIR") or None

FACE_SIZE = 600       # 對齊後臉部影像寬度 (px)，所有指標都在這個尺度上計算，數值才可比較
MAX_UPLOAD_MB = 40     # 拍照流程：完整解析度的正臉 + 兩張側臉 + 睜眼影格

for d in (UPLOAD_DIR, PROC_DIR, HISTORY_DIR, AVATAR_DIR, MODEL_DIR):
    d.mkdir(parents=True, exist_ok=True)

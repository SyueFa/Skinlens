# Skinlens鏡面

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="design/brand/skinlens-cover-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="design/brand/skinlens-cover.svg" />
  <img src="design/brand/skinlens-cover.svg" alt="SkinLens" width="100%" />
</picture>

[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/) [![Flask 3](https://img.shields.io/badge/Backend-Flask%203-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/) [![MongoDB](https://img.shields.io/badge/Database-MongoDB-47A248?logo=mongodb&logoColor=white)](https://www.mongodb.com/) [![Model U-Net (ONNX)](https://img.shields.io/badge/Model-U--Net%20%28ONNX%29-8A2BE2?logo=onnx&logoColor=white)](#皺紋分割-u-net) [![AI Agent Ollama qwen3.5:4b](https://img.shields.io/badge/AI%20Agent-qwen3.5%3A4b-555555?logo=ollama&logoColor=white)](https://ollama.com/) [![Platform Windows | macOS | Linux](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-0078D4)](#快速開始) [![License MIT](https://img.shields.io/badge/License-MIT-3DA639)](LICENSE) [![Data CC BY-NC-SA 4.0](https://img.shields.io/badge/Data-CC%20BY--NC--SA%204.0-EF9421)](LICENSE-DATA.md)

**Skinlens鏡面**是一個臉部膚況分析網站。拍一張臉部照片 → 自動前處理 → 分析斑點、皺紋、紋理、毛孔、棕色斑、紅色區 (加 UV 照片可再測紫外線色斑、紫質) → 報告告訴你**問題在哪裡、代表什麼、怎麼改善**。會員可以保存每次結果，用趨勢圖追蹤保養前後的變化。

參考醫美診所 VISIA 膚質檢測的做法，改用一般手機照片 + 影像處理 + 機器學習校正。照片有兩種來源：

- **網頁拍照流程** (建議)：用瀏覽器開相機，語音和嗶聲引導：睜眼看鏡頭 (用眼白校色)、閉眼連拍 3 張正臉、轉頭拍左右側臉，模仿 VISIA 拍攝艙的固定流程 (見[網頁拍照流程](#網頁拍照流程))
- **上傳照片**：任何一張正面臉部照片

## 功能介紹

| 功能 | 說明 |
|---|---|
| **拍照引導** | 瀏覽器開相機，語音、嗶聲、震動一步一步提示；自動偵測臉的角度，做對了才倒數拍照；等太久或沒有臉部偵測模型時照時間拍，不會卡住 |
| **膚況分析** | 6 項指標：斑點、皺紋、紋理、毛孔、棕色斑、紅色區 (0–100，越高越好)；有 UV 照片再加紫外線色斑、紫質 |
| **分析報告** | 整體分數、每項的程度和白話說明、在臉上標出問題位置、最該先改善的項目、保養建議 (附出處) |
| **和同齡的人比** | 和同年齡、同性別的參考族群比，給出在同齡人中的位置 (百分位)，並註明是和哪一組人比 |
| **拍攝品質提醒** | 照片模糊、太暗、光線不均、反光多、臉沒正對時提醒，告訴你哪幾項分數受影響、怎麼重拍 |
| **側臉** | 拍左右側臉，補充魚尾紋、外側臉頰的量測；可選擇算進分數 (`SIDE_SCORE=1`，預設關閉) |
| **我的紀錄** | 會員可儲存每次結果，看分數趨勢、任選兩次比較、刪除 |
| **AI 小幫手** | 用白話解釋報告、說明分數變化趨勢、提醒拍攝問題、自動總結這次結果、幫忙草擬聯絡表單、檢查保養品成分適不適合現在用、產生給皮膚科醫師看的摘要；回答會附上根據 (資料來自哪次分析、哪份文獻)，並檢查不會自己編數字。模型在本機跑 (Ollama)，照片和資料不會傳到外部。(自動總結、聯絡表單草稿、顯示根據、成分檢查、看診摘要：後端 API 已完成，畫面待前端接上) |
| **指標百科** | 每個指標代表什麼、怎麼量、準不準 |
| **問題與聯絡** | 常見問題、聯絡表單 (管理員從後台 API 讀取) |
| **會員與帳號** | 註冊登入、頭像、基本資料、修改密碼、一鍵刪除我的所有資料 |
| **資安保護** | 密碼加密儲存；登入、改密碼、聯絡表單、照片分析有次數限制；拒絕超大圖片；瀏覽器安全標頭 (只執行自己網站的程式、不能被別的網站嵌入) |

### 本機演示

前端和後端是同一個程式，`uv run python app.py` 後開 http://127.0.0.1:5000，用電腦鏡頭拍照即可，**不需要網路**。
事先確認：MongoDB 有啟動、Ollama 有啟動且已下載 `qwen3.5:4b` (AI 小幫手)、`setup.py` 沒有 `[!!]`。
想用手機拍：照[用手機測試拍照流程](#用手機測試拍照流程)開 HTTPS 模式；場地 Wi-Fi 常擋裝置互連，用手機熱點給電腦連比較穩。

| 層 | 技術 |
|---|---|
| 前端 | HTML、CSS、JavaScript (沒有框架、沒有建置步驟，`design/web-prototype/src`，由 Flask 直接提供) |
| 後端 | Python 3.12、Flask 3 (Blueprint、session 登入) |
| 資料庫 | MongoDB (pymongo)，本機或 MongoDB Atlas；網站使用者的照片也存在資料庫 (GridFS) |
| 影像分析 | OpenCV、MediaPipe Face Landmarker (478 點)、scikit-image |
| 機器學習 | PyTorch U-Net (皺紋分割、痘痘偵測，網站用 ONNX Runtime 在 CPU 推論)、scikit-learn Gradient Boosting (校正模型，目前沒有指標使用) |

### 系統架構

![系統架構圖：使用者端、Flask 後端、影像分析引擎、AI 小幫手、資料層，以及外部的資料集、腳本、GitHub Release 與 Ollama](docs/images/architecture-arch.svg)

<details>
<summary><b>拍照分析流程</b> (從拍照或上傳到存進我的紀錄)</summary>

![拍照分析流程](docs/images/architecture-flow.svg)

</details>

<details>
<summary><b>AI 小幫手流程</b> (急症檢查、整理資料、呼叫模型、回答檢查)</summary>

![AI 小幫手流程](docs/images/architecture-agent.svg)

</details>

三張圖都由 [docs/gen_diagrams.py](docs/gen_diagrams.py) 從同一份定義產生：[docs/architecture.drawio](docs/architecture.drawio) (三頁，用 [draw.io](https://app.diagrams.net) 打開) 和上面的 SVG。
要改圖時改這支程式，再執行 `uv run python docs/gen_diagrams.py docs/architecture.drawio docs/images`；不要只改 `.drawio`，下次產生會被蓋掉。

## 快速開始

Windows、macOS (Apple 晶片，macOS 14 以上)、Linux 都可以在自己的電腦上執行。

### 1. 先安裝兩個程式

| | Windows | macOS | Linux |
|---|---|---|---|
| [uv](https://docs.astral.sh/uv/) (會自動安裝 Python 3.12) | `winget install astral-sh.uv` | `brew install uv` | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| [MongoDB](https://www.mongodb.com/docs/manual/installation/) (資料庫) | `winget install MongoDB.Server` | `brew tap mongodb/brew`<br>`brew install mongodb-community`<br>`brew services start mongodb-community` | 照[官方說明](https://www.mongodb.com/docs/manual/administration/install-on-linux/)安裝，或用 Docker：<br>`docker run -d -p 27017:27017 mongo` |

裝完重新開一個終端機。不想安裝 MongoDB，可以用免費的 [MongoDB Atlas](https://www.mongodb.com/atlas)，把連線字串填到 `.env` 的 `MONGO_URI`。

資料放在哪裡：

| 資料 | 放在哪裡 | 用 Atlas 時 |
|---|---|---|
| 會員、分析紀錄、聯絡訊息、訓練資料的標註與特徵等 (所有集合) | 資料庫 | 在線上 |
| 網站使用者的照片：會員紀錄的原圖與縮圖、頭像、網站上「同意提供」的訓練照片 | 資料庫的 GridFS (`files.files`、`files.chunks`，`skinlens/storage.py`) | 在線上：換電腦、部署到雲端都看得到 |
| 匯入的公開資料集訓練照片 (FFHQ-Wrinkle、Kaggle 等，約 1.4 GB) | 本機 `data/uploads`、`data/processed`，資料庫只存路徑 | 留在本機 (放不進 Atlas 免費方案的 512 MB)，只有訓練、評估腳本會用到 |

- Atlas 免費方案 512 MB：目前資料約 5 MB；每筆會員紀錄的原圖約 1~3 MB，大約可以存 200~300 筆
- 本機的資料庫要搬到 Atlas：`.env` 改好 `MONGO_URI` 後執行 `uv run python scripts/migrate_to_atlas.py` (只列出兩邊的資料)，確認後加 `--copy` 複製 (線上同名資料庫要是空的)
- 舊版存在本機 `data/history`、`data/avatars` 的照片，執行 `uv run python scripts/migrate_photos_to_db.py` 搬進資料庫 (先加 `--dry-run` 看會搬什麼；本機檔案預設保留當備份，確認網站正常後可以加 `--delete-local` 刪掉)
- 自動測試一律用本機的 `skinlens_test` 資料庫，不會在 Atlas 建立或清空資料 (`tests/conftest.py`)；要用別的測試資料庫可以設 `TEST_MONGO_URI`

### 2. 下載專案並啟動

```bash
git clone https://github.com/SyueFa/Skinlens.git
cd Skinlens
uv run python scripts/setup.py    # 只要做一次：安裝套件、建立 .env、下載臉部模型、檢查環境
uv run python app.py              # 打開 http://localhost:5000
```

第一次會下載套件，需要幾分鐘。`setup.py` 會列出每一項有沒有準備好：`[OK]` 是好了，`[--]` 是可以不裝，`[!!]` 是一定要處理。
之後每次只要執行 `uv run python app.py`，按 `Ctrl+C` 關閉。

### 3. 選用功能

沒有這些也能用，只是功能少一點：

| 功能 | 怎麼加 | 沒有時 |
|---|---|---|
| 皺紋、痘痘 AI 模型 | 安裝時會自動下載；也可以執行 `uv run python scripts/download_models.py`，從 [GitHub Release models-v1](https://github.com/SyueFa/Skinlens/releases/tag/models-v1) 下載到 `models/` (各約 98 MB，不在 git 裡)，重新啟動 | 改用傳統演算法，準確度較低 |
| AI 小幫手 | 安裝 [Ollama](https://ollama.com)，執行 `ollama pull qwen3.5:4b` (約 3.4 GB) | 小幫手不能用，其他功能照常 |

### 遇到問題

| 情況 | 處理 |
|---|---|
| 連不上 MongoDB | 確認 MongoDB 有啟動。Windows：「服務」裡的 MongoDB Server；macOS：`brew services start mongodb-community` |
| 5000 埠被占用 (macOS 的 AirPlay 會用到) | 在 `.env` 加一行 `PORT=5001`，改開 http://localhost:5001。這個設定會讓同一個網路的其他裝置也連得到 |
| 出現「應用程式控制原則已封鎖此檔案」 | Windows 11 的智慧型應用程式控制擋住 Python 套件，要到「Windows 安全性 → 應用程式與瀏覽器控制」關閉。**關閉後可能要重灌 Windows 才能再打開**，請自己評估 |
| Linux 出現 `libGL.so.1` 或 `libEGL.so.1` 找不到 | `sudo apt install libgl1 libegl1 libgles2 libglib2.0-0` |
| 終端機顯示 `uv` 找不到 | 關掉終端機重新開 |

設定都在 `.env` (不進 git)。`ADMIN_EMAIL` / `ADMIN_PASSWORD` 會在啟動時自動建立管理員帳號 (後台只有 API：`/api/admin/*`，例如聯絡表單訊息 `GET /api/admin/contacts`)。
更新 `.env` 或校準檔 (`models/*.json`) 後要重新啟動。

### 用手機測試拍照流程

手機瀏覽器只有在 HTTPS 下才允許開相機，所以要用區網 HTTPS 模式 (自簽憑證)：

```bash
mkdir -p data/certs
openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=skinlens" \
    -keyout data/certs/key.pem -out data/certs/cert.pem        # 只要做一次 (一年有效)
```

接著在 `.env` 加一行 `HTTPS=1`，執行 `uv run python app.py`，手機開 `https://<電腦的區網 IP>:5000`。測完把那一行刪掉。
Windows 沒有 `openssl` 的話，用安裝 Git 時附的 Git Bash 執行上面的指令。

手機和電腦要在同一個 Wi-Fi；第一次開會出現「不安全」警告，按「繼續前往」。這個模式會關掉除錯模式，
勾選「同意」的照片存到 `informations/capture_<時間>/` (每張連拍、睜眼影格、側臉與分數)，不進資料庫，方便比較穩定度。

## 前端

首頁 `/` 就是整個網站 (單頁應用，用 `#history` 這類網址切換畫面)，原始碼在 `design/web-prototype/src`，透過 `src/js/api/flask.js` 呼叫 `/api/*`。
直接用瀏覽器打開 `src/index.html` 會改用瀏覽器內的模擬資料 (`api/mock.js`)，方便只改畫面時預覽。

| 畫面 | 內容 | 用到的 API |
|---|---|---|
| 分析 `#home` / `#capture` | 網頁拍照流程 (語音、嗶聲、震動提示) 或上傳照片 | `POST /api/analyze` |
| 報告 `#report` | 整體分數、6 項指標 (0–100，越高越好)、問題位置、保養建議、優先改善、拍攝品質提醒；會員按「儲存到我的紀錄」 | `POST /api/history` |
| 我的紀錄 `#history` | 分數趨勢、任選兩筆比較、刪除 | `GET /api/history`、`DELETE /api/history/<id>` |
| 指標百科 `#knowledge` | 每個指標代表什麼、怎麼量、準不準 | — |
| 問題與聯絡 `#faq` | 常見問題、聯絡表單 (存到資料庫，管理員用 `GET /api/admin/contacts` 讀) | `POST /api/contact` |
| 登入 / 註冊 `#login` | | `POST /api/auth/login`、`/register` |
| 帳號 `#account` | 頭像、名稱、基本資料、修改密碼、登出、刪除我的所有資料 | `/api/auth/*` |

API 規格與欄位對照：[`design/README.md`](design/README.md)、[`docs/規則.md`](docs/規則.md)。

## 專案結構

```
app.py                         Flask 入口
skinlens/
  __init__.py                  create_app()：註冊 Blueprint、錯誤處理
  config.py                    設定 (讀 .env)
  db.py                        MongoDB 連線、集合、索引 (繁體中文排序 zh_Hant)
  storage.py                   網站使用者的照片存取 (MongoDB GridFS；相容舊版本機檔案)
  auth.py                      註冊 / 登入 / 登出 / 權限檢查
  routes/
    pages.py                   提供前端 (design/web-prototype/src) 的首頁與 css / js / icons
    api.py                     分析、歷史紀錄、聯絡表單、知識庫 API
    agent.py                   AI 小幫手 API
    admin.py                   後台 API (統計、標註、訓練、匯出、聯絡表單訊息)
  agent/                       AI 小幫手：整理要給模型的資料、呼叫 Ollama、網站操作說明 (help.md)
  services/
    analyzer.py                分析流程：前處理 → 指標 → (模型校正) → 連拍合併 → 族群常模 → 報告
    trainer.py                 Gradient Boosting 訓練 / 預測
  analysis/
    preprocess.py              EXIF 轉正、臉部偵測與對齊、頭部角度、高解析度臉部、光照平整、膚色遮罩、10 分區、品質檢查
    color.py                   校色：眼白估光源 (兩段式排除反光)、Shades-of-Gray 備援、拍照流程的睜眼影格 → 閉眼照片
    indicators.py              8 項指標演算法
    chromophore.py             黑色素 / 血紅素分離 (Tsumura 1999)、反光遮罩
    wrinkle_seg.py             AI 皺紋分割推論 (ONNX Runtime，CPU)
    acne_seg.py                AI 痘痘偵測推論 (ONNX Runtime，CPU) 與 Hayashi 痤瘡分級換算
    knowledge.py               指標意義、原因、依嚴重度的建議、就醫提醒
design/web-prototype/src/       前端 (index.html、css、js/views 各畫面、js/api/flask.js 接後端)
    js/views/capture.js        網頁拍照流程 (語音、嗶聲、震動提示、睜眼影格、閉眼連拍、側臉)
scripts/
  setup.py                     新電腦第一次執行前要跑：建立 .env、下載臉部模型、檢查環境
  download_models.py           下載 MediaPipe 臉部模型、前端拍照引導的網頁版 MediaPipe、皺紋與痘痘 AI 模型 (setup.py 會執行)
  import_ffhq_wrinkle.py       匯入 FFHQ-Wrinkle 人工皺紋標註
  import_kaggle_skin.py        匯入 Kaggle 人工評分 (毛孔、紅色區、斑點、紋理)
  import_folder.py             批次匯入照片 + labels.csv
  calibrate_full.py            用全部 FFHQ (約 4 萬張) 重新校準所有族群校準 + 族群常模
  calibrate_advice.py          用全部 FFHQ 重算個人化建議的門檻 → models/advice_calib.json
  fit_chromophore.py           估計黑色素 / 血紅素方向 → models/chromophore.json
  fit_color_ref.py             估計校色參考色 (眼白本身略帶黃紅) → models/color_ref.json
  eval_color_norm.py           校色評估 (合成燈光 / 手機色偏後能不能校回同一個顏色)
  reextract_features.py        演算法改動後重新計算全部特徵 (--workers 多程序平行)
  migrate_photos_to_db.py      把舊版存在本機 data/ 的會員照片、頭像搬進資料庫 (GridFS)
  migrate_to_atlas.py          把本機整個資料庫 (含 GridFS 照片、索引) 複製到 .env 指定的 Atlas；不加參數只列出兩邊的資料
  compare_features.py          新特徵的對照實驗 (重複 10 次分組)
  prepare_wrinkle_seg.py       皺紋分割資料準備 (轉到臉部座標、切分)
  train_wrinkle_seg.py         U-Net 皺紋分割訓練與評分
  export_wrinkle_onnx.py       U-Net 轉成 ONNX 給網站用 → models/wrinkle_seg.onnx
  eval_wrinkle_score.py        皺紋分數準確度比較 (AI 分割 vs. 分數模型 vs. 基準線)
  prepare_acne.py              痘痘偵測資料準備 (ACNE04 照片 + Acne04-v2 逐顆標註)
  train_acne_seg.py            痘痘偵測 U-Net 訓練與評分 (逐顆 F1、Hayashi 等級一致率)
  export_acne_onnx.py          痘痘 U-Net 轉 ONNX → models/acne_seg.onnx / .json
  build_norms.py               族群常模：FFHQ + FFHQ-Aging 年齡 / 性別標籤 → models/norms.json
tests/                         端對端測試 (uv run pytest)：test_app 後端、test_frontend 前端用到的每支 API
docs/                          規則.md (前後端規則)、架構圖 architecture.drawio、README 用的 SVG (images/)、產生腳本 gen_diagrams.py
```

## MongoDB 集合

| 集合 | 用途 | 重要欄位 |
|---|---|---|
| `contacts` | 聯絡表單訊息 | name、email、topic、message、user_id、created_at、handled |
| `users` | 會員 | email (唯一)、name、password_hash、role (user/admin)、profile |
| `analyses` | 每次分析結果 (會員歷史、同齡百分位) | user_id、age、lighting、overall_score、results、report、photo_id、thumb_id (GridFS) |
| `images` | 訓練用照片 | sha256 (唯一)、raw_path / processed_path (公開資料集，本機) 或 raw_id / processed_id (網站同意提供，GridFS)、features、split、source |
| `annotations` | 人工標註 = 訓練答案 | image_id、indicator、annotator、severity (0~4)、score (0~100) |
| `subjects` | 匿名受測者 | code、age、gender、skin_type |
| `model_versions` | 訓練紀錄 | name、deployed、metrics、n_samples |
| `files.files`、`files.chunks` | 網站使用者的照片 (GridFS)，`metadata.kind`：photo、thumb、avatar、raw、processed | metadata.kind、metadata.owner (會員 _id) |

`users` 另有 avatar_id (頭像，GridFS)。

## 分析流程

```
照片 → 前處理 (analysis/preprocess.py)
        1. EXIF 轉正 (保留最長邊 4096 px 的原圖，毛孔、紋理要用)
        2. MediaPipe 偵測 478 個臉部特徵點 + 頭部角度 (左右轉、上下仰俯，超過 15° 提醒重拍)
        3. 依雙眼連線轉正、裁切、縮放到寬 600px  ← 所有量測在同一尺度才能比較；
           紋理、毛孔另外從原圖取最多 2.5 倍的高解析度臉部
        4. 校色 (analysis/color.py)：眼白估光源 → von Kries 校正 (只改顏色、不改曝光)；
           眼白不可用時依可信度混合 Shades-of-Gray。拍照流程改用睜眼影格的眼白，校正閉眼照片
        5. 光照平整：只用皮膚估平滑的光照場再除掉 (Retinex 概念)；左右臉亮度差 > 2.5 倍提醒重拍
        6. 自適應膚色模型 → 皮膚遮罩，排除頭髮眼眉嘴；反光 > 12% 提醒洗臉重拍
        7. 切 10 個分區：額頭、眉間、左右眼尾、眼下、鼻、左右臉頰、法令紋、下巴
        8. 品質檢查：模糊、太暗、過曝、臉太小 → 顯示警告
     → 指標辨識 (analysis/indicators.py)：原始量測值 → 校準曲線 → 0~100 嚴重度、病灶遮罩、各分區數值
        (每項的做法見下方「8 項指標怎麼算」)
     → 黑色素 / 血紅素分離與反光遮罩 (analysis/chromophore.py)：色素圖給斑點、棕色斑、紅色區用，也當模型特徵
     → 模型校正 (services/trainer.py)：有上線的指標才改用模型分數 (目前沒有：Kaggle 只當評估，見「準確度」)
     → (網頁拍照流程) 正臉連拍 3 張合併 (services/analyzer.combine_burst)：每張各自分析，
        清晰度最高的一張 < 8 → 要求重拍；低於最清楚那張 60% 的不計分；每項指標取中位數，
        標示圖用分數最接近中位數的那張；計分照片之間差距 > 25 分 → 提醒重拍
     → 族群常模 (services/analyzer._percentiles，models/norms.json)：和同年齡、同性別的 FFHQ 參考族群比，
        「贏過 X% 的人」；依序找樣本數 ≥ 30 的最細分組：年齡 + 性別 → 年齡 → 性別 → 所有人
     → 報告 + 建議 (analysis/knowledge.py)：優先改善 3 項 (比同齡同性別差最多的先處理)、依病灶類型與位置的
        個人化建議 (例如紅色區分成發炎紅點 / 大片泛紅 / 血管；子量測超過 FFHQ 4 萬張的第 75 百分位才出現，
        scripts/calibrate_advice.py → models/advice_calib.json)、可信度標示 (已驗證 / 準確度中等 / 僅供參考)、
        拍攝品質對哪些指標有影響
```

### 8 項指標怎麼算

每項都照 VISIA 的範圍 (ROI) 與判讀原理設計；偵測範圍、門檻都以「比自己臉上的雜訊高幾倍」(中位數 / MAD) 決定，不用固定亮度門檻。

| 指標 | VISIA | Skinlens | 範圍 |
|---|---|---|---|
| 斑點 | 標準白光，棕色或紅色、和周圍有明顯對比的斑塊 | 黑色素圖 + 血紅素圖的局部偏高 (光照強弱被色素分離分到別的成分，陰影、毛孔暗影不會被當成斑點)；靠近痘痘 AI 偵測範圍 (≤ 5 mm) 的算痘疤類、其餘是其他斑點；**混合計分：痘疤類仿 PAHPI (數量、大小、深淺) + 其他斑點數量，各佔一半** | 額頭、眉間、鼻、兩頰 |
| 皺紋 | 標準白光，亮度上的線狀暗紋 | **AI 分割 (U-Net，1 萬張自動遮罩預訓練)** 直接畫出皺紋線，線條像素 ÷ 臉寬²；沒有模型檔時退回 Frangi 脊線濾波 | 整張臉 |
| 紋理 | 凸起、凹陷造成的明暗變化 | 高解析度 log 亮度 → 帶通 DoG 0.25–1 mm (用瞳距 63 mm 換算像素)，殘差標準差；另記雜訊強度參考值給校正模型 | 只看兩頰 |
| 毛孔 | 比周圍暗、呈圓形 | 色素分離的光照 / 凹凸成分 (雀斑、痘印不會被當毛孔)，多尺度 LoG (半徑 0.15 / 0.25 / 0.4 mm)，量測值是每平方公分個數；**計分用不設門檻的暗點訊號並扣除照片清晰度** | 兩頰 + 鼻 |
| 棕色斑 | 交叉偏振光，RBX 的棕色 (黑色素) 通道 | Tsumura 黑色素圖：大片色素沉澱 + 局部色斑；排除反光與凹摺陰影 | 額頭、眉間、鼻、兩頰 |
| 紅色區 | 交叉偏振光，RBX 的紅色 (血紅素) 通道 | Tsumura 血紅素圖：大片泛紅、血管線條；**痘痘用 AI (ACNE04 訓練的 U-Net) 逐顆找出、左右半臉分開數 → Hayashi 痤瘡分級**；**仿 RASI 混合計分：每區 (泛紅 + 痘痘 + 微血管) × 面積係數，四區加權** | 泛紅：額頭、眉間、鼻、兩頰、下巴；痘痘：整張臉的皮膚 |
| 紫外線色斑 | UV 光下表皮黑色素吸收 UV 變暗 | 需要使用者另外用 365nm UV 燈拍 (實驗性) | 額頭 + 兩頰 |
| 紫質 | UV 光下痤瘡桿菌代謝物發橘紅色螢光 | 需要 365nm UV 燈 (實驗性) | T 字部位 |

沒有偏振片：偵測反光與過曝像素後排除 (不截斷的線性浮點影像上判斷)，表面淡淡的油光仍去不掉，所以棕色斑、紅色區比 VISIA 不準。

### 網頁拍照流程

VISIA 用拍攝艙固定燈光、頭部位置與相機；手機做不到，改用流程引導 (`design/web-prototype/src/js/views/capture.js`)：

| 步驟 | 做什麼 | 為什麼 |
|---|---|---|
| 0. 對正 | 瀏覽器內 MediaPipe 即時偵測，臉在框內、左右轉 ≤ 10°、上下 ≤ 12° 並穩定 0.8 秒才開始 | 代替 VISIA 的額頭 / 下巴托架 |
| 1. 睜眼看鏡頭 5 秒 | 背景每 0.6 秒擷取一張影格 | 後端用眼白估光源顏色 |
| 2. 閉眼倒數 3 秒 | 嗶聲 + 語音 (閉眼看不到螢幕) | 和 VISIA 一樣閉眼拍，眼睛不會干擾分析 |
| 3. 連拍 3 張正臉 | 間隔 0.4 秒；Android 用相機完整解析度拍照，iPhone 用最高解析度影片畫面 | 每張各自分析、取中位數；太模糊的不計分 |
| 4. 側臉 (選用) | 眼睛繼續閉著，語音引導轉向左、右，轉到 25° 以上才拍 | 魚尾紋、外側臉頰的補充量測 (像 VISIA 的側面照) |

後端用睜眼影格的眼白校色閉眼照片，並用額頭、臉頰的膚色對齊兩者 (修正相機在這幾秒間的白平衡漂移)。

## 準確度：怎麼計分、怎麼驗證

1. **參考族群校準** (`scripts/calibrate_full.py`)：原本演算法的參數是經驗值，跟真實臉部差很多 (例如毛孔中位數 30，經驗值假設 12，幾乎人人被判「嚴重」)。改用 FFHQ 臉部當參考族群 (和族群常模同一批：49,800 張排除偵測不到臉、左右轉超過 20°、深色眼鏡後 **40,088 張**)，在對數尺度上把第 65 百分位對到嚴重度 50、第 95 百分位對到 85。**斑點、紋理、毛孔、棕色斑、紅色區都用這個分數** (RASI 的泛紅 / 微血管、PAHPI 各項、毛孔的清晰度校正也都用這 40,088 張)。網站更新校準檔後要重新啟動。
2. **皺紋**用 AI 分割 (U-Net) 畫出的皺紋線直接計分 (見下方「皺紋分割」)。
3. **校正模型** (`POST /api/admin/train`，Gradient Boosting)：功能保留，但**目前沒有指標使用**。唯一的評分資料 Kaggle 是 640×640 模糊網路圖
   (臉寬中位數 272 px、清晰度 3.6；手機網站拍照約 21)，評分只有 0–5 分，用它訓練學到的是「模糊小圖上評分者的習慣」，
   會把高解析度手機照片的分數帶偏，所以 Kaggle 只拿來評估 (`trainer.EVAL_ONLY_SOURCES`)。

驗證只用**公開資料集作者的標註** (不自己標)，並註明出處：

| 指標 | 計分 | 驗證資料 | 結果 |
|---|---|---|---|
| 皺紋 | U-Net (1 萬張預訓練) | FFHQ-Wrinkle 人工遮罩，測試組 100 張 | 分數誤差 10.24 (基準線 21.32)、皺紋量相關 r 0.875、等級差一級內 97%、Dice 0.628 |
| 斑點 | **混合計分** (痘疤類仿 PAHPI + 其他斑點數量) | Roboflow：痘疤色素沉澱 327 個框、痘疤 119 個框、雀斑 491 個框 | 痘疤類找到率 87–95% (亂猜 51–60%)，集中度 3.3–3.6×；**雀斑集中度 0.6–0.8× (漏抓)** |
| 紅色區 | **仿 RASI 混合計分** (泛紅 + 痘痘 + 微血管) | ACNE04 + Acne04-v2 測試組 128 張 (專家逐顆標註)；Roboflow 丘疹、膿皰 | **痘痘 AI 逐顆 F1 0.670 (找到率 65%、正確率 69%)**，痘痘數和專家相關 0.88，Hayashi 等級差一級以內 98%；同一分析範圍的演算法 F1 只有 0.222 |
| 棕色斑 | 族群校準 | Roboflow：整張分類 (正常 55 張 vs 色斑 212 張) | AUC 0.626 (偏弱) |
| 紋理 | 族群校準 | FFHQ-Aging 年齡標籤 (成年人 1,500 張) | 和年齡層排序相關 0.455，扣掉照片清晰度後 0.375 |
| 毛孔 | 族群校準 (**扣除照片清晰度**) | FFHQ 40,088 張 | 原本的每 cm² 個數主要反映照片清晰度；改用暗點訊號扣除清晰度後，和清晰度 ρ 0.55 → 0.03、成年人 (9,128 張) 和年齡 0.24 → 0.29 |
| 紫外線色斑、紫質 | — | — | 實驗性 (需 365nm UV 燈) |

### Kaggle 人工評分 (只評估) — `scripts/eval_kaggle.py`

校準分數和 Kaggle 0–5 分評分 (195 張) 的一致程度：

| 指標 | 排序相關 ρ | 平均差 (0–100) | 等級一致 | 差一級以內 |
|---|---|---|---|---|
| 斑點 | 0.25 | 26.9 | 21% | 58% |
| 紋理 | 0.41 | 33.2 | 13% | 29% |
| 毛孔 | 0.43 | 30.9 | 17% | 45% |
| 棕色斑 | 0.08 | 27.6 | 22% | 57% |
| 紅色區 | 0.30 | 25.1 | 27% | 66% |

平均差偏大一部分是尺度不同 (我們是「和 FFHQ 族群比」)；臉夠大又清楚的照片只有 12 張，看不出趨勢。

### 痘痘偵測 AI (ACNE04) — `scripts/train_acne_seg.py`

紅色區原本用演算法 (血紅素圖的局部紅點) 數發炎痘痘。**有完整標註、而且訓練出來比演算法準的就用 AI**：
ACNE04 (Wu et al., ICCV 2019，學術用途免費) 的照片 + Acne04-v2 的專家重新標註 (Gazeau et al., MICCAI 2024，1,204 張、32,443 顆，每顆都標)。

- U-Net + ResNet34 畫出每顆痘痘，連通區塊 = 一顆；照片縮小到約每公釐 5.1 px 訓練 (網站推論時把高解析度臉部縮放到同尺度)，隨機縮放 0.7–1.4 倍
- 依檔名雜湊切 train 964 / val 112 / test 128；只用 val 挑回合與門檻值，test 最後評一次

| ACNE04 測試組 (同一分析範圍、同樣對答案規則) | 找到率 | 正確率 | F1 | 痘痘數 vs 等級 ρ |
|---|---|---|---|---|
| 演算法 (局部紅點) | 34.7% | 16.3% | 0.222 | 0.276 |
| **AI (U-Net)** | **67.5%** | **61.2%** | **0.642** | **0.387** |

**Hayashi 痤瘡分級** (每半臉發炎痘痘數；文獻 1–5 輕度、6–20 中度、21–50 重度、> 50 極重度)：Acne04-v2 標得比 ACNE04 原始等級細
(被判中度的照片，專家數出的中位數是 22 顆)，用文獻切點只有 27–32% 和原始等級一致，所以切點用 train 重新校正成 13 / 69 / 121 顆；
就算痘痘數完全正確，換算等級也只有約 55–61% 一致 (這份資料的上限)。AI 的痘痘數換算後：完全一致 60%、差一級以內 98%。
報告上依 Hayashi 等級換成 0–100 (等級對齊網站的 5 級，每 20 分一級)，和紅色區面積的分數取較嚴重的。

### 斑點混合計分 — `skinlens/analysis/pahpi.py`、`scripts/tune_spot_split.py`、`scripts/calibrate_full.py`、`scripts/eval_spots_kaggle.py`

斑點分兩類：和痘痘 AI 偵測範圍距離 ≤ 5 mm 的算**痘疤類**，其餘是**其他斑點 (雀斑等)** (演算法的顏色、大小、成群程度都分不開兩者，接近亂猜；
這個規則雀斑 99% 分對，痘疤約 1/4 被分進痘疤類)。痘疤類仿 PAHPI (Savory et al., JAAD 2014) 評數量、大小、深淺；其他斑點依雀斑量表只看數量 (密度)；
每項用 FFHQ 族群校準成 0–4 級，兩類各佔一半線性換成 0–100。

| Kaggle 斑點人工評分 195 張 | Spearman ρ |
|---|---|
| 混合計分 | 0.304 [0.170, 0.433] |
| 舊：斑點面積族群校準 | 0.247 [0.107, 0.387] |

方向變好但不顯著 (+0.057)；計法是在這份資料上比較後選的，結果偏樂觀。

### 紅色區混合計分 (仿 RASI) — `skinlens/analysis/rasi.py`、`scripts/calibrate_full.py`、`scripts/eval_rasi_acne04.py`

泛紅、痘痘、微血管都要佔分數比重，照 RASI (Rosacea Area and Severity Index，Wienholtz et al., JEADV 2023；和醫師整體評分相關 0.73) 合計：
每區 (泛紅 E + 丘疹膿皰 P + 微血管 T，各 0–4，權重相同) × 面積係數 (0–6)，總分 = 0.4 兩頰 + 0.3 額頭 + 0.2 鼻子 + 0.1 下巴 (0–72)，
依原始分級 (<3 很輕微、3–6 輕微、6–11 中度、11–20 重度、≥20 很嚴重) 對齊網站的 5 級換成 0–100。
P 用 AI 痘痘數 (換算成半臉密度) 套 ACNE04 校正的 Hayashi 等級；E、T 沒有醫師評分可對照，用 FFHQ 族群校準 (P65→50、P95→85) 每 20 分一級。

| ACNE04 測試組 118 張 (醫師 Hayashi 等級) | Spearman ρ |
|---|---|
| 仿 RASI 混合 | 0.353 [0.177, 0.511] |
| 舊：max(泛紅面積分數, Hayashi 分數) | 0.305 [0.132, 0.476] |
| 只看 Hayashi | 0.482 |

新 − 舊 +0.05 (不顯著)：沒有變差。這份資料只評痘痘，混入泛紅會稀釋；泛紅本身沒有公開標註可以驗證。

### 毛孔：扣除照片清晰度 — `skinlens/analysis/sharpness.py`、`scripts/calibrate_full.py`

臉寬 600 px 時毛孔只有 1–2 個像素，數到的顆數主要在量照片清晰度：同一張臉用比較清楚的相機拍，分數會變差。
計分改用不設門檻的暗點訊號 (毛孔響應高於中位數部分的平均)，再扣掉清晰度：log(訊號) − β·log(清晰度)，β = 0.507 由 FFHQ 40,088 張估計，之後族群校準。

| FFHQ 40,088 張 (年齡：成年人 9,128 張) | 和清晰度 ρ | 成年人和年齡 ρ |
|---|---|---|
| 原本：每 cm² 顆數 | 0.55 | 0.24 |
| 暗點訊號扣除清晰度 | 0.03 | 0.29 |

(最早在 1,561 張、各年齡層 × 性別平均抽樣的小樣本上，顆數和年齡只有 0.09、校正後 0.22。)

報告的量測值仍是每 cm² 顆數。也試了毛孔面積 % (和顆數差不多)；紋理做同樣的校正後和年齡、Kaggle 的相關都變低 (清晰度是用臉部細節算的，粗糙皮膚本身細節就多)，沒有採用。
棕色斑試了色素總量、不均度、不同門檻面積、仿 mMASI 分區，都沒有比現在好 (`informations/tools/exp_btp.py`，不進 git)。

### Roboflow 公開資料集 (只評估) — `scripts/download_roboflow.py`、`scripts/eval_roboflow.py`

用作者標的框 (轉到臉部座標) 算**找到率**。這些框都沒標完整，所以不算正確率，改附對照：**隨機基準** (同樣大小的框隨機放的找到率) 與
**集中度** (框內病灶面積比例 ÷ 整體比例，1 = 和亂猜一樣)。資料集：akash Skin Problems Detection (CC BY 4.0，fork 後不縮圖、
不增強；臉寬中位數 970 px)、Facial Skin (MIT)、Pigmentation Melasma Dark Spots (CC BY 4.0)。含側臉的結果：

| 作者標註 | → 指標 | 框數 | 找到率 | 隨機基準 | 集中度 |
|---|---|---|---|---|---|
| 痘疤色素沉澱 (akash) | 斑點 | 327 | 95% | 60% | 3.6× |
| 痘疤 (Facial Skin) | 斑點 | 119 | 87% | 51% | 3.3× |
| 丘疹 (akash) | 紅色區 | 158 | 79% | 37% | 3.1× |
| 膿皰 (akash) | 紅色區 | 79 | 80% | 33% | 2.6× |
| 痘疤色素沉澱 (akash) | 棕色斑 | 327 | 43% | 30% | 1.4× |
| 雀斑 (兩個資料集) | 斑點 | 358 + 133 | 96–98% | 89–97% | 0.6–0.8× |

雀斑漏抓的推測原因：斑點要比周圍高出 3 倍雜訊才算，雀斑密集時周圍基準被拉高，個別雀斑就不突出。
棕色斑整張分類：正常 55 張嚴重度中位數 13.1、各種色斑 21–27，AUC 0.626。

### 紋理、毛孔換顏色通道的實驗 (沒有採用)

紅光在皮膚內散射較深、會抹平表面紋理，所以試了亮度 / 綠 / 藍 / 紅與去色素的光照成分，在 FFHQ 成年人 1,500 張上比
「和年齡的相關 (扣掉清晰度)」、手機連拍穩定度、Kaggle 相關：紋理用綠色只好 0.011 (不顯著)，藍、紅顯著較差 (紅最差，符合散射理論)，
維持亮度；毛孔各種通道與「先用傳統方法產生粗略標籤、再讓 U-Net 反覆修正」的免標註 AI (PS-Net 概念，Visual Intelligence 2025)
都沒有改善，瓶頸在解析度。

皺紋答案 = 遮罩白線像素 ÷ 臉部面積，再用和其他指標相同的族群規則 (log 尺度、P65→50、P95→85) 換成分數 (`import_ffhq_wrinkle.py --relabel`)。

資料品質處理：Kaggle 的 200 筆評分裡有 3 張照片重複且評分不一致 (取平均)、10 張臉以 Roboflow 副本出現兩次 (同一組，避免交叉驗證洩漏)。

### 黑色素 / 血紅素分離 (對照實驗)

依 Tsumura et al. (JOSA A, 1999)：把照片轉成線性亮度的光學密度，用 FastICA 從 300 張 FFHQ 臉 (90 萬個皮膚像素) 估計黑色素、血紅素在相機 RGB 上的方向 (`scripts/fit_chromophore.py`)，每張照片分離出黑色素圖、血紅素圖；另外標出油光反射像素 (VISIA 用偏光濾鏡消除，一般相機沒有)。

停用 Kaggle 校正模型之前做的對照實驗 (Kaggle 195 張、10 種分組)，加入這 31 個新特徵前後的誤差改善 (`scripts/compare_features.py`)：

| 指標 | 加入前 | 加入後 | 差異 | 10 次中變好 |
|---|---|---|---|---|
| 紅色區 | 13.2% | 21.3% | +8.1 | 10/10 |
| 紋理 | 7.6% | 10.2% | +2.6 | 10/10 |
| 棕色斑 | -0.4% | 1.9% | +2.2 | 8/10 |
| 斑點 | 12.0% | 12.9% | +0.8 | 7/10 |
| 皺紋 | 23.0% | 22.5% | -0.5 | 2/10 |
| 毛孔 | 9.9% | 8.0% | -1.9 | 0/10 |

顏色類指標都有幫助，看形狀的皺紋、毛孔反而變差，所以這兩項不使用色素特徵 (`trainer.FEATURE_EXCLUDE`)。
限制：陰影處的環境光偏藍，和黑色素方向重疊，黑色素圖仍會殘留部分陰影；血紅素圖則相當乾淨。

### 族群常模：和同年齡、同性別的人比

VISIA 會和同性別、同年齡、同膚色的臨床資料庫比，給「百分位」。這裡用 FFHQ 臉部照片當參考族群 (`scripts/build_norms.py`)：

- 年齡層、性別來自 FFHQ-Aging 的標籤 (CC BY-NC-SA 4.0)，年齡、性別各自信心 ≥ 0.8 才用在該條件的分組
- 49,800 張跑完整分析 (和網站相同)，排除左右轉 > 20°、戴墨鏡、偵測不到臉，使用 **40,088 張**；
  年齡層 × 性別共 33 組 (每組至少 30 張)，每組存各指標嚴重度的百分位表
- 報告依序找樣本數夠的最細分組：年齡 + 性別 → 年齡 → 性別 → 所有人，並註明「和誰比」
- 合理性：皺紋中位數 20–29 歲女性 15.5 → 70 歲以上 78.7、紋理 15.2 → 60.8，隨年齡上升
- **不分膚色**：沒校準的照片量 ITA° 受曝光影響太大 (暖光室內的淺膚色會量成「深」)，分錯組就比錯對象；
  ITA° 仍會計算並記錄 (`quality.skin_tone`)，之後有可靠的量法再加

演算法、校準曲線或校正模型改了以後，嚴重度會變，要重跑 `uv run --extra train python scripts/calibrate_full.py --workers 12` (重新校準並重算常模)，
再跑 `scripts/calibrate_advice.py --workers 12` 重算個人化建議的門檻。

### 皺紋分割 (U-Net)

讓模型直接看照片「畫出皺紋線」，再和 FFHQ-Wrinkle 的人工遮罩 (皺紋線 = 255) 逐像素對答案。

- 資料：1,000 張照片與遮罩都轉到前處理後的臉部座標 (`scripts/prepare_wrinkle_seg.py`)，固定切成 train 800 / val 100 / test 100
- 模型：U-Net + ResNet34 編碼器 (ImageNet 預訓練)，Dice + BCE 損失，60 回合 (`scripts/train_wrinkle_seg.py`)
- 只用 val 挑最佳回合與門檻值，test 只在最後評分一次

| 測試組 100 張 | Dice | IoU | 容許 2px Dice | 召回率 (容許 2px) | 皺紋量相關 r |
|---|---|---|---|---|---|
| **U-Net (AI)** | **0.618** | **0.448** | **0.777** | **0.780** | **0.871** |
| Frangi 濾波 (原本的傳統演算法) | 0.108 | 0.057 | 0.215 | 0.136 | 0.441 |

![測試組範例：照片、人工答案、U-Net、Frangi (綠 = 畫對、紅 = 多畫、藍 = 漏畫)](docs/images/wrinkle_seg_test.jpg)

#### 皺紋分數：AI 分割直接計分 vs. 分數模型

U-Net 畫出的線條像素 ÷ 臉部面積，套用和人工答案完全相同的換算，就是皺紋分數，不需要再訓練分數模型。同樣在測試組 100 張上比較 (`scripts/eval_wrinkle_score.py`，分數模型只用其他 900 張訓練)：

| 測試組 100 張 | 平均誤差 MAE | 比基準線改善 | 相關係數 r | 等級完全猜中 | 差一級以內 |
|---|---|---|---|---|---|
| **AI 分割直接計分** | **10.46** | **50.9%** | **0.867** | **56%** | **95%** |
| 分數模型 (Gradient Boosting) | 15.71 | 26.3% | 0.589 | 42% | 83% |
| 基準線 (一律猜平均) | 21.32 | — | — | 24% | 64% |

等級是 優良 / 輕微 / 中等 / 明顯 / 嚴重 五級 (每 20 分一級)。網站上推論用 ONNX Runtime 在 CPU 跑 (約 0.1 秒 / 張，`scripts/export_wrinkle_onnx.py` 轉檔)。
限制：測試照片是高畫質正臉；模糊、臉太小或做表情的自拍，細紋容易漏掉，分數會偏低。

範例照片來自 FFHQ (各照片依原作者的 Creative Commons 授權)，遮罩來自 FFHQ-Wrinkle (CC BY-NC-SA 4.0)。

#### 自動遮罩預訓練 (兩階段)

照 FFHQ-Wrinkle 論文的做法 (Moon et al., ICPR 2024)：先用 FFHQ-Wrinkle 的自動遮罩 (用紋理圖產生的粗略答案，0–150 的連續值，
約 29% 像素非零，眼睛輪廓、唇緣也會被標進去) 預訓練，讓模型先學會「臉上的細線長什麼樣子」，再用 800 張人工遮罩微調。
同一份程式、同樣的 800 / 100 / 100 切分與設定，只差起點；驗證組、測試組的照片不參與預訓練：

| 測試組 100 張 | 沒有預訓練 | 1 萬張預訓練 (20 回合) | 5 萬張預訓練 (8 回合) |
|---|---|---|---|
| Dice | 0.6184 | **0.6281** | 0.6226 |
| 容許 2px Dice | 0.7768 | **0.7871** | 0.7809 |
| 皺紋量相關 r | 0.871 | **0.882** | 0.848 |
| 和「沒有預訓練」比 (bootstrap 5,000 次) | — | +0.0097，95% 區間 [+0.001, +0.018]，逐張 64 勝 36 敗 | +0.0041，[−0.004, +0.012] (不顯著) |

只有 1 萬張的版本顯著比較好；5 萬張沒有更好 (和 1 萬張比 +0.0055、[−0.003, +0.014] 分不出高下)，
可能是自動遮罩本身粗糙，預訓練越多越習慣錯的答案。1 萬張版本轉成 ONNX 後在 CPU 上測試組 Dice 0.6282 (和 PyTorch 一致)，**網站已換成這個版本**
(網站實際流程：分數誤差 10.46 → 10.24、r 0.867 → 0.875、差一級內 95% → 97%)。參數搜尋 (`scripts/sweep_wrinkle_seg.py`，18 組) 沒有找到更好的組合。

```bash
uv run python scripts/download_ffhq.py --meta <ffhq-dataset-v2.json> --out datasets/ffhq_images1024 --start 0 --end 10000 \
    --exclude data/wrinkle_seg/split.json                               # 原圖 (逐張驗 MD5，驗證 / 測試組不下載)
uv run python scripts/prepare_wrinkle_weak.py datasets/ffhq_images1024 <weak_wrinkle_masks>   # 轉到臉部座標
uv run --extra train python scripts/train_wrinkle_seg.py --pretrain data/wrinkle_weak --epochs 20 --batch 16
uv run --extra train python scripts/train_wrinkle_seg.py --init models/wrinkle_seg_pretrain.pt --tag pretrain10k
uv run --extra train python scripts/export_wrinkle_onnx.py --tag pretrain10k   # → wrinkle_seg_pretrain10k.onnx / .json
```

訓練環境：`uv sync --extra train` 會安裝 PyTorch；網站本身不需要 PyTorch，`requirements.txt` 也不含。

### 重建資料 (新電腦)

```bash
# FFHQ-Wrinkle 遮罩：https://github.com/labhai/ffhq-wrinkle-dataset ；對應照片：FFHQ images1024x1024
uv run python scripts/import_ffhq_wrinkle.py <images 資料夾> <manual_wrinkle_masks 資料夾>
# Kaggle：https://www.kaggle.com/datasets/killa92/facial-skin-analysis-and-type-classification
uv run python scripts/import_kaggle_skin.py <資料集資料夾>   # 例：datasets/skin_type_classification_dataset
uv run python scripts/fit_chromophore.py
# AI 皺紋分割 (模型檔約 98MB 不放 git，發布在 GitHub Release；沒有時會自動退回傳統 Frangi 演算法)
# 自己重新訓練的話，換掉 Release 上的檔案後要更新 scripts/download_models.py 的 AI_MODELS (SHA-256)
uv run python scripts/prepare_wrinkle_seg.py
uv run --extra train python scripts/train_wrinkle_seg.py
uv run --extra train python scripts/export_wrinkle_onnx.py
# AI 痘痘偵測 (ACNE04：https://github.com/xpwu95/LDL ；Acne04-v2 標註：https://github.com/AIpourlapeau/acne04v2)
uv run python scripts/prepare_acne.py
uv run --extra train python scripts/train_acne_seg.py
uv run --extra train python scripts/export_acne_onnx.py
uv run python scripts/reextract_features.py --workers 16   # 特徵計算幾乎都是 CPU，多核心約快 10 倍 (1,195 張約 3 分鐘)
# 族群校準 + 族群常模 (FFHQ images1024 放在 datasets/ffhq_images1024；系統記憶體約用 40 GB)
uv run --extra train python scripts/calibrate_full.py --workers 12
# 個人化建議的門檻 (同一批照片的第 75 百分位)
uv run --extra train python scripts/calibrate_advice.py --workers 12
```

資料集授權：FFHQ-Wrinkle 為 CC BY-NC-SA 4.0 (禁止商業用途)；Kaggle 資料集頁面未標示授權，僅用於非商業課堂作品。

## 測試

```bash
uv run pytest -q    # 使用獨立的 skinlens_test 資料庫，跑過所有頁面與 API (要先啟動 MongoDB)
```

## 開發流程

採用 GitHub Flow：

1. 每項工作 (功能、修正、文件) 從 `main` 開一個分支：`feat/…`、`fix/…`、`docs/…`、`chore/…`
2. commit 前實際執行驗證 (測試、跑網站、量化評估)，PR 描述寫清楚改了什麼、怎麼驗證、結果如何
3. 開 Pull Request，確認後用 **Squash and merge** 合併 (每個 PR 在 `main` 上是一個 commit)
4. 合併後自動刪除分支

## 部署 (Render + MongoDB Atlas)

> 以下是規劃步驟；展示以本機執行為主。

1. MongoDB Atlas 建立免費叢集，取得 `mongodb+srv://...` 連線字串
2. Render 新增 Web Service，連到這個 repo
3. Start Command：`uv run python scripts/download_models.py && uv run python app.py`
4. Environment Variables：`MONGO_URI`、`SECRET_KEY`、`ADMIN_EMAIL`、`ADMIN_PASSWORD`、`PYTHON_VERSION=3.12.6`
   (`.env` 不會上傳，這些要在 Render 網頁上填；**不要**設 `HTTPS=1`，HTTPS 由 Render 處理)
5. Render 會自動設 `RENDER=true`，程式就會：從轉送伺服器的標頭讀使用者真正的 IP (次數限制才不會把所有人算成同一個)、登入 cookie 只走 HTTPS。換到其他雲端平台時，自己設 `TRUST_PROXY=1` (前面有幾層轉送伺服器就填幾)

注意：
- AI 模型檔不進 git：部署時執行 `uv run python scripts/download_models.py` 會從 GitHub Release 下載，否則會退回傳統演算法
- Render 免費方案只有 512 MB 記憶體、閒置會休眠；影像分析 (MediaPipe + ONNX Runtime + 最大 4096 px 的照片) 可能超過，部署前要先實測，必要時升級方案
- 頭像、會員紀錄的照片存在 Atlas (GridFS)，Render 重啟或重新部署後不會消失；只有本機的公開資料集訓練照片不在雲端，網站本身用不到

## 拍攝規範 (影響準確度最大的因素)

- 先洗臉擦乾、不擦保養品，約 10 分鐘後再拍 (手機沒有偏振片，油光會影響棕色斑、紅色區)
- 素顏、頭髮撥開、不要開美顏 / 濾鏡
- 正面均勻光源 (面對窗戶或環形燈)，避免頂光、側光造成陰影被誤判成斑點 / 皺紋
- 手機與眼睛同高、臉正對鏡頭；靠近一點、用主鏡頭最高畫質 (毛孔、紋理需要解析度)
- 追蹤前後變化：**同一支手機**、同地點、同燈光、同距離 (不同手機的調色風格差異修不掉)

## 限制與隱私

- 結果是保養參考，不是醫療診斷；網頁上有免責聲明
- 一般相機沒有偏光濾鏡，表面反光會影響紅色區 / 棕色斑判斷；紫外線色斑、紫質需要 365nm UV 燈拍攝
- 眼白校色修得掉「燈光」的色偏，修不掉「手機本身的調色風格」
  要跨手機一致需要依手機型號拍色卡校準，所以比較前後變化要固定用同一支手機
- 沒登入且沒勾同意時，照片分析完即丟棄；會員紀錄只有本人看得到，可一鍵刪除
- AI 小幫手在本機執行 (Ollama)，對話和報告內容不會送到外部服務
- 訓練資料只存匿名代碼

## 授權

- **程式碼**：MIT 授權，見 [LICENSE](LICENSE)
- **模型、校準資料、範例照片**：用 FFHQ 等資料集算出來或訓練的，照原資料集用 CC BY-NC-SA 4.0 授權，**不能商業使用**；痘痘 AI 模型只能用在學術和非商業用途。詳細的檔案清單和資料集出處見 [LICENSE-DATA.md](LICENSE-DATA.md)
- 分析結果只是保養參考，不是醫療診斷

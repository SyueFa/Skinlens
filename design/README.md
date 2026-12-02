# 設計：網站前端與品牌素材

這個資料夾放的是 Skinlens 的介面：`web-prototype/src` **就是網站的前端**，由 Flask (`skinlens/routes/pages.py`) 在首頁 `/` 直接提供 (沒有建置步驟)，
透過 `/api/*` 使用後端。舊版的 Jinja2 / jQuery 頁面已經移除。

| 資料夾 | 內容 |
|---|---|
| [`web-prototype/`](web-prototype/) | 網站前端（手機與電腦通用）：拍照 / 上傳、報告、紀錄、指標百科、問題與聯絡、登入與帳號設定；Liquid Glass 介面、深淺色、無障礙 |
| [`brand/`](brand/) | Logo、App 圖示（給 Icon Composer 的分層 SVG，預設／深色／單色）、網頁 favicon 與 PWA 圖示 |

## 執行

```bash
uv run python app.py                              # 前端 + 後端 → http://localhost:5000
open design/web-prototype/src/index.html          # 只看畫面：用瀏覽器內的模擬資料 (不需要後端)
```

Flask 提供 `js/config.js` 時會把 `apiBase` 改成 `/api` (原始檔保持空白 = 模擬資料)，所以同一份原始碼兩種方式都能用。
`node design/web-prototype/tools/dev-server.js` (可加 `PROXY=http://localhost:5000`) 也還能用，給只改畫面時測試 HTTP 流程。

細節見 [`web-prototype/README.md`](web-prototype/README.md)。

## 和現有後端的對接

前後端已定案的規則 (分數方向、照片保存、拍照流程、API 欄位) 見 [`docs/規則.md`](../docs/規則.md)。

前端透過 `web-prototype/src/js/api/flask.js` 使用 `skinlens/routes/api.py`、`skinlens/auth.py`：（測試：`tests/test_frontend.py` 照這裡的格式把每支 API 都走一遍）

| 前端的動作 | 對應的 Flask API | 轉接時的處理 |
|---|---|---|
| 分析 | `POST /api/analyze` | 相機拍攝：閉眼照 → `file`、正臉 → `frames`、左右轉 → `sides`、`device` (從瀏覽器推測)；相簿上傳：照片 → `file`。都帶 `source` (`camera` / `photo`)。光線用 `quality.light_uneven`、`light_brighter_side`、`light_lr_stops` |
| 報告 | 同上的回應 | 指標分數用後端的 `score`（0–100，越高越好，前端不換算），`level` 直接沿用；`quality.warnings` 顯示為拍攝品質提醒；各指標的 `overlay` 顯示在「問題在哪裡」 |
| 儲存 | `POST /api/history`（`token` = 分析回傳的 `save_token`、`file` = 當初那張照片） | 分析時後端不存任何東西；會員按「儲存到我的紀錄」才存（含原圖）。未登入：按鈕導向登入頁 |
| 我的紀錄 | `GET /api/history` | `scores` 是 0–100 分（越高越好），直接用；`device` (沒有時用 `source`)、`lighting`、`uneven_light` 組成說明文字。UV 光源的紀錄沒有 6 項指標，略過不顯示 |
| 病灶數、量測值 | 同上的回應；`GET /api/history` 的 `absolute` | 每個指標列的第二行顯示 `count_name` + `count` 與 `absolute`（名稱、數值、單位），照 `docs/規則.md` §2「報告上的數字」；紀錄列表沒有病灶數，只顯示量測值 |
| 問題在哪裡 | 同上的回應 | 原圖加 6 項指標的 `overlay`，選項和右側指標清單相同 |
| 拍照引導 | `/static/js/facepose.js`、`/static/vendor/mediapipe/`、`/models/face_landmarker.task` | 接 Flask 時載入 Flask 網站同一套 MediaPipe 臉部偵測，依實際角度提示並點亮 Face ID 式刻度（門檻同 `skinlens/static/js/capture.js`：正面 yaw ±10°、pitch ±12°，側臉至少 25°）；示範模式沒有模型，刻度依步驟點亮 |
| 保養建議 | 同上的回應 | 每個指標的 `advice`、`personal`、`doctor`，以及 `priorities`（優先改善與原因）直接顯示；紀錄詳細只有分數，依分數對應的等級顯示和 `skinlens/analysis/knowledge.py` 相同的建議文字 |
| 刪除 | `DELETE /api/history/<aid>` | 不變 |
| 聯絡表單 | `POST /api/contact` (JSON `{name, email, topic, message}`) | 存到 `contacts` 集合，回 `201 {ok, delivered: true}`；管理員用 `GET /api/admin/contacts` 讀 |
| 刪除我的所有資料 | `DELETE /api/auth/data` | 帳號頁按鈕 (確認後)：刪除全部紀錄、照片與頭像，帳號保留，回 `{deleted, user}` |
| 登入／註冊／登出 | `POST /api/auth/login`、`/register`、`/logout`，`GET /api/auth/me` | 回應的 `user` 經 `contract.user()` 驗證；右上角顯示頭像與名稱 |
| 基本資料 | `PUT /api/auth/profile` | 傳 `age`／`gender`／`skin_type` |
| 頭像、名稱、修改密碼 | `PUT /api/auth/profile` (`name`)、`PUT /api/auth/password`、`PUT`/`DELETE`/`GET /api/auth/avatar` | 後端回傳的 `user` 有 `avatar` 欄位（值可為 `null`）時才顯示這三項 (已實作，見下方) |

任何請求回 401（例如在別的裝置改了密碼，舊的登入就會失效）時，前端會清掉登入狀態、提示「登入已過期」，在帳號頁時自動轉到登入頁，登入後回到原本的頁面。若 `apiBase` 設成另一個網域，後端回傳的相對網址（頭像、`overlay`）會自動補上該網域，但 session cookie 需要 `SameSite=None; Secure` 才能跨站送出。

### 帳號 API (已實作：`skinlens/auth.py`，測試 `tests/test_account.py`)

前端的帳號頁使用這組端點；`public_user()` 一律回傳 `avatar` 欄位，所以兩邊都會開放名稱、密碼、頭像設定。

| 端點 | 請求 | 成功回應 | 錯誤 |
|---|---|---|---|
| `PUT /api/auth/profile` | JSON，新增可選欄位 `name`（1~30 字） | `{user}` | 400 名稱長度不符或不是字串。只帶 `name` 時不可清掉 `age`／`gender`／`skin_type` |
| `PUT /api/auth/password` | JSON `{current, new}`，`new` 至少 8 字元 | `{ok: true}` | 400 目前密碼錯誤／新密碼太短 |
| `PUT /api/auth/avatar` | multipart 欄位 `avatar`，8 MB 內 | `{user}` | 400 沒有檔案、413 太大、415 不是圖片 |
| `DELETE /api/auth/avatar` | — | `{user}`（`avatar: null`） | |
| `GET /api/auth/avatar` | 需登入，只回傳本人的頭像 | `image/jpeg` | 404 沒有頭像 |

- `user.avatar`：有頭像時是 `"/api/auth/avatar?v=<版本>"`，沒有時是 `null`。每次更換版本都要不同（例如毫秒時間戳），前端靠它避開快取
- 頭像處理：依 EXIF 轉正、裁成 256×256 正方形、存成 JPEG（不保留 EXIF 與 GPS）；限制像素數避免解壓縮炸彈
- `GET /api/auth/avatar` 的 `Cache-Control` 要是 `private`，不可被共用快取存起來
- 改密碼後，其他裝置的登入應失效（例如 session 記錄密碼版本）；改密碼的這台維持登入
- 錯誤一律回 `{error: "給使用者看的中文訊息"}`，前端直接顯示

頭像存在 `data/avatars/<會員 id>.jpg` (不進 git)；`PUT /api/auth/profile` 只改有傳的欄位，年齡、性別、膚質傳空字串或 `null` 代表清除。

`config.js` 的 `apiStyle` 設成 `"spec"` 時，改用 [`web-prototype/docs/API.md`](web-prototype/docs/API.md) 定義的端點（`http.js`），給之後想重新設計 API 時使用。

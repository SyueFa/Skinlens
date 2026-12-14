# SkinLens API 規格（前端 ↔ 後端）

> 目前的 Flask 網站不使用這份規格：原型透過 `src/js/api/flask.js` 直接接現有的 `/api/analyze`、`/api/history`（見 `design/README.md`）。這份規格保留給之後重新設計 API 時參考，設定 `apiStyle: "spec"` 即會改用 `http.js`。

前端只透過 `SL.api` 這組介面取資料，實作有兩份，對外行為完全一樣：

- `src/js/api/mock.js`：瀏覽器內的模擬後端，用 localStorage 存資料。`config.apiBase` 留空時使用。
- `src/js/api/http.js`：真正打後端的版本。`config.apiBase` 有值時使用。

後端只要實作下面 5 個端點，前端不用改任何畫面程式。所有回應進到畫面之前，都會先經過 `src/js/api/contract.js` 驗證；格式不符時，畫面會顯示「回應格式不正確：欄位名」。

`tools/dev-server.js` 是照這份規格寫的參考實作（資料存在記憶體），可以直接拿來對照。

---

## 共通規則

| 項目 | 規則 |
|---|---|
| Base URL | `config.apiBase`，例如 `https://api.skinlens.example/v1`，結尾不要加 `/` |
| 格式 | JSON，UTF-8。上傳照片用 `multipart/form-data` |
| 身分驗證 | 前端送出時帶 `credentials: "include"`，預設使用 Cookie Session。若採跨網域 Cookie，`POST`、`DELETE` 需搭配 CSRF Token 或自訂請求標頭驗證（前端 `http.js` 要一併加上）。若 API 和網頁不同網域，CORS 必須回 `Access-Control-Allow-Credentials: true`，而且 `Access-Control-Allow-Origin` 要寫明確的網域，不能用 `*` |
| 時間 | ISO 8601 字串，例如 `2026-11-29T21:30:00+08:00`。前端用使用者裝置的時區顯示 |
| 錯誤 | HTTP 狀態碼 ≥ 400，body 為 `{ "code": "機器可讀代碼", "message": "給使用者看的句子" }` |

**`message` 會直接顯示給使用者看**，所以必須是繁體中文、說明發生了什麼事以及怎麼解決，例如「照片太暗，請在光線充足的地方重拍」。沒有 `message` 時，前端會顯示「伺服器暫時無法回應（狀態碼）」。網路斷線時，前端會顯示「連不上伺服器，請確認網路後再試一次」。

---

## 1. 分析照片

`POST /analyses` · `multipart/form-data`

| 欄位 | 型別 | 說明 |
|---|---|---|
| `image` | File | 照片。前端接受 `image/*` 和 `.heic` / `.heif` |
| `source` | `"camera"` \| `"photo"` | 相機拍攝或相簿上傳 |
| `frame_eyesClosed`、`frame_left`、`frame_right` | File，選填 | 只在相機拍攝時出現：閉眼、轉向左、轉向右三個步驟的截圖 |

相機拍攝時，`image` 是第 1 步（正臉看鏡頭）的原始解析度照片，通常是 JPEG，依瀏覽器也可能是 PNG 或 WebP；另外 3 張以 `frame_*` 欄位一起送出。第 1 步沒拍到時 `image` 改用閉眼照，這時不再另外送 `frame_eyesClosed`。後端可以先只用 `image`，其餘欄位忽略即可。所有照片都是**未鏡像**的原始畫面，畫面左側即照片左側（`lighting.brighterSide` 以此為準）。

成功時回 `201`，body 為 [Analysis](#analysis)。

常見錯誤：

| 狀態 | code 範例 | message 範例 |
|---|---|---|
| 400 | `image_required` | 需要一張照片才能分析 |
| 413 | `image_too_large` | 照片超過 15 MB，請改用較小的照片 |
| 415 | `unsupported_format` | 這個檔案格式無法分析，請改用 JPG 或 PNG |
| 422 | `face_not_found` | 照片中找不到完整的臉，請正面重拍 |
| 503 | `unavailable` | 分析服務暫時忙碌，請稍後再試 |

> **隱私承諾**：照片保存規則照 `docs/規則.md` §3：預設什麼都不存，分析完就丟棄；會員按「存到我的紀錄」才保存這次的分數與照片原圖（不留 EXIF / GPS）。前端的拍照頁、常見問題都照這個寫。

前端至少會顯示分析動畫 `config.minAnalyzeMs`（預設 5.8 秒），API 回應比這個快也沒關係。

## 2. 列出紀錄

`GET /records` → `200`

```json
{ "records": [ Record, ... ] }
```

順序不限，前端會依 `takenAt` 由新到舊排序。趨勢圖只畫最近 6 筆。目前沒有分頁，若紀錄可能很多，請另外討論加上分頁的方式。

## 3. 儲存紀錄

`POST /records` · JSON

```json
{ "analysisId": "an_lx9f2k" }
```

成功時回 `201`，body 為 [Record](#record)。分析結果要在後端保留到使用者按「儲存」為止；找不到時回 `404`，`message` 例如「找不到這次的分析結果，請重新分析」。

## 4. 刪除紀錄

`DELETE /records/{id}` → `204`，沒有 body。

前端在呼叫之前，已經跳出對話框請使用者確認，並告知無法復原，所以後端可以直接刪除。

## 5. 聯絡表單

`POST /contact` · JSON

```json
{ "name": "可空白", "email": "a@b.co", "topic": "分析結果", "message": "內容" }
```

成功時回 `202`（body 可為空或任意 JSON）。前端已經檢查過 Email 格式和內容不得空白，後端仍應自行驗證，失敗時回 `422`。

`topic` 目前的選項：分析結果、拍照問題、帳號與隱私、其他。

---

## 資料格式

### 指標代碼

| key | 名稱 |
|---|---|
| `spots` | 斑點 |
| `wrinkles` | 皺紋 |
| `texture` | 紋理 |
| `pores` | 毛孔 |
| `brownSpots` | 棕色斑 |
| `redAreas` | 紅色區 |

6 項都必須提供，缺一項整筆資料就會被判定為格式錯誤。

### Analysis

```json
{
  "id": "an_lx9f2k",
  "takenAt": "2026-11-29T21:30:00+08:00",
  "source": "photo",
  "demo": false,
  "overall": 64,
  "indicators": {
    "spots":      { "score": 48, "level": 2 },
    "wrinkles":   { "score": 72, "level": 1 },
    "texture":    { "score": 78, "level": 1 },
    "pores":      { "score": 12, "level": 4 },
    "brownSpots": { "score": 91, "level": 0 },
    "redAreas":   { "score": 38, "level": 3 }
  },
  "lighting": { "uneven": true, "brighterSide": "left", "stops": 1.4 },
  "regions": {
    "spots":    [[36, 32], [58, 24], [70, 44]],
    "redAreas": [[28, 54], [74, 52]],
    "pores":    [[50, 54], [45, 60]]
  }
}
```

| 欄位 | 型別 | 說明 |
|---|---|---|
| `id` | string | 儲存紀錄時要用到 |
| `takenAt` | ISO 時間 | 拍攝或上傳的時間 |
| `source` | `camera` \| `photo` | 報告顯示為「前鏡頭」或「相簿照片」；裝置名稱（例如 iPhone）在紀錄的 `note` 裡 |
| `demo` | boolean | `true` 時，報告會標示「示範分數」。正式模型請給 `false` |
| `overall` | 0–100 | 整體分數，**越高越好** |
| `indicators.*.score` | 0–100 | 該指標的分數，**越高越好** (和整體分數同方向；後端算好，前端不換算) |
| `indicators.*.level` | 0–4 | 0 優良、1 輕微、2 中等、3 明顯、4 嚴重。顏色和文字由前端決定。level ≥ 3 會算進「有 N 項要注意」 |
| `lighting.uneven` | boolean | `true` 時，顯示「光線不太均勻」警告和重拍按鈕 |
| `lighting.brighterSide` | `left` \| `right` | 指的是**照片畫面**的左右，不是使用者臉的左右 |
| `lighting.stops` | number | 兩側亮度差幾級，前端直接顯示這個數字 |
| `indicators.*.count`、`countName` | number、string | 選填。病灶數與名稱，例如「斑點 16 個」。紋理沒有病灶數 |
| `indicators.*.absolute` | `{ name, value, unit }` | 選填。量測值（VISIA 的絕對分數），例如 `{ "name": "斑點面積", "value": 1.1, "unit": "%" }`，越低越好 |
| `advice.*` | `{ tips: string[], personal: [string, string][], doctor: string }` | 選填。該指標的保養建議：`tips` 依等級的建議、`personal` 是「你的情況 → 建議」、`doctor` 是就醫提醒。沒有時前端依等級顯示內建文字 |
| `priorities` | `{ key, why }[]` | 選填。優先改善的指標（最多 3 項），依 `docs/規則.md` §2 排序。`why` 目前後端回傳分數（例如「54 分」），和指標列重複，前端不顯示。沒有時前端選等級中等以上、分數最低的 3 項（「僅供參考」排後面） |
| `warnings` | `string[]` | 選填。拍攝品質提醒，顯示在報告的提醒框 |
| `overlays.*`、`photo` | 圖片網址 | 選填。各指標的標示圖與分析用原圖（`png`、`jpeg`、`webp` 的 data URI，以 `/` 開頭的同站路徑，或 https 網址；其他格式視為沒有圖），「問題在哪裡」使用；載入失敗時退回臉部示意圖 |
| `summary` | string | 選填。一句話總結 |
| `saved`、`canSave` | boolean | 選填。`saved`：分析時已存檔；`canSave`：這次分析可以存到紀錄（`false` 時報告頁提示再分析一次）。沒有時 `canSave` 視為 `true` |
| `regions.*` | `[x, y][]` | 問題位置（6 項指標各一組）。座標是臉部示意圖上的百分比（0–100，原點在左上），每種最多 12 點 |

模擬資料的 level 依「明顯程度」(= 100 − score) 每 20 分一級：`<20 / <40 / <60 / <80 / 其餘`（和 `docs/規則.md` 相同），`overall = 100 − 平均明顯程度 × 0.83`。這只是示範；Flask 後端的分數與等級由模型端算好 (`score` = 100 − 嚴重度，每 20 分一級)。

### Record

```json
{
  "id": "rec_mx2ye4",
  "takenAt": "2026-11-29T21:30:00+08:00",
  "source": "camera",
  "note": "iPhone · 自然光",
  "unevenLight": false,
  "overall": 64,
  "scores": { "spots": 48, "wrinkles": 72, "texture": 78, "pores": 12, "brownSpots": 91, "redAreas": 38 },
  "absolute": { "spots": { "name": "斑點面積", "value": 1.1, "unit": "%" }, "wrinkles": null, "texture": null, "pores": null, "brownSpots": null, "redAreas": null }
}
```

| 欄位 | 說明 |
|---|---|
| `note` | **由後端組合**，前端不會傳送：依 `source` 與光線檢測結果產生，例如「iPhone · 自然光」「相簿照片 · 光線不均」。顯示在紀錄列表的第二行。比較兩筆紀錄時，若兩筆的 `note` 不同，前端會提醒「光源不同，差異可能來自光線」 |
| `unevenLight` | 拍攝時光線是否不均，保留給之後的篩選功能使用 |
| `absolute` | 選填。各指標的量測值 `{ name, value, unit }`（沒有時為 `null`），顯示在紀錄詳細各指標的第二行 |

---

## 各模式的功能差異

`SL.api.capabilities` 告訴畫面哪些功能可以用（mock = 瀏覽器內模擬資料，flask = 接現有 Flask，http = 照本文件實作的新後端）：

| 能力 | mock | flask | http | 影響 |
|---|---|---|---|---|
| `sample` | ✓ | ✗ | ✗ | 直接打開報告頁、還沒做過分析時，mock 顯示範例報告；其他模式導回拍照頁 |
| `resetDemo` | ✓ | ✗ | ✗ | 「更多」選單的「重設範例資料」只在 mock 出現 |
| `demo` | ✓ | ✗ | ✗ | 聯絡表單送出後的提示文字不同；登入頁顯示「帳號只存在這台裝置」；存檔不需要登入 |
| `accounts` | ✓ | ✓ | ✗ | 有 `SL.api.auth` 時顯示右上角帳號按鈕與 `#login`、`#account`。mock 的帳號存在 localStorage（密碼以 SHA-256 雜湊），只供展示；flask 接 `/api/auth/*`；http 沒有帳號端點 |
| `contact` | ✓ | ✓ | ✓ | 聯絡表單；`false` 時隱藏表單，只顯示信箱 |
| `getRecord`（函式） | ✗ | ✓ | ✗ | 紀錄詳細先用列表資料顯示，有 `SL.api.getRecord` 時再讀單筆完整報告（`GET /api/history/<id>`），補上個人化建議、就醫提醒與優先改善。本文件沒有定義單筆端點，http 模式只顯示列表資料 |
| `autoSave` | ✗ | ✗ | ✗ | `true` 時分析就自動存檔、報告頁不顯示存檔按鈕。目前三種模式都要按「存到我的紀錄」 |

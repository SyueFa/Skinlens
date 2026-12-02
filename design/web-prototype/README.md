# SkinLens 前端（交接用）

手機與電腦通用的網頁版。沒有框架、沒有建置相依套件，`src/` 裡的檔案直接用瀏覽器就能打開。

## 快速開始

| 目的 | 指令 |
|---|---|
| 看畫面（資料用瀏覽器內的模擬後端） | 直接開 `src/index.html` |
| 走一遍真實的 HTTP 流程 | `node tools/dev-server.js`，再開 http://localhost:8080 |
| 模擬後端出錯 | `FAIL=analyses node tools/dev-server.js`（`records`、`contact` 也可以） |
| 產生部署檔 | `python3 build.py`，或 `python3 build.py https://api.example.com/v1` 直接寫入 API 位址（同時改用 `docs/API.md` 的端點，`apiStyle: "spec"`） |
| 接本機 Flask | `PROXY=http://localhost:5000 node tools/dev-server.js`；要測臉部角度引導時，用 `POSE_LIB`、`POSE_WASM`、`POSE_MODEL` 指定 MediaPipe 程式與模型的網址（伺服器要能提供這些檔案） |

`build.py` 會產生：

- `dist/site/`：拆檔版，放到任何靜態主機就能用。
- `dist/SkinLens.html`：單一檔案，方便寄送。
- `dist/artifact.html`：claude.ai 線上預覽用。

## 接後端只要三步

1. 照 [`docs/API.md`](docs/API.md) 實作 5 個端點。`tools/dev-server.js` 是可以直接對照的參考實作。
2. 把 `src/js/config.js` 的 `apiBase` 改成 API 位址並把 `apiStyle` 改成 `"spec"`，或在建置時傳入（`build.py` 會一起改）。
3. 用 `node tools/dev-server.js` 的流程對照測試；錯誤訊息請照 API.md 的規定寫成使用者看得懂的句子。

畫面程式完全不需要修改。

## 目錄與責任

```
src/
  index.html               頁面結構（9 個畫面、對話框、分頁列），沒有任何程式邏輯
  css/styles.css           所有樣式與設計 token（深淺色、高對比、減少動態效果）
  icons/                   favicon、主畫面圖示、manifest
  js/
    config.js              apiBase、apiStyle（flask 或 spec）、分析動畫最短時間、localStorage 前綴
    data/content.js        文案與靜態資料：指標名稱、拍攝步驟、指標百科、常見問題
    api/contract.js        資料格式驗證。所有 API 回應都先經過這裡，畫面只會拿到正確的資料
    api/mock.js            模擬後端（localStorage）。回傳格式和真實 API 相同
    api/http.js            真實後端（fetch）。介面和 mock 相同
    api/flask.js           接現有 Flask 的 /api/analyze、/api/history、/api/auth/*（預設）
    api/index.js           apiBase 空白 → mock；apiStyle "flask" → flask.js；"spec" → http.js
    ui/dom.js              共用工具：建立元素、提示訊息、分段控制、日期格式、計時器；以及共用狀態 SL.state
    ui/dialogs.js          比較面板、確認對話框、焦點限制
    ui/visuals.js          純視覺：流動背景、WebGL 玻璃大字、Chrome 折射。和資料無關，可以整個拿掉
    views/capture.js       拍照引導（Face ID 式刻度；接 Flask 時用 MediaPipe 偵測臉部角度）、相簿上傳
    views/analyzing.js     分析進度、呼叫 api.analyze、錯誤與重試
    views/report.js        報告渲染、問題位置、儲存紀錄
    views/history.js       紀錄列表、比較、趨勢圖、編輯刪除、載入與錯誤狀態
    views/knowledge.js     指標百科
    views/faq.js           問題與聯絡（同一頁）
    views/account.js       登入、註冊、帳號設定（頭像、名稱、基本資料、密碼）、右上角帳號按鈕
    app.js                 路由（#home、#capture、#login、#account…）、頂部導覽與分頁列的滑塊、選單、外觀設定、重設範例
docs/API.md                API 規格
tools/dev-server.js        前端開發工具：本機伺服器 + 模擬 API（資料存在記憶體，不部署）
build.py                   產生 dist/
```

**載入順序**寫在 `index.html` 最下方：config → data → api → ui → views → app。每個檔案都把自己的東西掛在全域的 `SL` 底下（例如 `SL.api`、`SL.views.report`）。用一般的 `<script>` 而不是 ES modules，是為了讓 `src/index.html` 直接雙擊就能開啟；若要改用 Vite 等建置工具，依這個順序轉成 `import` 即可。

## 資料流

```
畫面事件 → views/*.js → SL.api.xxx()（mock 或 http）
                         ↓ Promise
                    SL.contract 驗證、轉換（ISO 字串 → Date）
                         ↓
                    SL.state → 渲染
```

`SL.state` 的欄位：

| 欄位 | 內容 |
|---|---|
| `photo` | `{ file, url }`，相簿上傳的照片。回到首頁或拍照頁時，會呼叫 `revokeObjectURL` 釋放 |
| `analysis` | 最近一次的分析結果，報告頁用 |
| `savedId` | 已經儲存過的分析 id，避免重複儲存 |
| `records` | 紀錄列表快取。`null` 代表下次進入紀錄頁時要重新載入 |
| `pick` | 比較用的兩筆紀錄 id，依勾選順序排列，最多 2 筆 |
| `pendingK` | 從報告卡片跳到百科時，要打開的指標 |

**前後端分工**：分數、等級、整體分數、問題位置、光線判斷都由後端算；文字、顏色、日期格式、等級名稱由前端決定。

## 安全性

- 所有文字都用 `textContent` 或 `createElement` 放進畫面，沒有 `innerHTML` 字串拼接，後端回傳的文字不會被當成 HTML 執行。
- 唯一用 `innerHTML` 的地方是 `ui/visuals.js` 產生的 SVG 濾鏡，內容全是固定的數字，不含任何外部資料。

## 尚未完成（需要排進開發）

| 項目 | 現況 | 需要做的事 |
|---|---|---|
| 紀錄分頁 | 一次取回紀錄（後端回傳最新 200 筆） | 紀錄很多時加上分頁或時間範圍 |
| 照片前處理 | 原圖直接上傳 | 上傳前在前端縮圖並轉成 JPEG，可以減少流量，也能處理 HEIC |
| 多語系 | 文案集中在 `data/content.js` 和 `index.html` | 若要支援其他語言，先把 `index.html` 裡的文字也移到 content |

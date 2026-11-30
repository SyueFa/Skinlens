# 設計：新版介面原型與品牌素材

這個資料夾放的是 Skinlens 的新版介面設計，**和目前上線的 Flask 網站（`skinlens/`）是分開的**：這裡的檔案不會被 `app.py` 載入，合併進來不影響現有功能。

| 資料夾 | 內容 |
|---|---|
| [`web-prototype/`](web-prototype/) | 可操作的網頁原型（手機與電腦通用），7 個頁面、Liquid Glass 介面、深淺色、無障礙。沒有框架，`src/index.html` 直接用瀏覽器打開即可 |
| [`brand/`](brand/) | Logo、App 圖示（給 Icon Composer 的分層 SVG，預設／深色／單色）、網頁 favicon 與 PWA 圖示 |

## 快速看原型

```bash
open design/web-prototype/src/index.html          # 用瀏覽器內的模擬資料
node design/web-prototype/tools/dev-server.js     # 走一遍 HTTP 流程 → http://localhost:8080
```

細節見 [`web-prototype/README.md`](web-prototype/README.md)。

## 和現有後端的差異（接上前要處理）

原型目前依照自己的 API 規格（[`web-prototype/docs/API.md`](web-prototype/docs/API.md)）撰寫，和 `skinlens/routes/api.py` 現有的端點不同：

| 原型 | 現有 Flask | 差異 |
|---|---|---|
| `POST /analyses`（`image`、`frame_*`） | `POST /api/analyze`（`file`、`frames`、`sides`、`bursts`） | 欄位名稱、連拍與校色影格的送法 |
| `POST /records`（分析後另外按儲存） | 分析時直接存檔 | 原型多一個「儲存」步驟 |
| `GET /records`、`DELETE /records/{id}` | `GET /api/history`、`DELETE /api/history/<aid>` | 路徑與回應欄位 |
| 錯誤 `{ code, message }` | 錯誤 `{ error }` | 錯誤格式 |

建議在後續 PR 二選一：讓 `web-prototype/src/js/api/http.js` 改接現有 `/api/*`（改動最小），或讓後端補上原型的端點。

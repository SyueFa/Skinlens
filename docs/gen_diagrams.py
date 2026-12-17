"""從同一份定義產生 draw.io 檔 + README 用的 SVG，確保兩邊一致。
用法：python docs/gen_diagrams.py docs/architecture.drawio docs/images
改圖時改這支程式再重新產生，不要只改 .drawio (下次產生會被蓋掉)。"""
import html
import sys
from pathlib import Path
from xml.sax.saxutils import escape

# 圖層 → (底色, 框線)
PAL = {
    "client": ("#e8f0fb", "#3b6fb6"), "server": ("#e6f4ec", "#2f8a57"),
    "engine": ("#fdf1e3", "#c07a1e"), "ai": ("#f1ebfa", "#7a4fb5"),
    "data": ("#e3f3f3", "#1f8a8a"), "ext": ("#f2f2f5", "#6b6f80"),
    "neutral": ("#ffffff", "#5b6770"), "yes": ("#e6f4ec", "#2f8a57"), "no": ("#fbe9e7", "#b5452f"),
}
FONT = "Noto Sans TC, PingFang TC, Microsoft JhengHei, Noto Sans CJK TC, sans-serif"
SVG_FONT = "'Noto Sans TC','PingFang TC','Microsoft JhengHei','Noto Sans CJK TC','WenQuanYi Zen Hei',sans-serif"
MUTED = "#5b6770"


def lines(s):
    return s.split("\n") if s else []


class Diagram:
    def __init__(self, name, w, h, pad_left=0):
        self.name, self.w, self.h, self.pad = name, w, h, pad_left
        self.nodes, self.edges = [], []

    def band(self, id, x, y, w, h, title, sub, layer):
        self.nodes.append(dict(id=id, x=x, y=y, w=w, h=h, title=title, sub=sub, layer=layer, kind="band"))

    def box(self, id, x, y, w, h, title, sub="", layer="neutral", kind="box"):
        self.nodes.append(dict(id=id, x=x, y=y, w=w, h=h, title=title, sub=sub, layer=layer, kind=kind))

    def edge(self, a, b, label="", dashed=False, pts=None, sa=None, ta=None):
        """sa / ta：出口、入口在框上的位置 (0~1, 0~1)；pts：轉折點。"""
        self.edges.append(dict(a=a, b=b, label=label, dashed=dashed, pts=pts, sa=sa, ta=ta))

    def n(self, id):
        return next(n for n in self.nodes if n["id"] == id)

    # ---------- draw.io ----------
    def drawio(self, page_id):
        cells = ['<mxCell id="0"/>', '<mxCell id="1" parent="0"/>']
        for n in self.nodes:
            fill, stroke = PAL[n["layer"]]
            dash = "dashed=1;" if n["layer"] == "ext" and n["kind"] == "band" else ""
            title = "<br>".join(escape(t) for t in lines(n["title"]))
            sub = "<br>".join(escape(t) for t in lines(n["sub"]))
            base = f"whiteSpace=wrap;html=1;fontFamily={FONT};"
            if n["kind"] == "band":
                val = f'<b style="font-size:15px">{title}</b><br><span style="font-size:11px;color:{MUTED}">{sub}</span>'
                style = (f"rounded=1;arcSize=2;fillColor={fill};strokeColor={stroke};{dash}"
                         f"verticalAlign=top;align=left;spacingLeft=12;spacingTop=6;{base}")
            else:
                val = f"<b>{title}</b>" + (f'<br><span style="font-size:11px;color:{MUTED}">{sub}</span>' if sub else "")
                if n["kind"] == "diamond":
                    style = f"rhombus;fillColor={fill};strokeColor={stroke};{base}"
                elif n["kind"] == "db":
                    style = f"shape=cylinder3;boundedLbl=1;size=8;fillColor=#ffffff;strokeColor={stroke};{base}"
                elif n["kind"] == "terminal":
                    style = f"rounded=1;arcSize=50;fillColor={fill};strokeColor={stroke};{base}"
                else:
                    f2 = fill if n["layer"] in ("yes", "no") else "#ffffff"
                    style = f"rounded=1;arcSize=12;fillColor={f2};strokeColor={stroke};{base}"
            cells.append(f'<mxCell id="{page_id}{n["id"]}" value="{html.escape(val)}" style="{style}" vertex="1" parent="1">'
                         f'<mxGeometry x="{n["x"]}" y="{n["y"]}" width="{n["w"]}" height="{n["h"]}" as="geometry"/></mxCell>')
        for i, e in enumerate(self.edges):
            st = (f"edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;endArrow=block;endFill=1;strokeColor={MUTED};"
                  f"fontFamily={FONT};fontSize=11;labelBackgroundColor=#ffffff;")
            if e["dashed"]:
                st += "dashed=1;"
            for key, anchor in (("exit", e["sa"]), ("entry", e["ta"])):
                if anchor:
                    st += f"{key}X={anchor[0]};{key}Y={anchor[1]};{key}Dx=0;{key}Dy=0;"
            pts = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in (e["pts"] or []))
            arr = f'<Array as="points">{pts}</Array>' if pts else ""
            cells.append(f'<mxCell id="{page_id}-edge-{i}" value="{html.escape(e["label"])}" style="{st}" edge="1" parent="1" '
                         f'source="{page_id}{e["a"]}" target="{page_id}{e["b"]}">'
                         f'<mxGeometry relative="1" as="geometry">{arr}</mxGeometry></mxCell>')
        return (f'<diagram id="{page_id}" name="{escape(self.name)}"><mxGraphModel dx="1200" dy="800" grid="1" gridSize="10" '
                f'guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="{self.w}" '
                f'pageHeight="{self.h}" math="0" shadow="0"><root>{"".join(cells)}</root></mxGraphModel></diagram>')

    # ---------- SVG (自帶樣式，可直接放進 README) ----------
    def _anchor(self, n, a):
        return (n["x"] + n["w"] * a[0], n["y"] + n["h"] * a[1])

    def _path(self, e):
        a, b = self.n(e["a"]), self.n(e["b"])
        p0 = self._anchor(a, e["sa"] or (0.5, 1))
        p1 = self._anchor(b, e["ta"] or (0.5, 0))
        mids = list(e["pts"] or [])
        if not mids and p0[0] != p1[0] and p0[1] != p1[1]:
            my = (p0[1] + p1[1]) / 2
            mids = [(p0[0], my), (p1[0], my)]
        return [p0] + mids + [p1]

    def svg(self):
        W = self.w + self.pad
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{-self.pad} 0 {W} {self.h}" width="{W}" height="{self.h}" '
             f'role="img" aria-label="{escape(self.name)}" font-family="{escape(SVG_FONT)}">',
             f'<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
             f'<path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/></marker></defs>',
             f'<rect x="{-self.pad}" width="{W}" height="{self.h}" fill="#ffffff"/>']
        for n in self.nodes:
            fill, stroke = PAL[n["layer"]]
            x, y, w, h = n["x"], n["y"], n["w"], n["h"]
            cx = x + w / 2
            if n["kind"] == "band":
                dash = ' stroke-dasharray="6 4"' if n["layer"] == "ext" else ""
                o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="8" fill="{fill}" stroke="{stroke}"{dash}/>')
                o.append(f'<text x="{x + 14}" y="{y + 25}" font-size="15" font-weight="700" fill="{stroke}">{escape(n["title"])}</text>')
                o.append(f'<text x="{x + 14}" y="{y + 43}" font-size="11" fill="{MUTED}">{escape(n["sub"])}</text>')
                continue
            if n["kind"] == "diamond":
                o.append(f'<polygon points="{cx},{y} {x + w},{y + h / 2} {cx},{y + h} {x},{y + h / 2}" fill="{fill}" stroke="{stroke}" stroke-width="1.3"/>')
            elif n["kind"] == "db":
                ry = 7
                o.append(f'<path d="M{x},{y + ry} a{w / 2},{ry} 0 0 0 {w},0 v{h - 2 * ry} a{w / 2},{ry} 0 0 1 {-w},0 z" fill="#ffffff" stroke="{stroke}" stroke-width="1.3"/>')
                o.append(f'<ellipse cx="{cx}" cy="{y + ry}" rx="{w / 2}" ry="{ry}" fill="#ffffff" stroke="{stroke}" stroke-width="1.3"/>')
            else:
                rx = h / 2 if n["kind"] == "terminal" else 8
                f2 = fill if n["kind"] == "terminal" or n["layer"] in ("yes", "no") else "#ffffff"
                o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{f2}" stroke="{stroke}" stroke-width="1.3"/>')
            rows = [(t, 13, "700", "#1f2933") for t in lines(n["title"])] + [(t, 11, "400", MUTED) for t in lines(n["sub"])]
            total = sum(r[1] + 4 for r in rows) - 4
            ty = y + h / 2 - total / 2 + (5 if n["kind"] == "db" else 0)
            for t, size, weight, color in rows:
                ty += size
                o.append(f'<text x="{cx}" y="{ty - 1}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="middle">{escape(t)}</text>')
                ty += 4
        for e in self.edges:
            pts = self._path(e)
            d = "M" + " L".join(f"{px},{py}" for px, py in pts)
            dash = ' stroke-dasharray="5 4"' if e["dashed"] else ""
            o.append(f'<path d="{d}" fill="none" stroke="{MUTED}" stroke-width="1.3"{dash} marker-end="url(#arr)"/>')
        for e in self.edges:            # 標籤最後畫，才不會被線蓋住
            if not e["label"]:
                continue
            pts = self._path(e)
            segs = list(zip(pts, pts[1:]))
            (ax, ay), (bx, by) = max(segs, key=lambda s: abs(s[0][0] - s[1][0]) + abs(s[0][1] - s[1][1]))
            mx, my = (ax + bx) / 2, (ay + by) / 2
            tw = text_width(e["label"], 11) + 12
            o.append(f'<rect x="{mx - tw / 2}" y="{my - 10}" width="{tw}" height="20" rx="4" fill="#ffffff"/>')
            o.append(f'<text x="{mx}" y="{my + 4}" font-size="11" fill="#33404a" text-anchor="middle">{escape(e["label"])}</text>')
        o.append("</svg>")
        return "\n".join(o)

    def check(self):
        """文字比框寬就列出來 (產生時順便檢查)。"""
        ids = {n["id"] for n in self.nodes}
        if len(ids) != len(self.nodes):
            raise ValueError(f"{self.name}：節點 ID 重複")
        if any(e["a"] not in ids or e["b"] not in ids for e in self.edges):
            raise ValueError(f"{self.name}：連線指向不存在的節點")
        bad = []
        for n in self.nodes:
            if n["kind"] == "band":
                continue
            room = n["w"] * (0.62 if n["kind"] == "diamond" else 0.92)
            for t, size in [(t, 13) for t in lines(n["title"])] + [(t, 11) for t in lines(n["sub"])]:
                if text_width(t, size) > room:
                    bad.append(f'{self.name} / {n["id"]}: {t}')
        return bad


def text_width(s, size):
    return sum(size if ord(c) > 0x2E80 else size * 0.56 for c in s)


# ======================================================== 圖 1：系統架構
A = Diagram("系統架構圖", 1500, 920, pad_left=50)

A.band("bA", 20, 20, 1160, 190, "使用者端（瀏覽器）",
       "HTML · CSS · JavaScript，沒有框架、沒有建置步驟（design/web-prototype/src，由 Flask 直接提供）", "client")
for i, (t, s) in enumerate([("拍照引導", "瀏覽器內 MediaPipe\n語音 · 嗶聲 · 震動"), ("分析報告", "6 項指標 · 問題位置\n保養建議 · 拍攝提醒"),
                            ("我的紀錄", "分數趨勢 · 兩次比較\n刪除"), ("指標百科 / 問題與聯絡", "指標說明 · 常見問題\n聯絡表單"),
                            ("帳號", "登入註冊 · 頭像\n修改密碼 · 刪除資料"), ("AI 小幫手", "右下角玻璃球\n聊天視窗")]):
    A.box(f"p{i}", 40 + i * 189, 72, 175, 66, t, s, "client")
A.box("api", 40, 150, 1120, 40, "js/api/flask.js：呼叫後端 API", "fetch · JSON；照片用 multipart 上傳", "client")

A.band("bB", 20, 260, 1160, 140, "Flask 後端（Python 3.12 · Flask 3）",
       "Blueprint 路由 · session 登入 · 同一 IP 次數限制 · 安全標頭（CSP）", "server")
for i, (t, s) in enumerate([("前端檔案", "GET / · css · js"), ("分析 API", "POST /api/analyze"),
                            ("紀錄 API", "/api/history"), ("帳號 API", "/api/auth/*"),
                            ("聯絡 / 百科 API", "/api/contact\n/api/knowledge"), ("AI 小幫手 API", "/api/agent/*"),
                            ("後台 API", "/api/admin/*\n（管理員）")]):
    A.box(f"s{i}", 40 + i * 162, 316, 148, 64, t, s, "server")

A.band("bC", 20, 450, 620, 240, "影像分析引擎（services/analyzer.py · analysis/）",
       "OpenCV · MediaPipe · scikit-image · ONNX Runtime（CPU）", "engine")
A.box("c0", 40, 506, 180, 64, "前處理", "MediaPipe 478 點\n對齊 600px · 10 分區", "engine")
A.box("c1", 240, 506, 180, 64, "校色 + 光照平整", "眼白估光源\n品質檢查", "engine")
A.box("c2", 440, 506, 180, 64, "6 項指標計算", "色素分離 · 皺紋、痘痘用 ONNX\n缺模型則用傳統演算法", "engine")
A.box("c3", 440, 606, 180, 64, "連拍合併 + 側臉", "每張各算、取中位數\n魚尾紋 · 外側臉頰", "engine")
A.box("c4", 240, 606, 180, 64, "族群常模", "和同年齡、同性別比", "engine")
A.box("c5", 40, 606, 180, 64, "報告 + 建議", "優先改善 · 保養建議\n可信度標示", "engine")
A.edge("c0", "c1", sa=(1, 0.5), ta=(0, 0.5))
A.edge("c1", "c2", sa=(1, 0.5), ta=(0, 0.5))
A.edge("c2", "c3")
A.edge("c3", "c4", sa=(0, 0.5), ta=(1, 0.5))
A.edge("c4", "c5", sa=(0, 0.5), ta=(1, 0.5))

A.band("bD", 660, 450, 520, 240, "AI 小幫手（skinlens/agent/）",
       "聊天 · 自動總結 · 成分檢查 · 看診摘要；對話不存", "ai")
A.box("g0", 680, 506, 146, 64, "急症檢查", "提到急症就直接\n提醒就醫", "ai")
A.box("g1", 847, 506, 146, 64, "整理資料", "分數、變化、建議\n由程式先算好", "ai")
A.box("g2", 1014, 506, 146, 64, "呼叫本機模型", "Ollama /api/chat\n只送文字", "ai")
A.box("g3", 1014, 606, 146, 64, "回答檢查", "講反或編數字\n就重問一次", "ai")
A.box("g4", 847, 606, 146, 64, "回答 + 根據", "附上資料出處\n相關連結", "ai")
A.edge("g0", "g1", sa=(1, 0.5), ta=(0, 0.5))
A.edge("g1", "g2", sa=(1, 0.5), ta=(0, 0.5))
A.edge("g2", "g3")
A.edge("g3", "g4", sa=(0, 0.5), ta=(1, 0.5))

A.band("bE", 20, 740, 1160, 150, "資料層", "MongoDB（pymongo）· 本機或 MongoDB Atlas；會員與網站自願提供的照片存於 GridFS", "data")
for i, (t, s) in enumerate([("users", "會員"), ("analyses", "分析紀錄"), ("contacts", "聯絡訊息"), ("images", "訓練照片 · 特徵"),
                            ("annotations", "人工標註"), ("subjects", "匿名受測者"), ("model_versions", "訓練紀錄"),
                            ("GridFS", "會員照 · 頭像\n自願提供的訓練照")]):
    A.box(f"d{i}", 40 + i * 122, 796, 118, 72, t, s, "data", kind="db")
A.box("mdl", 1026, 796, 134, 72, "models/ · data/", "校準檔 · 族群常模\nAI 模型 · 資料集照片", "data")

A.edge("api", "bB", "fetch · JSON", sa=(0.5, 1), ta=(0.5, 0))
A.edge("s1", "bC", "呼叫分析", ta=(0.413, 0))
A.edge("s5", "bD", "整理問題", ta=(0.5077, 0))
A.edge("bB", "bE", "pymongo 讀寫", sa=(0, 0.5), ta=(0, 0.5), pts=[(8, 330), (8, 815)])
A.edge("bC", "bE", "讀校準檔、AI 模型", ta=(0.2672, 0))

A.band("bX", 1210, 20, 270, 870, "外部與離線", "資料集 · 腳本 · 模型 · 部署", "ext")
A.box("x0", 1230, 76, 230, 64, "公開資料集", "FFHQ · FFHQ-Wrinkle\nACNE04 · Kaggle", "ext")
A.box("x1", 1230, 190, 230, 64, "離線腳本 scripts/", "匯入 · 訓練 · 評估\n重算校準與族群常模", "ext")
A.box("x2", 1230, 316, 230, 64, "GitHub Release", "AI 模型檔\n（download_models.py 下載）", "ext")
A.box("x3", 1230, 506, 230, 64, "Ollama（本機）", "預設 qwen3.5:4b\n文字送至設定的 Ollama，不送原圖", "ext")
A.box("x4", 1230, 796, 230, 72, "部署（規劃中）", "Render + MongoDB Atlas\n展示以本機執行為主", "ext")
A.edge("x0", "x1")
A.edge("x1", "mdl", dashed=True, sa=(0, 0.5), ta=(1, 0.3), pts=[(1192, 222), (1192, 818)])
A.edge("x2", "mdl", dashed=True, sa=(0, 0.75), ta=(1, 0.7), pts=[(1200, 364), (1200, 846)])
A.edge("g2", "x3", "HTTP", sa=(1, 0.5), ta=(0, 0.5))

# ======================================================== 圖 2：拍照分析流程
F = Diagram("拍照分析流程", 1220, 1740)
F.band("la", 20, 20, 400, 1700, "瀏覽器（前端）", "design/web-prototype/src", "client")
F.band("lb", 440, 20, 500, 1700, "Flask 後端 + 影像分析引擎", "routes/api.py · services/analyzer.py · analysis/", "server")
F.band("lc", 960, 20, 240, 1700, "MongoDB", "analyses · images · GridFS", "data")

F.box("t0", 130, 84, 180, 44, "開始分析", "", "client", kind="terminal")
F.box("q0", 120, 154, 200, 80, "拍照還是上傳？", "", "neutral", kind="diamond")
F.edge("t0", "q0")
cam = [("c1", "對正", "瀏覽器內 MediaPipe\n無模型或等待逾時則依時間拍"),
       ("c2", "睜眼看鏡頭", "曝光穩定後每 0.6 秒取樣\n供後端眼白校色"),
       ("c3", "閉眼連拍 3 張正臉", "嗶聲 + 語音提示\n間隔 0.4 秒"),
       ("c4", "拍左右側臉", "25° 為姿勢門檻，逾時仍拍\n有拍則補充，預設不計分")]
for i, (id, t, s) in enumerate(cam):
    F.box(id, 36, 270 + i * 80, 220, 60, t, s, "client")
for a, b in zip(["c1", "c2", "c3"], ["c2", "c3", "c4"]):
    F.edge(a, b)
F.edge("q0", "c1", "拍照", pts=[(220, 252), (146, 252)])
F.box("u1", 280, 270, 124, 60, "上傳照片", "任何一張\n正面臉部照片", "client")
F.edge("q0", "u1", "上傳", sa=(1, 0.5), pts=[(342, 194)])
F.box("s1", 40, 604, 360, 64, "送出分析", "照片 · 睜眼影格 · 連拍 · 側臉\n年齡、性別、是否同意提供照片", "client")
F.edge("c4", "s1", ta=(0.2944, 0))
F.edge("u1", "s1", ta=(0.8389, 0))

F.box("b0", 490, 604, 400, 64, "POST /api/analyze", "同一 IP 10 分鐘最多 30 次", "server")
F.edge("s1", "b0", sa=(1, 0.5), ta=(0, 0.5))
F.box("b1", 490, 694, 400, 56, "前處理", "EXIF 轉正 · MediaPipe 478 點 · 依雙眼轉正、縮到寬 600px")
F.edge("b0", "b1")
F.box("q1", 590, 776, 200, 76, "偵測到臉？", "", "neutral", kind="diamond")
F.edge("b1", "q1")
F.box("e1", 806, 786, 124, 56, "回傳錯誤", "網頁提示重拍", "no")
F.edge("q1", "e1", "否", sa=(1, 0.5), ta=(0, 0.5))
F.box("b2", 490, 878, 400, 56, "校色 + 光照平整", "眼白估光源（有睜眼影格就用影格）· 除掉大範圍明暗")
F.edge("q1", "b2", "是")
F.box("b3", 490, 958, 400, 56, "皮膚遮罩 · 10 分區 · 品質檢查", "模糊、光線不均、反光、臉沒正對 → 加上重拍提醒")
F.box("b4", 490, 1038, 400, 56, "6 項指標計算", "斑點 · 皺紋 · 紋理 · 毛孔 · 棕色斑 · 紅色區")
F.box("b5", 490, 1118, 400, 56, "連拍合併 + 側臉補充", "每張各算、取中位數，太模糊的不計分 · 魚尾紋、外側臉頰")
F.box("b6", 490, 1198, 400, 56, "族群常模 + 報告與建議", "和同年齡、同性別比 · 優先改善 3 項 · 保養建議")
for a, b in zip(["b2", "b3", "b4", "b5"], ["b3", "b4", "b5", "b6"]):
    F.edge(a, b)
F.box("q2", 570, 1280, 240, 80, "勾選同意提供照片？", "", "neutral", kind="diamond")
F.edge("b6", "q2")
F.box("db1", 978, 1280, 204, 80, "匿名 analyses + images", "訓練原圖／處理圖 → GridFS\n本機測試可改存資料夾", "data", kind="db")
F.edge("q2", "db1", "是", sa=(1, 0.5), ta=(0, 0.5))
F.box("b7", 490, 1388, 400, 60, "回傳報告", "不自動存入會員紀錄；會員另附簽章（1 小時內可儲存）", "server")
F.edge("q2", "b7", "否")
F.edge("db1", "b7", sa=(0.5, 1), ta=(1, 0.5), pts=[(1080, 1418)])

F.box("r1", 40, 1388, 360, 60, "顯示報告", "分數 · 問題位置 · 建議 · 拍攝品質提醒", "client")
F.edge("b7", "r1", sa=(0, 0.5), ta=(1, 0.5))
F.box("r2", 232, 1474, 168, 56, "AI 小幫手自動總結", "POST /api/agent/summary", "client")
F.edge("r1", "r2", sa=(0.767, 1), ta=(0.5, 0))
F.box("q3", 38, 1556, 240, 84, "會員按\n「存到我的紀錄」？", "", "neutral", kind="diamond")
F.edge("r1", "q3", sa=(0.328, 1), ta=(0.5, 0))
F.box("v1", 490, 1566, 400, 64, "POST /api/history", "驗證簽章 · 同一會員 · 照片雜湊相同才寫入", "server")
F.edge("q3", "v1", "是", sa=(1, 0.5), ta=(0, 0.5))
F.box("db2", 990, 1566, 180, 64, "analyses + GridFS", "分析結果 · 原圖 · 縮圖", "data", kind="db")
F.edge("v1", "db2", sa=(1, 0.5), ta=(0, 0.5))
F.box("t1", 40, 1664, 160, 40, "結束（不存紀錄）", "", "client", kind="terminal")
F.edge("q3", "t1", "否", pts=[(158, 1652), (120, 1652)])
F.box("t2", 230, 1664, 180, 40, "加入我的紀錄", "", "client", kind="terminal")
F.edge("v1", "t2", "成功", ta=(1, 0.5), pts=[(690, 1684)])

# ======================================================== 圖 3：AI 小幫手流程
G = Diagram("AI 小幫手流程", 1180, 1060)
G.band("la", 20, 20, 360, 1020, "瀏覽器（前端）", "js/ui/agent.js", "client")
G.band("lb", 400, 20, 500, 1020, "Flask 後端（AI 小幫手）", "routes/agent.py · agent/context.py · agent/chat.py", "ai")
G.band("lc", 920, 20, 240, 1020, "推論與資料", "Ollama 預設本機 · MongoDB／Atlas", "ext")

G.box("t0", 110, 84, 180, 44, "使用者提問", "", "client", kind="terminal")
G.box("a0", 40, 154, 320, 64, "送出問題", "問題 · 目前在哪一頁 · 這次報告\n最近 6 則對話", "client")
G.edge("t0", "a0")
G.box("a1", 450, 154, 400, 64, "POST /api/agent/chat", "/api/agent/* 共用：每 IP 10 分鐘 60 次；問題上限 500 字", "ai")
G.edge("a0", "a1", sa=(1, 0.5), ta=(0, 0.5))
G.box("q1", 550, 244, 200, 76, "提到急症？", "", "neutral", kind="diamond")
G.edge("a1", "q1")
G.box("w1", 770, 254, 116, 56, "直接提醒就醫", "不問模型", "no")
G.edge("q1", "w1", "是", sa=(1, 0.5), ta=(0, 0.5))
G.box("a2", 450, 346, 400, 64, "找報告與紀錄", "會員：讀自己的標準光歷史紀錄\n未帶報告時可用最近一筆")
G.edge("q1", "a2", "否")
G.box("db", 960, 346, 180, 64, "analyses", "會員的分析紀錄", "data", kind="db")
G.edge("a2", "db", "讀取", sa=(1, 0.5), ta=(0, 0.5))
G.box("a3", 450, 436, 400, 64, "整理要給模型看的資料", "數字、等級、變化、建議都由程式先算好\n配對網站操作說明（help.md）與文獻出處")
G.edge("a2", "a3")
G.box("a4", 450, 526, 400, 56, "呼叫模型", "以文字送出問題與上下文，不送原圖")
G.edge("a3", "a4")
G.box("ol", 960, 522, 180, 64, "Ollama", "預設 qwen3.5:4b", "ext")
G.edge("a4", "ol", "HTTP", sa=(1, 0.5), ta=(0, 0.5))
G.box("q2", 560, 608, 180, 76, "模型有回應？", "", "neutral", kind="diamond")
G.edge("a4", "q2")
G.box("e1", 756, 618, 130, 56, "聊天回 503", "提示尚未啟動\n或請稍後再試", "no")
G.edge("q2", "e1", "否", sa=(1, 0.5), ta=(0, 0.5))
G.box("q3", 530, 710, 240, 84, "分數講反或有\n資料裡沒有的數字？", "", "neutral", kind="diamond")
G.edge("q2", "q3", "是")
G.box("rq", 756, 822, 130, 72, "重問一次", "還是錯：改用固定\n說明或刪掉那幾句", "no")
G.edge("q3", "rq", "是", sa=(1, 0.5), ta=(0.5, 0), pts=[(821, 752)])
G.box("a5", 450, 822, 290, 72, "回傳回答", "回答 · 資料出處 · 相關連結\n需要時附聯絡表單草稿", "ai")
G.edge("q3", "a5", "否", ta=(0.6897, 0))
G.edge("rq", "a5", sa=(0, 0.5), ta=(1, 0.5))
G.box("r1", 40, 822, 320, 72, "顯示回答", "附上根據（哪次分析、哪份文獻）\n對話不存", "client")
G.edge("a5", "r1", sa=(0, 0.5), ta=(1, 0.5))
G.box("note", 40, 925, 846, 96, "其他端點的模型用途與備援",
       "/summary 自動總結：模型不可用時改用固定句型；/ingredients 成分檢查：規則判斷，模型只潤飾說明。\n"
       "/doctor 看診摘要：程式組裝報告與變化，模型只整理自述；不可用時保留原文。", "ai")

PAGES = [(A, "arch"), (F, "flow"), (G, "agent")]

if __name__ == "__main__":
    drawio_out, svg_dir = Path(sys.argv[1]), Path(sys.argv[2])
    for d, _ in PAGES:
        for msg in d.check():
            print("文字可能超出框：", msg)
    drawio_out.parent.mkdir(parents=True, exist_ok=True)
    svg_dir.mkdir(parents=True, exist_ok=True)
    drawio_out.write_text('<mxfile host="app.diagrams.net">' + "".join(d.drawio(pid) for d, pid in PAGES) + "</mxfile>",
                          encoding="utf-8")
    for d, pid in PAGES:
        (svg_dir / f"architecture-{pid}.svg").write_text(d.svg(), encoding="utf-8")
    print("ok", drawio_out)

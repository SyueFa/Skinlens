"""使用者 API：膚況分析、歷史紀錄、指標知識庫。"""
import json
import os
import re
from flask import Blueprint, request, jsonify, g, send_file, abort
from ..auth import login_required
from ..db import analyses, contacts, LIGHTINGS, now, oid
from ..analysis.knowledge import INDICATORS as KB, LEVELS, GENERAL_TIPS, DISCLAIMER
from ..services import analyzer
from ..web import RateLimit, client_ip, json_body, text, wait_text

bp = Blueprint("api", __name__, url_prefix="/api")
MAX_FRAMES = 12      # 拍照流程最多接收幾張睜眼影格
MAX_BURSTS = 4       # 正臉連拍除了第一張 (file) 以外最多幾張
ANALYZE_LIMIT = RateLimit(30, 10 * 60)    # 同一個 IP 10 分鐘最多分析 30 次 (分析很吃電腦，避免被灌爆)


def _int_or_none(v, lo, hi):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return None
    return v if lo <= v <= hi else None


def _capture_info(s):
    """拍照流程送來的拍攝方式 (photo = 真正拍照 / video = 影片畫面) 與解析度。只留已知欄位、限制大小。"""
    if not s or len(s) > 2000:
        return None
    try:
        d = json.loads(s)
    except ValueError:
        return None
    def one(x):
        if not isinstance(x, dict):
            return None
        out = {"w": int(x.get("w") or 0), "h": int(x.get("h") or 0)}
        if x.get("method"):
            out["method"] = str(x["method"])[:10]
        return out
    try:
        return {"still": one(d.get("still")), "video": one(d.get("video")),
                "sides": [one(x) for x in (d.get("sides") or [])[:2]],
                "bursts": [one(x) for x in (d.get("bursts") or [])[:MAX_BURSTS]]}
    except (TypeError, ValueError, AttributeError):
        return None


@bp.post("/analyze")
def analyze():
    wait = ANALYZE_LIMIT.wait(client_ip())
    if wait:
        return jsonify(error=f"分析太多次了，請 {max(1, round(wait / 60))} 分鐘後再試"), 429
    ANALYZE_LIMIT.hit(client_ip())
    f = request.files.get("file")
    if not f:
        return jsonify(error="請選擇一張照片"), 400
    data = f.read()
    if not data:
        return jsonify(error="照片是空的，請重新選擇"), 400
    form = request.form
    prof = (g.user or {}).get("profile", {})
    lighting = form.get("lighting") if form.get("lighting") in LIGHTINGS else "standard"
    age = _int_or_none(form.get("age"), 10, 99) or prof.get("age")
    gender = form.get("gender") if form.get("gender") in ("F", "M", "other") else prof.get("gender")
    skin_type = form.get("skin_type") or prof.get("skin_type")
    consent = form.get("consent") in ("true", "1", "on")
    # 網頁拍照流程：file = 閉眼照片，frames = 拍照前睜眼看鏡頭時擷取的影格 (用眼白校色)
    frames = [b for b in (fr.read() for fr in request.files.getlist("frames")[:MAX_FRAMES]) if b]
    device = (form.get("device") or "").strip()[:60] or None   # 網頁相機沒有 EXIF，由前端從瀏覽器資訊推測
    sides = [b for b in (s.read() for s in request.files.getlist("sides")[:2]) if b]   # 左、右轉的側臉照片
    capture = _capture_info(form.get("capture"))
    # 正臉連拍：file 是第一張，bursts 是接著拍的其他張 (每張各自分析、取中位數)
    bursts = [b for b in (x.read() for x in request.files.getlist("bursts")[:MAX_BURSTS]) if b]
    source = form.get("source") if form.get("source") in ("camera", "photo") else None   # 相機拍的 / 相簿上傳
    try:
        report = analyzer.analyze(data, lighting, age, gender, skin_type, consent, user=g.user,
                                  frames=frames, device=device, sides=sides, capture=capture, bursts=bursts,
                                  source=source)
    except ValueError as e:          # 讀不到圖、找不到臉等
        return jsonify(error=str(e)), 422
    return jsonify(report)


# ------------------------------------------------------------ 歷史紀錄 (只能看自己的)
def _own(aid):
    a = analyses.find_one({"_id": oid(aid), "user_id": g.user["_id"]}) if oid(aid) else None
    if not a:
        abort(404)
    return a


@bp.get("/history")
@login_required
def history():
    rows = analyses.find({"user_id": g.user["_id"]}, {"report": 0}).sort("created_at", -1).limit(200)
    return jsonify([{
        "id": str(a["_id"]), "created_at": a["created_at"].isoformat(), "lighting": a["lighting"],
        "overall_score": a["overall_score"], "summary": a["summary"], "device": a.get("device"),
        "source": a.get("source"), "uneven_light": bool(a.get("light_uneven")),
        "side_scored": bool(a.get("side_scored")),
        "scores": {k: round(100 - v["severity"], 1) for k, v in a["results"].items()},
        "absolute": {k: _absolute(k, v) for k, v in a["results"].items()},
    } for a in rows])


def _absolute(k, v):
    """歷史紀錄的量測值 (VISIA 絕對分數)。舊紀錄沒存 absolute 時，raw 本身就是同一個量的直接用 (皺紋的 raw 不是長度，不補)。"""
    if v.get("absolute"):
        return v["absolute"]
    name, unit, field = analyzer.ABSOLUTE.get(k, (None, None, None))
    if field == "raw" and v.get("raw") is not None:
        return {"name": name, "value": round(float(v["raw"]), 2), "unit": unit}
    return None


@bp.get("/history/<aid>")
@login_required
def history_detail(aid):
    a = _own(aid)
    return jsonify({**a["report"], "id": str(a["_id"]), "created_at": a["created_at"].isoformat(),
                    "has_image": bool(a.get("thumb_path"))})


@bp.post("/history")
@login_required
def history_save():
    """存到我的紀錄：form 欄位 token (分析回傳的 save_token) + file (當初分析的那張照片)。
    分析時伺服器不留任何東西，所以要靠簽章確認內容沒被改、是同一個會員、照片也是同一張。"""
    import hashlib
    f = request.files.get("file")
    data = f.read() if f else b""
    payload = analyzer.read_save_token(request.form.get("token"))
    if payload == "expired":
        return jsonify(error="這次分析已經超過 1 小時，請重新分析後再儲存"), 400
    if not payload or not data:
        return jsonify(error="儲存資料不完整，請重新分析後再儲存"), 400
    if payload["uid"] != str(g.user["_id"]):
        return jsonify(error="這次分析不是用目前的帳號做的，請重新分析後再儲存"), 403
    if hashlib.sha256(data).hexdigest() != payload["sha"]:
        return jsonify(error="照片和分析結果對不上，請重新分析後再儲存"), 400
    aid = analyzer.save_history(g.user, data, payload)
    return jsonify(id=str(aid), created_at=payload["at"]), 201


@bp.get("/history/<aid>/image")
@login_required
def history_image(aid):
    a = _own(aid)
    if not a.get("thumb_path") or not os.path.exists(a["thumb_path"]):
        abort(404)
    return send_file(a["thumb_path"], mimetype="image/jpeg")


def _delete_analysis(a):
    analyzer.delete_analysis(a)


@bp.delete("/history/<aid>")
@login_required
def history_delete(aid):
    _delete_analysis(_own(aid))
    return jsonify(ok=True)


@bp.delete("/history")
@login_required
def history_delete_all():
    """個資法：使用者可以一次刪除自己全部的分析紀錄與照片。"""
    rows = list(analyses.find({"user_id": g.user["_id"]}, {"thumb_path": 1, "photo_path": 1}))
    for a in rows:
        _delete_analysis(a)
    return jsonify(ok=True, deleted=len(rows))


# ------------------------------------------------------------ 聯絡表單
CONTACT_TOPICS = ("分析結果", "拍照問題", "帳號與隱私", "其他")
CONTACT_LIMIT = RateLimit(5, 10 * 60)        # 同一個 IP 10 分鐘內最多送 5 則，避免被灌留言
MAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@bp.post("/contact")
def contact():
    """聯絡表單：存到 contacts 集合 (管理員用 GET /api/admin/contacts 讀)，不寄信。不用登入。"""
    d = json_body()
    name, email, msg = (text(d, k) for k in ("name", "email", "message"))
    topic = d.get("topic") if d.get("topic") in CONTACT_TOPICS else "其他"
    if not MAIL_RE.match(email) or len(email) > 120:
        return jsonify(error="請填正確的 Email，我們才能回覆你"), 400
    if not msg:
        return jsonify(error="請寫下想告訴我們的內容"), 400
    if len(msg) > 2000 or len(name) > 60:
        return jsonify(error="內容太長了，請精簡到 2,000 字以內"), 400
    wait = CONTACT_LIMIT.wait(client_ip())
    if wait:
        return jsonify(error=wait_text(wait)), 429
    CONTACT_LIMIT.hit(client_ip())
    contacts.insert_one({"name": name or None, "email": email, "topic": topic, "message": msg,
                         "user_id": g.user["_id"] if g.user else None, "created_at": now(), "handled": False})
    return jsonify(ok=True, delivered=True), 201


# ------------------------------------------------------------ 知識庫
@bp.get("/knowledge")
def knowledge():
    return jsonify(indicators=KB, levels=[n for _, n in LEVELS], general_tips=GENERAL_TIPS, disclaimer=DISCLAIMER)

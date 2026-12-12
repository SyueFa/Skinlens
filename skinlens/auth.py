"""會員註冊 / 登入 / 登出 (Flask session + 雜湊密碼)、帳號設定 (名稱、密碼、頭像) 與權限檢查。

網站前端 (design/web-prototype 的 flask.js) 使用這組 API (規格見 design/README.md)。
錯誤一律回 {error: 給使用者看的中文訊息}。
"""
import io
import re
import time
from functools import wraps
from flask import Blueprint, request, session, jsonify, g, send_file
from pymongo.errors import DuplicateKeyError
from werkzeug.security import generate_password_hash, check_password_hash
from .db import users, now, oid
from .config import ADMIN_EMAIL, ADMIN_PASSWORD, AVATAR_DIR
from .web import RateLimit, client_ip, json_body, text, wait_text

bp = Blueprint("auth", __name__, url_prefix="/api/auth")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
NAME_MAX = 30
PW_MIN = 8
AVATAR_MAX_MB = 8
AVATAR_SIZE = 256
AVATAR_MAX_PIXELS = 40_000_000          # 解壓縮炸彈：超過 4,000 萬像素的圖不處理
# 密碼猜錯：同一個 IP + 帳號 15 分鐘內最多錯 5 次 (登入成功就清掉)；改密碼時「目前的密碼」也一樣
LOGIN_FAILS = RateLimit(5, 15 * 60)
PROFILE_CHOICES = {"gender": {"F", "M", "other"}, "skin_type": {"oily", "dry", "combination", "normal", "sensitive"}}


def public_user(u):
    """回傳給前端的會員資料。avatar 欄位一定有 (沒有頭像時是 None)：前端看到這個欄位才開放名稱、密碼、頭像設定。"""
    if not u:
        return None
    ver = u.get("avatar_ver")
    return {"id": str(u["_id"]), "email": u["email"], "name": u.get("name") or u["email"].split("@")[0],
            "role": u.get("role", "user"), "profile": u.get("profile", {}),
            "avatar": f"/api/auth/avatar?v={ver}" if ver else None}


def _login(u):
    """寫入 session。pw 是密碼版本：改密碼後，其他裝置的舊 session 就會失效。"""
    session.clear()
    session["uid"] = str(u["_id"])
    session["pw"] = u.get("pw_ver", 0)


def load_current_user():
    """每個請求開始時呼叫：從 session 取出目前登入的會員，放到 g.user。
    密碼版本對不上 (在別的裝置改了密碼) 就登出。"""
    uid = oid(session.get("uid"))
    u = users.find_one({"_id": uid}) if uid else None
    if u and session.get("pw", 0) != u.get("pw_ver", 0):
        session.clear()
        u = None
    g.user = u


def login_required(fn):
    """API 用：沒登入回 401 (前端會清掉登入狀態、轉到登入畫面)。"""
    @wraps(fn)
    def wrapper(*a, **kw):
        if not g.user:
            return jsonify(error="請先登入"), 401
        return fn(*a, **kw)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not g.user:
            return jsonify(error="請先登入"), 401
        if g.user.get("role") != "admin":
            return jsonify(error="需要管理員權限"), 403
        return fn(*a, **kw)
    return wrapper


def ensure_admin():
    """依 .env 的 ADMIN_EMAIL / ADMIN_PASSWORD 建立或更新管理員帳號。"""
    if not (ADMIN_EMAIL and ADMIN_PASSWORD):
        return
    users.update_one({"email": ADMIN_EMAIL.lower()},
                     {"$set": {"password_hash": generate_password_hash(ADMIN_PASSWORD), "role": "admin"},
                      "$setOnInsert": {"name": "管理員", "created_at": now(), "profile": {}}},
                     upsert=True)


@bp.post("/register")
def register():
    d = json_body()
    email = text(d, "email").lower()
    pw = d["password"] if isinstance(d.get("password"), str) else ""
    name = text(d, "name")[:NAME_MAX]
    if not EMAIL_RE.match(email):
        return jsonify(error="Email 格式不正確"), 400
    if len(pw) < PW_MIN:
        return jsonify(error=f"密碼至少 {PW_MIN} 個字元"), 400
    try:
        r = users.insert_one({"email": email, "name": name or email.split("@")[0], "role": "user",
                              "password_hash": generate_password_hash(pw), "profile": {}, "created_at": now()})
    except DuplicateKeyError:
        return jsonify(error="這個 Email 已經註冊過了，請直接登入"), 409
    u = users.find_one({"_id": r.inserted_id})
    _login(u)
    return jsonify(user=public_user(u))


@bp.post("/login")
def login():
    d = json_body()
    email = text(d, "email").lower()
    pw = d["password"] if isinstance(d.get("password"), str) else ""
    key = (client_ip(), email)
    wait = LOGIN_FAILS.wait(key)
    if wait:
        return jsonify(error=wait_text(wait)), 429
    u = users.find_one({"email": email}) if email else None
    if not u or not check_password_hash(u["password_hash"], pw):
        LOGIN_FAILS.hit(key)
        return jsonify(error="Email 或密碼錯誤"), 401
    LOGIN_FAILS.reset(key)
    _login(u)
    return jsonify(user=public_user(u))


@bp.post("/logout")
def logout():
    session.clear()
    return jsonify(ok=True)


@bp.get("/me")
def me():
    return jsonify(user=public_user(g.user))


@bp.put("/profile")
@login_required
def update_profile():
    """顯示名稱、年齡、性別、膚質 (年齡等分析時自動帶入)。
    只改有傳的欄位：只傳 name 不會清掉其他資料；年齡、性別、膚質傳空字串 = 清除。"""
    d = request.get_json(silent=True)
    if not isinstance(d, dict):
        return jsonify(error="資料格式不正確"), 400
    sets, unsets = {}, {}
    if "name" in d:
        name = d["name"].strip() if isinstance(d["name"], str) else ""
        if not name or len(name) > NAME_MAX:
            return jsonify(error=f"名稱請填 1~{NAME_MAX} 個字"), 400
        sets["name"] = name
    if "age" in d:
        if d["age"] in (None, ""):
            unsets["profile.age"] = ""
        else:
            try:
                age = int(d["age"])
            except (TypeError, ValueError):
                return jsonify(error="年齡要是數字"), 400
            if not 10 <= age <= 99:
                return jsonify(error="年齡請填 10~99"), 400
            sets["profile.age"] = age
    for k, allowed in PROFILE_CHOICES.items():
        if k not in d:
            continue
        if d[k] in (None, ""):
            unsets[f"profile.{k}"] = ""
        elif d[k] in allowed:
            sets[f"profile.{k}"] = d[k]
        else:
            return jsonify(error="選項不正確，請重新選擇"), 400
    if not isinstance(g.user.get("profile"), dict):      # 舊資料沒有 profile：先建立，profile.xxx 才寫得進去
        users.update_one({"_id": g.user["_id"]}, {"$set": {"profile": {}}})
    upd = {**({"$set": sets} if sets else {}), **({"$unset": unsets} if unsets else {})}
    if upd:
        users.update_one({"_id": g.user["_id"]}, upd)
    return jsonify(user=public_user(users.find_one({"_id": g.user["_id"]})))


@bp.put("/password")
@login_required
def change_password():
    """改密碼：要先輸入目前的密碼。密碼版本 +1 讓其他裝置的登入失效；這台更新 session，維持登入。"""
    d = json_body()
    cur, new = d.get("current"), d.get("new")
    key = (client_ip(), g.user["email"])
    wait = LOGIN_FAILS.wait(key)
    if wait:
        return jsonify(error=wait_text(wait)), 429
    if not isinstance(cur, str) or not check_password_hash(g.user["password_hash"], cur):
        LOGIN_FAILS.hit(key)
        return jsonify(error="目前的密碼不正確"), 400
    LOGIN_FAILS.reset(key)
    if not isinstance(new, str) or len(new) < PW_MIN:
        return jsonify(error=f"新密碼至少 {PW_MIN} 個字元"), 400
    ver = g.user.get("pw_ver", 0) + 1
    users.update_one({"_id": g.user["_id"]}, {"$set": {"password_hash": generate_password_hash(new), "pw_ver": ver}})
    session["pw"] = ver
    return jsonify(ok=True)


def _avatar_path(u):
    return AVATAR_DIR / f"{u['_id']}.jpg"


@bp.put("/avatar")
@login_required
def upload_avatar():
    """頭像：依 EXIF 轉正、從中間裁成正方形、縮成 256×256 存成 JPEG (新建的影像不帶 EXIF、GPS)。"""
    from PIL import Image, ImageOps, UnidentifiedImageError
    f = request.files.get("avatar")
    data = f.read(AVATAR_MAX_MB * 1024 * 1024 + 1) if f else b""
    if not data:
        return jsonify(error="請選擇一張圖片"), 400
    if len(data) > AVATAR_MAX_MB * 1024 * 1024:
        return jsonify(error=f"圖片太大了，請選 {AVATAR_MAX_MB} MB 以內的圖片"), 413
    try:
        im = Image.open(io.BytesIO(data))
        if im.width * im.height > AVATAR_MAX_PIXELS:          # 只讀了檔頭，還沒解壓縮
            return jsonify(error="圖片尺寸太大，請換一張"), 413
        im = ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), (AVATAR_SIZE, AVATAR_SIZE), Image.LANCZOS)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return jsonify(error="這個檔案不是可以讀取的圖片，請改用 JPG 或 PNG"), 415
    im.save(_avatar_path(g.user), "JPEG", quality=88)
    users.update_one({"_id": g.user["_id"]}, {"$set": {"avatar_ver": int(time.time() * 1000)}})
    return jsonify(user=public_user(users.find_one({"_id": g.user["_id"]})))


@bp.delete("/avatar")
@login_required
def delete_avatar():
    _avatar_path(g.user).unlink(missing_ok=True)
    users.update_one({"_id": g.user["_id"]}, {"$unset": {"avatar_ver": ""}})
    return jsonify(user=public_user(users.find_one({"_id": g.user["_id"]})))


@bp.delete("/data")
@login_required
def delete_my_data():
    """刪除我的資料 (個資法)：全部分析紀錄、紀錄的照片 (原圖、縮圖) 與頭像。帳號本身保留。"""
    from .db import analyses
    from .services.analyzer import delete_analysis
    rows = list(analyses.find({"user_id": g.user["_id"]}, {"thumb_path": 1, "photo_path": 1}))
    for a in rows:
        delete_analysis(a)
    _avatar_path(g.user).unlink(missing_ok=True)
    users.update_one({"_id": g.user["_id"]}, {"$unset": {"avatar_ver": ""}})
    return jsonify(ok=True, deleted=len(rows), user=public_user(users.find_one({"_id": g.user["_id"]})))


@bp.get("/avatar")
@login_required
def get_avatar():
    """只回傳本人的頭像。Cache-Control: private (不能被共用快取存起來)；網址帶版本號，換頭像就會換網址。"""
    p = _avatar_path(g.user)
    if not g.user.get("avatar_ver") or not p.exists():
        return jsonify(error="沒有頭像"), 404
    r = send_file(io.BytesIO(p.read_bytes()), mimetype="image/jpeg")   # 先讀進記憶體：Windows 上檔案開著就不能換、刪
    r.headers["Cache-Control"] = "private, max-age=86400"
    return r

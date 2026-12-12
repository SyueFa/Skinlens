"""SkinLens 膚況分析網站：Flask 應用程式工廠。"""
from datetime import timedelta
from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix
from .config import SECRET_KEY, MAX_UPLOAD_MB, SECURE_COOKIE, TRUST_PROXY
from .db import init_db
from .auth import bp as auth_bp, load_current_user, ensure_admin
from .routes.pages import bp as pages_bp
from .routes.api import bp as api_bp
from .routes.admin import bp as admin_bp
from .routes.agent import bp as agent_bp


# 瀏覽器的保護設定。前端的程式、樣式、圖片、模型都放在自己網站上，所以只允許 'self'：
# wasm-unsafe-eval 給拍照引導的 MediaPipe (WebAssembly)；blob:/data: 是程式自己產生的暫存圖片；
# HTML 裡有 style="..."，所以樣式要允許 unsafe-inline (樣式不能執行程式)
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self' 'wasm-unsafe-eval'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data: blob:",
    "media-src 'self' data: blob:",
    "connect-src 'self' data: blob:",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])


def security_headers(resp):
    h = resp.headers
    h.setdefault("Content-Security-Policy", CSP)               # 只能載入自己網站的程式，被塞進來的程式碼不會執行
    h.setdefault("X-Frame-Options", "DENY")                     # 舊瀏覽器：不准別的網站把這裡嵌進去 (點擊劫持)
    h.setdefault("X-Content-Type-Options", "nosniff")           # 不准瀏覽器自己猜檔案類型
    h.setdefault("Referrer-Policy", "same-origin")              # 連到別的網站時不帶網址
    h.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")   # 只有自己的網頁能開鏡頭
    if TRUST_PROXY and request.is_secure:                       # 雲端正式網址：之後瀏覽器一律用 https 連
        h.setdefault("Strict-Transport-Security", "max-age=15552000")
    return resp


def create_app():
    app = Flask(__name__, static_folder=None)    # 前端在 design/web-prototype/src (routes/pages.py)
    app.config.update(
        SECRET_KEY=SECRET_KEY,
        MAX_CONTENT_LENGTH=MAX_UPLOAD_MB * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=SECURE_COOKIE,
        PERMANENT_SESSION_LIFETIME=timedelta(days=14),
        JSON_AS_ASCII=False,
    )
    app.json.ensure_ascii = False
    if TRUST_PROXY:      # 從轉送伺服器加的標頭讀出使用者真正的 IP 和 https (次數限制才不會把所有人算成同一個)
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=TRUST_PROXY, x_proto=TRUST_PROXY, x_host=TRUST_PROXY)

    init_db()
    ensure_admin()

    app.before_request(load_current_user)
    app.after_request(security_headers)
    for bp in (pages_bp, auth_bp, api_bp, admin_bp, agent_bp):
        app.register_blueprint(bp)

    @app.errorhandler(HTTPException)
    def http_error(e):
        msg = {404: "找不到這個頁面或資料", 413: f"檔案太大 (上限 {MAX_UPLOAD_MB}MB)",
               405: "不支援這個操作"}.get(e.code, e.description)
        if request.path.startswith("/api/"):
            return jsonify(error=msg), e.code
        return msg, e.code, {"Content-Type": "text/plain; charset=utf-8"}

    @app.errorhandler(Exception)
    def server_error(e):
        app.logger.exception("Unhandled error")
        if request.path.startswith("/api/"):
            return jsonify(error="伺服器發生錯誤，請稍後再試"), 500
        return "伺服器發生錯誤，請稍後再試", 500, {"Content-Type": "text/plain; charset=utf-8"}

    return app

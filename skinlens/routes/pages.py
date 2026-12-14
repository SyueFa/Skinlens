"""網站前端：design/web-prototype/src (沒有框架、沒有建置步驟，直接提供原始檔)，透過 /api/* 使用後端。

前端是單頁應用 (網址用 #history、#account 這類 hash 切換畫面)，所以只需要首頁和 css / js / icons / audio (拍照引導的真人錄音) 四個資料夾。
"""
from flask import Blueprint, Response, send_from_directory
from ..config import BASE_DIR

bp = Blueprint("pages", __name__)
FRONTEND = BASE_DIR / "design" / "web-prototype" / "src"


@bp.get("/")
def index():
    return send_from_directory(FRONTEND, "index.html", max_age=0)


@bp.get("/js/config.js")
def frontend_config():
    """前端原始檔預設用瀏覽器內的模擬資料 (apiBase 空白)；由 Flask 提供時改接本機的 /api (Flask 格式)。"""
    js = (FRONTEND / "js" / "config.js").read_text(encoding="utf-8")
    js = js.replace('apiBase: ""', 'apiBase: "/api"').replace('apiStyle: "spec"', 'apiStyle: "flask"')
    return Response(js, mimetype="text/javascript", headers={"Cache-Control": "no-cache"})


@bp.get("/<any(css, js, icons, audio):folder>/<path:name>")
def frontend_file(folder, name):
    return send_from_directory(FRONTEND / folder, name, max_age=0)


@bp.get("/favicon.ico")
def favicon():
    return send_from_directory(FRONTEND / "icons", "favicon.ico", max_age=86400)

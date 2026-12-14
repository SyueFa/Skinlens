"""新版前端 (design/web-prototype/src) 由 Flask 在首頁提供，並透過 /api 使用後端。
這裡照前端 src/js/api/flask.js 送出的請求格式，把它用到的每一支 API 都走一遍，
再檢查回應有前端 (flask.js 轉換 + contract.js 驗證) 需要的欄位與範圍。
執行：.venv/Scripts/python.exe -m pytest -q tests/test_frontend.py"""
import io
import json
import re
import sys
import uuid
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # 測試資料庫等環境設定在 conftest.py

import pytest  # noqa: E402
from PIL import Image  # noqa: E402
from skinlens import create_app  # noqa: E402
from skinlens.db import users, analyses  # noqa: E402
from faces import face_photos  # noqa: E402
from skinlens.routes.pages import FRONTEND  # noqa: E402

app = create_app()
app.testing = True
FACE = face_photos()
KEYS = ["spots", "wrinkles", "texture", "pores", "brown_spots", "red_areas"]


@pytest.fixture(autouse=True, scope="module")
def _cleanup():
    yield
    ids = [u["_id"] for u in users.find({"email": {"$regex": r"^fe-[0-9a-f]{8}@test\.local$"}}, {"_id": 1})]
    from skinlens import storage
    from skinlens.services.analyzer import PHOTO_FIELDS
    for a in analyses.find({"user_id": {"$in": ids}}, PHOTO_FIELDS):
        storage.remove(a, "thumb", "photo")
    for u in users.find({"_id": {"$in": ids}, "avatar_id": {"$exists": True}}, {"avatar_id": 1}):
        storage.delete(u["avatar_id"])
    analyses.delete_many({"user_id": {"$in": ids}})
    users.delete_many({"_id": {"$in": ids}})


def _user_ok(u):
    """contract.user：id、email 是字串；有 avatar 欄位 (可為 null) 才開放帳號設定。"""
    assert isinstance(u["id"], str) and isinstance(u["email"], str) and "avatar" in u


def test_frontend_served():
    c = app.test_client()
    html = c.get("/")
    assert html.status_code == 200 and b'<script src="js/config.js"></script>' in html.data
    # index.html 引用的每個 css / js / icons 檔都要拿得到
    refs = re.findall(r'(?:src|href)="((?:css|js|icons)/[^"]+)"', html.data.decode("utf-8"))
    assert len(refs) > 20
    for ref in refs:
        r = c.get("/" + ref)
        assert r.status_code == 200, ref
        r.close()
    # 前端預設是瀏覽器內的模擬資料；由 Flask 提供時要改接 /api (Flask 格式)
    cfg = c.get("/js/config.js").data.decode("utf-8")
    assert 'apiBase: "/api"' in cfg and 'apiStyle: "flask"' in cfg
    assert 'apiBase: ""' in (FRONTEND / "js" / "config.js").read_text(encoding="utf-8")   # 原始檔不改
    # 只開放前端資料夾，不能讀到上層的檔案
    assert c.get("/js/../../README.md").status_code == 404
    assert c.get("/js/%2e%2e/%2e%2e/README.md").status_code == 404
    assert c.get("/favicon.ico").status_code == 200
    assert c.get("/nope").status_code == 404


@pytest.mark.skipif(not (FRONTEND / "js" / "vendor" / "mediapipe" / "vision_bundle.mjs").exists(),
                    reason="沒有前端 MediaPipe (scripts/download_models.py)")
def test_mediapipe_served():
    """拍照引導的 MediaPipe：config.js 設定的路徑都拿得到，而且檔案類型正確 (.wasm 要 application/wasm 才能載入)。"""
    c = app.test_client()
    cfg = (FRONTEND / "js" / "config.js").read_text(encoding="utf-8")
    paths = dict(re.findall(r'(lib|wasm|model): "([^"]+)"', cfg))
    assert set(paths) == {"lib", "wasm", "model"}
    want = {paths["lib"]: "javascript", paths["wasm"] + "/vision_wasm_internal.js": "javascript",
            paths["wasm"] + "/vision_wasm_internal.wasm": "application/wasm", paths["model"]: ""}
    for path, mime in want.items():
        r = c.get("/" + path)
        assert r.status_code == 200 and mime in r.content_type, (path, r.status_code, r.content_type)
        r.close()


def test_voice_clips_served():
    """拍照引導的真人錄音：capture.js 的 CLIPS 列的每個檔都在 audio/ 裡、拿得到、類型是 audio/mpeg。"""
    js = (FRONTEND / "js" / "views" / "capture.js").read_text(encoding="utf-8")
    block = js[js.index("var CLIPS = {"):js.index("};", js.index("var CLIPS = {"))]
    names = re.findall(r'": "([a-z-]+)"', block)
    assert len(names) == 18 and len(set(names)) == 18          # 18 句，檔名不重複
    c = app.test_client()
    for n in names:
        r = c.get(f"/audio/{n}.mp3")
        assert r.status_code == 200 and r.content_type == "audio/mpeg" and len(r.data) > 1000, n
        r.close()
    assert c.get("/audio/../../README.md").status_code == 404


def test_auth_flow():
    c = app.test_client()
    assert c.get("/api/auth/me").get_json().get("user") is None            # 沒登入：user 是 null (不是 401)
    email = f"fe-{uuid.uuid4().hex[:8]}@test.local"
    r = c.post("/api/auth/register", json={"email": email, "password": "password1", "name": "前端"})
    assert r.status_code == 200
    _user_ok(r.get_json()["user"])
    _user_ok(c.get("/api/auth/me").get_json()["user"])
    u = c.put("/api/auth/profile", json={"age": 28, "gender": "F", "skin_type": "oily"}).get_json()["user"]
    assert u["profile"] == {"age": 28, "gender": "F", "skin_type": "oily"}
    assert c.put("/api/auth/profile", json={"name": "新名字"}).get_json()["user"]["name"] == "新名字"
    buf = io.BytesIO()
    Image.new("RGB", (300, 200), (200, 80, 40)).save(buf, "JPEG")
    u = c.put("/api/auth/avatar", data={"avatar": (io.BytesIO(buf.getvalue()), "a.jpg")}).get_json()["user"]
    assert u["avatar"].startswith("/api/auth/avatar?v=")                    # 相對網址 → contract.img 接受
    assert c.get(u["avatar"]).status_code == 200
    assert c.delete("/api/auth/avatar").get_json()["user"]["avatar"] is None
    assert c.put("/api/auth/password", json={"current": "wrong", "new": "password2"}).status_code == 400
    assert c.put("/api/auth/password", json={"current": "password1", "new": "password2"}).get_json()["ok"]
    assert c.post("/api/auth/logout").status_code == 200
    assert c.get("/api/auth/me").get_json().get("user") is None
    r = c.post("/api/auth/login", json={"email": email, "password": "wrong"})
    assert r.status_code == 401 and r.get_json()["error"]                  # 錯誤訊息給使用者看
    assert c.post("/api/auth/login", json={"email": email, "password": "password2"}).status_code == 200
    assert c.get("/api/history").get_json() == []


def test_contact():
    from skinlens.db import contacts
    c = app.test_client()
    bad = c.post("/api/contact", json={"email": "not-mail", "message": "hi"})
    assert bad.status_code == 400 and bad.get_json()["error"]
    assert c.post("/api/contact", json={"email": "a@b.co", "message": "  "}).status_code == 400
    assert c.post("/api/contact", json={"email": "a@b.co", "message": "x" * 2001}).status_code == 400
    tag = uuid.uuid4().hex
    r = c.post("/api/contact", json={"name": "小明", "email": "a@b.co", "topic": "拍照問題", "message": tag})
    assert r.status_code == 201 and r.get_json()["delivered"] is True          # 前端顯示「已送出」
    row = contacts.find_one({"message": tag})
    assert row["topic"] == "拍照問題" and row["user_id"] is None
    assert c.get("/api/admin/contacts").status_code == 401                      # 只有管理員讀得到
    from skinlens.auth import ensure_admin
    ensure_admin()                       # test_app.py 會清空測試資料庫，這裡重新建立管理員
    adm = app.test_client()
    adm.post("/api/auth/login", json={"email": "admin@test.local", "password": "admin-pass-123"})
    assert any(x["message"] == tag for x in adm.get("/api/admin/contacts").get_json())
    contacts.delete_one({"_id": row["_id"]})


def test_analyze_save_history_delete():
    c = app.test_client()
    email = f"fe-{uuid.uuid4().hex[:8]}@test.local"
    c.post("/api/auth/register", json={"email": email, "password": "password1"})
    photo = Path(FACE[0]).read_bytes()
    # 相機流程 (flask.js)：file = 閉眼照、frames = 睜眼影格、capture = 拍攝資訊、source = camera、device
    r = c.post("/api/analyze", data={
        "file": (io.BytesIO(photo), "closed.jpg"), "frames": (io.BytesIO(photo), "open.jpg"),
        "capture": json.dumps({"still": None, "bursts": [], "sides": [], "video": None}),
        "lighting": "standard", "source": "camera", "device": "Windows 網路攝影機"})
    assert r.status_code == 200, r.get_json()
    d = r.get_json()
    assert d["saved_to_history"] is False and d["can_save"] and d["save_token"]   # 分析時不存
    assert 0 <= d["overall_score"] <= 100
    ind = {i["key"]: i for i in d["indicators"]}
    for k in KEYS:
        assert 0 <= ind[k]["score"] <= 100 and ind[k]["level"] in range(5), k
        assert isinstance(ind[k].get("advice", []), list)
        if ind[k].get("overlay"):
            assert ind[k]["overlay"].startswith(("/", "data:image/"))
    q = d["quality"]
    assert isinstance(q.get("warnings", []), list)
    assert all(isinstance(p["why"], str) and p["key"] in KEYS for p in d.get("priorities") or [])
    # 存到我的紀錄：token + 當初那張照片
    s = c.post("/api/history", data={"token": d["save_token"], "file": (io.BytesIO(photo), "photo.jpg")})
    assert s.status_code == 201, s.get_json()                              # 前端用 r.ok 判斷，201 也算成功
    saved = s.get_json()
    assert isinstance(saved["id"], str)
    # 換一張照片不能用同一個 token
    other = io.BytesIO()
    Image.new("RGB", (64, 64)).save(other, "JPEG")
    assert c.post("/api/history", data={"token": d["save_token"], "file": (other, "x.jpg")}).status_code >= 400
    # 我的紀錄 (flask.js toRecord + contract.record)
    h = c.get("/api/history").get_json()
    assert len(h) == 1 and h[0]["id"] == saved["id"]
    datetime.fromisoformat(h[0]["created_at"].replace("Z", "+00:00"))
    assert 0 <= h[0]["overall_score"] <= 100 and h[0]["source"] == "camera" and h[0]["device"] == "Windows 網路攝影機"
    assert all(0 <= h[0]["scores"][k] <= 100 for k in KEYS)
    assert c.delete(f"/api/history/{saved['id']}").status_code == 200
    assert c.get("/api/history").get_json() == []
    # 刪除我的所有資料 (帳號頁)：存兩筆再全部刪除，帳號保留
    for _ in range(2):
        d = c.post("/api/analyze", data={"file": (io.BytesIO(photo), "a.jpg"), "source": "photo"}).get_json()
        assert c.post("/api/history", data={"token": d["save_token"], "file": (io.BytesIO(photo), "a.jpg")}).status_code == 201
    r = c.delete("/api/auth/data").get_json()
    assert r["ok"] and r["deleted"] == 2 and r["user"]["email"] == email
    assert c.get("/api/history").get_json() == [] and c.get("/api/auth/me").get_json()["user"]
    # 沒登入：可以分析但不能存
    anon = app.test_client()
    d2 = anon.post("/api/analyze", data={"file": (io.BytesIO(photo), "a.jpg"), "source": "photo"}).get_json()
    assert not d2.get("can_save") and not d2.get("save_token")
    assert anon.get("/api/history").status_code == 401

"""格式不對的資料要回 400 (不是伺服器錯誤 500)；登入、改密碼、聯絡表單有次數限制。"""
import uuid

import pytest
from skinlens import create_app
from skinlens.auth import LOGIN_FAILS, ensure_admin
from skinlens.db import users
from skinlens.routes.api import CONTACT_LIMIT

app = create_app()
app.testing = True
BAD = [[1, 2], "x", 123, None, {"email": 123, "password": "x"}, {"email": ["a"], "password": 1}, {"email": "a@b.c", "password": 123}]


@pytest.fixture(autouse=True)
def clean_limits():
    for lim in (LOGIN_FAILS, CONTACT_LIMIT):
        lim._hits.clear()
    yield
    for lim in (LOGIN_FAILS, CONTACT_LIMIT):
        lim._hits.clear()


@pytest.fixture
def member():
    c = app.test_client()
    email = f"bad-{uuid.uuid4().hex[:8]}@test.local"
    c.post("/api/auth/register", json={"email": email, "password": "password-123"})
    yield c, email
    users.delete_one({"email": email})


@pytest.mark.parametrize("body", BAD)
@pytest.mark.parametrize("url", ["/api/auth/login", "/api/auth/register", "/api/contact"])
def test_bad_json_is_not_500(url, body):
    assert app.test_client().post(url, json=body).status_code in (400, 401)


@pytest.mark.parametrize("body", [[1], "x", {"current": 1, "new": 2}])
def test_bad_password_change(member, body):
    c, _ = member
    assert c.put("/api/auth/password", json=body).status_code == 400


def test_login_limit(member):
    _, email = member
    c = app.test_client()
    for _ in range(5):
        assert c.post("/api/auth/login", json={"email": email, "password": "wrong-pass"}).status_code == 401
    r = c.post("/api/auth/login", json={"email": email, "password": "password-123"})
    assert r.status_code == 429 and "分鐘後再試" in r.get_json()["error"]          # 猜對也要等


def test_login_success_clears_fails(member):
    _, email = member
    c = app.test_client()
    for _ in range(4):
        c.post("/api/auth/login", json={"email": email, "password": "wrong-pass"})
    assert c.post("/api/auth/login", json={"email": email, "password": "password-123"}).status_code == 200
    for _ in range(4):
        assert c.post("/api/auth/login", json={"email": email, "password": "wrong-pass"}).status_code == 401


def test_password_change_limit(member):
    c, _ = member
    for _ in range(5):
        assert c.put("/api/auth/password", json={"current": "wrong-pass", "new": "newpass123"}).status_code == 400
    assert c.put("/api/auth/password", json={"current": "password-123", "new": "newpass123"}).status_code == 429


def test_contact_limit():
    c = app.test_client()
    body = {"email": "a@b.c", "message": "你好", "topic": "其他"}
    for _ in range(5):
        assert c.post("/api/contact", json=body).status_code == 201
    assert c.post("/api/contact", json=body).status_code == 429


def test_contact_list_message_is_rejected():
    assert app.test_client().post("/api/contact", json={"email": "a@b.c", "message": ["x"]}).status_code == 400


def test_admin_bad_input():
    ensure_admin()                     # 其他測試檔可能清掉了測試資料庫
    c = app.test_client()
    assert c.post("/api/auth/login", json={"email": "admin@test.local", "password": "admin-pass-123"}).status_code == 200
    assert c.get("/api/admin/images?limit=abc&skip=x").status_code == 200
    for body in ([1], "x", {"image_id": "x"}):
        assert c.post("/api/admin/annotations", json=body).status_code in (400, 404)
        assert c.post("/api/admin/lesions", json=body).status_code in (400, 404)


def test_analyze_limit():
    from skinlens.routes.api import ANALYZE_LIMIT
    c = app.test_client()
    for _ in range(ANALYZE_LIMIT.limit):
        assert c.post("/api/analyze").status_code == 400        # 沒附照片也算一次
    r = c.post("/api/analyze")
    assert r.status_code == 429 and "分鐘後再試" in r.get_json()["error"]


def test_huge_image_is_rejected():
    """檔頭寫很大的圖 (解壓縮炸彈) 不解壓縮，直接回 422。"""
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("L", (9000, 9000)).save(buf, "PNG")           # 8100 萬像素，壓縮後只有幾十 KB
    assert len(buf.getvalue()) < 1_000_000
    r = app.test_client().post("/api/analyze", data={"file": (io.BytesIO(buf.getvalue()), "a.png")},
                               content_type="multipart/form-data")
    assert r.status_code == 422 and "解析度太高" in r.get_json()["error"]


def test_security_headers():
    c = app.test_client()
    for path in ("/", "/api/knowledge", "/no-such-page"):
        h = c.get(path).headers
        assert "frame-ancestors 'none'" in h["Content-Security-Policy"]
        assert h["X-Frame-Options"] == "DENY" and h["X-Content-Type-Options"] == "nosniff"
        assert h["Referrer-Policy"] == "same-origin"


def test_cookie_not_secure_without_https():
    assert app.config["SESSION_COOKIE_SECURE"] is False      # http 測試時 Secure 會讓登入失效，只有 HTTPS=1 才開


def test_local_ignores_forwarded_ip():
    """本機直接連線：不相信 X-Forwarded-For (不然改標頭就能躲過次數限制)。"""
    from skinlens.routes.api import ANALYZE_LIMIT
    c = app.test_client()
    for i in range(ANALYZE_LIMIT.limit):
        c.post("/api/analyze", headers={"X-Forwarded-For": f"10.0.0.{i}"})
    assert c.post("/api/analyze", headers={"X-Forwarded-For": "10.9.9.9"}).status_code == 429


def test_render_reads_real_ip_and_secure_cookie():
    """在 Render 上 (RENDER=true)：從轉送標頭讀使用者 IP，cookie 只走 HTTPS。設定只在 import 時讀，所以開新的 Python 跑。"""
    import os, subprocess, sys
    code = """
from skinlens import create_app
from skinlens.routes.api import ANALYZE_LIMIT
app = create_app(); c = app.test_client()
assert app.config["SESSION_COOKIE_SECURE"] is True
for _ in range(ANALYZE_LIMIT.limit):
    c.post("/api/analyze", headers={"X-Forwarded-For": "1.1.1.1", "X-Forwarded-Proto": "https"})
assert c.post("/api/analyze", headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 429
assert c.post("/api/analyze", headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 400   # 別人不受影響
h = c.get("/", headers={"X-Forwarded-Proto": "https"}).headers
assert "max-age" in h["Strict-Transport-Security"]
print("OK")
"""
    env = dict(os.environ, RENDER="true", MONGO_DB="skinlens_test")
    r = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=120)
    assert r.stdout.strip().endswith("OK"), r.stderr[-1500:]

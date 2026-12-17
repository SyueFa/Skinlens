"""帳號 API：名稱、部分更新基本資料、改密碼 (其他裝置登出)、頭像 (轉正裁切、去 EXIF、權限、快取標頭)。
和 test_app.py 共用測試資料庫 skinlens_test (test_app 匯入時會清空)，所以這裡每次用新的 Email。
執行：.venv/Scripts/python.exe -m pytest -q tests/test_account.py"""
import io
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # 測試資料庫等環境設定在 conftest.py

import pytest  # noqa: E402
from PIL import Image  # noqa: E402
from skinlens import create_app  # noqa: E402
from skinlens.db import users, analyses  # noqa: E402

app = create_app()
app.testing = True


@pytest.fixture(autouse=True, scope="module")
def _cleanup():
    """跑完刪掉這裡建立的帳號、分析紀錄與照片 (test_app.py 會統計會員人數；照片存在測試資料庫的 GridFS)。"""
    yield
    ids = [u["_id"] for u in users.find({"email": {"$regex": r"^acc-[0-9a-f]{8}@test\.local$"}}, {"_id": 1})]
    from skinlens import storage
    from skinlens.services.analyzer import PHOTO_FIELDS
    for a in analyses.find({"user_id": {"$in": ids}}, PHOTO_FIELDS):
        storage.remove(a, "thumb", "photo")
    for u in users.find({"_id": {"$in": ids}, "avatar_id": {"$exists": True}}, {"avatar_id": 1}):
        storage.delete(u["avatar_id"])
    analyses.delete_many({"user_id": {"$in": ids}})
    users.delete_many({"_id": {"$in": ids}})


def _client():
    c = app.test_client()
    email = f"acc-{uuid.uuid4().hex[:8]}@test.local"
    r = c.post("/api/auth/register", json={"email": email, "password": "password1", "name": "原名"})
    assert r.status_code == 200
    return c, email, r.get_json()["user"]


def _jpeg(w, h, exif_orientation=None):
    im = Image.new("RGB", (w, h), (200, 80, 40))
    im.paste((20, 200, 20), (0, 0, w // 4, h))                   # 左邊一條綠色：檢查轉正方向
    buf = io.BytesIO()
    if exif_orientation:
        ex = Image.Exif()
        ex[0x0112] = exif_orientation
        ex[0x8825] = {2: (25.0, 2.0, 0.0)}                       # GPS：存檔後不能留下
        im.save(buf, "JPEG", exif=ex.tobytes())
    else:
        im.save(buf, "JPEG")
    return buf.getvalue()


def test_profile_partial_update():
    c, _, u = _client()
    assert u["avatar"] is None                                    # 有 avatar 欄位 → 前端開放帳號設定
    r = c.put("/api/auth/profile", json={"age": 30, "gender": "F", "skin_type": "dry"})
    assert r.get_json()["user"]["profile"] == {"age": 30, "gender": "F", "skin_type": "dry"}
    r = c.put("/api/auth/profile", json={"name": "  新名字 "})
    u = r.get_json()["user"]
    assert u["name"] == "新名字" and u["profile"] == {"age": 30, "gender": "F", "skin_type": "dry"}   # 只改名稱不清資料
    assert c.put("/api/auth/profile", json={"name": ""}).status_code == 400
    assert c.put("/api/auth/profile", json={"name": "字" * 31}).status_code == 400
    assert c.put("/api/auth/profile", json={"name": 123}).status_code == 400
    assert c.put("/api/auth/profile", json={"age": 5}).status_code == 400
    assert c.put("/api/auth/profile", json={"gender": "X"}).status_code == 400
    r = c.put("/api/auth/profile", json={"age": "", "gender": "", "skin_type": ""})   # 帳號頁選「不填」= 清除
    assert r.get_json()["user"]["profile"] == {}


def test_password_change_logs_out_other_devices():
    c, email, _ = _client()
    other = app.test_client()
    assert other.post("/api/auth/login", json={"email": email, "password": "password1"}).status_code == 200
    assert c.put("/api/auth/password", json={"current": "wrong-pass", "new": "newpass123"}).status_code == 400
    assert c.put("/api/auth/password", json={"current": "password1", "new": "short"}).status_code == 400
    assert c.put("/api/auth/password", json={"current": "password1", "new": "newpass123"}).get_json() == {"ok": True}
    assert c.get("/api/auth/me").get_json()["user"]["email"] == email          # 改密碼的這台維持登入
    assert other.get("/api/auth/me").get_json()["user"] is None                # 另一台登出
    assert other.get("/api/history").status_code == 401
    assert app.test_client().post("/api/auth/login", json={"email": email, "password": "password1"}).status_code == 401
    assert app.test_client().post("/api/auth/login", json={"email": email, "password": "newpass123"}).status_code == 200


def test_avatar():
    c, _, _ = _client()
    assert c.get("/api/auth/avatar").status_code == 404
    assert c.put("/api/auth/avatar", data={}).status_code == 400
    r = c.put("/api/auth/avatar", data={"avatar": (io.BytesIO(b"not an image"), "a.jpg")})
    assert r.status_code == 415 and "error" in r.get_json()
    big = io.BytesIO(b"\xff" * (8 * 1024 * 1024 + 10))
    assert c.put("/api/auth/avatar", data={"avatar": (big, "big.jpg")}).status_code == 413
    # EXIF orientation 6 = 要順時針轉 90°：存起來的是轉正、裁成 256×256、沒有 EXIF 的 JPEG
    r = c.put("/api/auth/avatar", data={"avatar": (io.BytesIO(_jpeg(400, 300, 6)), "me.jpg")})
    assert r.status_code == 200
    url = r.get_json()["user"]["avatar"]
    assert url.startswith("/api/auth/avatar?v=")
    g = c.get(url)
    assert g.status_code == 200 and g.mimetype == "image/jpeg" and "private" in g.headers["Cache-Control"]
    im = Image.open(io.BytesIO(g.data))
    assert im.size == (256, 256) and not im.getexif()
    top, bottom = im.getpixel((128, 5)), im.getpixel((128, 250))
    assert top[1] > 150 and bottom[1] < 150                      # 綠條從左邊轉到上面 = 有依 EXIF 轉正
    assert app.test_client().get(url).status_code == 401         # 別人 (沒登入) 拿不到
    other, _, _ = _client()
    assert other.get("/api/auth/avatar").status_code == 404      # 另一個會員拿到的是自己的 (沒有)
    r2 = c.put("/api/auth/avatar", data={"avatar": (io.BytesIO(_jpeg(300, 300)), "b.jpg")})
    assert r2.get_json()["user"]["avatar"] != url                # 換頭像 → 網址版本不同
    d = c.delete("/api/auth/avatar")
    assert d.get_json()["user"]["avatar"] is None and c.get("/api/auth/avatar").status_code == 404


def _face():
    from faces import face_photos
    return face_photos()[0]


def _analyze_and_save(c, **form):
    d = c.post("/api/analyze", data={"file": (open(_face(), "rb"), "face.jpg"), **form}).get_json()
    r = c.post("/api/history", data={"token": d["save_token"], "file": (open(_face(), "rb"), "face.jpg")})
    assert r.status_code == 201
    return d, r.get_json()["id"]


def test_history_fields_for_prototype():
    """原型 (design/web-prototype 的 flask.js) 需要的欄位：拍攝來源、光線是否不均、哪一邊比較亮。"""
    c, _, _ = _client()
    d, _ = _analyze_and_save(c, source="photo")
    q = d["quality"]
    assert isinstance(q["light_uneven"], bool) and q["light_brighter_side"] in ("left", "right", None)
    _analyze_and_save(c, source="hacker")                                  # 不認得的值當沒給
    h = c.get("/api/history").get_json()
    assert [x["source"] for x in h] == [None, "photo"] and all(isinstance(x["uneven_light"], bool) for x in h)


def test_save_rules():
    """存檔規則：分析時什麼都不存；按「存到我的紀錄」才存 (含原圖、去 EXIF)；簽章、會員、照片都要對得上；重按只存一筆。"""
    from skinlens.db import analyses as A
    from faces import face_photos
    face = _face()
    anon = app.test_client()
    d = anon.post("/api/analyze", data={"file": (open(face, "rb"), "face.jpg")}).get_json()
    assert not d["can_save"] and "save_token" not in d and d["analysis_id"] is None      # 沒登入：不能存、也沒存

    c, _, u = _client()
    before = A.count_documents({})
    d = c.post("/api/analyze", data={"file": (open(face, "rb"), "face.jpg")}).get_json()
    assert A.count_documents({}) == before and c.get("/api/history").get_json() == []     # 會員分析完也還沒存
    tok = d["save_token"]
    save = lambda cl, t=tok, f=face: cl.post("/api/history", data={"token": t, "file": (open(f, "rb"), "face.jpg")})
    assert save(c, tok[:-3] + "abc").status_code == 400                                   # 簽章被改
    assert save(c, f=face_photos()[1]).status_code == 400   # 換了照片
    other, _, _ = _client()
    assert save(other).status_code == 403                                                  # 別的會員拿去存
    assert anon.post("/api/history", data={"token": tok}).status_code == 401              # 沒登入
    r1, r2 = save(c), save(c)
    assert r1.status_code == r2.status_code == 201 and r1.get_json()["id"] == r2.get_json()["id"]   # 重按只存一筆
    aid = r1.get_json()["id"]
    from skinlens import storage
    doc = A.find_one({"_id": __import__("bson").ObjectId(aid)})
    assert "photo_path" not in doc and "thumb_path" not in doc                             # 照片存資料庫，不存本機
    photo = storage.get(doc["photo_id"])
    assert photo and storage.get(doc["thumb_id"])
    assert not Image.open(io.BytesIO(photo)).getexif()                                     # 原圖不留 EXIF (GPS)
    assert c.get(f"/api/history/{aid}/image").status_code == 200
    c.delete(f"/api/history/{aid}")
    assert storage.get(doc["photo_id"]) is None and storage.get(doc["thumb_id"]) is None   # 刪紀錄連照片一起刪

    # 刪除我的資料：紀錄、照片、頭像都刪
    _, aid2 = _analyze_and_save(c)
    p2 = A.find_one({"_id": __import__("bson").ObjectId(aid2)})["photo_id"]
    c.put("/api/auth/avatar", data={"avatar": (io.BytesIO(_jpeg(300, 300)), "a.jpg")})
    av = users.find_one({"email": c.get("/api/auth/me").get_json()["user"]["email"]})["avatar_id"]
    r = c.delete("/api/auth/data").get_json()
    assert r["deleted"] == 1 and r["user"]["avatar"] is None
    assert storage.get(p2) is None and storage.get(av) is None                            # 照片、頭像都從資料庫刪掉
    assert c.get("/api/history").get_json() == [] and c.get("/api/auth/avatar").status_code == 404


def test_save_burst_representative_not_first(monkeypatch):
    """拍照流程連拍：代表照片不是第一張時，前端送回的第一張 (file) 也要存得進去；送連拍的別張不行。"""
    from skinlens.services import analyzer
    from faces import face_photos
    monkeypatch.setattr(analyzer, "BURST_MIN_BLUR", 0)       # 測試照片很糊，關掉清晰度門檻

    def jpg(path, q):
        b = io.BytesIO()
        Image.open(path).convert("RGB").save(b, "JPEG", quality=q)
        return b.getvalue()

    a, b = face_photos()
    first, bursts = jpg(a, 92), [jpg(b, 92), jpg(b, 90)]   # 後兩張分數接近 → 代表照片是第 2 或第 3 張
    c, _, _ = _client()
    d = c.post("/api/analyze", data={"file": (io.BytesIO(first), "s.jpg"), "source": "camera",
                                     "bursts": [(io.BytesIO(x), f"b{i}.jpg") for i, x in enumerate(bursts)]}).get_json()
    assert d["quality"]["burst"]["representative"] != 1
    save = lambda data: c.post("/api/history", data={"token": d["save_token"], "file": (io.BytesIO(data), "s.jpg")})
    assert save(bursts[0]).status_code == 400                # 送連拍的其他張不行
    assert save(first).status_code == 201                    # 送第一張 (前端保留的那張) 存得進去

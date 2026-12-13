"""網站使用者的照片存在資料庫 (GridFS，skinlens/storage.py)：會員紀錄、頭像、同意提供的訓練照片。
舊版存在本機 data/ 的照片照樣讀得到、刪得掉，也能用 scripts/migrate_photos_to_db.py 搬進資料庫。
執行：.venv/Scripts/python.exe -m pytest -q tests/test_storage.py"""
import io
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import pytest  # noqa: E402
from PIL import Image  # noqa: E402
from skinlens import create_app, storage  # noqa: E402
from skinlens.auth import ensure_admin  # noqa: E402
from skinlens.config import HISTORY_DIR, UPLOAD_DIR, PROC_DIR  # noqa: E402
from skinlens.db import users, analyses, images, subjects, db  # noqa: E402

app = create_app()
app.testing = True


def _jpeg(color=(200, 80, 40), size=(120, 90)):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "JPEG")
    return buf.getvalue()


@pytest.fixture
def member():
    c = app.test_client()
    email = f"st-{uuid.uuid4().hex[:8]}@test.local"
    c.post("/api/auth/register", json={"email": email, "password": "password1"})
    u = users.find_one({"email": email})
    yield c, u
    for a in analyses.find({"user_id": u["_id"]}):
        storage.remove(a, "thumb", "photo")
    analyses.delete_many({"user_id": u["_id"]})
    for f in db["files.files"].find({"metadata.owner": u["_id"]}, {"_id": 1}):
        storage.delete(f["_id"])
    users.delete_one({"_id": u["_id"]})


def test_put_get_delete():
    fid = storage.put(b"abc", "photo")
    assert storage.get(fid) == b"abc" and storage.get(str(fid)) == b"abc"
    storage.delete(fid)
    assert storage.get(fid) is None
    storage.delete(fid)                              # 刪兩次不會出錯
    assert storage.get("not-an-id") is None and storage.get(None) is None


def test_legacy_local_history_photo(member):
    """搬進資料庫之前的舊紀錄 (thumb_path、photo_path 在本機)：縮圖照樣看得到，刪紀錄時本機檔案一起刪。"""
    c, u = member
    thumb, photo = HISTORY_DIR / f"test-{uuid.uuid4().hex}.jpg", HISTORY_DIR / f"test-{uuid.uuid4().hex}_photo.jpg"
    thumb.write_bytes(_jpeg()); photo.write_bytes(_jpeg())
    aid = analyses.insert_one({"user_id": u["_id"], "lighting": "standard", "overall_score": 70, "summary": "",
                               "results": {}, "report": {}, "thumb_path": str(thumb), "photo_path": str(photo),
                               "created_at": datetime.now(timezone.utc)}).inserted_id
    assert c.get(f"/api/history/{aid}").get_json()["has_image"] is True
    r = c.get(f"/api/history/{aid}/image")
    assert r.status_code == 200 and r.data == thumb.read_bytes()
    assert c.delete(f"/api/history/{aid}").status_code == 200
    assert not thumb.exists() and not photo.exists()


def test_avatar_replace_keeps_one(member):
    """換頭像時舊的刪掉，資料庫裡同一個會員只留一張頭像；刪頭像後一張都不剩。"""
    c, u = member
    n = lambda: db["files.files"].count_documents({"metadata.owner": u["_id"], "metadata.kind": "avatar"})
    for color in ((255, 0, 0), (0, 0, 255)):
        assert c.put("/api/auth/avatar", data={"avatar": (io.BytesIO(_jpeg(color, (300, 300))), "a.jpg")}).status_code == 200
    assert n() == 1
    got = Image.open(io.BytesIO(c.get("/api/auth/avatar").data)).convert("RGB").getpixel((128, 128))
    assert got[2] > 200 and got[0] < 60                             # 拿到的是第二張 (藍色)
    c.delete("/api/auth/avatar")
    assert n() == 0 and c.get("/api/auth/avatar").status_code == 404


def test_training_image_storage():
    """網站同意提供的照片存進資料庫 (in_db=True)，後台看得到、刪得掉；匯入腳本的照片照舊存本機。"""
    from skinlens.services.analyzer import store_training_image
    face = np.full((60, 50, 3), 120, np.uint8)
    pp = {"face": face, "quality": {}}
    sha_web, sha_local = uuid.uuid4().hex.encode(), uuid.uuid4().hex.encode()
    web = store_training_image(sha_web, pp, {}, "standard", in_db=True)
    loc = store_training_image(sha_local, pp, {}, "standard")
    dw, dl = images.find_one({"_id": web}), images.find_one({"_id": loc})
    try:
        assert "raw_path" not in dw and storage.get(dw["raw_id"]) == sha_web
        assert cv2.imdecode(np.frombuffer(storage.get(dw["processed_id"]), np.uint8), cv2.IMREAD_COLOR).shape == face.shape
        assert "raw_id" not in dl and Path(dl["raw_path"]).parent == UPLOAD_DIR and Path(dl["processed_path"]).parent == PROC_DIR
        ensure_admin()
        adm = app.test_client()
        adm.post("/api/auth/login", json={"email": "admin@test.local", "password": "admin-pass-123"})
        assert adm.get(f"/api/admin/images/{web}/file?kind=raw").data == sha_web
        assert adm.get(f"/api/admin/images/{web}/file").status_code == 200
        assert adm.delete(f"/api/admin/images/{web}").status_code == 200
        assert storage.get(dw["raw_id"]) is None and storage.get(dw["processed_id"]) is None
        assert adm.delete(f"/api/admin/images/{loc}").status_code == 200
        assert not Path(dl["raw_path"]).exists() and not Path(dl["processed_path"]).exists()
    finally:
        for d in (dw, dl):
            storage.remove(d, "raw", "processed")
            images.delete_one({"_id": d["_id"]})
            subjects.delete_one({"_id": d["subject_id"]})


def test_migrate_script(member, monkeypatch):
    """搬移腳本：舊紀錄的本機照片搬進資料庫，路徑換成 _id；本機檔案預設保留；不見的檔案只拿掉路徑。"""
    import migrate_photos_to_db as mig
    c, u = member
    thumb = HISTORY_DIR / f"test-{uuid.uuid4().hex}.jpg"
    thumb.write_bytes(_jpeg())
    gone = HISTORY_DIR / f"test-{uuid.uuid4().hex}_photo.jpg"          # 檔案早就不見了
    aid = analyses.insert_one({"user_id": u["_id"], "lighting": "standard", "overall_score": 70, "summary": "",
                               "results": {}, "report": {}, "thumb_path": str(thumb), "photo_path": str(gone),
                               "created_at": datetime.now(timezone.utc)}).inserted_id
    try:
        monkeypatch.setattr(sys, "argv", ["migrate", "--dry-run"])
        mig.main()
        assert "thumb_path" in analyses.find_one({"_id": aid})              # 試跑不寫入
        monkeypatch.setattr(sys, "argv", ["migrate"])
        mig.main()
        d = analyses.find_one({"_id": aid})
        assert "thumb_path" not in d and "photo_path" not in d and "photo_id" not in d
        assert storage.get(d["thumb_id"]) == thumb.read_bytes() and thumb.exists()   # 本機檔案保留
        assert c.get(f"/api/history/{aid}/image").data == thumb.read_bytes()
        mig.main()                                                            # 再跑一次：不會重複搬
        assert db["files.files"].count_documents({"_id": d["thumb_id"]}) == 1
    finally:
        thumb.unlink(missing_ok=True)

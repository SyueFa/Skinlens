"""把舊版存在本機 data/ 的網站使用者照片搬進資料庫 (GridFS，見 skinlens/storage.py)。

搬哪些：
  analyses  會員紀錄的原圖 photo_path、縮圖 thumb_path → photo_id、thumb_id
  users     頭像 data/avatars/<會員 id>.jpg → avatar_id
  images    網站上「同意提供訓練資料」的照片 (source = upload) raw_path、processed_path → raw_id、processed_id
不搬：匯入的公開資料集訓練照片 (FFHQ-Wrinkle、Kaggle 等，source 不是 upload)，約 1.4 GB，留在本機。

重複執行沒關係 (已經搬過的會跳過)。本機檔案預設保留當備份；確認網站正常後可以加 --delete-local 刪掉。
本機檔案已經不見的，只把資料庫裡的路徑拿掉 (網站本來就讀不到)。

用法：uv run python scripts/migrate_photos_to_db.py [--dry-run] [--delete-local]
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from skinlens import storage  # noqa: E402
from skinlens.config import AVATAR_DIR, MONGO_URI, MONGO_DB  # noqa: E402
from skinlens.db import analyses, users, images, oid  # noqa: E402

WEB_SOURCE = "upload"       # analyzer.store_training_image 的預設來源 = 網站上同意提供的照片


def move(coll, doc, keys, kind, owner, a, stat):
    """doc 的 <key>_path 檔案 → GridFS，寫入 <key>_id、拿掉 <key>_path。"""
    upd, unset, done = {}, {}, []
    for k in keys:
        p = doc.get(k + "_path")
        if not p or doc.get(k + "_id"):
            continue
        f = Path(p)
        if f.exists():
            if not a.dry_run:
                upd[k + "_id"] = storage.put(f.read_bytes(), kind.get(k, k), owner)
            done.append(f)
            stat["moved"] += 1
        else:
            stat["missing"] += 1
        unset[k + "_path"] = ""
    if (upd or unset) and not a.dry_run:
        coll.update_one({"_id": doc["_id"]}, {"$set": upd, "$unset": unset} if upd else {"$unset": unset})
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只列出會搬什麼，不寫入")
    ap.add_argument("--delete-local", action="store_true", help="搬完刪掉本機檔案")
    a = ap.parse_args()
    host = MONGO_URI.split("@")[-1]          # 不印帳號密碼
    print(f"資料庫：{host} / {MONGO_DB}{' (試跑，不寫入)' if a.dry_run else ''}")
    stat = {"moved": 0, "missing": 0}
    local = []

    q = {"$or": [{"photo_path": {"$exists": True}}, {"thumb_path": {"$exists": True}}]}
    for d in analyses.find(q):
        local += move(analyses, d, ("photo", "thumb"), {}, d.get("user_id"), a, stat)
    print(f"會員紀錄：搬了 {stat['moved']} 張，檔案已不見 {stat['missing']} 張")

    n0 = stat["moved"]
    for f in sorted(AVATAR_DIR.glob("*.jpg")):
        u = users.find_one({"_id": oid(f.stem)})
        if not u or u.get("avatar_id"):
            continue
        if not a.dry_run:
            users.update_one({"_id": u["_id"]}, {"$set": {"avatar_id": storage.put(f.read_bytes(), "avatar", u["_id"]),
                                                          "avatar_ver": u.get("avatar_ver") or 1}})
        local.append(f)
        stat["moved"] += 1
    print(f"頭像：搬了 {stat['moved'] - n0} 張")

    n0, m0 = stat["moved"], stat["missing"]
    for d in images.find({"source": WEB_SOURCE, "$or": [{"raw_path": {"$exists": True}}, {"processed_path": {"$exists": True}}]}):
        local += move(images, d, ("raw", "processed"), {}, None, a, stat)
    print(f"網站同意提供的訓練照片：搬了 {stat['moved'] - n0} 張，檔案已不見 {stat['missing'] - m0} 張")

    if a.delete_local and not a.dry_run:
        for f in local:
            f.unlink(missing_ok=True)
        print(f"刪掉本機檔案 {len(local)} 個")
    elif local:
        print(f"本機檔案保留 {len(local)} 個當備份；確認網站正常後可以加 --delete-local 刪掉")


if __name__ == "__main__":
    main()

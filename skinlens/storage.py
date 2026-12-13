"""網站使用者的照片存在 MongoDB 的 GridFS (bucket「files」：files.files + files.chunks)，和資料庫在同一個地方。
資料庫放在 MongoDB Atlas 時照片也跟著上線：換電腦、部署到雲端或重新部署都不會不見。

存在這裡的照片 (metadata.kind)：
  photo      會員紀錄的原圖 (analyses.photo_id；依 EXIF 轉正後重新存成 JPEG，不留 EXIF / GPS)
  thumb      會員紀錄的臉部縮圖 (analyses.thumb_id)
  avatar     會員頭像 256×256 (users.avatar_id)
  raw        網站上「同意提供訓練資料」的原圖 (images.raw_id)
  processed  同上，前處理後的臉部影像 (images.processed_id)

不在這裡的：匯入公開資料集的訓練照片 (scripts/import_*.py) 留在本機 data/uploads、data/processed
(images.raw_path、processed_path)，約 1.4 GB，放不進 Atlas 免費方案的 512 MB。
舊版存在本機的照片 (analyses.photo_path、thumb_path) 讀取時照樣相容；用 scripts/migrate_photos_to_db.py 搬上來。
"""
from pathlib import Path

import gridfs

from .db import db, oid

bucket = gridfs.GridFSBucket(db, bucket_name="files")


def put(data: bytes, kind: str, owner=None) -> object:
    """存一張 JPEG，回傳檔案 _id。owner：會員 _id (刪帳號資料時好查)。"""
    return bucket.upload_from_stream(f"{kind}.jpg", data, metadata={"kind": kind, "owner": owner,
                                                                    "contentType": "image/jpeg"})


def get(file_id):
    """讀照片；沒有這個檔案回傳 None。"""
    fid = oid(file_id)
    if not fid:
        return None
    try:
        return bucket.open_download_stream(fid).read()
    except gridfs.errors.NoFile:
        return None


def delete(file_id):
    fid = oid(file_id)
    if fid:
        try:
            bucket.delete(fid)
        except gridfs.errors.NoFile:
            pass


def read(doc, key):
    """紀錄或訓練照片的影像：新的存在 GridFS (<key>_id)，舊的是本機檔案 (<key>_path)。都沒有回傳 None。"""
    if doc.get(key + "_id"):
        return get(doc[key + "_id"])
    p = doc.get(key + "_path")
    if p and Path(p).exists():
        return Path(p).read_bytes()
    return None


def has(doc, key):
    return bool(doc.get(key + "_id")) or bool(doc.get(key + "_path") and Path(doc[key + "_path"]).exists())


def remove(doc, *keys):
    """刪掉紀錄或訓練照片的影像 (GridFS 的和舊版本機檔案都刪)。"""
    for k in keys:
        if doc.get(k + "_id"):
            delete(doc[k + "_id"])
        if doc.get(k + "_path"):
            Path(doc[k + "_path"]).unlink(missing_ok=True)

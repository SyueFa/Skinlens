"""把本機 MongoDB 的資料搬到 .env 裡 MONGO_URI 指定的線上資料庫 (MongoDB Atlas)。

用法 (在專案根目錄執行)：
  uv run python scripts/migrate_to_atlas.py                 只列出兩邊有哪些資料，不改任何東西
  uv run python scripts/migrate_to_atlas.py --drop 名稱 ... 刪掉線上的這些資料庫 (刪了救不回來)
  uv run python scripts/migrate_to_atlas.py --copy          把本機的資料庫複製到線上 (線上同名資料庫必須是空的)

來源預設是本機 mongodb://localhost:27017，可以用 --source 改。
資料庫名稱用 .env 的 MONGO_DB (預設 skinlens)。索引一起複製，帳號密碼不會印出來。
網站使用者的照片 (會員紀錄、頭像) 存在資料庫的 GridFS (files.files、files.chunks)，會一起搬；
匯入的公開資料集訓練照片在本機 data/uploads、data/processed，不會被搬 (放不進 Atlas 免費方案)。
舊版存在本機 data/history、data/avatars 的照片，先在本機執行 scripts/migrate_photos_to_db.py 搬進資料庫再複製。
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pymongo import MongoClient  # noqa: E402
from skinlens.config import MONGO_URI, MONGO_DB  # noqa: E402

SYSTEM_DBS = {"admin", "local", "config"}
BATCH = 500


def hide_password(uri):
    return re.sub(r"//([^:/@]+):[^@]+@", r"//\1:****@", uri)


def is_local(uri):
    return any(h in uri for h in ("localhost", "127.0.0.1", "[::1]"))


def summary(client, title):
    print(f"\n=== {title}")
    names = [n for n in client.list_database_names() if n not in SYSTEM_DBS]
    if not names:
        print("  (沒有資料庫)")
    for name in names:
        db = client[name]
        cols = sorted(db.list_collection_names())
        total = sum(db[c].estimated_document_count() for c in cols)
        print(f"  資料庫 {name}：{len(cols)} 個集合，共 {total} 筆")
        for c in cols:
            print(f"      {c}: {db[c].estimated_document_count()} 筆")
    return names


def copy_db(src_db, dst_db):
    if dst_db.list_collection_names():
        sys.exit(f"線上的 {dst_db.name} 已經有資料，為了避免覆蓋，先用 --drop {dst_db.name} 清掉再搬。")
    for info in src_db.list_collections():
        if info.get("type", "collection") != "collection" or info["name"].startswith("system."):
            continue
        name = info["name"]
        options = {k: v for k, v in info.get("options", {}).items() if k in ("collation", "validator", "validationLevel", "validationAction", "capped", "size", "max")}
        dst = dst_db.create_collection(name, **options)
        src = src_db[name]
        # 索引 (_id 以外)
        for idx_name, idx in src.index_information().items():
            if idx_name == "_id_":
                continue
            keys = idx.pop("key")
            idx.pop("v", None)
            idx.pop("ns", None)
            dst.create_index(keys, name=idx_name, **idx)
        n, batch = 0, []
        for doc in src.find():
            batch.append(doc)
            if len(batch) >= BATCH:
                dst.insert_many(batch, ordered=False)
                n += len(batch)
                batch = []
        if batch:
            dst.insert_many(batch, ordered=False)
            n += len(batch)
        ok = "OK" if dst.count_documents({}) == src.count_documents({}) else "數量不符！"
        print(f"  {name}: 複製 {n} 筆 {ok}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", default="mongodb://localhost:27017", help="本機資料庫位址")
    p.add_argument("--drop", nargs="+", metavar="DB", help="刪掉線上的這些資料庫")
    p.add_argument("--copy", action="store_true", help=f"把本機的 {MONGO_DB} 複製到線上")
    args = p.parse_args()

    if is_local(MONGO_URI):
        sys.exit(".env 的 MONGO_URI 還是本機位址，請先改成 Atlas 的連線字串。")

    print(f"本機 (來源)：{args.source}  資料庫 {MONGO_DB}")
    print(f"線上 (目的)：{hide_password(MONGO_URI)}")
    src = MongoClient(args.source, serverSelectionTimeoutMS=5000, tz_aware=True)
    dst = MongoClient(MONGO_URI, serverSelectionTimeoutMS=15000, tz_aware=True)

    if args.drop:
        for name in args.drop:
            if name in SYSTEM_DBS:
                print(f"  跳過系統資料庫 {name}")
                continue
            dst.drop_database(name)
            print(f"  已刪除線上資料庫 {name}")

    if args.copy:
        print(f"\n複製 {MONGO_DB} ...")
        copy_db(src[MONGO_DB], dst[MONGO_DB])

    summary(src, "本機")
    summary(dst, "線上 (Atlas)")


if __name__ == "__main__":
    main()

"""端對端測試：用 Flask test client 跑過所有頁面與 API。使用獨立的測試資料庫，不影響正式資料。
執行：uv run python -m pytest -q tests  (或 uv run python tests/test_app.py)"""
import os, sys, glob, io
from pathlib import Path
from PIL import Image as PILImage
os.environ["MONGO_DB"] = "skinlens_test"
os.environ["ADMIN_EMAIL"] = "admin@test.local"
os.environ["ADMIN_PASSWORD"] = "admin-pass-123"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from skinlens.db import client
client.drop_database("skinlens_test")
from skinlens import create_app

FACE = sorted(glob.glob(r"D:/code/visia/data/processed/*.jpg"))[0]
app = create_app()
app.testing = True


def check(cond, msg):
    print(("  ok  " if cond else "  FAIL ") + msg)
    if not cond:
        check.failed += 1
check.failed = 0


def run():
    c = app.test_client()
    print("[頁面 - 未登入]")
    for p in ["/", "/knowledge", "/about", "/login", "/register"]:
        check(c.get(p).status_code == 200, f"GET {p} 200")
    for p in ["/history", "/account", "/admin"]:
        r = c.get(p)
        check(r.status_code == 302 and "/login" in r.headers["Location"], f"GET {p} 未登入 → 導向登入")
    check(c.get("/nope").status_code == 404, "不存在頁面 404")
    check(c.get("/api/history").status_code == 401, "API 未登入 401")
    check(c.get("/api/admin/stats").status_code == 401, "後台 API 未登入 401")
    check(c.get("/api/knowledge").get_json()["indicators"]["wrinkles"]["name"] == "皺紋", "知識庫中文正常")

    print("[分析 - 未登入]")
    check(c.post("/api/analyze", data={}).status_code == 400, "沒附檔案 400")
    r = c.post("/api/analyze", data={"file": (io.BytesIO(b"not an image"), "x.jpg")})
    check(r.status_code == 422, f"非圖片檔 422 ({r.status_code} {r.get_json()})")
    blank = io.BytesIO()
    PILImage.new("RGB", (640, 480), (180, 170, 160)).save(blank, "JPEG"); blank.seek(0)
    r = c.post("/api/analyze", data={"file": (blank, "blank.jpg")})
    check(r.status_code == 422 and "偵測不到臉部" in r.get_json()["error"], f"沒有臉的圖片 422 + 提示 ({r.status_code} {r.get_json()})")
    r = c.post("/api/analyze", data={"file": (open(FACE, "rb"), "face.jpg"), "age": "30"})
    d = r.get_json()
    check(r.status_code == 200 and len(d["indicators"]) == 6 and d["unavailable"], f"一般光源分析 6 項可見光指標 + UV 提示 ({r.status_code})")
    check(d["analysis_id"] is None and d["saved_to_history"] is False, "未登入未同意 → 不存")
    w = next(i for i in d["indicators"] if i["key"] == "wrinkles")
    from skinlens.analysis import wrinkle_seg
    expect = "ai_seg" if wrinkle_seg.available() else "model"
    check(w["source"] == expect, f"皺紋計分來源 = {expect} ({w['source']})")
    check(w["source"] != "ai_seg" or w["overlay"].startswith("data:image/jpeg"), "AI 皺紋線標示圖")
    check(not d["notices"] and not any(i["experimental"] for i in d["indicators"]), "一般光源沒有實驗性提示")
    r = c.post("/api/analyze", data={"file": (open(FACE, "rb"), "face.jpg"), "lighting": "uv"})
    d = r.get_json()
    check(r.status_code == 200 and sorted(i["key"] for i in d["indicators"]) == ["porphyrins", "uv_spots"],
          "UV 光源只分析紫外線色斑、紫質")
    check(all(i["experimental"] for i in d["indicators"]) and "實驗性" in d["notices"][0], "UV 結果標示實驗性 + 提醒")

    print("[會員]")
    check(c.post("/api/auth/register", json={"email": "bad", "password": "12345678"}).status_code == 400, "Email 格式錯 400")
    check(c.post("/api/auth/register", json={"email": "a@b.co", "password": "123"}).status_code == 400, "密碼太短 400")
    r = c.post("/api/auth/register", json={"email": "user@test.local", "password": "password1", "name": "小明"})
    check(r.status_code == 200 and r.get_json()["user"]["name"] == "小明", "註冊成功並登入")
    check(c.post("/api/auth/register", json={"email": "USER@test.local", "password": "password1"}).status_code == 409, "重複 Email 409 (不分大小寫)")
    check(c.put("/api/auth/profile", json={"age": 28, "gender": "F", "skin_type": "oily"}).status_code == 200, "更新個人資料")
    check(c.put("/api/auth/profile", json={"age": 300}).status_code == 400, "年齡超出範圍 400")
    for p in ["/history", "/account"]:
        check(c.get(p).status_code == 200, f"GET {p} 登入後 200")
    check(c.get("/admin").status_code == 302, "一般會員進後台 → 導回")
    check(c.get("/api/admin/stats").status_code == 403, "一般會員後台 API 403")

    print("[歷史紀錄]")
    ids = []
    for _ in range(2):
        r = c.post("/api/analyze", data={"file": (open(FACE, "rb"), "face.jpg")})
        d = r.get_json()
        check(r.status_code == 200 and not d["saved_to_history"] and d["can_save"] and d["save_token"],
              "登入分析 → 先不存，給儲存用的簽章")
        s = c.post("/api/history", data={"token": d["save_token"], "file": (open(FACE, "rb"), "face.jpg")})
        check(s.status_code == 201, "按「存到我的紀錄」→ 存入")
        ids.append(s.get_json()["id"])
    h = c.get("/api/history").get_json()
    check(len(h) == 2 and "wrinkles" in h[0]["scores"], f"紀錄列表 2 筆 ({len(h)})")
    check(h[0]["absolute"]["spots"]["unit"] == "%" and h[0]["absolute"]["pores"]["unit"] == "個/cm²",
          "紀錄列表有量測值 (VISIA 絕對分數)")
    from skinlens.analysis import wrinkle_seg
    if wrinkle_seg.available():   # 皺紋長度沒有 raw 可以補：要真的在存檔時寫進紀錄才會有
        check((h[0]["absolute"]["wrinkles"] or {}).get("unit") == "mm", "存檔時有寫入量測值 (皺紋長度 mm)")
    det = c.get(f"/api/history/{ids[0]}").get_json()
    check(det["has_image"] and "overlay" not in det["indicators"][0], "紀錄詳情 (不含 base64 圖)")
    check(c.get(f"/api/history/{ids[0]}/image").status_code == 200, "紀錄照片可讀")
    check(c.get(f"/history/{ids[0]}").status_code == 200, "報告頁 200")
    check(c.get("/api/history/zzz").status_code == 404, "錯誤 id 404")

    other = app.test_client()
    other.post("/api/auth/register", json={"email": "other@test.local", "password": "password2"})
    check(other.get(f"/api/history/{ids[0]}").status_code == 404, "別人看不到我的紀錄")
    check(other.delete(f"/api/history/{ids[0]}").status_code == 404, "別人刪不掉我的紀錄")

    check(c.delete(f"/api/history/{ids[0]}").status_code == 200, "刪除單筆")
    check(len(c.get("/api/history").get_json()) == 1, "剩 1 筆")
    check(c.delete("/api/history").get_json()["deleted"] == 1, "刪除全部")
    c.post("/api/auth/logout")
    check(c.get("/api/auth/me").get_json()["user"] is None, "登出")

    print("[同意存入訓練資料]")
    r = c.post("/api/analyze", data={"file": (open(FACE, "rb"), "face.jpg"), "consent": "true"})
    check(r.get_json()["analysis_id"] is not None, "勾同意 → 存入")

    print("[後台]")
    check(c.post("/api/auth/login", json={"email": "admin@test.local", "password": "wrong"}).status_code == 401, "管理員密碼錯 401")
    check(c.post("/api/auth/login", json={"email": "admin@test.local", "password": "admin-pass-123"}).status_code == 200, "管理員登入")
    check(c.get("/admin").status_code == 200, "後台頁 200")
    s = c.get("/api/admin/stats").get_json()
    check(s["images"] == 1 and s["users"] == 3, f"統計 ({s['images']} 照片, {s['users']} 會員)")
    imgs = c.get("/api/admin/images").get_json()
    iid = imgs["items"][0]["id"]
    check(c.get(f"/api/admin/images/{iid}/file").status_code == 200, "照片檔可讀")
    check(c.post("/api/admin/annotations", json={"image_id": iid, "items": [{"indicator": "spots", "severity": 9}]}).status_code == 400, "嚴重度超出 400")
    r = c.post("/api/admin/annotations", json={"image_id": iid, "items": [{"indicator": "spots", "severity": 2}, {"indicator": "pores", "severity": 1}]})
    check(r.status_code == 200 and r.get_json()["saved"] == 2, "儲存標註")
    check(c.get("/api/admin/images?unlabeled=true").get_json()["total"] == 0, "未標註篩選")
    t = c.post("/api/admin/train").get_json()
    check(t["trained"] is False and "樣本不足" in t["metrics"]["spots"]["status"], "樣本不足不上線")
    check(len(c.get("/api/admin/models").get_json()) == 1, "訓練紀錄")
    csv = c.get("/api/admin/export.csv")
    check(csv.status_code == 200 and b"label_spots" in csv.data, "匯出 CSV")

    print("[逐顆病灶標註]")
    check(c.get("/admin/lesions").status_code == 200, "病灶標註頁 200")
    check(c.get(f"/api/admin/lesions/{iid}?indicator=wrinkles").status_code == 400, "不能逐顆標註的指標 400")
    r = c.get(f"/api/admin/lesions/{iid}?indicator=spots")
    lj = r.get_json()
    check(r.status_code == 200 and lj["image"].startswith("data:image/png") and len(lj["size"]) == 2 and not lj["saved"],
          f"候選點 ({len(lj.get('candidates', []))} 個)")
    cands = [dict(p, label="yes" if i % 2 == 0 else "no") for i, p in enumerate(lj["candidates"])]
    added = [{"x": 100.0, "y": 120.0, "r": 3}]
    check(c.post("/api/admin/lesions", json={"image_id": iid, "indicator": "spots", "candidates": cands}).status_code == 400,
          "缺尺寸 400")
    r = c.post("/api/admin/lesions", json={"image_id": iid, "indicator": "spots", "size": lj["size"],
                                           "candidates": cands, "added": added})
    st = r.get_json().get("stats", {})
    check(r.status_code == 200 and st["yes"] == (len(cands) + 1) // 2 and st["missed"] == 1, f"儲存病灶標註 {st}")
    again = c.get(f"/api/admin/lesions/{iid}?indicator=spots").get_json()
    check(again["saved"] and again["added"] == added and [p["label"] for p in again["candidates"]] == [p["label"] for p in cands],
          "重新讀取 → 載入已存的標註")
    check(len(c.get("/api/admin/lesions").get_json()) == 1, "已標註清單")
    ev = c.get("/api/admin/lesions/eval").get_json()
    sp = ev.get("spots", {})
    # 演算法沒改：偵測結果 = 原候選點，標「是」的全部對到；補的那顆沒找到
    check(sp.get("images") == 1 and sp["tp"] == st["yes"] and sp["truth"] == st["yes"] + 1, f"評估目前演算法 {sp}")

    check(c.delete(f"/api/admin/images/{iid}").status_code == 200, "刪除照片")
    check(c.get("/api/admin/stats").get_json()["images"] == 0, "照片已刪")
    check(len(c.get("/api/admin/lesions").get_json()) == 0, "刪照片時一併刪除病灶標註")

    client.drop_database("skinlens_test")
    print(f"\n{'全部通過' if not check.failed else f'失敗 {check.failed} 項'}")
    return check.failed


def test_hayashi():
    """Hayashi 痤瘡分級：每半臉痘痘數 → 等級 → 0–100 嚴重度 (等級對齊 5 級，每 20 分一級，等級內線性)。"""
    from skinlens.analysis import acne_seg as A
    t1, t2, t3 = A.conf()["hayashi_cuts"]
    assert A.hayashi_grade(0) == 0 and A.hayashi_severity(0) == 0
    assert A.hayashi_grade(1) == 1 and 20 <= A.hayashi_severity(1) < 40           # 輕度
    assert A.hayashi_grade(t1) == 1 and A.hayashi_severity(t1) == 40.0             # 切點本身還在下一級的下緣
    assert A.hayashi_grade(t1 + 1) == 2 and 40 <= A.hayashi_severity(t1 + 1) < 60  # 中度
    assert A.hayashi_grade(t2 + 1) == 3 and 60 <= A.hayashi_severity(t2 + 1) < 80  # 重度
    assert A.hayashi_grade(t3 + 1) == 4 and 80 <= A.hayashi_severity(t3 + 1) <= 100
    assert A.hayashi_severity(10 * t3) == 100.0                                     # 上限
    sev = [A.hayashi_severity(n) for n in range(0, 3 * t3)]
    assert all(b >= a for a, b in zip(sev, sev[1:]))                                # 痘痘越多分數不會變低


def test_visia_numbers():
    """VISIA 三種數字：量測值帶單位、皺紋用長度 mm、分數依據；舊紀錄沒存 absolute 時用 raw 補 (皺紋不補)。"""
    import numpy as np
    from skinlens.analysis import indicators as I
    from skinlens.services import analyzer as A
    from skinlens.routes.api import _absolute
    assert A.absolute("spots", {"raw": 1.234}) == {"name": "斑點面積", "value": 1.23, "unit": "%"}
    assert A.absolute("wrinkles", {"raw": 0.01}) is None                          # 沒有 AI 長度就不顯示
    assert A.absolute("wrinkles", {"raw": 0.01, "length_mm": 52.3})["unit"] == "mm"
    red = {"acne_method": "ai", "severity_hayashi": 45, "severity_area": 30, "source": "heuristic"}
    assert A.score_basis("red_areas", red) == "Hayashi 痤瘡分級"
    assert A.score_basis("red_areas", {**red, "severity_hayashi": 10}) == "族群校準"
    assert A.score_basis("wrinkles", {"method": "unet", "source": "ai_seg"}) == "人工標註校準"
    assert A.score_basis("red_areas", {**red, "rasi": {"total": 4.0}}).startswith("仿 RASI")
    assert _absolute("pores", {"raw": 12.5})["value"] == 12.5 and _absolute("wrinkles", {"raw": 0.01}) is None
    m = np.zeros((100, 100), bool)
    m[50, 10:60] = True                                                             # 50 px 的橫線
    m[np.arange(10, 40), np.arange(10, 40)] = True                                  # 30 步斜線 ≈ 41 px
    L = I._length_mm(m, {"ipd": 63.0})                                              # 每公釐 1 px
    assert abs(L - (49 + 29 * np.sqrt(2))) < 3, L


def test_personal_advice():
    """個人化建議依病灶類型分流；照片品質警告對應到受影響的指標；優先改善依贏過 % 排、僅供參考的排後面。"""
    from skinlens.analysis.knowledge import personal_advice, quality_notes
    from skinlens.services.analyzer import _priorities
    red = personal_advice("red_areas", {"inflamed_spots": 20, "diffuse_pct": 1.0, "vessel_pct": 0.5, "by_region": {}})
    assert len(red) == 2 and "發炎" in red[0][0] and "血管" in red[1][0]            # 發炎紅點 + 血管，沒有大片泛紅
    assert "紅色" in personal_advice("spots", {"brown_count": 2, "red_count": 9, "by_region": {}})[0][0]
    assert personal_advice("red_areas", {"inflamed_spots": 1, "diffuse_pct": 0, "vessel_pct": 0, "by_region": {}}) == []
    wr = personal_advice("wrinkles", {"by_region": {"forehead": 200, "nasolabial": 300}})
    assert "表情紋" in wr[0][0] and "靜態紋" in wr[1][0]
    q = quality_notes(["影像模糊，細紋與毛孔可能偵測不準", "臉上反光較多 (油光或過曝，占皮膚 15%)"])
    assert set(q) == {"wrinkles", "texture", "pores", "brown_spots", "red_areas"}     # 反光警告裡的「過曝」不能誤觸
    assert quality_notes(["連拍 3 張中有 1 張比較模糊 (可能晃到)，沒有計入分數"]) == {}  # 沒計分的那張不影響
    ind = lambda k, sev, rel, lv=3: {"key": k, "name": k, "level": lv, "level_name": "明顯", "severity": sev, "percentile": 50,
                                     "experimental": False, "reliability": [rel, "", ""], "personal": [], "advice": ["a"]}
    pr = _priorities([ind("pores", 90, "reference"), ind("spots", 62, "partial"), ind("red", 75, "verified"),
                      ind("ok", 30, "verified", lv=1)])
    assert [p["key"] for p in pr] == ["red", "spots", "pores"]                     # 分數低的先；等級輕微的不列；毛孔最嚴重但僅供參考排最後
    assert pr[0]["why"] == "25 分" and "贏過" not in "".join(p["why"] for p in pr)  # 不顯示族群百分位


def test_lesion_match():
    """病灶比對：一對一配對；沒對到答案、但對到「還沒看過的候選點」的偵測結果不計入正確率。"""
    from skinlens.services import lesions as L
    truth = [{"x": 10, "y": 10, "r": 1.5}, {"x": 40, "y": 5, "r": 2}]
    preds = [{"x": 11, "y": 10}, {"x": 11.5, "y": 10.5}, {"x": 30, "y": 30}, {"x": 60, "y": 60}]
    assert L.match(preds, truth) == (1, 4, 2)                       # 兩個偵測都靠近同一個答案，只算一次
    assert L.match(preds, truth, [{"x": 30, "y": 30, "r": 2}]) == (1, 3, 2)
    doc = {"candidates": [{"label": "yes"}, {"label": "no"}, {"label": None}], "added": [{"x": 1, "y": 1}]}
    assert L.labeling_stats(doc) == {"yes": 1, "no": 1, "unreviewed": 1, "missed": 1, "precision": 0.5, "recall": 0.5}


def test_kaggle_import_helpers():
    """同一張臉的 Roboflow 副本要分到同一組；斑點依定義取暗斑 / 雀斑 / 痘疤最大值。"""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
    from import_kaggle_skin import original_of, labels_of
    assert original_of("oily_8a72f4-Copy_jpg.rf.63a8a6.jpg") == original_of("oily_8a72f4-Copy_jpg.rf.d434fc.jpg")
    assert original_of("normal_new_9bb5e1_jpg.rf.16c11a.jpg") == original_of("dry_9bb5e1_jpg.rf.abc123.jpg")
    lab = labels_of({"dark spots(0-5)": 1.0, "freckles(0-5)": 4.0, "post acne marks(0-5)": 2.0, "Open pores (0-5)": 3.0})
    assert lab["spots"] == 4.0 and lab["brown_spots"] == 1.0 and lab["pores"] == 3.0
    assert labels_of({"pigmentation(0-5)": 3.0})["brown_spots"] == 3.0


def test_all():
    assert run() == 0


if __name__ == "__main__":
    sys.exit(1 if run() else 0)

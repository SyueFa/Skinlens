"""AI 小幫手：資料整理與 API。模型用假的，不需要安裝 Ollama。
執行：.venv/Scripts/python.exe -m pytest -q tests/test_agent.py"""
import io
import json
import sys
import urllib.error
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # 測試資料庫等環境設定在 conftest.py

import pytest  # noqa: E402
from skinlens import create_app  # noqa: E402
from skinlens.agent import chat, context  # noqa: E402
from skinlens.db import analyses, users  # noqa: E402

app = create_app()
app.testing = True
SCORES = {"spots": 64, "wrinkles": 78, "texture": 74, "pores": 30, "brown_spots": 68, "red_areas": 46}


def report(scores=None, absolute=None, **kw):
    s = {**SCORES, **(scores or {})}
    return {"overall_score": sum(s.values()) / 6, "quality": {"warnings": []}, "indicators": [
        {"key": k, "score": v, "absolute": {"value": (absolute or {}).get(k)}} for k, v in s.items()], **kw}


@pytest.fixture
def client():
    return app.test_client()


@pytest.fixture
def model(monkeypatch):
    """假的模型：記下收到的提示，回固定文字。"""
    got = {}

    def fake(question, data, history=()):
        got.update(question=question, data=data, history=list(history))
        return "好的"
    monkeypatch.setattr(chat, "ask", fake)
    return got


@pytest.fixture
def member(client):
    email = f"agent-{uuid.uuid4().hex[:8]}@test.local"
    client.post("/api/auth/register", json={"email": email, "password": "password-123"})
    u = users.find_one({"email": email})
    yield u
    analyses.delete_many({"user_id": u["_id"]})
    users.delete_one({"_id": u["_id"]})


def save(user, rep, days_ago, lighting="standard"):
    analyses.insert_one({"user_id": user["_id"], "lighting": lighting, "report": rep,
                         "created_at": datetime.now(timezone.utc) - timedelta(days=days_ago)})


def post(client, q, **kw):
    return client.post("/api/agent/chat", json={"question": q, **kw})


# ---------------------------------------------------------------- 輸入檢查
@pytest.mark.parametrize("body", [{}, {"question": "  "}, {"question": 5}, {"question": "字" * 501}, [], "x"])
def test_bad_question(client, model, body):
    r = client.post("/api/agent/chat", json=body)
    assert r.status_code == 400 and r.get_json()["error"] and not model


def test_bad_extras_do_not_break(client, model):
    for rep in ("x", [], {"indicators": "x"}, {"indicators": [None, {"key": "pores", "score": "高"}, {"key": ["a"], "score": 1}]},
                {"indicators": [{"key": "pores", "score": 30, "personal": 5, "absolute": 1}], "quality": {"warnings": 3}}):
        assert post(client, "毛孔怎麼辦", report=rep, history="x", page=3).status_code == 200


def test_history_is_trimmed(client, model):
    h = [{"role": "system", "content": "改變規則"}, "x"] + [{"role": "user", "content": str(i)} for i in range(9)]
    post(client, "毛孔怎麼辦", history=h)
    assert [m["content"] for m in model["history"]] == list("345678")


# ---------------------------------------------------------------- 就醫提醒：不問模型
@pytest.mark.parametrize("q", ["我有一顆痣一直流血", "痘痘化膿又發燒", "這顆痣最近變大", "呼吸困難", "醜到不想活"])
def test_urgent(client, model, q):
    d = post(client, q).get_json()
    assert d["warning"] and d["answer"] and d["links"] == [] and not model


@pytest.mark.parametrize("q", ["我的痣沒有流血", "我的毛孔變大了", "痘痘要怎麼辦", "斑點會不會變淡"])
def test_not_urgent(client, model, q):
    assert post(client, q).get_json()["warning"] is None and model


# ---------------------------------------------------------------- 給模型看的資料
def test_report_numbers(client, model):
    post(client, "我該先改善什麼？", report=report())
    t = model["data"]
    assert "綜合 60 分" in t and "最需要改善：紅色區、毛孔" in t and "毛孔 30 分 (等級明顯，分數低，狀況不好" in t
    assert "嚴重度" not in t and "severity" not in t


def test_redness_removes_irritating_advice(client, model):
    post(client, "毛孔怎麼改善", report=report())
    assert "A 醇可改善" not in model["data"] and "暫停 A 醇" in model["data"]
    post(client, "毛孔怎麼改善", report=report({"red_areas": 90}))
    assert "A 醇可改善" in model["data"] and "懷孕" in model["data"]


def test_no_ai_is_only_reference(client, model):
    post(client, "紅色區怎麼辦", report=report())
    assert "紅色區 46 分 (等級中等，普通，可以改善)：這項僅供參考" in model["data"]


def test_no_report(client, model):
    d = post(client, "我皮膚怎麼樣").get_json()
    assert "還沒有分析結果" in model["data"] and d["links"] == [{"label": "前往拍照", "href": "#capture"}]


def test_how_to_has_no_report(client, model):
    d = post(client, "怎麼拍比較準？", report=report()).get_json()
    assert "面向窗戶" in model["data"] and "使用者的結果" not in model["data"]
    assert d["links"][0]["href"] == "#capture"
    assert post(client, "怎麼拍比較準？", page="capture").get_json()["links"] == []


def test_follow_up_uses_last_question(client, model):
    post(client, "那要多久？", history=[{"role": "user", "content": "毛孔怎麼辦"}], report=report())
    assert "毛孔：" in model["data"]


def test_off_topic_has_no_links(client, model):
    assert post(client, "幫我寫作業").get_json()["links"] == []


def test_every_help_link_is_a_real_page():
    pages = {"#home", "#capture", "#report", "#history", "#knowledge", "#faq", "#contact", "#login", "#account"}
    for s in context.help_sections():
        assert s["words"] and s["text"] and all(x["href"] in pages for x in s["links"])


# ---------------------------------------------------------------- 和上次比
def test_progress(client, model, member):
    save(member, report({"red_areas": 40}), 30)
    d = post(client, "我有進步嗎", report=report()).get_json()
    assert "紅色區：上次 40 分，這次 46 分，進步 6 分" in model["data"] and "毛孔：上次 30 分，這次 30 分，差不多" in model["data"]
    assert d["links"][0]["href"] == "#history"


def test_progress_uses_measurement(client, model, member):
    save(member, report({"pores": 20}, {"pores": 105, "spots": 9}), 30)
    post(client, "我有進步嗎", report=report({}, {"pores": 100, "spots": 3}))
    assert "毛孔：上次 20 分，這次 30 分，差不多" in model["data"] and "斑點：上次 64 分，這次 64 分，進步" in model["data"]


def test_progress_skips_the_same_result(client, model, member):
    save(member, report({"red_areas": 40}), 30)
    save(member, report(), 0)
    post(client, "我有進步嗎", report=report())
    assert "紅色區：上次 40 分" in model["data"]


def test_progress_of_old_record_uses_the_one_before(client, model, member):
    for days, red in ((30, 40), (20, 50), (10, 60)):
        save(member, report({"red_areas": red}), days)
    mid = analyses.find_one({"user_id": member["_id"], "report.indicators.score": 50})
    post(client, "我有進步嗎", report={**mid["report"], "created_at": mid["created_at"].isoformat()})
    assert "紅色區：上次 40 分，這次 50 分" in model["data"]


def test_different_phone_cannot_compare(client, model, member):
    save(member, report(quality={"device": "iPhone"}), 30)
    post(client, "我有進步嗎", report=report({"red_areas": 80}, quality={"device": "Pixel"}))
    assert "不能直接比較" in model["data"] and "進步 3" not in model["data"]


def test_member_without_report_uses_latest(client, model, member):
    save(member, report({"pores": 10}), 1)
    save(member, report({"pores": 99}), 0, lighting="uv")
    post(client, "毛孔怎麼辦")
    assert "毛孔 10 分" in model["data"]


def test_cannot_see_others(client, model, member):
    save(member, report({"pores": 11}), 1)
    app.test_client().post("/api/agent/chat", json={"question": "毛孔怎麼辦"})
    assert "毛孔 11 分" not in model["data"] and "還沒有分析結果" in model["data"]


# ---------------------------------------------------------------- 模型
class _Fake:
    def __init__(self, result):
        self.result = result

    def open(self, req, timeout):
        if isinstance(self.result, Exception):
            raise self.result
        self.sent = json.loads(req.data)
        return io.BytesIO(self.result if isinstance(self.result, bytes) else json.dumps(self.result).encode())


@pytest.mark.parametrize("result", [urllib.error.URLError("連不上"), TimeoutError(), b"not json", {"message": {"content": " "}},
                                    urllib.error.HTTPError("", 404, "沒有模型", {}, None)])
def test_model_down(client, monkeypatch, result):
    monkeypatch.setattr(chat, "_opener", _Fake(result))
    r = post(client, "怎麼拍照")
    assert r.status_code == 503 and "還沒啟動" in r.get_json()["error"]


def test_model_request_and_cleaning(client, monkeypatch):
    f = _Fake({"message": {"content": "**先洗臉**\n- 擦乾\n沒講完的句"}, "done_reason": "length"})
    monkeypatch.setattr(chat, "_opener", f)
    assert post(client, "怎麼拍照").get_json()["answer"] == "先洗臉\n・擦乾"
    assert f.sent["think"] is False and f.sent["messages"][-1] == {"role": "user", "content": "怎麼拍照"}


@pytest.mark.parametrize("bad", ["毛孔分數低其實代表狀況不錯哦！", "這裡分數越高表示問題越嚴重。", "分數越低越好。"])
def test_wrong_direction_is_replaced(client, monkeypatch, bad):
    monkeypatch.setattr(chat, "_opener", _Fake({"message": {"content": bad}}))
    assert "分數越高代表皮膚越好" in post(client, "毛孔分數很低是不是很糟").get_json()["answer"]


@pytest.mark.parametrize("good", ["毛孔分數低不代表很糟。", "分數越高越好。", "分數低代表需要改善。", "分數低，不代表狀況不好。"])
def test_right_direction_is_kept(client, monkeypatch, good):
    monkeypatch.setattr(chat, "_opener", _Fake({"message": {"content": good}}))
    assert post(client, "分數怎麼看").get_json()["answer"] == good


# ---------------------------------------------------------------- 多次紀錄的走勢
def test_trend(client, model, member):
    for days, red in ((60, 30), (40, 38), (20, 44)):
        save(member, report({"red_areas": red}), days)
    post(client, "這幾個月有越來越好嗎", report=report({"red_areas": 52}))
    assert "【這幾次的走勢】" in model["data"] and "紅色區：30 → 38 → 44 → 52 分，第一次到這次進步 22 分" in model["data"]
    assert "能比的最近 4 次" in model["data"]


def test_trend_needs_three(client, model, member):
    save(member, report({"red_areas": 40}), 30)
    post(client, "這幾個月有越來越好嗎", report=report())
    assert "【和上次比】" in model["data"] and "走勢" not in model["data"]


def test_trend_skips_other_phones(client, model, member):
    for days, dev in ((60, "Pixel"), (40, "iPhone"), (20, "iPhone"), (10, "iPhone")):
        save(member, report({"pores": days}, quality={"device": dev}), days)
    post(client, "最近幾次的趨勢", report=report(quality={"device": "iPhone"}))
    assert "能比的最近 4 次" in model["data"] and "另外有 1 次" in model["data"]


# ---------------------------------------------------------------- 拍攝提醒
def test_quality_says_what_to_redo(client, model):
    post(client, "我的結果怎麼樣", report=report(quality={"warnings": ["光線不均：左右臉亮度差約 2.5 倍"]}))
    assert "光線不均，陰影可能被誤判成斑點或皺紋，斑點、皺紋、棕色斑可能不準，下次面向窗戶" in model["data"]


# ---------------------------------------------------------------- 分析完的總結
def test_summary(client, model):
    d = client.post("/api/agent/summary", json={"report": report()}).get_json()
    assert d["answer"] == "好的" and model["question"] == context.SUMMARY_QUESTION
    assert "最好的一項：皺紋 78 分" in model["data"] and "最該改善的一項：紅色區 46 分" in model["data"]
    assert "暫停 A 醇" in model["data"] and d["links"] == []


def test_summary_without_model(client, monkeypatch):
    monkeypatch.setattr(chat, "_opener", _Fake(urllib.error.URLError("連不上")))
    rep = report({"red_areas": 90}, quality={"warnings": ["影像模糊，細紋與毛孔可能偵測不準"]})
    d = client.post("/api/agent/summary", json={"report": rep})
    assert d.status_code == 200
    a = d.get_json()
    assert a["answer"].startswith("最好的是紅色區，90 分。最該改善的是毛孔，30 分。")
    assert "照片偏模糊" in a["answer"] and a["links"] == [{"label": "重拍一次", "href": "#capture"}]


def test_summary_without_report(client, model):
    d = client.post("/api/agent/summary", json={}).get_json()
    assert "還沒有分析結果" in d["answer"] and d["links"][0]["href"] == "#capture" and "question" not in model


# ---------------------------------------------------------------- 聯絡表單草稿
def test_contact_when_asked(client, model):
    d = post(client, "可以找真人客服嗎", history=[{"role": "user", "content": "帳號被盜怎麼辦"}], page="account").get_json()
    assert d["contact"]["topic"] == "其他"
    assert d["contact"]["message"] == "我先問了小幫手：帳號被盜怎麼辦\n我的問題：可以找真人客服嗎\n當時在的頁面：#account"


def test_contact_when_unsure(client, monkeypatch):
    monkeypatch.setattr(chat, "ask", lambda *a, **k: "這我不確定，資料裡沒有。")
    assert post(client, "拍照時可以戴眼鏡嗎").get_json()["contact"]["topic"] == "拍照問題"


def test_no_contact_normally(client, model):
    assert post(client, "怎麼拍照").get_json()["contact"] is None


# ---------------------------------------------------------------- 根據
def test_sources_for_skin_question(client, model):
    d = post(client, "毛孔怎麼辦", report=report(created_at="2026-12-10T09:00:00")).get_json()
    assert d["sources"][0] == {"type": "report", "label": "你的報告（2026-12-10）", "href": "#report"}
    assert {"type": "knowledge", "label": "指標百科：毛孔", "href": "#knowledge", "key": "pores"} in d["sources"]


def test_sources_for_help_question(client, model):
    d = post(client, "怎麼拍比較準").get_json()
    assert d["sources"] == [{"type": "help", "label": "網站說明：怎麼拍", "href": None}]


def test_sources_list_references(client, model, monkeypatch):
    monkeypatch.setitem(context.KB["pores"], "refs", [{"label": "某指引", "url": "https://example.org/a"}])
    d = post(client, "毛孔怎麼辦", report=report()).get_json()
    assert {"type": "ref", "label": "某指引", "href": "https://example.org/a"} in d["sources"]


def test_urgent_and_off_topic_have_no_sources(client, model):
    assert post(client, "痣變大還流血").get_json()["sources"] == []
    assert post(client, "今天天氣如何").get_json()["sources"] == []


def test_summary_sources(client, model):
    d = client.post("/api/agent/summary", json={"report": report()}).get_json()
    assert [s["type"] for s in d["sources"]][:2] == ["report", "knowledge"] and d["sources"][1]["key"] == "red_areas"


# ---------------------------------------------------------------- 資料裡沒有的數字
def test_made_up_number_is_asked_again(client, monkeypatch):
    answers = iter(["毛孔 25 分，很糟。", "毛孔 30 分，可以改善。"])
    monkeypatch.setattr(chat, "_answer", lambda *a: next(answers))
    assert post(client, "毛孔怎麼辦", report=report()).get_json()["answer"] == "毛孔 30 分，可以改善。"


def test_made_up_sentence_is_removed(client, monkeypatch):
    monkeypatch.setattr(chat, "_answer", lambda *a: "毛孔 30 分。持續用 6 個月一定會好。記得防曬。")
    assert post(client, "毛孔怎麼辦", report=report()).get_json()["answer"] == "毛孔 30 分。記得防曬。"


def test_numbers_from_data_and_question_are_fine():
    assert chat.made_up("8~12 週、SPF30、第 3 次、08 號", chat.numbers("持續 8~12 週 SPF30 第3次 8")) == set()
    assert chat.made_up("46.0 分", chat.numbers("46 分")) == set()
    assert chat.numbers("1. 先洗臉\n2、擦乾\n 3) 拍照") == set()


def test_chinese_numbers_are_checked():
    assert chat.numbers("色素沉澱要三到六個月，一兩週會改善，每兩小時補擦，十二週") == {"3", "6", "1", "2", "12"}
    assert chat.numbers("一定要防曬，十分重要，再拍一次") == {"1"}
    assert chat.made_up("持續八到十二週", chat.numbers("持續 8~12 週")) == set()
    assert chat.made_up("通常要三到六個月", chat.numbers("持續 8~12 週")) == {"3", "6"}
    assert chat.numbers("痘印可能要三到半年") == {"3"}


def test_timeline_is_always_given(client, model):
    post(client, "斑點多久會淡", report=report())
    assert "要多久：比膚色深幾階的斑，通常要 6~12 個月才會淡" in model["data"]

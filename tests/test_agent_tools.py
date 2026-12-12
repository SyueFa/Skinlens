"""AI 小幫手的成分檢查、給醫師的摘要。模型用假的，不需要安裝 Ollama。"""
import uuid
from datetime import datetime, timezone, timedelta

import pytest
from skinlens import create_app
from skinlens.agent import chat, context, doctor, ingredients
from skinlens.db import analyses, users

app = create_app()
app.testing = True
SCORES = {"spots": 64, "wrinkles": 78, "texture": 74, "pores": 30, "brown_spots": 68, "red_areas": 46}
CALM = {"red_areas": 80}          # 泛紅不嚴重
LIST = ("Aqua (Water), Glycerin, Niacinamide, Retinol, Salicylic Acid, Cetyl Alcohol, Alcohol Denat., Parfum, "
        "Sodium Lactate, Lactobacillus Ferment, 甘油硬脂酸酯")


def report(scores=None, **kw):
    s = {**SCORES, **(scores or {})}
    return {"overall_score": sum(s.values()) / 6, "quality": {"warnings": []},
            "indicators": [{"key": k, "score": v} for k, v in s.items()], **kw}


def rep(scores=None, **kw):
    return context.read_report(report(scores, **kw))


@pytest.fixture
def client():
    return app.test_client()


@pytest.fixture
def model(monkeypatch):
    got = {}

    def fake(question, data, history=()):
        got.update(question=question, data=data)
        return got.get("reply", "好的")
    monkeypatch.setattr(chat, "ask", fake)
    return got


@pytest.fixture
def down(monkeypatch):
    def fake(*a, **k):
        raise chat.AgentDown("沒啟動")
    monkeypatch.setattr(chat, "ask", fake)


@pytest.fixture
def member(client):
    email = f"tools-{uuid.uuid4().hex[:8]}@test.local"
    client.post("/api/auth/register", json={"email": email, "password": "password-123"})
    client.put("/api/auth/profile", json={"age": 30, "gender": "F", "skin_type": "sensitive"})
    u = users.find_one({"email": email})
    yield u
    analyses.delete_many({"user_id": u["_id"]})
    users.delete_one({"_id": u["_id"]})


def save(user, r, days_ago, **q):
    r = dict(r)
    r["quality"] = {**r["quality"], **q}
    analyses.insert_one({"user_id": user["_id"], "lighting": "standard", "report": r,
                         "created_at": datetime.now(timezone.utc) - timedelta(days=days_ago)})


# ------------------------------------------------------------ 成分辨識
def test_find_skips_look_alikes():
    found, unknown = ingredients.find(LIST)
    names = [i["name"] for i, _ in found]
    assert names == ["A 醇類 (維生素 A 衍生物)", "水楊酸 (BHA)", "菸鹼醯胺 (維生素 B3)", "甘油", "香料", "酒精"]
    assert unknown == 6     # 水、Cetyl Alcohol (脂肪醇)、乳酸鈉、乳酸桿菌、甘油硬脂酸酯 都不是


@pytest.mark.parametrize("text,name", [
    ("視黃醇", "A 醇類 (維生素 A 衍生物)"), ("維他命A酸", "A 酸類 (處方 A 酸)"), ("Adapalene", "A 酸類 (處方 A 酸)"),
    ("AHA果酸", "果酸 (AHA)"), ("甘醇酸", "果酸 (AHA)"), ("3-O-Ethyl Ascorbic Acid", "維生素 C"),
    ("傳明酸", "傳明酸"), ("Ceramide NP", "神經醯胺"), ("玻尿酸鈉", "玻尿酸"), ("Linalool", "香料"),
])
def test_find_names(text, name):
    assert [i["name"] for i, _ in ingredients.find(text)[0]] == [name]


def test_aha_word_is_not_retinoid():
    """「AHA酸」裡有「A酸」，不能當成 A 酸。"""
    assert [i["name"] for i, _ in ingredients.find("AHA酸")[0]] == ["果酸 (AHA)"]


# ------------------------------------------------------------ 判斷
def test_red_skin_stops_actives():
    res = ingredients.check(LIST, rep())
    by = {i["name"]: i for i in res["items"]}
    assert res["verdict"] == "stop"
    assert by["A 醇類 (維生素 A 衍生物)"]["verdict"] == "stop" and by["水楊酸 (BHA)"]["verdict"] == "stop"
    assert by["香料"]["verdict"] == "caution" and by["甘油"]["verdict"] == "good"
    assert ingredients.STACK_TIP in res["notes"] and ingredients.PATCH_TEST in res["notes"]
    assert "懷孕或哺乳先問醫師" in res["notes"]


def test_helps_priority():
    res = ingredients.check("Water, Niacinamide", rep({**CALM, "brown_spots": 40}))
    assert res["verdict"] == "good" and "棕色斑" in res["items"][0]["why"]


def test_sensitive_skin_is_cautious():
    res = ingredients.check("Retinol", rep(CALM), skin_type="sensitive")
    assert res["verdict"] == "caution" and "敏感肌" in res["items"][0]["why"]


def test_no_report_does_not_judge():
    res = ingredients.check("Retinol, Parfum")
    assert res["verdict"] == "neutral" and all(i["why"] == "" for i in res["items"])
    assert "還沒有分析結果" in ingredients.data_text(res, None)


# ------------------------------------------------------------ /api/agent/ingredients
def test_ingredients_api(client, model):
    r = client.post("/api/agent/ingredients", json={"text": LIST, "report": report()})
    d = r.get_json()
    assert r.status_code == 200 and d["answer"] == "好的" and d["verdict"] == "stop"
    assert "暫停 A 醇和酸類" in model["data"] and "【使用者的結果】" in model["data"]
    assert d["sources"][0]["type"] == "report" and any(s["type"] == "ref" for s in d["sources"])
    assert d["links"] == []


def test_ingredients_api_without_model(client, down):
    d = client.post("/api/agent/ingredients", json={"text": "Retinol"}).get_json()
    assert d["answer"].startswith("沒有要特別避開的成分") and d["links"][0]["href"] == "#capture"


def test_ingredients_unknown_skips_model(client, model):
    d = client.post("/api/agent/ingredients", json={"text": "Water, Butylene Glycol"}).get_json()
    assert d["verdict"] == "none" and "沒有我認得的成分" in d["answer"] and not model


@pytest.mark.parametrize("body", [{}, {"text": ""}, {"text": 123}, {"text": "x" * 3001}, [1]])
def test_ingredients_bad_input(client, body):
    assert client.post("/api/agent/ingredients", json=body).status_code == 400


# ------------------------------------------------------------ /api/agent/doctor
def test_doctor_guest(client, model):
    model["reply"] = "・兩頰泛紅\n・大約兩週\n- 用了 A 醇後變嚴重"
    d = client.post("/api/agent/doctor", json={"report": report(), "note": "兩頰紅兩週了，用了A醇後變嚴重",
                                                "ingredients": "Retinol, Glycerin"}).get_json()
    titles = [s["title"] for s in d["sections"]]
    assert titles[0] == "基本資料" and titles[1].startswith("最近一次結果") and "變化" not in titles
    # 「泛紅」「大約」不是使用者寫的字 → 那兩行拿掉；整理過的後面附上原文
    assert d["sections"][2]["lines"] == ["用了 A 醇後變嚴重", "原文：兩頰紅兩週了，用了A醇後變嚴重"]
    assert d["note_tidied"]
    assert "含有：A 醇類 (維生素 A 衍生物)、甘油" in d["sections"][3]["lines"]
    assert "紅色區 46 分 (中等)" in d["text"] and "暫停 A 醇和酸類" in d["text"]
    assert d["text"].startswith(doctor.TITLE) and d["warning"] is None


def test_doctor_without_model_keeps_note(client, down):
    d = client.post("/api/agent/doctor", json={"note": "臉頰癢\n晚上比較紅"}).get_json()
    by = {s["title"]: s["lines"] for s in d["sections"]}
    assert by["自己的描述"] == ["臉頰癢", "晚上比較紅"] and not d["note_tidied"]
    assert by["最近一次結果"] == ["還沒有分析結果"]


def test_doctor_urgent_note(client, down):
    d = client.post("/api/agent/doctor", json={"note": "臉上的痣最近變大"}).get_json()
    assert d["warning"] and "皮膚科" in d["warning"]


def test_doctor_member_history(client, model, member):
    save(member, report({"red_areas": 30}), 60, device="我的手機")
    save(member, report({"red_areas": 40}), 30, device="我的手機")
    save(member, report({"red_areas": 50}), 20, device="其他手機")      # 換手機：不列入
    save(member, report(), 1, device="我的手機")
    d = client.post("/api/agent/doctor", json={}).get_json()
    by = {s["title"]: s["lines"] for s in d["sections"]}
    assert "年齡：30 歲" in by["基本資料"] and "性別：女" in by["基本資料"] and "自己判斷的膚質：敏感性" in by["基本資料"]
    ch = by["變化"]
    assert ch[0].startswith("能比的 3 次") and "紅色區：30 → 40 → 46 分" in ch
    assert any("另外有 1 次" in ln for ln in ch)
    assert [s["type"] for s in d["sources"]] == ["report", "history"]


def test_doctor_single_record(client, model, member):
    save(member, report(), 1)
    by = {s["title"]: s["lines"] for s in client.post("/api/agent/doctor", json={}).get_json()["sections"]}
    assert by["變化"] == ["只有這一次的紀錄"]


@pytest.mark.parametrize("body", [{"note": "x" * 501}, {"ingredients": "x" * 3001}])
def test_doctor_bad_input(client, body):
    assert client.post("/api/agent/doctor", json=body).status_code == 400


def test_agent_limit(client, down):
    from skinlens.routes.agent import AGENT_LIMIT
    for _ in range(AGENT_LIMIT.limit):
        client.post("/api/agent/doctor", json={})
    assert client.post("/api/agent/ingredients", json={"text": "Retinol"}).status_code == 429


def test_tidy_drops_made_up_lines():
    note = "額頭脫皮"
    got = doctor.tidy("・部位：額頭\n・症狀：脫皮\n・擦了什麼：洗面乳換新的之後開始\n這我不確定資料夠不夠", note)
    assert got == ["部位：額頭", "症狀：脫皮"]

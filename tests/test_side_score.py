"""側臉計分 (analyzer.score_sides)：比例、缺一側、預設關閉、整條流程。"""
import json
import os
os.environ["MONGO_DB"] = "skinlens_test"

import pytest
from faces import face_photos
from skinlens.agent import context
from skinlens.services import analyzer

KEYS = ("wrinkles", "spots", "brown_spots", "red_areas")
QS = list(range(0, 101, 5))


@pytest.fixture
def on(monkeypatch, tmp_path):
    """打開側臉計分；側臉量測值 x 就是第 x 百分位，對應正臉嚴重度也是 x，方便手算。"""
    f = tmp_path / "side_norms.json"
    f.write_text(json.dumps({"quantiles": QS, "q": {k: QS for k in KEYS}, "method": {k: "m" for k in KEYS}}), encoding="utf-8")
    monkeypatch.setattr(analyzer, "SIDE_NORMS_FILE", f)
    monkeypatch.setattr(analyzer, "SIDE_SCORE", True)
    norms = {"quantiles": QS, "groups": {"all": {"n": 1, "q": {k: QS for k in KEYS}}}}
    monkeypatch.setattr(analyzer, "_load_norms", lambda: norms)


def front(sev=20.0):
    return {k: {"severity": sev} for k in (*KEYS, "pores", "texture")}


def side(name, v, turn=0.5, method="m", **extra):
    return {"side": name, "turn": turn, "yaw": 30.0, **extra,
            "metrics": {k: {"crow": v, "cheek": v, "method": method} for k in KEYS}}


def test_weights(on):
    r = front(20)                                     # 正臉 80 分、左 60 分、右 70 分 → 75.5 分
    assert analyzer.score_sides(r, [side("左臉", 40), side("右臉", 30)])
    for k in KEYS:
        assert r[k]["severity"] == pytest.approx(24.5)
        assert r[k]["side_scores"] == {"front": 80, "left": 60, "right": 70}
    for k in ("pores", "texture"):                    # 這兩項不算側臉
        assert r[k] == {"severity": 20.0}


def test_missing_side_goes_to_front(on):
    r = front(20)
    assert analyzer.score_sides(r, [side("左臉", 40), side("右臉", 90, warning="轉得不夠")])
    assert r["spots"]["severity"] == pytest.approx(0.85 * 20 + 0.15 * 40)
    assert r["spots"]["side_scores"]["right"] is None


def test_same_side_twice_uses_bigger_turn(on):
    for order in (1, -1):
        r = front(20)
        analyzer.score_sides(r, [side("左臉", 40, turn=0.6), side("左臉", 90, turn=0.3)][::order])
        assert r["spots"]["side_scores"]["left"] == 60


@pytest.mark.parametrize("sides", [[], [{"error": "側臉照片偵測不到臉部"}], [side("左臉", 40, method="別的方法")],
                                   [side("左臉", None)], [side("左臉", 40, yaw=15.0)], [side("左臉", 40, yaw=None)]])
def test_unusable_sides_keep_front(on, sides):
    r = front(20)
    assert not analyzer.score_sides(r, sides)
    assert r == front(20)


def test_off_by_default(on, monkeypatch):
    monkeypatch.setattr(analyzer, "SIDE_SCORE", False)
    r = front(20)
    assert not analyzer.score_sides(r, [side("左臉", 40)])
    assert r == front(20)


def test_analyze_end_to_end(on, monkeypatch):
    data = open(face_photos()[0], "rb").read()
    base = analyzer.analyze(data)
    assert base["side_scored"] is False and all(i["side_scores"] is None for i in base["indicators"])
    monkeypatch.setattr(analyzer, "analyze_sides", lambda *_: [side("左臉", 100), side("右臉", 100)])
    for lighting, scored in (("standard", True), ("uv", False)):
        assert analyzer.analyze(data, lighting, sides=[b"x", b"x"])["side_scored"] is scored
    rep = analyzer.analyze(data, sides=[b"x", b"x"])
    for a in base["indicators"]:
        b = next(i for i in rep["indicators"] if i["key"] == a["key"])
        want = 0.7 * a["score"] if a["key"] in KEYS else a["score"]
        assert b["score"] == pytest.approx(want, abs=0.11)
    assert rep["overall_score"] == pytest.approx(sum(i["score"] for i in rep["indicators"]) / 6, abs=0.11)
    assert context.read_report(rep)["side_scored"] is True


def test_assistant_refuses_to_compare_with_and_without_sides():
    ind = [{"key": "spots", "score": 80}]
    a, b = (context.read_report({"indicators": ind, "side_scored": v}) for v in (True, False))
    assert "側臉" in context.progress_text(a, b)
    assert "側臉" not in context.progress_text(a, a)

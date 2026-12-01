"""個人化建議的門檻 (models/advice_calib.json，scripts/calibrate_advice.py 產生)。
執行：.venv/Scripts/python.exe -m pytest -q tests/test_advice.py"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from skinlens.analysis import knowledge as K  # noqa: E402

SUB = {"inflamed", "red_diffuse", "vessel", "brown_diffuse", "brown_focal"}
WR = {"forehead", "glabella", "crow", "under_eye", "nasolabial"}


def test_thresholds_complete_and_positive():
    assert set(K.SUB_TH) == SUB and set(K.WRINKLE_TH) == WR
    assert all(v > 0 for v in [*K.SUB_TH.values(), *K.WRINKLE_TH.values()])   # 門檻是 0 會讓每個人都觸發


@pytest.mark.skipif(not K._ADVICE_FILE.exists(), reason="沒有 models/advice_calib.json")
def test_calib_file_loaded():
    d = json.loads(K._ADVICE_FILE.read_text(encoding="utf-8"))
    assert d["n"] > 30000 and d["percentile"] == 75
    assert K.SUB_TH == d["sub"] and K.WRINKLE_TH == d["wrinkle"]
    # 每項建議在參考族群裡觸發的比例不超過 25% (「比一般人明顯」)，也不能幾乎沒人觸發
    for rate in [*d["sub_trigger_pct"].values(), *d["wrinkle_trigger_pct"].values()]:
        assert 5 <= rate <= 25


def test_advice_triggers_only_above_threshold():
    low = {"inflamed_spots": 0, "diffuse_pct": 0.0, "vessel_pct": 0.0}
    assert K.personal_advice("red_areas", low) == []
    high = {"inflamed_spots": int(K.SUB_TH["inflamed"]), "diffuse_pct": K.SUB_TH["red_diffuse"],
            "vessel_pct": K.SUB_TH["vessel"]}
    assert len(K.personal_advice("red_areas", high)) == 3
    reg = {"forehead": 0, "glabella": 0, "crow_l": 0, "crow_r": 0, "under_eye": 0, "nasolabial": 0}
    assert K.personal_advice("wrinkles", {"by_region": reg}) == []
    reg.update(crow_r=K.WRINKLE_TH["crow"], nasolabial=K.WRINKLE_TH["nasolabial"])
    assert len(K.personal_advice("wrinkles", {"by_region": reg})) == 2


def test_excellent_level_only_acne():
    """等級優良時只提痘痘 (紅色區分數看面積，痘痘多但面積小仍可能是優良)，其他建議都不提。"""
    many = {"inflamed_spots": int(K.SUB_TH["inflamed"]) + 5, "diffuse_pct": 99.0, "vessel_pct": 99.0}
    adv = K.personal_advice("red_areas", many, level=0)
    assert len(adv) == 1 and "發炎紅點" in adv[0][0]
    assert K.personal_advice("red_areas", {**many, "inflamed_spots": 0}, level=0) == []
    reg = {"forehead": 999, "glabella": 999, "crow_l": 999, "crow_r": 999, "under_eye": 999, "nasolabial": 999}
    assert K.personal_advice("wrinkles", {"by_region": reg}, level=0) == []
    assert K.personal_advice("brown_spots", {"diffuse_pct": 99, "count": 99}, level=0) == []

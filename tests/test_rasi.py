"""紅色區混合計分 (仿 RASI)：面積係數級距、分級換算、E / P / T 權重相同、區域權重 0.4 / 0.3 / 0.2 / 0.1。"""
import sys
from pathlib import Path

from pytest import approx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from skinlens.analysis import acne_seg, rasi  # noqa: E402

C = {"erythema": [0.0, 0.5, 0.01], "telangiectasia": [0.0, 0.5, 0.01]}   # 測試用校準：log(值) = 0 → 嚴重度 50


def region(e=0.0, t=0.0, acne_half=0.0, pct=0.0):
    return {"erythema": e, "telangiectasia": t, "acne": 0, "acne_half_face": acne_half, "involved_pct": pct}


def test_extent_and_severity_bands():
    assert [rasi.extent_factor(x) for x in (0, 5, 10, 29.9, 30, 55, 75, 95)] == [0, 1, 2, 2, 3, 4, 5, 6]
    # 原始分級 0 / <3 / 3–6 / 6–11 / 11–20 / ≥20 → 網站 5 級 (每 20 分一級，級內線性)
    assert [rasi.severity(t) for t in (0, 1.5, 3, 6, 11, 20, 46, 72, 90)] == [0, 10, 20, 40, 60, 80, 90, 100, 100]
    sev = [rasi.severity(t / 4) for t in range(0, 300)]
    assert all(b >= a for a, b in zip(sev, sev[1:]))                    # 總分越高嚴重度不會變低


def test_grades():
    assert rasi.grade(0, C["erythema"]) == 0 and rasi.grade(-1, C["erythema"]) == 0   # 沒有 = 0 級
    assert rasi.grade(1.0, C["erythema"]) == 2                          # 嚴重度 50 → 第 2 級
    assert rasi.grade(1e6, C["erythema"]) == 4                          # 封頂 4 級


def test_equal_feature_weights_and_region_weights():
    # 同一區：泛紅 2 級 + 0 + 0 和 0 + 0 + 微血管 2 級，分數一樣 (E、P、T 權重相同)
    e_only = rasi.score({"cheeks": region(e=1.0, pct=35)}, C)
    t_only = rasi.score({"cheeks": region(t=1.0, pct=35)}, C)
    assert e_only["total"] == t_only["total"] == approx(0.4 * 2 * 3)           # 兩頰權重 0.4 × (2) × 面積係數 3
    # 痘痘：半臉等量顆數 → ACNE04 校正的 Hayashi 等級
    t1 = acne_seg.conf()["hayashi_cuts"][0]
    p = rasi.score({"chin": region(acne_half=t1 + 1, pct=35)}, C)
    assert p["regions"]["chin"]["P"] == 2 and p["total"] == approx(0.1 * 2 * 3)
    # 混合：泛紅和痘痘都有 → 加總，比只有其中一種高
    both = rasi.score({"cheeks": region(e=1.0, acne_half=t1 + 1, pct=35)}, C)
    assert both["total"] == approx(0.4 * (2 + 2) * 3) and both["total"] > e_only["total"]
    # 四區權重
    w = {k: rasi.score({k: region(e=1.0, pct=35)}, C)["total"] for k in rasi.REGIONS}
    assert w == {"cheeks": 2.4, "forehead": 1.8, "nose": 1.2, "chin": 0.6}
    assert rasi.score({}, C) == {"total": 0, "severity": 0.0, "regions": {}}

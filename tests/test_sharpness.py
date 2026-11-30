"""毛孔的清晰度校正：log(量測值) − β·log(清晰度)，再族群校準成 0–100。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from skinlens.analysis import sharpness  # noqa: E402

C = {"pores": {"beta": 0.5, "mid": 0.0, "scale": 1.0}}


def test_corrected_and_severity():
    # 清晰度變 4 倍、量測值變 2 倍 (= 4^0.5)：校正後一樣 → 分數一樣 (換清楚的相機不該變差)
    assert abs(sharpness.corrected(2.0, 4.0, 0.5) - sharpness.corrected(1.0, 1.0, 0.5)) < 1e-9
    assert sharpness.severity("pores", 2.0, 4.0, C) == sharpness.severity("pores", 1.0, 1.0, C) == 50.0
    assert sharpness.severity("pores", 4.0, 1.0, C) > 50.0                  # 同樣清晰度下暗點越多越嚴重
    assert sharpness.severity("texture", 1.0, 1.0, C) is None              # 沒校準的指標回傳 None (退回原本計分)
    assert sharpness.corrected(0.0, 0.0, 0.5) == sharpness.corrected(1e-4, 1.0, 0.5)   # 下限，不會 log(0)

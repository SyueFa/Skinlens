"""斑點混合計分：痘疤類仿 PAHPI (數量、大小、深淺)、其他斑點看數量，兩類各佔一半，線性換成 0–100。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from skinlens.analysis import pahpi  # noqa: E402

ONE = [0.0, 0.5, 0.01]                                    # 測試用校準：log(值) = 0 → 嚴重度 50 → 第 2 級
C = {c: {k: ONE for k in pahpi.ITEMS} for c in pahpi.CLASSES}


def spot(cls, d=1.0, z=1.0):
    return {"cls": cls, "d_mm": d, "z": z}


def test_measure():
    m = pahpi.measure([spot("scar", 2.0, 3.0), spot("scar", 4.0, 5.0), spot("other", 1.0, 3.5)])
    assert m["scar"] == {"number": 2.0, "size": 3.0, "intensity": 4.0}      # 數量、直徑中位數、深淺中位數
    assert m["other"] == {"number": 1.0, "size": 1.0, "intensity": 3.5}
    assert pahpi.measure([])["scar"] == {"number": 0.0, "size": 0.0, "intensity": 0.0}


def test_score():
    none = pahpi.score(pahpi.measure([]), C)
    assert none["severity"] == 0.0                                           # 沒有斑點 = 0
    # 數量 1、大小 1、深淺 1 → 每項都是第 2 級 (一半)；兩類權重相同，各佔 50 分
    only_scar = pahpi.score(pahpi.measure([spot("scar")]), C)
    only_other = pahpi.score(pahpi.measure([spot("other", 1e6, 1e6)]), C)    # 其他斑點只看數量：大小、深淺不影響
    assert only_scar["severity"] == only_other["severity"] == 25.0
    assert only_other["grades"]["other"] == {"number": 2}
    both = pahpi.score(pahpi.measure([spot("scar"), spot("other")]), C)
    assert both["severity"] == 50.0
    big = pahpi.score(pahpi.measure([spot("scar", 1e6, 1e6)] * 3 + [spot("other")] * 3), C)
    assert big["grades"]["other"] == {"number": 4} and big["severity"] == 100.0   # 兩類都滿級 = 100 (封頂)
    assert pahpi.score(pahpi.measure([spot("scar")]), None) is None or pahpi.calib() is not None

"""逐顆病灶標註：斑點、棕色斑、毛孔的「正確答案」與找到率 / 正確率。

流程 (後台 /admin/lesions)：
  1. 對一張訓練照片跑完整分析，把指標的病灶遮罩拆成一個個連通區塊 = 候選點 (中心、半徑，臉部座標)
  2. 標註者逐一點「是 / 不是」，漏掉的直接在臉上補點
  3. 存進 lesion_labels：答案 = 確認為「是」的候選點 + 補的點。存的是位置，和演算法版本無關
  4. 演算法改了以後 evaluate() 重跑偵測、和同一份答案比對，算出新版本的找到率 (recall) 與正確率 (precision)
臉部座標來自前處理 (轉正、裁切、縮放到寬 600px)，同一張原圖每次都一樣；size 不同代表前處理改了，該張不比對。
"""
from __future__ import annotations
import base64

import cv2
import numpy as np

from ..db import images, lesion_labels
from .analyzer import extract
from .. import storage

INDICATORS = {"spots": "斑點", "brown_spots": "棕色斑", "pores": "毛孔"}   # 可以一顆一顆數的指標
MATCH_MIN_PX = 4.0       # 比對容許距離：max(答案半徑 × MATCH_R, MATCH_MIN_PX)
MATCH_R = 1.5


def candidates(mask) -> list[dict]:
    """病灶遮罩 → 連通區塊的中心與等面積半徑 (臉部座標)。"""
    n, _, stats, cents = cv2.connectedComponentsWithStats(np.asarray(mask, np.uint8), connectivity=8)
    return [{"x": round(float(cents[i][0]), 1), "y": round(float(cents[i][1]), 1),
             "r": round(float(np.sqrt(stats[i, cv2.CC_STAT_AREA] / np.pi)), 1)} for i in range(1, n)]


def detect(image_doc, indicator):
    """重跑一次完整分析 → (前處理結果, 候選點)。"""
    data = storage.read(image_doc, "raw")
    if not data:
        raise ValueError("找不到這張照片的檔案")
    pp, results, _ = extract(data, image_doc.get("lighting") or "standard")
    return pp, candidates(results[indicator]["mask"])


def face_png_b64(pp):
    ok, buf = cv2.imencode(".png", pp["face"])
    return "data:image/png;base64," + base64.b64encode(buf).decode()


def truth_points(doc):
    """答案 = 確認為「是」的候選點 + 補的點。"""
    return [c for c in doc.get("candidates", []) if c.get("label") == "yes"] + list(doc.get("added", []))


def _pair(preds, targets):
    """一對一配對 (由近到遠)，回傳配對到的偵測結果索引。"""
    pairs = []
    for i, p in enumerate(preds):
        for j, t in enumerate(targets):
            d = float(np.hypot(p["x"] - t["x"], p["y"] - t["y"]))
            if d <= max(t.get("r", 0) * MATCH_R, MATCH_MIN_PX):
                pairs.append((d, i, j))
    used_p, used_t = set(), set()
    for d, i, j in sorted(pairs):
        if i not in used_p and j not in used_t:
            used_p.add(i); used_t.add(j)
    return used_p


def match(preds, truth, unknown=()):
    """偵測結果和答案一對一配對。回傳 (配對成功數, 計入的偵測數, 答案數)。
    unknown：標註者還沒看過的候選點。沒對到答案、但對到這些點的偵測結果不知道對錯，不計入正確率。"""
    hit = _pair(preds, truth)
    rest = [p for i, p in enumerate(preds) if i not in hit]
    ignored = len(_pair(rest, list(unknown))) if unknown else 0
    return len(hit), len(preds) - ignored, len(truth)


def labeling_stats(doc):
    """標註當下那版演算法的表現：正確率 = 是 / (是 + 不是)，找到率 = 是 / (是 + 漏掉補上的)。"""
    c = doc.get("candidates", [])
    yes, no = sum(x.get("label") == "yes" for x in c), sum(x.get("label") == "no" for x in c)
    missed = len(doc.get("added", []))
    return {"yes": yes, "no": no, "unreviewed": len(c) - yes - no, "missed": missed,
            "precision": round(yes / (yes + no), 3) if yes + no else None,
            "recall": round(yes / (yes + missed), 3) if yes + missed else None}


def evaluate(indicator=None):
    """用全部標註答案評估「目前」的演算法 (每張重跑偵測)。回傳各指標的找到率、正確率、F1。"""
    q = {"indicator": indicator} if indicator else {}
    out = {}
    for doc in lesion_labels.find(q):
        ind = doc["indicator"]
        o = out.setdefault(ind, {"name": INDICATORS.get(ind, ind), "images": 0, "skipped": 0, "tp": 0, "pred": 0, "truth": 0})
        im = images.find_one({"_id": doc["image_id"]}, {"raw_path": 1, "raw_id": 1, "lighting": 1})
        if not im or not storage.has(im, "raw"):
            o["skipped"] += 1; continue
        pp, preds = detect(im, ind)
        if list(pp["face"].shape[1::-1]) != list(doc.get("size", [])):
            o["skipped"] += 1; continue          # 前處理改過，臉部座標對不上
        unknown = [c for c in doc.get("candidates", []) if c.get("label") not in ("yes", "no")]
        tp, n_pred, n_truth = match(preds, truth_points(doc), unknown)
        o["images"] += 1; o["tp"] += tp; o["pred"] += n_pred; o["truth"] += n_truth
    for o in out.values():
        p = o["tp"] / o["pred"] if o["pred"] else None
        r = o["tp"] / o["truth"] if o["truth"] else None
        o.update(precision=round(p, 3) if p is not None else None, recall=round(r, 3) if r is not None else None,
                 f1=round(2 * p * r / (p + r), 3) if p and r else None)
    return out

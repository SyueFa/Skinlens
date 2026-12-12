"""後台 API (限管理員)：統計、照片標註、模型訓練、匯出資料。"""
import csv
import io
import os
from flask import Blueprint, request, jsonify, send_file, abort, Response, g
from pymongo import ReturnDocument
from ..auth import admin_required
from ..db import users, subjects, images, annotations, analyses, model_versions, lesion_labels, contacts, INDICATORS, oid, now
from ..services import trainer, lesions
from ..web import json_body

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


@bp.before_request
@admin_required
def _guard():
    """這個 Blueprint 底下全部 API 都要管理員權限。"""
    return None


@bp.get("/contacts")
@admin_required
def contact_list():
    """聯絡表單的訊息 (新到舊，最多 200 筆)。"""
    rows = contacts.find().sort("created_at", -1).limit(200)
    return jsonify([{"id": str(c["_id"]), "name": c.get("name"), "email": c["email"], "topic": c["topic"],
                     "message": c["message"], "created_at": c["created_at"].isoformat(), "handled": c.get("handled", False)}
                    for c in rows])


@bp.get("/stats")
def stats():
    labeled = {r["_id"]: r["n"] for r in annotations.aggregate([
        {"$group": {"_id": {"ind": "$indicator", "img": "$image_id"}}},
        {"$group": {"_id": "$_id.ind", "n": {"$sum": 1}}}])}
    sources = {r["_id"] or "upload": r["n"] for r in images.aggregate([{"$group": {"_id": "$source", "n": {"$sum": 1}}}])}
    mv = model_versions.find_one(sort=[("created_at", -1)])
    return jsonify({
        "users": users.count_documents({}), "analyses": analyses.count_documents({}),
        "images": images.count_documents({}), "subjects": subjects.count_documents({}),
        "sources": sources, "labeled": {k: labeled.get(k, 0) for k in INDICATORS},
        "latest_model": ({"name": mv["name"], "deployed": mv.get("deployed"), "metrics": mv["metrics"],
                          "created_at": mv["created_at"].isoformat()} if mv else None),
    })


@bp.get("/images")
def list_images():
    q = {}
    if request.args.get("source"):
        q["source"] = request.args["source"]
    if request.args.get("unlabeled") == "true":
        labeled_ids = annotations.distinct("image_id")
        q["_id"] = {"$nin": labeled_ids}
    limit = min(max(request.args.get("limit", 50, type=int), 1), 200)     # 不是數字時用預設值
    skip = max(request.args.get("skip", 0, type=int), 0)
    rows = list(images.find(q, {"features": 0}).sort("created_at", -1).skip(skip).limit(limit))
    ann = {}
    for a in annotations.find({"image_id": {"$in": [r["_id"] for r in rows]}}):
        ann.setdefault(a["image_id"], {})[a["indicator"]] = {"severity": a.get("severity"), "score": a.get("score"),
                                                             "annotator": a.get("annotator")}
    return jsonify(total=images.count_documents(q), items=[{
        "id": str(r["_id"]), "source": r.get("source"), "lighting": r.get("lighting"), "split": r.get("split"),
        "created_at": r["created_at"].isoformat(), "annotations": ann.get(r["_id"], {}),
    } for r in rows])


def _image(image_id):
    im = images.find_one({"_id": oid(image_id)}) if oid(image_id) else None
    if not im:
        abort(404)
    return im


@bp.get("/images/<image_id>/file")
def image_file(image_id):
    im = _image(image_id)
    path = im["processed_path"] if request.args.get("kind", "processed") == "processed" else im["raw_path"]
    if not os.path.exists(path):
        abort(404)
    return send_file(path, mimetype="image/jpeg")


@bp.post("/annotations")
def save_annotations():
    d = json_body()
    im = _image(d.get("image_id"))
    annotator = (d["annotator"] if isinstance(d.get("annotator"), str) and d["annotator"] else g.user["email"])[:40]
    items = d.get("items", [])
    if not isinstance(items, list) or not all(isinstance(it, dict) for it in items):
        return jsonify(error="標註格式錯誤"), 400
    saved = 0
    for it in items:
        ind = it.get("indicator")
        if ind not in INDICATORS:
            return jsonify(error=f"未知的指標 {ind}"), 400
        sev, score = it.get("severity"), it.get("score")
        if sev is None and score is None:
            continue
        if sev is not None and (not isinstance(sev, int) or not 0 <= sev <= 4):
            return jsonify(error="嚴重度要是 0~4 的整數"), 400
        annotations.find_one_and_update(
            {"image_id": im["_id"], "indicator": ind, "annotator": annotator},
            {"$set": {"severity": sev, "score": float(score) if score is not None else sev * 25,
                      "note": it.get("note"), "updated_at": now()},
             "$setOnInsert": {"created_at": now()}},
            upsert=True, return_document=ReturnDocument.AFTER)
        saved += 1
    return jsonify(ok=True, saved=saved)


# ------------------------------------------------------------ 逐顆病灶標註 (services/lesions.py)
def _lesion_indicator(v):
    if v not in lesions.INDICATORS:
        abort(400, description=f"只能標註 {', '.join(lesions.INDICATORS)}")
    return v


@bp.get("/lesions/<image_id>")
def lesion_candidates(image_id):
    """重跑偵測 → 臉部影像 + 候選點；有存過的標註一起回傳 (候選點以存檔為準，避免演算法改了對不上)。"""
    im = _image(image_id)
    ind = _lesion_indicator(request.args.get("indicator", "spots"))
    if not os.path.exists(im["raw_path"]):
        abort(404)
    try:
        pp, cands = lesions.detect(im, ind)
    except ValueError as e:
        return jsonify(error=str(e)), 422
    size = list(pp["face"].shape[1::-1])
    saved = lesion_labels.find_one({"image_id": im["_id"], "indicator": ind, "annotator": g.user["email"]})
    if saved and saved.get("size") == size:
        cands, added = saved["candidates"], saved.get("added", [])
    else:
        added = []
    return jsonify(image=lesions.face_png_b64(pp), size=size, indicator=ind, candidates=cands, added=added,
                   saved=bool(saved), updated_at=saved["updated_at"].isoformat() if saved else None)


def _point(p, with_label=False):
    out = {"x": round(float(p["x"]), 1), "y": round(float(p["y"]), 1), "r": round(max(0.5, float(p.get("r", 3))), 1)}
    if with_label:
        out["label"] = p.get("label") if p.get("label") in ("yes", "no") else None
    return out


@bp.post("/lesions")
def save_lesions():
    d = json_body()
    im = _image(d.get("image_id"))
    ind = _lesion_indicator(d.get("indicator"))
    size = d.get("size")
    if not (isinstance(size, list) and len(size) == 2):
        return jsonify(error="缺少影像尺寸"), 400
    try:
        cands = [_point(c, True) for c in d.get("candidates", [])]
        added = [_point(p) for p in d.get("added", [])]
    except (TypeError, ValueError, KeyError, AttributeError):
        return jsonify(error="標註格式錯誤"), 400
    doc = {"size": [int(size[0]), int(size[1])], "candidates": cands, "added": added, "updated_at": now()}
    lesion_labels.update_one({"image_id": im["_id"], "indicator": ind, "annotator": g.user["email"]},
                             {"$set": doc, "$setOnInsert": {"created_at": now()}}, upsert=True)
    return jsonify(ok=True, stats=lesions.labeling_stats(doc))


@bp.get("/lesions")
def lesion_summary():
    """已標註的照片清單與標註當下的統計。"""
    rows = list(lesion_labels.find({}, {"candidates": 1, "added": 1, "image_id": 1, "indicator": 1,
                                        "annotator": 1, "updated_at": 1}).sort("updated_at", -1))
    return jsonify([{"image_id": str(r["image_id"]), "indicator": r["indicator"], "annotator": r["annotator"],
                     "updated_at": r["updated_at"].isoformat(), **lesions.labeling_stats(r)} for r in rows])


@bp.get("/lesions/eval")
def lesion_eval():
    """用全部標註答案評估目前的演算法 (每張重跑偵測，張數多時要等一下)。"""
    ind = request.args.get("indicator")
    return jsonify(lesions.evaluate(_lesion_indicator(ind) if ind else None))


@bp.delete("/images/<image_id>")
def delete_image(image_id):
    """受測者要求刪除資料時使用 (個資法)。"""
    im = _image(image_id)
    for p in (im.get("raw_path"), im.get("processed_path")):
        if p and os.path.exists(p):
            os.remove(p)
    annotations.delete_many({"image_id": im["_id"]})
    lesion_labels.delete_many({"image_id": im["_id"]})
    analyses.update_many({"image_id": im["_id"]}, {"$set": {"image_id": None}})
    images.delete_one({"_id": im["_id"]})
    return jsonify(ok=True)


@bp.post("/train")
def train():
    return jsonify(trainer.train())


@bp.get("/models")
def models():
    return jsonify([{"name": m["name"], "deployed": m.get("deployed"), "n_samples": m.get("n_samples"),
                     "metrics": m["metrics"], "created_at": m["created_at"].isoformat()}
                    for m in model_versions.find().sort("created_at", -1).limit(20)])


@bp.get("/export.csv")
def export_csv():
    """匯出 特徵 + 標註 表格，可以拿去 Jupyter 做進一步分析。"""
    ann = {}
    for a in annotations.find():
        ann.setdefault(a["image_id"], {}).setdefault(a["indicator"], []).append(a.get("score") or 0)
    rows, keys = [], set()
    for im in images.find({"features": {"$ne": None}}, {"features": 1, "split": 1, "lighting": 1, "source": 1}):
        r = {"image_id": str(im["_id"]), "source": im.get("source"), "split": im.get("split"),
             "lighting": im.get("lighting"), **im["features"]}
        for ind in INDICATORS:
            v = ann.get(im["_id"], {}).get(ind)
            r[f"label_{ind}"] = round(sum(v) / len(v), 2) if v else ""
        keys |= set(im["features"])
        rows.append(r)
    cols = ["image_id", "source", "split", "lighting"] + sorted(keys) + [f"label_{i}" for i in INDICATORS]
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)
    return Response("﻿" + buf.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=skinlens_dataset.csv"})

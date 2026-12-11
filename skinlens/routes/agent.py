"""AI 小幫手 API。格式說明在 docs/規則.md 第 8 節。對話不存。"""
from flask import Blueprint, current_app, g, jsonify, request
from ..agent import chat, context
from ..db import analyses

bp = Blueprint("agent", __name__, url_prefix="/api/agent")
MAX_QUESTION = 500
MAX_HISTORY = 6


def _history(v):
    """之前的對話：只留格式正確的最近幾則。"""
    out = [{"role": m["role"], "content": m["content"][:MAX_QUESTION]} for m in (v if isinstance(v, list) else [])
           if isinstance(m, dict) and m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str)]
    return out[-MAX_HISTORY:]


def _reports(sent):
    """→ (這次的報告, 上一次的報告)。沒送報告的會員用最近一筆紀錄。"""
    cur = context.read_report(sent)
    if not g.user:
        return cur, None
    rows = analyses.find({"user_id": g.user["_id"], "lighting": "standard"}, {"report": 1, "created_at": 1}).sort("created_at", -1).limit(200)
    for a in rows:
        when = a["created_at"].isoformat()
        rep = context.read_report({**(a.get("report") or {}), "created_at": when})
        if not rep:
            continue
        if not cur:
            cur = rep
        elif not context.same_result(cur, rep) and (not cur["created_at"] or when < cur["created_at"]):
            return cur, rep
    return cur, None


@bp.post("/chat")
def ask():
    d = request.get_json(silent=True)
    d = d if isinstance(d, dict) else {}
    q = d["question"].strip() if isinstance(d.get("question"), str) else ""
    if not q:
        return jsonify(error="請輸入問題"), 400
    if len(q) > MAX_QUESTION:
        return jsonify(error=f"問題太長了，請精簡到 {MAX_QUESTION} 字以內"), 400
    hit = context.urgent(q)
    if hit:
        return jsonify(answer=hit[1], warning=hit[0], links=[])
    page = d["page"] if isinstance(d.get("page"), str) else None
    hist = _history(d.get("history"))
    cur, prev = _reports(d.get("report"))
    data, links = context.build(
        q, page, cur, prev, (g.user or {}).get("profile", {}).get("skin_type"), bool(g.user),
        next((m["content"] for m in reversed(hist) if m["role"] == "user"), None))
    try:
        answer = chat.ask(q, data, hist)
    except chat.AgentDown as e:
        current_app.logger.warning("AI 小幫手沒有回應：%s", e)
        return jsonify(error="小幫手還沒啟動，請稍後再試"), 503
    return jsonify(answer=answer, warning=None, links=links)

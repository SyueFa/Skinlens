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
    """→ (這次的報告, 上一次的報告, 更早的紀錄 [由新到舊，不含這次])。沒送報告的會員用最近一筆紀錄。"""
    cur = context.read_report(sent)
    if not g.user:
        return cur, None, []
    rows = analyses.find({"user_id": g.user["_id"], "lighting": "standard"},
                         {"report": 1, "created_at": 1, "side_scored": 1}).sort("created_at", -1).limit(200)
    past = []
    for a in rows:
        when = a["created_at"].isoformat()
        rep = context.read_report({**(a.get("report") or {}), "created_at": when})
        if not rep:
            continue
        if not cur:
            cur = rep
        elif not context.same_result(cur, rep) and (not cur["created_at"] or when < cur["created_at"]):
            past.append(rep)
    return cur, (past[0] if past else None), past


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
        return jsonify(answer=hit[1], warning=hit[0], links=[], sources=[], contact=None)
    page = d["page"] if isinstance(d.get("page"), str) else None
    hist = _history(d.get("history"))
    cur, prev, past = _reports(d.get("report"))
    last = next((m["content"] for m in reversed(hist) if m["role"] == "user"), None)
    data, links, sources = context.build(
        q, page, cur, prev, (g.user or {}).get("profile", {}).get("skin_type"), bool(g.user), last,
        context.trend_text(cur, past))
    try:
        answer = chat.ask(q, data, hist)
    except chat.AgentDown as e:
        current_app.logger.warning("AI 小幫手沒有回應：%s", e)
        return jsonify(error="小幫手還沒啟動，請稍後再試"), 503
    return jsonify(answer=answer, warning=None, links=links, sources=sources, contact=context.contact_draft(q, answer, page, last))


@bp.post("/summary")
def summary():
    """分析完自動打開小幫手時的三句話總結。模型沒啟動時改用固定句型，所以不會回 503。"""
    d = request.get_json(silent=True)
    d = d if isinstance(d, dict) else {}
    cur, _, _ = _reports(d.get("report"))
    if not cur:
        return jsonify(answer="還沒有分析結果。先拍一張，我再幫你看哪裡該先改善。", warning=None,
                       links=[{"label": "前往拍照", "href": "#capture"}], sources=[])
    links = [{"label": "重拍一次", "href": "#capture"}] if cur["notes"] else []
    try:
        answer = chat.ask(context.SUMMARY_QUESTION, context.summary_data(cur))
    except chat.AgentDown as e:
        current_app.logger.warning("AI 小幫手沒有回應，總結改用固定句型：%s", e)
        answer = context.summary_fallback(cur)
    return jsonify(answer=answer, warning=None, links=links, sources=context.summary_sources(cur))

"""AI 小幫手 API。格式說明在 docs/規則.md 第 8 節。對話不存。"""
from flask import Blueprint, current_app, g, jsonify, request
from ..agent import chat, context, doctor, ingredients
from ..db import analyses
from ..web import RateLimit, client_ip, json_body, text, wait_text

bp = Blueprint("agent", __name__, url_prefix="/api/agent")
MAX_QUESTION = 500
MAX_HISTORY = 6
AGENT_LIMIT = RateLimit(60, 10 * 60)     # 同一個 IP 10 分鐘最多問 60 次 (模型很吃電腦)


@bp.before_request
def _limit():
    wait = AGENT_LIMIT.wait(client_ip())
    if wait:
        return jsonify(error=wait_text(wait)), 429
    AGENT_LIMIT.hit(client_ip())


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


def _skin_type():
    return (g.user or {}).get("profile", {}).get("skin_type")


@bp.post("/ingredients")
def check_ingredients():
    """保養品成分檢查：對照這次的膚況說適不適合。判斷由程式做，模型只講成白話；模型沒啟動時用固定句型 (不回 503)。"""
    d = json_body()
    t = text(d, "text")
    if not t:
        return jsonify(error="請貼上成分表"), 400
    if len(t) > ingredients.MAX_TEXT:
        return jsonify(error=f"成分表太長了，請精簡到 {ingredients.MAX_TEXT} 字以內"), 400
    cur, _, _ = _reports(d.get("report"))
    res = ingredients.check(t, cur, _skin_type())
    answer = ingredients.fallback(res)
    if res["verdict"] != "none":
        try:
            answer = chat.ask(ingredients.QUESTION, ingredients.data_text(res, cur))
        except chat.AgentDown as e:
            current_app.logger.warning("AI 小幫手沒有回應，成分檢查改用固定句型：%s", e)
    links = [] if cur else [{"label": "前往拍照", "href": "#capture"}]
    return jsonify(answer=answer, warning=None, links=links, **res)


@bp.post("/doctor")
def doctor_summary():
    """給皮膚科醫師看的摘要。結果和變化由程式寫，模型只整理使用者自己的描述；模型沒啟動時照原文 (不回 503)。"""
    d = json_body()
    note, ing = text(d, "note"), text(d, "ingredients")
    if len(note) > doctor.MAX_NOTE:
        return jsonify(error=f"描述太長了，請精簡到 {doctor.MAX_NOTE} 字以內"), 400
    if len(ing) > ingredients.MAX_TEXT:
        return jsonify(error=f"成分表太長了，請精簡到 {ingredients.MAX_TEXT} 字以內"), 400
    hit = context.urgent(note) if note else None
    cur, _, past = _reports(d.get("report"))
    lines, tidied = [], False
    if note:
        try:
            lines, tidied = doctor.tidy(chat.ask(doctor.NOTE_QUESTION, "【使用者寫的狀況】\n" + note), note), True
        except chat.AgentDown as e:
            current_app.logger.warning("AI 小幫手沒有回應，摘要的描述照原文：%s", e)
        if lines:                      # 整理時可能漏掉細節，原文也附上
            lines.append("原文：" + " ".join(doctor.note_fallback(note)))
        else:
            lines, tidied = doctor.note_fallback(note), False
    sections, sources = doctor.build(cur, past, (g.user or {}).get("profile"), lines, ing, bool(g.user))
    return jsonify(title=doctor.TITLE, sections=sections, text=doctor.to_text(sections), note_tidied=tidied,
                   warning=hit[0] if hit else None, sources=sources)

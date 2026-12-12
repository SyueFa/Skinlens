"""整理要給模型看的資料。小模型容易講錯，所以數字、比較、建議都在這裡算好，模型只負責講成白話。"""
import math
import re
from functools import lru_cache
from pathlib import Path
from ..analysis.knowledge import INDICATORS as KB, QUALITY_IMPACT, RELIABILITY, level_of

KEYS = ("spots", "wrinkles", "texture", "pores", "brown_spots", "red_areas")

# 問題裡出現這些字 → 在問哪一項指標
INDICATOR_WORDS = {
    "spots": "斑點|痘疤|痘印|雀斑|曬斑|斑斑|淡斑|黑點",
    "wrinkles": "皺紋|細紋|法令紋|魚尾紋|抬頭紋|眼紋|老化",
    "texture": "紋理|粗糙|凹凸|不平滑|凹洞",
    "pores": "毛孔|粉刺|黑頭|出油",
    "brown_spots": "棕色斑|肝斑|色素|膚色不均|暗沉|淡斑|曬斑",
    "red_areas": "紅色區|泛紅|發紅|臉紅|紅紅|痘痘|青春痘|冒痘|長痘|敏感",
}
SKIN_WORDS = re.compile("改善|保養|皮膚|膚況|膚質|我的臉|我臉|變好|變差|結果|防曬|保濕|A ?醇|酸類|精華|擦什麼")
PROGRESS_WORDS = re.compile("進步|退步|變好了|變差了|有變好|有變差|有沒有變|上次|改變|比較好了|趨勢|這陣子|這幾個月|最近幾次|一直|越來越")
# 等級名稱 (例如「明顯」) 單獨看不出好壞，小模型會講反，所以另外寫成白話
VERDICT = ("狀況很好", "狀況還不錯", "普通，可以改善", "分數低，狀況不好，需要改善", "分數很低，狀況很差，最需要改善")
# 拍攝品質問題 → 下次怎麼拍 (關鍵字對應 knowledge.QUALITY_IMPACT)
RETAKE = {"影像模糊": "手機拿穩、等對焦清楚再拍", "反光較多": "洗臉擦乾、先不擦保養品",
          "光線不均": "面向窗戶，讓光從正前方照", "光線太暗": "換到亮一點的地方",
          "過曝或反光太多": "避開直射的強光", "臉沒有正對鏡頭": "手機和眼睛同高、臉正對鏡頭",
          "分數差距較大": "拍的時候保持不動"}
TREND_MAX = 6          # 趨勢最多列幾次
ACTIVES = re.compile("A ?醇|A ?醛|A ?酸|水楊酸|果酸|乳酸|杏仁酸|酸類|去角質")   # 泛紅時要先停的成分

# ---------------------------------------------------------------- 一定要就醫的情況：不問模型，回固定文字
_NOT = r"(?<!沒有)(?<!沒)(?<!不會)(?<!沒在)(?<!不)"
URGENT = [
    (re.compile("呼吸困難|喘不過氣|喉嚨腫|意識不清"),
     "請立刻撥 119 或去急診。", "這可能很緊急，先不要等，也不要再擦任何東西。"),
    (re.compile("自殺|不想活|想死|傷害自己"),
     "你現在需要有人陪。可以撥安心專線 1925，24 小時都有人接。", "聽起來你很難受。先找一個信任的人陪你，皮膚的事我們之後再聊。"),
    (re.compile(_NOT + r"(流血|出血|化膿|流膿|潰爛|發燒|發高燒)|(痣|斑|黑點|腫塊)[^，。？?]{0,8}" + _NOT + r"(變大|變形|變黑)"),
     "這種情況請盡快看皮膚科醫師。", "照片分析看不出是什麼原因。看診前先不要擠、不要摳，也不要自己擦藥。"),
]


def urgent(question):
    """需要就醫時回傳 (提醒, 說明)，否則 None。"""
    return next(((w, a) for rx, w, a in URGENT if rx.search(question)), None)


# ---------------------------------------------------------------- 使用者的報告
def read_report(d):
    """把報告 (前端送來或資料庫裡的) 轉成可信的格式：只留六項指標，分數不合理的丟掉。沒有可用的指標回 None。"""
    if not isinstance(d, dict) or not isinstance(d.get("indicators"), list):
        return None
    items = {}
    for i in d["indicators"][:20]:
        if not isinstance(i, dict) or i.get("key") not in KEYS:
            continue
        s = _num(i.get("score"))
        if s is None or not 0 <= s <= 100:
            continue
        k = i["key"]
        lv, name = level_of(100 - s)
        ab = i.get("absolute") if isinstance(i.get("absolute"), dict) else {}
        personal = [(p[0][:60], p[1][:120]) for p in (i.get("personal") if isinstance(i.get("personal"), list) else [])[:3]
                    if isinstance(p, (list, tuple)) and len(p) == 2 and all(isinstance(t, str) for t in p)]
        # 可信度的文字以「有 AI 模型」為前提；這次沒用到 AI 就只能當參考
        no_ai = (k == "wrinkles" and i.get("source") != "ai_seg") or (k == "red_areas" and not i.get("acne"))
        items[k] = {"name": KB[k]["name"], "score": round(s), "level": lv, "level_name": name, "absolute": _num(ab.get("value")),
                    "personal": personal, "reference": no_ai or RELIABILITY[k][0] == "reference"}
    if not items:
        return None
    q = d.get("quality") if isinstance(d.get("quality"), dict) else {}
    warnings = [w for w in (q.get("warnings") if isinstance(q.get("warnings"), list) else []) if isinstance(w, str)]
    overall = _num(d.get("overall_score"))
    if overall is None or not 0 <= overall <= 100:
        overall = sum(v["score"] for v in items.values()) / len(items)
    return {"overall": round(overall), "items": items, "uneven": bool(q.get("light_uneven")),
            "side_scored": d.get("side_scored") is True,
            "device": q.get("device") if isinstance(q.get("device"), str) else None,
            "created_at": d["created_at"] if isinstance(d.get("created_at"), str) else None,
            "notes": [{"note": note, "names": [KB[k]["name"] for k in inds if k in items], "retake": RETAKE[kw]}
                      for kw, inds, note in QUALITY_IMPACT if any(kw in w for w in warnings)]}


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def priorities(rep):
    """優先改善：和報告頁同一個規則 (中等以上，分數最低的先；僅供參考的排後面)。"""
    ks = [k for k, v in rep["items"].items() if v["level"] >= 2]
    return sorted(ks, key=lambda k: (RELIABILITY[k][0] == "reference", rep["items"][k]["score"]))[:3]


def calm_first(rep):
    """泛紅中等以上：先修護，暫停 A 醇和酸類 (和其他指標的建議衝突時，以這個為準)。"""
    return bool(rep) and rep["items"].get("red_areas", {}).get("level", 0) >= 2


def report_text(rep):
    top = [rep["items"][k]["name"] for k in priorities(rep)]
    lines = [f"綜合 {rep['overall']} 分。" + (f"最需要改善：{'、'.join(top)}。" if top else "各項都不錯，維持防曬與保濕就好。")]
    for k, v in sorted(rep["items"].items(), key=lambda t: t[1]["score"]):
        line = f"{v['name']} {v['score']} 分 (等級{v['level_name']}，{VERDICT[v['level']]})"
        extra = [p[0] for p in v["personal"]]
        if v["reference"]:
            extra.append("這項僅供參考，手機拍的分數常比實際低，不用太擔心" if k == "pores" else "這項僅供參考")
        lines.append(line + (f"：{'；'.join(extra)}" if extra else ""))
    if calm_first(rep):
        lines.append("注意：泛紅期間先修護皮膚，暫停 A 醇和酸類。")
    if rep["notes"]:
        lines.append(quality_text(rep))
    return "\n".join(lines)


def quality_text(rep):
    """這次照片的問題、哪幾項可能不準、下次怎麼拍。"""
    return "拍攝提醒：" + "；".join(f"{n['note']}，{'、'.join(n['names'])}可能不準，下次{n['retake']}"
                                 for n in rep["notes"]) + "。"


# ---------------------------------------------------------------- 和上次比
def progress_text(cur, prev):
    """兩份報告的比較，結論由程式算好。cur、prev 是 read_report 的結果。"""
    if not cur or not prev:
        return "只有一次結果，還不能比較。再分析並儲存一次就能比。" if cur else ""
    why = []
    if cur["device"] and prev["device"] and cur["device"] != prev["device"]:
        why.append("兩次用不同手機")
    if cur["uneven"] or prev["uneven"]:
        why.append("有一次光線不均勻")
    if cur["side_scored"] != prev["side_scored"]:
        why.append("有一次沒有拍側臉")
    if why:
        return f"不能直接比較，因為{'、'.join(why)}。請用同一支手機、同樣的光線再拍一次。不要說進步或退步。"
    when = f"上次是 {prev['created_at'][:10]}。" if prev["created_at"] else ""
    lines = [when + f"綜合：上次 {prev['overall']} 分，這次 {cur['overall']} 分，{_change(cur['overall'] - prev['overall'], 3)}"]
    for k, v in cur["items"].items():
        p = prev["items"].get(k)
        if p:
            lines.append(f"{v['name']}：上次 {p['score']} 分，這次 {v['score']} 分，{_item_change(v, p)}")
    return "\n".join(lines)


def comparable(a, b):
    """兩份報告能不能比：同一支手機 (有一邊不知道就不管)、光線都均勻、都有或都沒有算側臉。"""
    return (not (a["device"] and b["device"] and a["device"] != b["device"]) and not a["uneven"] and not b["uneven"]
            and a["side_scored"] == b["side_scored"])


def trend_text(cur, past):
    """多次紀錄的走勢 (cur 是最新的，past 由新到舊)。能比的少於 3 次 (含這次) 就不給，交給 progress_text。"""
    if not cur:
        return ""
    ok = [r for r in past if comparable(cur, r)]
    series = (ok[:TREND_MAX - 1][::-1]) + [cur]
    if len(series) < 3:
        return ""
    first = series[0]
    span = f"從 {first['created_at'][:10]} 到 {cur['created_at'][:10] if cur['created_at'] else '這次'}" if first["created_at"] else ""
    lines = [f"能比的最近 {len(series)} 次{span}。綜合：{' → '.join(str(r['overall']) for r in series)} 分，"
             f"{_change(cur['overall'] - first['overall'], 3)}"]
    for k, v in sorted(cur["items"].items(), key=lambda t: t[1]["score"]):
        vals = [r["items"][k]["score"] for r in series if k in r["items"]]
        if len(vals) >= 3 and k in first["items"]:
            lines.append(f"{v['name']}：{' → '.join(map(str, vals))} 分，第一次到這次{_item_change(v, first['items'][k])}")
    skipped = len(past) - len(ok)
    if skipped:
        lines.append(f"另外有 {skipped} 次換了手機、光線不均或側臉算法不同，沒有算進來。")
    return "\n".join(lines)


def _change(diff, tol):
    return "差不多" if abs(diff) < tol else f"進步 {round(diff)} 分" if diff > 0 else f"退步 {round(-diff)} 分"


def _item_change(v, p):
    """有量測值就用量測值判斷 (越低越好，變化 10% 以內當作重拍誤差)，沒有才看分數。"""
    a, b = v["absolute"], p["absolute"]
    if a is None or b is None:
        return _change(v["score"] - p["score"], 5)
    if abs(a - b) <= 0.1 * max(a, b):
        return "差不多 (在誤差範圍內)"
    return "進步" if a < b else "退步"


def same_result(a, b):
    """剛分析完又按了儲存時，最新一筆紀錄就是這份報告，不要拿自己和自己比。"""
    return a["overall"] == b["overall"] and {k: v["score"] for k, v in a["items"].items()} == {k: v["score"] for k, v in b["items"].items()}


# ---------------------------------------------------------------- 說明文字
@lru_cache(maxsize=1)
def help_sections():
    """讀 help.md → [{title, words, links, text}]。"""
    out = []
    for block in Path(__file__).with_name("help.md").read_text(encoding="utf-8").split("\n## ")[1:]:
        title, *rows = block.strip().split("\n")
        sec = {"title": title, "words": [], "links": [], "text": ""}
        body = []
        for r in rows:
            if r.startswith("關鍵字:"):
                sec["words"] = [w.strip() for w in r[4:].split(",")]
            elif r.startswith("按鈕:"):
                label, href = r[3:].strip().rsplit(" ", 1)
                sec["links"].append({"label": label, "href": href})
            else:
                body.append(r)
        sec["text"] = "\n".join(body).strip()
        out.append(sec)
    return out


def _section(title):
    return next(s for s in help_sections() if s["title"] == title)


def match(question, page=None):
    """判斷問題在問什麼 → {indicators, help, skin, progress, known}。known=False 表示看不出來。"""
    q = question.upper()
    inds = [k for k, w in INDICATOR_WORDS.items() if re.search(w, question)]
    helps = sorted((s for s in help_sections() if any(w.upper() in q for w in s["words"])),
                   key=lambda s: -sum(len(w) for w in s["words"] if w.upper() in q))[:2]
    progress = bool(PROGRESS_WORDS.search(question))
    skin = bool(inds or progress or SKIN_WORDS.search(question))
    known = bool(inds or helps or skin)
    if not known and page == "report":
        skin = True          # 看不出來但人在報告頁：多半在問自己的結果
    return {"indicators": inds[:2], "help": helps, "skin": skin, "progress": progress, "known": known}


def reference_text(keys, rep):
    """指標說明與建議 (依使用者這次的等級)。泛紅時先拿掉會刺激的建議。"""
    calm, out = calm_first(rep), []
    for k in keys:
        v = rep["items"].get(k) if rep else None
        adv = list(KB[k]["advice"][v["level"] if v else 1])
        adv += [p[1] for p in v["personal"]] if v else []
        if calm:
            adv = [a for a in adv if "暫停" in a or not ACTIVES.search(a)]
        text = f"{KB[k]['name']}：{KB[k]['what']}\n可能原因：{'、'.join(KB[k]['causes'])}"
        if KB[k].get("timeline"):
            text += f"\n要多久：{KB[k]['timeline']}"
        if adv:
            text += f"\n建議：{'；'.join(adv)}"
        if v and v["level"] >= 3 and KB[k]["doctor"]:
            text += f"\n提醒：{KB[k]['doctor']}"
        out.append(text)
    text = "\n".join(out)
    if not calm and ACTIVES.search(text):
        text += "\n提到 A 醇或酸類時要提醒：懷孕或哺乳先問醫師、白天要防曬、刺痛就停用。"
    return text


def build(question, page=None, report=None, previous=None, skin_type=None, logged_in=False, last_question=None, trend=""):
    """→ (要附給模型的資料, 前往按鈕, 根據)。report、previous 是 read_report 的結果；trend 是 trend_text 的結果。
    根據 (sources) 是這次真的附給模型的資料，由程式列出，不讓模型自己標。"""
    m = match(question, page)
    if not m["known"] and last_question:       # 「那要多久？」這種接著問的，看上一題
        m = match(last_question, page)
    parts, links, sources = [], [], []
    if m["skin"]:
        if report:
            sources.append(report_source(report))
            t = report_text(report)
            if skin_type:
                t += f"\n膚質：{ {'oily': '油性', 'dry': '乾性', 'combination': '混合性', 'normal': '中性', 'sensitive': '敏感性'}.get(skin_type, '未填') }"
            if report["created_at"]:
                t = f"這是 {report['created_at'][:10]} 的結果。\n" + t
            parts.append("【使用者的結果】\n" + t)
            if m["progress"]:
                parts.append("【和上次比】\n" + (progress_text(report, previous) + ("" if logged_in or previous else "要登入並儲存結果才有紀錄。")))
                if trend:
                    parts.append("【這幾次的走勢】\n" + trend)
                if previous:
                    sources.append({"type": "history", "label": "你的紀錄", "href": "#history"})
                links.append({"label": "看我的紀錄", "href": "#history"})
        else:
            parts.append("【使用者的結果】\n還沒有分析結果，要先拍照分析才知道。")
            links.append({"label": "前往拍照", "href": "#capture"})
        keys = m["indicators"]
        if not keys and report and not m["progress"]:
            keys = priorities(report)[:2] or sorted(report["items"], key=lambda k: report["items"][k]["score"])[:2]
        if keys:
            parts.append("【相關說明】\n" + reference_text(keys, report))
            sources += knowledge_sources(keys)
    helps = m["help"]
    if not parts and not helps:
        helps = [_section("開始分析")]
        show_links = False                     # 看不懂的問題只給參考，不硬塞按鈕
    else:
        show_links = True
    if helps:
        parts.append("【網站操作】\n" + "\n\n".join(f"{s['title']}：\n{s['text']}" for s in helps))
        if show_links:
            links += [x for s in helps for x in s["links"]]
            sources += [{"type": "help", "label": f"網站說明：{s['title']}", "href": None} for s in helps]
    seen, out = {f"#{page}"}, []
    for x in links:                            # 不重複、不放現在這一頁、最多兩個
        if x["href"] not in seen:
            seen.add(x["href"])
            out.append(dict(x))
    return "\n\n".join(parts), out[:2], sources


def report_source(rep):
    when = rep["created_at"][:10] if rep["created_at"] else None
    return {"type": "report", "label": f"你的報告（{when}）" if when else "你這次的分析", "href": "#report"}


def knowledge_sources(keys):
    """指標百科 + 這幾項保養建議的出處 (knowledge.INDICATORS 的 refs)。"""
    out = [{"type": "knowledge", "label": f"指標百科：{KB[k]['name']}", "href": "#knowledge", "key": k} for k in keys]
    seen = set()
    for k in keys:
        for r in KB[k].get("refs", []):
            if r["url"] not in seen:
                seen.add(r["url"])
                out.append({"type": "ref", "label": r["label"], "href": r["url"]})
    return out


# ---------------------------------------------------------------- 分析完的總結
SUMMARY_QUESTION = ("用三句話總結我的結果：第一句說最好的一項，第二句說最該改善的一項，第三句說先做什麼。"
                    "有拍攝提醒的話，再加一句說哪幾項可能不準、下次怎麼拍；沒有就不要提重拍。"
                    "最好的一項用稱讚的口氣，不要說「只有」。")


def summary_parts(rep):
    """總結要用的事實，由程式挑好：(最好的, 最該改善的, 先做什麼)。"""
    items = rep["items"]
    best = max(items, key=lambda k: items[k]["score"])
    worst = (priorities(rep) or sorted(items, key=lambda k: items[k]["score"]))[0]
    v = items[worst]
    if worst == "red_areas" and calm_first(rep):
        tip = "修護皮膚，暫停 A 醇和酸類"
    elif v["personal"]:
        tip = v["personal"][0][1]
    else:
        tip = (KB[worst]["advice"][v["level"]] or ["維持防曬與保濕"])[0]
    return best, worst, tip.rstrip("。")


def summary_data(rep):
    best, worst, tip = summary_parts(rep)
    items = rep["items"]
    lines = [f"最好的一項：{items[best]['name']} {items[best]['score']} 分",
             f"最該改善的一項：{items[worst]['name']} {items[worst]['score']} 分 ({VERDICT[items[worst]['level']]})",
             f"先做什麼：{tip}"]
    if ACTIVES.search(tip):
        lines.append("提到 A 醇或酸類時要提醒：懷孕或哺乳先問醫師、白天要防曬、刺痛就停用。")
    if rep["notes"]:
        lines.append(quality_text(rep))
    return "【使用者的結果】\n" + report_text(rep) + "\n\n【總結要用的重點】\n" + "\n".join(lines)


def summary_sources(rep):
    _, worst, _ = summary_parts(rep)
    return [report_source(rep), *knowledge_sources([worst])]


def summary_fallback(rep):
    """模型沒啟動時的總結 (固定句型)。"""
    best, worst, tip = summary_parts(rep)
    items = rep["items"]
    text = (f"最好的是{items[best]['name']}，{items[best]['score']} 分。"
            f"最該改善的是{items[worst]['name']}，{items[worst]['score']} 分。可以先{tip}。")
    return text + ("\n" + quality_text(rep)[5:] if rep["notes"] else "")


# ---------------------------------------------------------------- 答不出來時幫忙填聯絡表單
CONTACT_TOPIC = {"怎麼拍": "拍照問題", "拍不起來": "拍照問題", "帳號": "帳號與隱私", "照片與隱私": "帳號與隱私",
                 "刪除資料": "帳號與隱私", "看懂分數": "分析結果", "紀錄與比較": "分析結果"}
UNSURE = re.compile("不確定|不清楚|不知道|沒辦法回答|無法回答|幫不上")


def contact_draft(question, answer, page=None, last_question=None):
    """使用者要找真人，或小幫手答不出來 → 聯絡表單的主題和內容 (使用者自己填 Email 再送出)；否則 None。"""
    m = match(question, page)
    asks_human = any(s["title"] == "聯絡我們" for s in m["help"])
    if not asks_human and not UNSURE.search(answer):
        return None
    titles = [s["title"] for s in m["help"]]
    topic = next((CONTACT_TOPIC[t] for t in titles if t in CONTACT_TOPIC), "分析結果" if m["skin"] else "其他")
    lines = [f"我的問題：{question}"]
    if last_question and asks_human:
        lines.insert(0, f"我先問了小幫手：{last_question}")
    if page:
        lines.append(f"當時在的頁面：#{page}")
    return {"topic": topic, "message": "\n".join(lines)[:1000]}


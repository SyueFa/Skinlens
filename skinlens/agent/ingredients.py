"""保養品成分檢查：使用者貼上成分表，對照這次的膚況說「適不適合現在用」。
判斷全部由程式做 (認得哪些成分、要不要暫停、對哪一項有幫助)，模型只負責講成白話。
成分的作用和注意事項只寫有出處的 (出處在 knowledge.REFS)；看不出濃度，所以不判斷「夠不夠強」。"""
import re
from ..analysis.knowledge import GENERAL_TIPS, INDICATORS as KB, REFS
from . import context

MAX_TEXT = 3000       # 成分表最多幾個字
MAX_TOKENS = 150      # 最多看幾個成分

_AAD = {r["label"]: r for refs in REFS.values() for r in refs}


def _refs(*labels):
    return [_AAD[x] for x in labels]


RETINOID = _refs("美國皮膚科學會：A 醇與 A 酸", "美國皮膚科學會：懷孕期間的保養")
EXFOLIATE = _refs("美國皮膚科學會：在家安全去角質")
ACNE_OTC = _refs("美國食藥署：痘痘成藥的水楊酸濃度")
DARK_SPOT = _refs("美國皮膚科學會：淡化深色斑點", "美國皮膚科學會：肝斑的治療")
RED_CARE = _refs("美國皮膚科學會：泛紅肌膚的保養")
SUN = _refs("美國皮膚科學會：防曬")

_NO_LETTER = r"(?<![A-Za-z])"
# 每個成分：name 顯示名稱、pat 比對成分表 (不分大小寫)、what 做什麼、helps 對哪幾項有幫助、
# kind：active = 泛紅時要先停 (A 醇和酸類，和報告的建議同一個規則)、irritant = 泛紅或敏感肌時要小心
# notes：pregnancy 懷孕哺乳先問醫師、sun 白天要防曬、drug 屬於藥品
INGREDIENTS = [
    {"name": "A 醇類 (維生素 A 衍生物)", "kind": "active", "helps": ["wrinkles", "texture", "spots"],
     "pat": _NO_LETTER + r"A ?醇|" + _NO_LETTER + r"A ?醛|retinol|retinal|retinyl|hydroxypinacolone retinoate|視黃醇|視黃醛|維生素 ?A(?!酸)|維他命 ?A(?!酸)",
     "what": "促進角質代謝，改善細紋和膚質", "notes": ["pregnancy", "sun"], "refs": RETINOID},
    {"name": "A 酸類 (處方 A 酸)", "kind": "active", "helps": ["wrinkles", "texture", "red_areas"],
     "pat": _NO_LETTER + r"A ?酸|tretinoin|retinoic acid|adapalene|tazarotene|阿達帕林|維生素 ?A酸",
     "what": "比 A 醇強，用在痘痘和光老化", "notes": ["pregnancy", "sun", "drug"], "refs": RETINOID},
    {"name": "果酸 (AHA)", "kind": "active", "helps": ["texture", "brown_spots"],
     "pat": r"glycolic|lactic acid|mandelic|甘醇酸|乳酸(?!桿菌|菌|鈉)|杏仁酸|果酸|(?<![A-Za-z])AHA(?![A-Za-z])",
     "what": "去角質，讓膚質變平滑、膚色變亮", "notes": ["sun"], "refs": EXFOLIATE + RED_CARE},
    {"name": "水楊酸 (BHA)", "kind": "active", "helps": ["pores", "red_areas"],
     "pat": r"salicyl|水楊酸|柳酸|(?<![A-Za-z])BHA(?![A-Za-z])",
     "what": "能進到毛孔裡去角質，用在粉刺和痘痘", "notes": ["pregnancy"], "refs": EXFOLIATE + ACNE_OTC},
    {"name": "過氧化苯甲醯", "kind": "irritant", "helps": ["red_areas"],
     "pat": r"benzoyl peroxide|過氧化苯甲醯",
     "what": "殺痘痘菌，用在發炎的紅痘痘；會讓皮膚乾、可能漂白衣物", "notes": [], "refs": ACNE_OTC},
    {"name": "杜鵑花酸", "kind": "", "helps": ["red_areas", "brown_spots"],
     "pat": r"azelaic|杜鵑花酸|壬二酸",
     "what": "用在痘痘、泛紅和色素沉澱，剛開始用可能會刺刺的", "notes": [], "refs": DARK_SPOT},
    {"name": "菸鹼醯胺 (維生素 B3)", "kind": "", "helps": ["brown_spots", "spots"],
     "pat": r"niacinamide|nicotinamide|菸鹼醯胺|煙醯胺|維生素 ?B3|維他命 ?B3",
     "what": "淡化色素、幫助皮膚屏障，通常比較溫和", "notes": [], "refs": _refs("菸鹼醯胺淡斑研究 (Hakozaki 等，2002)")},
    {"name": "維生素 C", "kind": "", "helps": ["brown_spots", "spots"],
     "pat": r"ascorb|抗壞血酸|維生素 ?C|維他命 ?C",
     "what": "抗氧化、淡化色素；高濃度的純維生素 C 可能刺痛", "notes": [], "refs": DARK_SPOT},
    {"name": "傳明酸", "kind": "", "helps": ["brown_spots"],
     "pat": r"tranexamic|傳明酸|凝血酸",
     "what": "用在淡化色素和肝斑", "notes": [], "refs": DARK_SPOT},
    {"name": "熊果素", "kind": "", "helps": ["brown_spots", "spots"],
     "pat": r"arbutin|熊果素",
     "what": "淡化色素", "notes": [], "refs": DARK_SPOT},
    {"name": "麴酸", "kind": "irritant", "helps": ["brown_spots", "spots"],
     "pat": r"kojic|麴酸",
     "what": "淡化色素，少數人會過敏發紅", "notes": [], "refs": DARK_SPOT},
    {"name": "對苯二酚", "kind": "irritant", "helps": ["brown_spots"],
     "pat": r"hydroquinone|對苯二酚|氫醌",
     "what": "用在肝斑等色素問題", "notes": ["drug"], "refs": DARK_SPOT},
    {"name": "神經醯胺", "kind": "", "helps": [], "gentle": True,
     "pat": r"ceramide|神經醯胺|賽洛美",
     "what": "補強皮膚屏障、保濕，泛紅時適合", "notes": [], "refs": []},
    {"name": "玻尿酸", "kind": "", "helps": [], "gentle": True,
     "pat": r"hyalur|玻尿酸|透明質酸",
     "what": "保濕", "notes": [], "refs": []},
    {"name": "甘油", "kind": "", "helps": [], "gentle": True,
     "pat": r"^(glycerin|glycerine|glycerol|甘油)$",
     "what": "保濕", "notes": [], "refs": []},
    {"name": "泛醇 (維生素原 B5)", "kind": "", "helps": [], "gentle": True,
     "pat": r"panthenol|泛醇|維生素原 ?B5|維他命原 ?B5",
     "what": "保濕、舒緩", "notes": [], "refs": []},
    {"name": "積雪草", "kind": "", "helps": [], "gentle": True,
     "pat": r"centella|madecassoside|asiaticoside|積雪草",
     "what": "常用來舒緩", "notes": [], "refs": []},
    {"name": "物理性防曬 (氧化鋅、二氧化鈦)", "kind": "", "helps": [], "gentle": True,
     "pat": r"zinc oxide|titanium dioxide|氧化鋅|二氧化鈦",
     "what": "防曬成分，泛紅時比較適合；不過也可能只是當顏料，要看產品有沒有標 SPF", "notes": [], "refs": SUN + RED_CARE},
    {"name": "香料", "kind": "irritant", "helps": [],
     "pat": r"fragrance|parfum|perfume|香料|香精|limonene|linalool|citral|geraniol|eugenol|citronellol|coumarin|檸檬烯|芳樟醇",
     "what": "讓產品有香味，泛紅或敏感時容易刺激", "notes": [], "refs": RED_CARE},
    {"name": "酒精", "kind": "irritant", "helps": [],
     "pat": r"^(sd )?alcohol( denat\.?)?$|denatured alcohol|^ethanol$|變性酒精|^酒精$|^乙醇$",
     "what": "清爽、幫助吸收，泛紅或敏感時容易刺激、變乾", "notes": [], "refs": RED_CARE},
    {"name": "薄荷醇、樟腦", "kind": "irritant", "helps": [],
     "pat": r"menthol|camphor|薄荷醇|樟腦",
     "what": "涼感成分，泛紅或敏感時容易刺激", "notes": [], "refs": RED_CARE},
]
for _i in INGREDIENTS:
    _i["rx"] = re.compile(_i["pat"], re.I)

NOTE_TEXT = {"pregnancy": "懷孕或哺乳先問醫師", "sun": "白天一定要防曬", "drug": "屬於藥品，要照醫師或藥師的指示用"}
VERDICT_TEXT = {"stop": "現在先不要用", "caution": "可以用，但要注意", "good": "適合你現在的狀況",
                "neutral": "沒有要特別避開的成分", "none": "沒有我認得的成分"}
PATCH_TEST = next(t for t in GENERAL_TIPS if t.startswith("新產品"))
STACK_TIP = next(t for t in GENERAL_TIPS if t.startswith("酸類"))
QUESTION = ("我貼了一份保養品的成分表，請用白話告訴我現在適不適合用：先講結論，再講最重要的一兩個原因，"
            "最後講使用時要注意什麼。只講下面資料列出的成分。")


def split(text):
    """成分表 → 每個成分 (逗號、頓號、換行分開；括號裡的別名也拆開)。"""
    parts = re.split(r"[,，、;；\n/|。]+|\(|\)|（|）", text)
    return [p.strip(" \t*・.:：") for p in parts if p.strip(" \t*・.:：")][:MAX_TOKENS]


def find(text):
    """→ (認得的成分 [依 INGREDIENTS 的順序、不重複，附成分表上的原文], 認不出來的有幾個)。"""
    hits, unknown = {}, 0
    for tok in split(text):
        found = [i for i in INGREDIENTS if i["rx"].search(tok)]
        if not found:
            unknown += 1
        for i in found:
            hits.setdefault(i["name"], (i, []))[1].append(tok)
    order = [i["name"] for i in INGREDIENTS]
    return [(hits[n][0], hits[n][1]) for n in order if n in hits], unknown


def judge(item, rep, skin_type=None):
    """一個成分對這個人的判斷 → (verdict, 原因)。"""
    red = context.calm_first(rep)
    sensitive = skin_type == "sensitive"
    if item["kind"] == "active" and red:
        return "stop", "你的紅色區分數偏低 (泛紅)，要先修護皮膚，暫停 A 醇和酸類"
    if item["kind"] in ("active", "irritant") and (red or sensitive):
        return "caution", ("你現在有泛紅" if red else "你填的膚質是敏感肌") + "，這個成分可能刺激，先小範圍試"
    top = context.priorities(rep) if rep else []
    helped = [k for k in item["helps"] if k in top]
    if helped:
        return "good", f"對你最需要改善的{'、'.join(KB[k]['name'] for k in helped)}有幫助"
    if item.get("gentle") and red:
        return "good", "溫和，泛紅時適合"
    return "neutral", ""


def check(text, rep=None, skin_type=None):
    """→ {verdict, verdict_text, items, unknown, notes, sources}。rep 是 context.read_report 的結果。"""
    found, unknown = find(text)
    items, notes, sources, seen = [], [], [], set()
    for item, raw in found:
        v, why = judge(item, rep, skin_type)
        items.append({"name": item["name"], "matched": raw[:3], "verdict": v, "what": item["what"], "why": why,
                      "notes": [NOTE_TEXT[n] for n in item["notes"]]})
        for n in item["notes"]:
            if NOTE_TEXT[n] not in notes:
                notes.append(NOTE_TEXT[n])
        for r in item["refs"]:
            if r["url"] not in seen:
                seen.add(r["url"])
                sources.append({"type": "ref", "label": r["label"], "href": r["url"]})
    rank = ["stop", "caution", "good", "neutral"]
    verdict = min((i["verdict"] for i in items), key=rank.index) if items else "none"
    if sum(1 for item, _ in found if item["kind"] == "active") >= 2:
        notes.append(STACK_TIP)
    if items:
        notes.append(PATCH_TEST)
    if rep:
        sources.insert(0, context.report_source(rep))
    return {"verdict": verdict, "verdict_text": VERDICT_TEXT[verdict], "items": items, "unknown": unknown,
            "notes": notes, "sources": sources}


def data_text(res, rep):
    """給模型看的資料。"""
    lines = [f"結論：{res['verdict_text']}"]
    if not rep:
        lines.append("使用者還沒有分析結果，只能說成分的作用和一般的注意事項，不能說適不適合他。")
    for i in res["items"]:
        lines.append(f"・{i['name']}：{i['what']}" + (f"。{i['why']}" if i["why"] else ""))
    if res["unknown"]:
        lines.append(f"另外有 {res['unknown']} 個成分不在資料裡，不做判斷，不要猜它們的作用。")
    lines.append("成分表看不出濃度，不要說夠不夠強。")
    if res["notes"]:
        lines.append("注意：" + "；".join(res["notes"]))
    out = "【成分檢查結果 (由程式判斷)】\n" + "\n".join(lines)
    if rep:
        out = "【使用者的結果】\n" + context.report_text(rep) + "\n\n" + out
    return out


def fallback(res):
    """模型沒啟動時的固定句型。"""
    if res["verdict"] == "none":
        return "這份成分表裡沒有我認得的成分，沒辦法判斷。可以把成分表完整貼上，或問皮膚科醫師、藥師。"
    lines = [res["verdict_text"] + "。"]
    for i in res["items"]:
        if i["verdict"] in ("stop", "caution", "good"):
            lines.append(f"{i['name']}：{i['why']}。")
    if res["notes"]:
        lines.append("使用時：" + "；".join(res["notes"]) + "。")
    return "\n".join(lines)

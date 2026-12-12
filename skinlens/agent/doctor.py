"""給皮膚科醫師看的摘要：最近的結果、能比的紀錄怎麼變、使用者自己的描述、正在用的成分。
結果和變化都由程式寫 (醫師要的是準確，不是好聽)；模型只把使用者自己寫的描述整理成條列，
整理不出來或模型沒啟動時，就照原文放。摘要不存，也不放照片。"""
import re
from datetime import datetime, timezone
from . import context, ingredients

MAX_NOTE = 500
TITLE = "Skinlens 膚況紀錄摘要 (給醫師參考)"
GENDER = {"F": "女", "M": "男", "other": "其他"}
SKIN = {"oily": "油性", "dry": "乾性", "combination": "混合性", "normal": "中性", "sensitive": "敏感性"}
NOTE_QUESTION = ("把我寫的狀況拆成給皮膚科醫師看的短條列，一行一件事，用「・」開頭，"
                 "可以用「部位：」「症狀：」「多久：」「擦了什麼：」「有沒有變好：」這幾種開頭。"
                 "只能用我寫的內容，我沒寫的項目整行不要列，也不要說缺了什麼。不要加建議、不要猜原因、不要加開場白。")
# 模型自己加的評論 (不是使用者寫的)：整行拿掉
META = re.compile("沒有寫|沒寫|沒有提到|沒提到|資料不|不完整|資訊不夠|醫師可能|需要更多|以下是|整理如下|^建議|建議你|建議您"
                  "|不確定|只能根據|根據你")
LABEL = re.compile("^(部位|症狀|多久|擦了什麼|有沒有變好)[：:]")
FAITHFUL = 0.8        # 每一行 (拿掉開頭的標籤) 至少八成的字要在使用者寫的內容裡，不然就是模型自己加的
ABOUT = ["分數 0–100，越高代表皮膚狀況越好；由一般手機照片的演算法估計，受光線、手機、角度影響，不是醫療檢查。",
         "標「僅供參考」的項目在手機照片上比較不準。",
         "照片沒有放進摘要；需要時可以在手機上打開 Skinlens 的紀錄給醫師看。"]


def profile_lines(profile):
    p = profile or {}
    out = []
    if p.get("age"):
        out.append(f"年齡：{p['age']} 歲")
    if p.get("gender") in GENDER:
        out.append(f"性別：{GENDER[p['gender']]}")
    if p.get("skin_type") in SKIN:
        out.append(f"自己判斷的膚質：{SKIN[p['skin_type']]}")
    return out


def result_lines(rep):
    lines = [f"綜合 {rep['overall']} 分"]
    for v in sorted(rep["items"].values(), key=lambda v: v["score"]):
        lines.append(f"{v['name']} {v['score']} 分 ({v['level_name']})" + ("，僅供參考" if v["reference"] else ""))
    if context.calm_first(rep):
        lines.append("報告給的建議：泛紅期間先修護皮膚，暫停 A 醇和酸類")
    for n in rep["notes"]:
        lines.append(f"拍攝品質：{n['note']} ({'、'.join(n['names'])}可能不準)")
    return lines


def change_lines(cur, past):
    """能比的紀錄 (同一支手機、光線均勻、側臉算法相同) 由舊到新列出。"""
    ok = [r for r in past if context.comparable(cur, r)][:context.TREND_MAX - 1][::-1] + [cur]
    if len(ok) < 2:
        return (["只有這一次的紀錄"] if not past else
                [f"另外有 {len(past)} 次紀錄，但換了手機、光線不均或側臉算法不同，不能直接比"])
    dates = [r["created_at"][:10] if r["created_at"] else "這次" for r in ok]
    lines = [f"能比的 {len(ok)} 次：{' → '.join(dates)}",
             f"綜合：{' → '.join(str(r['overall']) for r in ok)} 分"]
    for k, v in sorted(cur["items"].items(), key=lambda t: t[1]["score"]):
        vals = [str(r["items"][k]["score"]) if k in r["items"] else "-" for r in ok]
        lines.append(f"{v['name']}：{' → '.join(vals)} 分")
    skipped = len(past) - (len(ok) - 1)
    if skipped > 0:
        lines.append(f"另外有 {skipped} 次換了手機、光線不均或側臉算法不同，沒有列入")
    return lines


def ingredient_lines(text, rep, skin_type):
    res = ingredients.check(text, rep, skin_type)
    if not res["items"]:
        return ["成分表裡沒有認得的成分"]
    lines = [f"含有：{'、'.join(i['name'] for i in res['items'])}"]
    if res["unknown"]:
        lines.append(f"另外 {res['unknown']} 個成分沒有辨識")
    return lines


def build(cur, past, profile, note_lines, ingredient_text, logged_in):
    """→ (sections, sources)。note_lines 是使用者描述 (已整理或原文) 的每一行。"""
    today = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d")
    sections = [{"title": "基本資料", "lines": [f"產生日期：{today}", *profile_lines(profile)]}]
    sources = []
    if cur:
        when = cur["created_at"][:10] if cur["created_at"] else "這次"
        sections.append({"title": f"最近一次結果 ({when})", "lines": result_lines(cur)})
        sources.append(context.report_source(cur))
        if logged_in:
            sections.append({"title": "變化", "lines": change_lines(cur, past)})
            if past:
                sources.append({"type": "history", "label": "你的紀錄", "href": "#history"})
    else:
        sections.append({"title": "最近一次結果", "lines": ["還沒有分析結果"]})
    if note_lines:
        sections.append({"title": "自己的描述", "lines": note_lines})
    if ingredient_text:
        sections.append({"title": "正在用的保養品成分", "lines": ingredient_lines(ingredient_text, cur, (profile or {}).get("skin_type"))})
    sections.append({"title": "說明", "lines": ABOUT})
    return sections, sources


def to_text(sections):
    out = [TITLE]
    for s in sections:
        out.append(f"\n【{s['title']}】")
        out += [ln if ln.startswith("・") else f"・{ln}" for ln in s["lines"]]
    return "\n".join(out)


def note_fallback(note):
    """模型沒啟動時：照使用者原文，一行一點。"""
    return [ln.strip() for ln in note.splitlines() if ln.strip()][:20]


def faithful(line, note):
    """這一行是不是從使用者寫的內容來的 (比字，不管標點、空白)。"""
    chars = [c for c in LABEL.sub("", line) if c.isalnum()]
    have = set(c.upper() for c in note if c.isalnum())
    return bool(chars) and sum(c.upper() in have for c in chars) >= FAITHFUL * len(chars)


def tidy(answer, note):
    """模型整理的條列 → 每一行 (拿掉開頭的符號、模型自己加的評論，和使用者沒寫過的內容)。"""
    lines = [ln.strip().lstrip("・-*").strip() for ln in answer.splitlines()]
    return [ln for ln in lines if ln and not META.search(ln) and faithful(ln, note)][:20]

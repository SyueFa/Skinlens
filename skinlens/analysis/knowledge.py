"""
指標知識庫：每個指標代表什麼、可能原因、依嚴重度的保養建議、何時該看醫師。
內容是一般保養衛教，不是醫療診斷；網站上要清楚標示。
"""
import json
from pathlib import Path

LEVELS = [(20, "優良"), (40, "輕微"), (60, "中等"), (80, "明顯"), (101, "嚴重")]


def level_of(sev: float) -> tuple[int, str]:
    for i, (th, name) in enumerate(LEVELS):
        if sev < th:
            return i, name
    return 4, "嚴重"


INDICATORS = {
    "spots": {
        "name": "斑點", "en": "Spots", "light": "可見光",
        "what": "皮膚表面肉眼可見、和周圍膚色有明顯顏色差異的小色塊：棕色的 (黑色素，例如雀斑、曬斑、痣、痘痘留下的色素沉澱) "
                "和紅色的 (血紅素，例如紅色痘印)。凹陷的痘疤屬於紋理，不算在這裡。",
        "causes": ["長期日曬累積", "痘痘發炎後留下的色素沉澱", "遺傳(雀斑)", "荷爾蒙變化"],
        "advice": {
            0: ["維持每天防曬 (SPF30 以上、PA+++)"],
            1: ["每天防曬、戶外每 2 小時補擦，流汗或游泳後馬上補", "可加入維他命 C 精華 (早上用) 幫助抗氧化與提亮"],
            2: ["防曬 + 淡斑成分：維他命 C、杜鵑花酸、麴酸或菸鹼醯胺 (B3) 擇一使用",
                "避免摳痘，減少新的痘疤色素沉澱"],
            3: ["淡斑需要時間：比膚色深幾階的斑，通常要 6~12 個月才會淡", "可諮詢皮膚科：A 酸類、果酸換膚、雷射/脈衝光等醫療選項"],
            4: ["建議先給皮膚科醫師檢查，排除需要處理的色素性病灶，再規劃淡斑療程"],
        },
        "timeline": "比膚色深幾階的斑，通常要 6~12 個月才會淡 (美國皮膚科學會)",
        "doctor": "斑點在短期內變大、形狀不規則、顏色不均或會出血，請盡快就醫。",
    },
    "wrinkles": {
        "name": "皺紋", "en": "Wrinkles", "light": "可見光",
        "what": "膠原蛋白與彈力纖維減少、加上表情肌反覆收縮造成的線條，常見於額頭、眉間、魚尾紋、眼下與法令紋。",
        "causes": ["自然老化", "紫外線 (光老化佔皮膚老化很大比例)", "皮膚乾燥缺水", "抽菸", "睡眠不足、反覆表情動作"],
        "advice": {
            0: ["防曬 + 基礎保濕即可"],
            1: ["加強保濕：玻尿酸、神經醯胺、甘油", "眼周用質地溫和的眼霜"],
            2: ["晚上可導入 A 醇 (視黃醇)，從低濃度、每週 2~3 次開始建立耐受", "白天一定要防曬 (A 醇會讓皮膚對光較敏感)"],
            3: ["A 醇要持續使用幾個月才看得出效果", "規律睡眠、戒菸"],
            4: ["可諮詢皮膚科或醫美：處方 A 酸、肉毒桿菌素 (動態紋)、玻尿酸填充 (靜態紋)、電波/音波拉提"],
        },
        "timeline": "A 醇要持續使用幾個月才看得出效果，沒有固定的週數",
        "doctor": "懷孕或哺乳期間不要自行使用 A 醇/A 酸類產品，請先問醫師。",
    },
    "texture": {
        "name": "紋理", "en": "Texture", "light": "可見光",
        "what": "兩頰皮膚表面的平滑度。凹凸不平、粗糙時分數會變低，可能是角質堆積、毛孔或痘疤造成。",
        "causes": ["老廢角質堆積", "皮膚乾燥", "痘疤", "清潔不足或過度清潔破壞屏障"],
        "advice": {
            0: ["維持溫和清潔與保濕"],
            1: ["每週 1~2 次溫和去角質 (乳酸、杏仁酸、PHA)", "保濕要足夠"],
            2: ["可使用低濃度果酸 (AHA) 或水楊酸 (BHA) 調理，從每週 2 次開始", "避免顆粒磨砂過度摩擦"],
            3: ["A 醇可促進角質代謝、改善粗糙", "注意屏障：刺痛泛紅就先停用酸類，改修護"],
            4: ["凹洞型痘疤需醫療處理：飛梭雷射、微針、皮下剝離等，建議諮詢皮膚科"],
        },
        "doctor": "",
    },
    "pores": {
        "name": "毛孔", "en": "Pores", "light": "可見光",
        "what": "皮脂腺開口。出油多、角栓堵塞、皮膚鬆弛時毛孔看起來會較大較明顯，常見於鼻子與兩頰 (這裡也只算這兩區)。",
        "causes": ["皮脂分泌旺盛 (油性/混合肌)", "角栓與粉刺堵塞", "老化造成皮膚鬆弛", "荷爾蒙"],
        "advice": {
            0: ["維持清潔與控油平衡"],
            1: ["早晚溫和潔面，選擇不致粉刺 (non-comedogenic) 的保養品"],
            2: ["水楊酸 (BHA, 0.5~2%) 能深入毛孔溶解油脂，每週 2~3 次", "菸鹼醯胺有助調節出油"],
            3: ["A 醇可改善毛孔外觀與角化", "避免用手擠粉刺，以免發炎擴大"],
            4: ["可諮詢皮膚科：處方 A 酸、杜鵑花酸，或雷射等療程"],
        },
        "doctor": "",
    },
    "uv_spots": {
        "name": "紫外線色斑", "en": "UV Spots", "light": "UV 光源",
        "what": "表皮下層的日曬傷害與黑色素，肉眼還看不到，在 UV 光下才顯現。可視為未來可能浮現的斑點。",
        "causes": ["過去累積的紫外線曝曬", "防曬不足"],
        "advice": {
            0: ["保持防曬習慣"],
            1: ["每天防曬，選擇廣效 (同時防 UVA/UVB)"],
            2: ["防曬 + 抗氧化 (維他命 C/E、阿魏酸)", "戶外加帽子、陽傘等物理遮蔽"],
            3: ["嚴格防曬、補擦，避開 10~14 點日照最強時段", "搭配淡斑成分預防浮現"],
            4: ["日曬傷害累積明顯，建議定期皮膚檢查"],
        },
        "doctor": "",
    },
    "brown_spots": {
        "name": "棕色斑", "en": "Brown Spots", "light": "可見光 (VISIA 用偏光)",
        "what": "表皮與真皮的黑色素沉澱，包含肝斑、曬斑、雀斑、發炎後色素沉澱，造成膚色不均。",
        "causes": ["紫外線", "荷爾蒙 (肝斑與懷孕、避孕藥相關)", "發炎後色素沉澱", "遺傳"],
        "advice": {
            0: ["持續防曬"],
            1: ["防曬 + 維他命 C 或菸鹼醯胺提亮"],
            2: ["淡斑成分：杜鵑花酸、麴酸或維他命 C 擇一使用；傳明酸要先給醫師評估", "防曬是基本，否則淡斑效果有限"],
            3: ["淡斑需要時間，通常要 6~12 個月", "肝斑怕刺激與熱，避免強力去角質與熱敷"],
            4: ["建議皮膚科評估斑的種類 (肝斑與曬斑療法不同)，可能使用口服傳明酸、處方淡斑藥膏或雷射"],
        },
        "timeline": "淡斑通常要 6~12 個月；肝斑容易在夏天變明顯、冬天變淡，也可能復發 (美國皮膚科學會)",
        "doctor": "肝斑用雷射處理不當可能反黑，治療前請由皮膚科醫師判斷。",
    },
    "red_areas": {
        "name": "紅色區", "en": "Red Areas", "light": "可見光 (VISIA 用偏光)",
        "what": "微血管擴張或發炎造成的泛紅區域，可能是痘痘發炎、敏感、酒糟或屏障受損。",
        "causes": ["痘痘發炎", "皮膚屏障受損/敏感", "酒糟性皮膚炎", "溫度變化、辛辣、酒精刺激", "過度去角質"],
        "advice": {
            0: ["維持溫和保養"],
            1: ["減少刺激：避免酒精、香料含量高的產品", "保濕修護：選無香料、標示給敏感肌用的保濕品"],
            2: ["暫停酸類與 A 醇，先修護屏障，泛紅穩定再慢慢加回", "洗臉用溫水、不要用力搓"],
            3: ["若泛紅伴隨痘痘，可用杜鵑花酸 (同時抗發炎與淡紅)", "記錄誘發因子 (熱、酒、辛辣、壓力)"],
            4: ["持續泛紅、灼熱或伴隨膿皰，可能是酒糟或其他皮膚炎，建議就醫"],
        },
        "doctor": "泛紅伴隨腫脹、疼痛、發燒或快速擴散，請立即就醫。",
    },
    "porphyrins": {
        "name": "紫質", "en": "Porphyrins", "light": "UV 光源",
        "what": "痤瘡桿菌 (C. acnes) 的代謝物，在 UV 光下發出橘紅色螢光，數量多代表毛孔內細菌較多、較容易長痘。",
        "causes": ["皮脂分泌多", "毛孔堵塞", "清潔不足", "荷爾蒙"],
        "advice": {
            0: ["維持清潔"],
            1: ["早晚清潔，枕頭套、手機螢幕定期清潔"],
            2: ["水楊酸幫助疏通毛孔", "減少高糖、高乳製品飲食可能有幫助 (因人而異)"],
            3: ["過氧化苯甲醯 (BPO) 可抗痤瘡桿菌，從低濃度局部使用", "杜鵑花酸也有抗菌效果"],
            4: ["若已經反覆長發炎痘，建議皮膚科：外用/口服抗生素、A 酸等處方治療"],
        },
        "doctor": "",
    },
}


# 保養建議的出處 (給一般民眾的權威說明為主)：小幫手回答時列在「根據」。改建議時要能在這些出處找到依據
REFS = {
    "spots": [
        {"label": "美國皮膚科學會：淡化深色斑點", "url": "https://www.aad.org/public/everyday-care/skin-care-secrets/routine/fade-dark-spots"},
        {"label": "美國皮膚科學會：防曬", "url": "https://www.aad.org/public/everyday-care/sun-protection/shade-clothing-sunscreen/practice-safe-sun"},
        {"label": "菸鹼醯胺淡斑研究 (Hakozaki 等，2002)", "url": "https://pubmed.ncbi.nlm.nih.gov/12100180/"},
    ],
    "wrinkles": [
        {"label": "美國皮膚科學會：A 醇與 A 酸", "url": "https://www.aad.org/public/everyday-care/skin-care-secrets/anti-aging/retinoid-retinol"},
        {"label": "美國皮膚科學會：預防皮膚提早老化", "url": "https://www.aad.org/public/everyday-care/skin-care-secrets/anti-aging/reduce-premature-aging-skin"},
        {"label": "美國皮膚科學會：懷孕期間的保養", "url": "https://www.aad.org/public/everyday-care/skin-care-secrets/routine/pregnancy-skin-care"},
    ],
    "texture": [
        {"label": "美國皮膚科學會：在家安全去角質", "url": "https://www.aad.org/public/everyday-care/skin-care-secrets/routine/safely-exfoliate-at-home"},
        {"label": "美國皮膚科學會：A 醇與 A 酸", "url": "https://www.aad.org/public/everyday-care/skin-care-secrets/anti-aging/retinoid-retinol"},
    ],
    "pores": [
        {"label": "美國皮膚科學會：毛孔粗大怎麼辦", "url": "https://www.aad.org/public/everyday-care/skin-care-secrets/face/treat-large-pores"},
        {"label": "美國食藥署：痘痘成藥的水楊酸濃度", "url": "https://www.ecfr.gov/current/title-21/chapter-I/subchapter-D/part-333/subpart-D"},
        {"label": "美國皮膚科學會：痘疤", "url": "https://www.aad.org/public/diseases/acne/derm-treat/scars"},
    ],
    "brown_spots": [
        {"label": "美國皮膚科學會：肝斑的治療", "url": "https://www.aad.org/public/diseases/a-z/melasma-treatment"},
        {"label": "美國皮膚科學會：淡化深色斑點", "url": "https://www.aad.org/public/everyday-care/skin-care-secrets/routine/fade-dark-spots"},
        {"label": "美國皮膚科學會：防曬", "url": "https://www.aad.org/public/everyday-care/sun-protection/shade-clothing-sunscreen/practice-safe-sun"},
    ],
    "red_areas": [
        {"label": "美國皮膚科學會：泛紅肌膚的保養", "url": "https://www.aad.org/public/diseases/rosacea/triggers/tips"},
        {"label": "美國皮膚科學會：臉為什麼會紅", "url": "https://www.aad.org/public/everyday-care/skin-care-secrets/face/facial-redness"},
        {"label": "美國皮膚科學會：不同痘痘的處理", "url": "https://www.aad.org/public/diseases/acne/diy/types-breakouts"},
    ],
}
for _k, _refs in REFS.items():
    INDICATORS[_k]["refs"] = _refs

GENERAL_TIPS = [
    "防曬是所有指標共同的基礎：每天、全年、陰天也要擦",
    "新產品一次只加一樣，先在手臂內側每天擦一小塊，連續 7~10 天沒問題再用在臉上",
    "酸類、A 醇、高濃度維他命 C 不要同一時段疊加，避免刺激",
    "睡眠、壓力、飲食與抽菸都會反映在皮膚上",
    "保養持續幾個月後再測一次比較效果；用同一支手機、同一個地點與燈光，結果才能比",
]

# ---------------------------------------------------------------- 可信度 (依公開資料集作者標註的驗證結果，README「準確度」)
RELIABILITY = {
    "wrinkles": ("verified", "已驗證", "和 FFHQ-Wrinkle 人工答案比，分數平均差約 10 分、相關 0.87"),
    "red_areas": ("verified", "已驗證", "痘痘 AI 在 ACNE04 專家標註的測試組：逐顆找到 65%、正確 69%，痘痘數和專家相關 0.88；Hayashi 等級差一級以內 98%"),
    "spots": ("partial", "準確度中等", "痘疤、痘印找得到 (集中 3.3~3.6 倍)，但密集的雀斑容易漏抓"),
    "brown_spots": ("reference", "僅供參考", "只能勉強分出正常皮膚與色斑 (AUC 0.63)；肝斑資料上標出的範圍太小、面積和肝斑大小無關；手機沒有偏光片，油光會干擾"),
    "texture": ("reference", "僅供參考", "和年齡有關 (相關 0.38)，但也受照片清晰度影響；沒有公開的人工答案可驗證"),
    "pores": ("reference", "僅供參考", "計分已扣除照片清晰度的影響 (FFHQ 4 萬張：和年齡相關 0.29、和清晰度 0.03)；一般解析度下毛孔只有 1~2 個像素，沒有公開的人工答案可驗證"),
    "uv_spots": ("reference", "實驗性", "需要 365nm UV 燈，尚未驗證"),
    "porphyrins": ("reference", "實驗性", "需要 365nm UV 燈，尚未驗證"),
}

# ---------------------------------------------------------------- 個人化建議
# 門檻 = FFHQ 參考族群子量測的第 75 百分位：超過就算「比一般人明顯」(很多人是 0 的量測往上取，超過門檻的人不超過 25%)。
# 由 scripts/calibrate_advice.py 用全部 FFHQ (約 4 萬張) 算出，寫在 models/advice_calib.json；下面是沒有那個檔時的備用值。
# 網站更新這個檔後要重新啟動。
SUB_TH = {"inflamed": 11, "red_diffuse": 4.3, "vessel": 0.21, "brown_diffuse": 2.9, "brown_focal": 10}
# 皺紋各區密度 (每千像素的皺紋線像素)
WRINKLE_TH = {"forehead": 69, "glabella": 33, "crow": 113, "under_eye": 62, "nasolabial": 95}
_ADVICE_FILE = Path(__file__).resolve().parent.parent.parent / "models" / "advice_calib.json"
if _ADVICE_FILE.exists():
    _adv = json.loads(_ADVICE_FILE.read_text(encoding="utf-8"))
    SUB_TH.update(_adv["sub"])
    WRINKLE_TH.update(_adv["wrinkle"])
REGION_NAMES = {"forehead": "額頭", "glabella": "眉間", "crow_l": "左眼尾", "crow_r": "右眼尾", "under_eye": "眼下",
                "nose": "鼻子", "cheek_l": "左臉頰", "cheek_r": "右臉頰", "nasolabial": "法令紋", "chin": "下巴"}


def personal_advice(key, r, level=1):
    """依病灶類型與位置，回傳 [(你的情況, 建議), ...]。只看已經算好的子量測。
    level = 這個指標的等級：優良 (0) 時不提建議 (避免沒問題也一堆建議)，唯一例外是發炎紅點 (痘痘)：
    紅色區的分數看的是面積，痘痘多但面積小時仍可能是優良，這時也要給痘痘照護建議。"""
    out = []
    if level < 1 and key != "red_areas":
        return out
    reg = r.get("by_region", {})
    if key == "spots":
        b, rd = r.get("brown_count", 0), r.get("red_count", 0)
        if rd > b and rd >= 3:
            out.append((f"紅色斑點 ({rd} 個) 比棕色多，多半是痘痘發炎後的紅色痘印",
                        "痘印會慢慢退：避免摳痘，可用杜鵑花酸或菸鹼醯胺幫助退紅、抗發炎"))
        elif b >= 3:
            out.append((f"棕色斑點 ({b} 個) 為主，多半和日曬或發炎後色素沉澱有關",
                        "防曬是淡斑的前提，再搭配維他命 C、杜鵑花酸或菸鹼醯胺"))
    elif key == "red_areas":
        if r.get("inflamed_spots", 0) >= SUB_TH["inflamed"]:
            out.append((f"有 {r['inflamed_spots']} 個發炎紅點 (比多數人多)，像是發炎中的痘痘",
                        "痘痘照護：水楊酸疏通毛孔、過氧化苯甲醯 (BPO) 局部抗菌；不要擠"))
        if level < 1:
            return out
        if r.get("diffuse_pct", 0) >= SUB_TH["red_diffuse"]:
            out.append((f"大片泛紅約占分析範圍 {r['diffuse_pct']:.0f}%，可能是屏障受損或敏感",
                        "先暫停酸類與 A 醇，用無香料的保濕品修護，泛紅穩定再慢慢加回；洗臉用溫水"))
        if r.get("vessel_pct", 0) >= SUB_TH["vessel"]:
            out.append(("看得到明顯的血管線條 (微血管擴張)",
                        "保養品對微血管擴張效果有限，介意的話可諮詢皮膚科 (例如血管雷射)"))
    elif key == "brown_spots":
        if r.get("diffuse_pct", 0) >= SUB_TH["brown_diffuse"]:
            out.append((f"有大片的色素沉澱 (約 {r['diffuse_pct']:.0f}%)，型態類似肝斑",
                        "肝斑怕刺激與熱：避免強力去角質、熱敷與三溫暖；傳明酸、雷射都要先給皮膚科醫師判斷"))
        if r.get("count", 0) >= SUB_TH["brown_focal"]:
            out.append((f"有 {r['count']} 塊局部色斑，型態類似曬斑或痘痘留下的色素沉澱",
                        "嚴格防曬，搭配杜鵑花酸、麴酸或維他命 C"))
    elif key == "wrinkles":
        dyn = [n for k, n in (("forehead", "額頭"), ("glabella", "眉間")) if reg.get(k, 0) >= WRINKLE_TH[k]]
        if max(reg.get("crow_l", 0), reg.get("crow_r", 0)) >= WRINKLE_TH["crow"]:
            dyn.append("眼尾")
        if dyn:
            out.append((f"{'、'.join(dyn)}的皺紋比較明顯，多半是表情紋 (動態紋)",
                        "表情紋和肌肉收縮有關：保濕與 A 醇能改善細紋，明顯的可諮詢醫師 (例如肉毒桿菌素)"))
        if reg.get("nasolabial", 0) >= WRINKLE_TH["nasolabial"]:
            out.append(("法令紋比較明顯，和膠原流失、皮膚鬆弛有關 (靜態紋)",
                        "A 醇可改善膚質，但深的法令紋保養品效果有限，介意的話可諮詢醫美 (填充、拉提)"))
        if reg.get("under_eye", 0) >= WRINKLE_TH["under_eye"]:
            out.append(("眼下細紋比較明顯", "眼周皮膚薄：用質地溫和的眼霜加強保濕，A 醇從低濃度開始"))
    return out


# ---------------------------------------------------------------- 拍攝品質對各指標的影響 (照片品質警告的關鍵片語 → 受影響的指標)
# 片語要對應 preprocess / analyzer 產生的警告原文，不能太短：例如「反光較多」的警告裡也有「過曝」兩字、
# 連拍「比較模糊，沒有計入分數」也有「模糊」，用太短的字會誤標其他指標
QUALITY_IMPACT = [
    ("影像模糊", ("wrinkles", "texture", "pores"), "照片偏模糊，細紋、紋理、毛孔可能被低估"),
    ("反光較多", ("brown_spots", "red_areas"), "臉上反光較多，色斑與泛紅可能不準"),
    ("光線不均", ("spots", "wrinkles", "brown_spots"), "光線不均，陰影可能被誤判成斑點或皺紋"),
    ("光線太暗", ("spots", "brown_spots", "texture"), "光線太暗，顏色與細節可能失真"),
    ("過曝或反光太多", ("spots", "brown_spots", "texture"), "過曝，斑點與紋理可能被洗掉"),
    ("臉沒有正對鏡頭", ("spots", "wrinkles", "texture", "pores", "brown_spots", "red_areas"), "臉沒有正對鏡頭，部分區域被壓縮"),
    ("分數差距較大", ("spots", "wrinkles", "texture", "pores", "brown_spots", "red_areas"), "連拍的照片之間差距較大"),
]


def quality_notes(warnings):
    """照片品質警告 → {指標: [影響說明]}。"""
    out = {}
    for w in warnings or []:
        for kw, inds, note in QUALITY_IMPACT:
            if kw in w:
                for k in inds:
                    out.setdefault(k, []).append(note)
    return out

DISCLAIMER = ("本系統以一般相機影像進行演算法估計，結果受光線、鏡頭、角度影響，僅供保養參考，"
              "不能取代皮膚科醫師診斷。若有疼痛、快速變化或持續惡化的皮膚問題，請就醫。")

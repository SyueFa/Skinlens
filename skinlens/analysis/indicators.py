"""
八項 VISIA 式指標的影像辨識 (傳統電腦視覺版，不需要訓練資料就能跑)。

每個指標輸出：
  raw      原始量測值 (例如斑點面積%、皺紋長度密度) → 給訓練模型當特徵
  severity 0~100 嚴重度 (用 logistic 函數把 raw 映射過去；參數是經驗值，之後用資料庫標註校正)
  count    偵測到的病灶數
  mask     要疊在臉上顯示的遮罩
  by_region 各分區的量測值

一般手機照片 (可見光) 只能做前 6 項；紫外線色斑、紫質需要上傳 UV 光源照片 (lighting="uv")。
"""
from __future__ import annotations
import json
from pathlib import Path
import cv2
import numpy as np
from skimage.filters import frangi
from . import acne_seg, chromophore, color, pahpi, rasi, sharpness, wrinkle_seg
from .preprocess import hires, base_res, to_face_scale
from skimage.measure import label, regionprops

# 疊圖顏色 (BGR)
COLORS = {
    "spots": (40, 40, 220), "wrinkles": (255, 200, 0), "texture": (0, 200, 255), "pores": (255, 0, 200),
    "uv_spots": (200, 120, 40), "brown_spots": (20, 90, 160), "red_areas": (60, 60, 255), "porphyrins": (0, 255, 255),
}

# logistic 參數 (mid, scale)：raw = mid 時 severity = 50
CALIB = {
    "spots": (0.9, 0.35),        # 斑點面積 %
    "wrinkles": (6.0, 2.5),      # 每千像素皺紋長度
    "texture": (4.0, 1.2),       # 兩頰帶通 (0.25–1 mm) 的 log 亮度標準差 × 100
    "pores": (1.5, 0.6),         # 每平方公分毛孔數
    "uv_spots": (3.0, 1.2),      # UV 暗斑面積 %
    "brown_spots": (2.5, 1.0),   # 棕色斑面積 % (ROI 內)
    "red_areas": (6.0, 2.5),     # 泛紅面積 %
    "porphyrins": (8.0, 3.0),    # 每萬像素紫質螢光點
}

# 用參考族群校準過的參數 (scripts/calibrate_full.py 產生) 覆蓋上面的經驗值
_CALIB_FILE = Path(__file__).resolve().parent.parent.parent / "models" / "calib.json"
if _CALIB_FILE.exists():
    CALIB.update({k: tuple(v) for k, v in json.loads(_CALIB_FILE.read_text(encoding="utf-8"))["calib"].items()})

# AI 皺紋分割的計分：和 FFHQ-Wrinkle 人工答案完全相同的換算 (scripts/import_ffhq_wrinkle.py 產生)
_WRINKLE_LABEL_FILE = _CALIB_FILE.parent / "wrinkle_label.json"
WRINKLE_SEG_CALIB = None
if _WRINKLE_LABEL_FILE.exists():
    _w = json.loads(_WRINKLE_LABEL_FILE.read_text(encoding="utf-8"))
    WRINKLE_SEG_CALIB = (_w["mid"], _w["scale"], _w["eps"])


# 紅色區 (RBX 式) 的門檻：單位是「高出全臉血紅素基準幾個標準差 (MAD 換算)」
RED_Z_DIFFUSE = 2.0     # 大片泛紅 (平滑後)
RED_Z_FOCAL = 3.0       # 局部紅點 (相對周圍)
# 斑點 (色素圖的局部偏高)：周圍範圍 σ (px，臉寬 600)、門檻 z、雜訊下限 (黑色素, 血紅素；光學密度單位)
SPOT_SIGMA = 10.0
SPOT_Z = 3.0
SPOT_FLOOR = (0.022, 0.011)   # 約手機照片的局部雜訊 (FFHQ 網路照片壓縮雜訊較大，第 5 百分位才到這裡)
SPOT_MIN_SOLIDITY = 0.75
SPOT_ROI = ("forehead", "glabella", "nose", "cheek_l", "cheek_r")   # VISIA 斑點的分析範圍
# 棕色斑 (黑色素圖)：大片色素沉澱 (肝斑) 與局部色斑
BROWN_Z_DIFFUSE = 2.0
BROWN_Z_FOCAL = 2.5
BROWN_SIGMA = 15.0
# 實際尺寸：成人瞳距平均約 63 mm，用它把像素換成 mm (毛孔、紋理在不同解析度的照片上才可比)
MM_PER_IPD = 63.0
PORE_R_MM = (0.15, 0.25, 0.4)       # 偵測的毛孔半徑 (多尺度)
PORE_AREA_MM2 = (0.03, 0.8)         # 毛孔面積範圍
PORE_Z = 3.5
PORE_FLOOR = 0.012                  # 毛孔響應的雜訊下限 (光學密度)
PORE_ROI = ("nose", "cheek_l", "cheek_r")          # VISIA：兩頰 + 鼻子 (不含額頭)
TEXTURE_BAND_MM = (0.25, 1.0)       # 紋理帶通 (DoG) 的兩個尺度：避開感光 / JPEG 雜訊，也避開大範圍起伏
TEXTURE_ROI = ("cheek_l", "cheek_r")                # VISIA：只看兩頰

def logistic(x, mid, scale):
    return float(100 / (1 + np.exp(-(x - mid) / scale)))


def _filter_components(binary, min_area, max_area, max_ecc=None, min_ecc=None, min_len=None, min_solidity=None):
    lab = label(binary > 0)
    keep = []
    for r in regionprops(lab):
        if not (min_area <= r.area <= max_area):
            continue
        if min_solidity is not None and r.solidity < min_solidity:   # 月牙形、不規則形 (鼻翼溝、陰影邊緣)
            continue
        if max_ecc is not None and r.eccentricity > max_ecc:
            continue
        if min_ecc is not None and r.eccentricity < min_ecc:
            continue
        if min_len is not None and r.axis_major_length < min_len:
            continue
        keep.append(r.label)
    return np.isin(lab, keep), len(keep)


def _core(pp, k=11):
    """侵蝕過的皮膚遮罩：避開臉部邊緣、髮際、五官交界的陰影，減少誤判。"""
    return cv2.erode(pp["skin"], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))) > 0


def _by_region(mask, regions, fn):
    res = {}
    for k, rm in regions.items():
        area = int((rm > 0).sum())
        if area > 200:
            res[k] = round(fn(mask & (rm > 0), rm > 0, area), 3)
    return res


def _area_pct(m, rm, area):
    return 100 * m.sum() / area


def _pack(name, raw, count, mask, regions, by_region_fn=_area_pct, extra=None, calib=None):
    mid, sc, *log_eps = calib or CALIB[name]
    x = np.log(raw + log_eps[0]) if log_eps else raw     # 校準檔可指定在對數尺度上計算 (右偏分布)
    return {"raw": round(float(raw), 3), "severity": round(logistic(x, mid, sc), 1), "count": int(count),
            "mask": mask, "by_region": _by_region(mask, regions, by_region_fn), **(extra or {})}


# ------------------------------------------------------------------------ 可見光指標
def _local_z(img, valid, sigma, floor):
    """色素圖的「局部偏高」：減掉周圍的平均 (只用有效皮膚做加權模糊，五官、反光不會被抹進來)，
    再除以自己臉上的雜訊 (MAD 換算的標準差，至少 floor，避免很乾淨的臉把微小起伏也放大成斑點)。"""
    v = valid.astype(np.float32)
    num = cv2.GaussianBlur(np.where(valid, img, 0).astype(np.float32), (0, 0), sigma)
    den = cv2.GaussianBlur(v, (0, 0), sigma)
    local = img - num / np.maximum(den, 1e-3)
    med, sig = chromophore.robust_stats(local[valid])
    return (local - med) / max(sig, floor)


def _spot_exclude(pp):
    """斑點偵測額外排除的五官交界 (天生色差、陰影、鬍根，不是斑點)：
      鼻翼與鼻孔下緣  鼻翼溝天生較紅、鼻孔邊有陰影、男生還有鬍根
      嘴角            唇緣偏紅、嘴角紋路的陰影、鬍根
      內眼角          淚阜的粉紅色、鼻樑側面的陰影"""
    kp, ipd = pp["kp"], pp["ipd"]
    cx = (kp["eye_l"][0] + kp["eye_r"][0]) / 2
    ny = kp["nose"][1]
    m = np.zeros(pp["skin"].shape, np.uint8)
    cv2.rectangle(m, (int(cx - 0.32 * ipd), int(ny - 0.08 * ipd)), (int(cx + 0.32 * ipd), int(ny + 0.22 * ipd)), 1, -1)
    for k in ("mouth_l", "mouth_r"):
        cv2.circle(m, (int(kp[k][0]), int(kp[k][1])), int(0.2 * ipd), 1, -1)
    polys = pp.get("polys")
    for k in ("eye_l", "eye_r"):
        if polys:
            p = polys[k]
            inner = p[np.argmin(np.abs(p[:, 0] - cx))]      # 眼睛輪廓最靠近鼻樑的點 = 內眼角
        else:
            e = kp[k]
            inner = (e[0] + np.sign(cx - e[0]) * 0.25 * ipd, e[1])
        cv2.circle(m, (int(inner[0]), int(inner[1])), int(0.16 * ipd), 1, -1)
    if polys:   # 唇緣再多留一點距離
        lips = np.zeros_like(m)
        cv2.fillPoly(lips, [polys["lips"].astype(np.int32)], 1)
        m |= cv2.dilate(lips, np.ones((int(0.14 * ipd) | 1,) * 2, np.uint8))
    return m > 0


def _roi(regions, names):
    m = None
    for k in names:
        r = regions[k] > 0
        m = r if m is None else (m | r)
    return m


def _spot_roi(pp):
    """斑點的分析範圍 (VISIA 總覽畫面的青色框：額頭 + 鼻子 + 兩頰)。"""
    return _roi(pp["regions"], SPOT_ROI)


FOLD_Z = 2.5          # 凹摺陰影：光照成分比周圍暗幾個標準差
FOLD_MIN_OD = 0.06    # 而且至少暗約 6% (光學密度)


def _fold_mask(pp):
    """凹摺與陰影 (法令紋、笑起來的蘋果肌下緣、眼窩)：色素分離的「光照」成分比周圍明顯偏高 (偏暗) 的帶狀區。
    陰影不是完美的灰 (皮膚之間互相反射會讓陰影偏棕紅)，會漏一點到黑色素圖、也會被紋理濾波當成凹凸，
    所以棕色斑、紋理、毛孔都排除這裡。尺度約 2–10% 瞳距，比毛孔、斑點大，比光照場小。"""
    if "_fold" in pp:
        return pp["_fold"]
    skin = pp["skin"] > 0
    sh = chromophore.shading(chromophore.face_lin(pp))
    w = skin.astype(np.float32)
    nb = lambda img, s: cv2.GaussianBlur(img * w, (0, 0), s) / np.maximum(cv2.GaussianBlur(w, (0, 0), s), 1e-3)
    ipd = pp["ipd"]
    d = nb(sh, max(1.0, 0.02 * ipd)) - nb(sh, 0.1 * ipd)
    if skin.sum() < 500:
        m = np.zeros(skin.shape, bool)
    else:
        med, sig = chromophore.robust_stats(d[skin])
        m = (d - med > max(FOLD_Z * sig, FOLD_MIN_OD)) & skin
        m = cv2.dilate(m.astype(np.uint8), np.ones((int(0.03 * ipd) | 1,) * 2, np.uint8)) > 0
    pp["_fold"] = m
    return m


def _eyelid_mask(pp):
    """上眼皮 (眼睛到眉毛之間)：皮膚薄、血管多，天生偏紅偏暗 (VISIA 閉眼拍，眼皮會被拍到但不計分)。"""
    polys = pp.get("polys")
    m = np.zeros(pp["skin"].shape, np.uint8)
    if not polys:
        for k in ("eye_l", "eye_r"):
            e = pp["kp"][k]
            cv2.ellipse(m, (int(e[0]), int(e[1] - 0.15 * pp["ipd"])),
                        (int(0.38 * pp["ipd"]), int(0.25 * pp["ipd"])), 0, 0, 360, 1, -1)
        return m > 0
    for e, b in (("eye_l", "brow_l"), ("eye_r", "brow_r")):
        hull = cv2.convexHull(np.vstack([polys[e], polys[b]]).astype(np.int32))
        cv2.fillConvexPoly(m, hull, 1)
    return cv2.dilate(m, np.ones((int(0.06 * pp["ipd"]) | 1,) * 2, np.uint8)) > 0


def detect_spots(pp):
    """斑點：和周圍膚色有明顯顏色差異的棕色或紅色小斑塊 (曬斑、雀斑、痣、痘疤、痘印)。仿 VISIA：
      1. 色素分離 (chromophore.py)：黑色素圖 (棕) + 血紅素圖 (紅)。光學密度裡光照強弱是三通道等量變化，
         被分到第三個成分 → 等於已經做了光照平整，陰影、皺紋凹陷、毛孔的暗影不會被當成斑點
      2. 兩張圖各自找「比周圍明顯偏高」的地方 (局部 z > SPOT_Z)
      3. 只在 VISIA 的 ROI 找 (額頭、眉間、鼻子、兩頰；SPOT_ROI)：眼角、黑眼圈、嘴角、下巴的
         天生色差和鬍根不算進來
      4. 留下小而不細長的塊 (排除皺紋、毛髮) → 依哪種色素偏高較多分成棕色 / 紅色斑點
      5. 量化：斑點面積占 ROI 有效皮膚 %、個數 (棕色 / 紅色)
    沒有色素方向檔時退回舊方法 (光照平整後的 L 通道黑帽運算)。"""
    mh = chromophore.maps(pp)
    skin = _core(pp)
    if mh is None or skin.sum() < 500:
        return _detect_spots_lab(pp)
    valid = skin & ~chromophore.invalid_mask(pp, skin) & ~_spot_exclude(pp)
    roi = valid & _spot_roi(pp)
    if roi.sum() < 500:
        roi = valid
    mel = cv2.GaussianBlur(mh[0], (0, 0), 1.0)    # 壓掉感光雜訊 / JPEG 區塊
    hem = cv2.GaussianBlur(mh[1], (0, 0), 1.0)
    zm = _local_z(mel, valid, SPOT_SIGMA, SPOT_FLOOR[0])
    zh = _local_z(hem, valid, SPOT_SIGMA, SPOT_FLOOR[1])
    # 周圍基準與雜訊用整張臉的有效皮膚算，只在 ROI 裡找斑點
    cand = ((zm > SPOT_Z) | (zh > SPOT_Z)) & roi
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
    # 斑點多半是實心的圓塊；鼻翼溝 (天生較紅) 的月牙形、陰影邊緣的不規則形用實心度排除
    mask, n = _filter_components(cand, 10, 900, max_ecc=0.93, min_solidity=SPOT_MIN_SOLIDITY)
    lab_img = label(mask)
    n_brown = n_red = 0
    px_mm = pp["ipd"] / MM_PER_IPD
    spot_list = []          # 每一顆：中心 (臉部座標)、直徑 mm、顏色、深淺 (比周圍高出幾個標準差)；仿 PAHPI 計分用
    for r in regionprops(lab_img):
        sel = lab_img == r.label
        m_z, h_z = float(zm[sel].mean()), float(zh[sel].mean())
        brown = m_z >= h_z
        n_brown += brown
        n_red += not brown
        spot_list.append({"x": round(float(r.centroid[1]), 1), "y": round(float(r.centroid[0]), 1),
                          "d_mm": round(2 * np.sqrt(r.area / np.pi) / px_mm, 2), "color": "brown" if brown else "red",
                          "z": round(max(m_z, h_z), 2)})
    raw = 100 * mask.sum() / max(int(roi.sum()), 1)
    extra = {"brown_count": n_brown, "red_count": n_red, "method": "chromophore", "spot_list": spot_list}
    if not acne_seg.available():
        return _pack("spots", raw, n, mask, pp["regions"], extra=extra)
    # 痘疤類 = 和痘痘 AI 偵測範圍距離 ≤ SCAR_NEAR_MM 的斑點，其餘是其他斑點 (雀斑等)；再仿 PAHPI 計分 (pahpi.py)
    amask = _acne_ai(pp)[0].astype(np.uint8)
    dist = cv2.distanceTransform(1 - amask, cv2.DIST_L2, 3) / px_mm if amask.any() else None
    H, W = amask.shape
    for sp in spot_list:
        near = dist is not None and dist[min(int(sp["y"]), H - 1), min(int(sp["x"]), W - 1)] <= pahpi.SCAR_NEAR_MM
        sp["cls"] = "scar" if near else "other"
    extra["scar_count"] = sum(sp["cls"] == "scar" for sp in spot_list)
    extra["other_count"] = len(spot_list) - extra["scar_count"]
    res = _pack("spots", raw, n, mask, pp["regions"], extra=extra)
    res["pahpi_measure"] = pahpi.measure(spot_list)
    r = pahpi.score(res["pahpi_measure"])
    if r is not None:
        res["severity_area"], res["pahpi"], res["severity"] = res["severity"], r, r["severity"]
    return res


def _detect_spots_lab(pp):
    """舊方法：比周圍皮膚暗的小色塊。光照平整後的 L 通道黑帽運算，再排除細長的 (皺紋 / 毛髮)。"""
    skin = _core(pp)
    L = cv2.cvtColor(pp["face_flat"], cv2.COLOR_BGR2LAB)[..., 0]   # 光照平整後：陰影側的斑點對比不會被壓低
    bh =cv2.morphologyEx(L, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (17, 17)))
    cand = (bh > 13) & skin
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
    mask, n = _filter_components(cand, 8, 900, max_ecc=0.93)
    raw = 100 * mask.sum() / max(skin.sum(), 1)
    return _pack("spots", raw, n, mask, pp["regions"], extra={"method": "lab"})


def detect_brown_spots(pp):
    """棕色斑：表皮與真皮的黑色素沉澱 (肝斑、曬斑、雀斑、發炎後色素沉澱)。仿 VISIA RBX 的 B 通道，流程同紅色區：
      1. 黑色素圖 (chromophore.py)：光照、陰影、血紅素被分到其他成分
      2. 以自己整張臉的黑色素基準 (中位數、MAD) 為單位 (z)，找兩種異常：
           大片色素沉澱  平滑後高於全臉基準 (肝斑、曬黑不均)
           局部色斑      明顯高於周圍 (曬斑、雀斑、痘疤色素沉澱)
      3. 只在 VISIA 的 ROI 找 (額頭、眉間、鼻子、兩頰)；眼皮、五官交界排除
      4. 量化：面積 % (raw)、塊數、強度 (平均高出基準幾個標準差)、色素不均度 (ROI 內黑色素的標準差)
    沒有色素方向檔時退回 Lab 的舊方法。"""
    mh = chromophore.maps(pp)
    skin = _core(pp)
    if mh is None or skin.sum() < 500:
        return _detect_brown_spots_lab(pp)
    valid = skin & ~chromophore.invalid_mask(pp, skin) & ~_spot_exclude(pp) & ~_eyelid_mask(pp)
    roi = valid & _spot_roi(pp) & ~_fold_mask(pp)
    if roi.sum() < 500:
        roi = valid
    mel = cv2.GaussianBlur(mh[0], (0, 0), 1.2)
    base, sig = chromophore.robust_stats(mel[valid])
    sig = max(sig, SPOT_FLOOR[0])
    z = (mel - base) / sig
    diffuse = (cv2.GaussianBlur(z, (0, 0), 6) > BROWN_Z_DIFFUSE) & roi
    diffuse, _ = _filter_components(diffuse, 80, 10 ** 7)
    zl = _local_z(mel, valid, BROWN_SIGMA, SPOT_FLOOR[0])
    focal = (zl > BROWN_Z_FOCAL) & (z > 1.0) & roi
    focal = cv2.morphologyEx(focal.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    focal, _ = _filter_components(focal, 15, 5000, max_ecc=0.95, min_solidity=0.6)
    mask = diffuse | focal
    n = int(label(mask).max())
    raw = 100 * mask.sum() / max(int(roi.sum()), 1)
    intensity = float(z[mask].mean()) if mask.any() else 0.0
    _, uneven = chromophore.robust_stats(mel[roi])
    return _pack("brown_spots", raw, n, mask, pp["regions"],
                 extra={"pigment_unevenness": round(100 * uneven, 3), "intensity": round(intensity, 3),
                        "diffuse_pct": round(100 * diffuse.sum() / max(int(roi.sum()), 1), 3),
                        "method": "melanin"})


def _detect_brown_spots_lab(pp):
    """舊方法：比周圍暗 + 偏黃棕 (Lab 的 b* 較高)。"""
    skin = _core(pp, 15)
    lab = cv2.cvtColor(pp["face_flat"], cv2.COLOR_BGR2LAB).astype(np.float32)   # 光照平整後
    L, b = lab[..., 0], lab[..., 2]
    Ld = L - cv2.GaussianBlur(L, (0, 0), 15)
    bd = b - cv2.GaussianBlur(b, (0, 0), 15)
    cand = (Ld < -7) & (bd > 2) & skin
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    mask, n = _filter_components(cand, 15, 5000, max_ecc=0.95)
    raw = 100 * mask.sum() / max(skin.sum(), 1)
    unevenness = float(np.std(b[skin])) if skin.any() else 0
    return _pack("brown_spots", raw, n, mask, pp["regions"], extra={"pigment_unevenness": round(unevenness, 2)})


def detect_red_areas(pp):
    """紅色區：血管擴張/發炎 (泛紅、酒糟、痘痘發炎、敏感)。仿 VISIA RBX 的流程：
      1. 反光排除 (VISIA 用交叉偏振光消除表面油光；手機沒有偏振片，改成偵測反光像素後排除)
      2. 色素分離：線性空間白平衡 → 光學密度 → 血紅素圖 (chromophore.py，Tsumura 1999；VISIA 的 R 通道)
         黑色素與陰影被分到其他成分，紅黑交雜的痘印也只取血紅素
      3. 以自己整張臉的血紅素基準 (中位數、MAD) 找三種異常：
           大片泛紅  平滑後高於全臉基準 (酒糟、敏感泛紅)
           局部紅點  明顯高於周圍 (發炎丘疹、痘痘)
           血管線條  血紅素圖上的亮脊線 (擴張的微血管)
      4. 量化：面積 % (raw)、紅點數 (count)、強度 (異常區平均高出基準幾個標準差)
    沒有色素方向檔 (models/chromophore.json) 時退回 Lab a* 的舊方法。"""
    mh = chromophore.maps(pp)
    skin = _core(pp)
    if mh is None or skin.sum() < 500:
        return _detect_red_areas_lab(pp)
    # 眼皮天生偏紅 (皮膚薄、血管多) → 不算進基準也不偵測；偵測只在 VISIA 的 ROI (額頭、眉間、鼻子、兩頰)，
    # 下巴邊緣、鬍子區、嘴角不算
    valid = skin & ~chromophore.invalid_mask(pp, skin) & ~_eyelid_mask(pp)
    roi = valid & _spot_roi(pp)
    if roi.sum() < 500:
        roi = valid
    zone = roi | (valid & (pp["regions"].get("chin", 0) > 0))   # 偵測範圍多含下巴 (RASI 四區)；raw 仍只算 roi
    hemo = cv2.GaussianBlur(mh[1], (0, 0), 1.2)             # 壓掉感光雜訊 / JPEG 區塊
    base, sig = chromophore.robust_stats(hemo[valid])
    z = (hemo - base) / sig                                   # 高出全臉基準幾個標準差

    # 大片泛紅：只和自己的臉比。不用族群的絕對門檻：手機照片光源不受控，白平衡後殘留的色偏
    # 會投影到血紅素方向，暖光下整張臉都被判成泛紅 (VISIA 能直接比是因為燈光固定)。
    # 整張臉偏紅的程度留給特徵 chromo.hemoglobin_mean，由校正模型從人工評分學。
    zs = cv2.GaussianBlur(z, (0, 0), 6)
    diffuse = (zs > RED_Z_DIFFUSE) & zone
    diffuse, _ = _filter_components(diffuse, 80, 10 ** 7)

    local = hemo - cv2.GaussianBlur(hemo, (0, 0), 12)
    lb, ls = chromophore.robust_stats(local[valid])
    focal_c = (((local - lb) / ls) > RED_Z_FOCAL) & (z > 1.0) & zone
    focal_c = cv2.morphologyEx(focal_c.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)) > 0
    papules, n_pap = _filter_components(focal_c, 12, 400, max_ecc=0.9)

    fr = frangi(np.clip(z, -3, 8) / 8, sigmas=(1.0, 1.5, 2.0), black_ridges=False)
    fr = fr / (fr[zone].max() + 1e-9)
    vessels, _ = _filter_components((fr > 0.15) & (z > 1.0) & zone, 10, 3000, min_ecc=0.95, min_len=12)

    mask = diffuse | papules | vessels
    n_valid = max(int(roi.sum()), 1)
    raw = 100 * (mask & roi).sum() / n_valid     # 紅色區面積 % (量測值；只算原本的 ROI)
    intensity = float(z[mask].mean()) if mask.any() else 0.0
    extra = {"inflamed_spots": int(n_pap), "intensity": round(intensity, 3),
             "diffuse_pct": round(100 * (diffuse & roi).sum() / n_valid, 3),
             "vessel_pct": round(100 * (vessels & roi).sum() / n_valid, 3), "method": "rbx"}
    acne = _acne_ai(pp) if acne_seg.available() else None
    if acne is None:
        return _pack("red_areas", raw, n_pap, mask, pp["regions"], extra=extra)
    # 痘痘數改用 AI (ACNE04 測試組 F1 0.642 vs 局部紅點 0.222)：標示圖換成 AI 找到的痘痘
    a_mask, left, right, centers = acne
    n_acne = left + right
    extra.update(inflamed_spots=n_acne, acne_left=left, acne_right=right, acne_method="ai",
                 hayashi_grade=acne_seg.hayashi_grade(max(left, right)))
    res = _pack("red_areas", raw, n_acne, diffuse | vessels | a_mask, pp["regions"], extra=extra)
    hs = acne_seg.hayashi_severity(max(left, right))
    res["severity_area"], res["severity_hayashi"] = res["severity"], hs
    # 嚴重度：泛紅、痘痘、微血管混合計分 (仿 RASI，rasi.py)；沒有校準檔時退回 max(面積, Hayashi)
    res["rasi_measure"] = rasi.measure(pp["regions"], valid, diffuse, vessels, zs, centers, pp["ipd"] / MM_PER_IPD,
                                       kp=pp["kp"], ipd=pp["ipd"])
    r = rasi.score(res["rasi_measure"])
    if r is None:
        res["severity"] = max(res["severity"], hs)
    else:
        res["rasi"], res["severity"] = r, r["severity"]
    return res


def _acne_ai(pp):
    """AI 痘痘偵測 (高解析度臉部，縮放到訓練尺度) → (600 px 臉部座標的痘痘遮罩, 左半臉顆數, 右半臉顆數, 中心點)。
    只算皮膚上的 (排除頭髮、眼睛、嘴唇、反光)，以鼻尖為中線分左右；Hayashi 是算每半臉。
    同一張照片只跑一次 (斑點的痘疤分類、紅色區共用)。"""
    if "_acne_ai" in pp:
        return pp["_acne_ai"]
    hr = hires(pp)
    lesions = acne_seg.detect(color.to_srgb(hr["lin"]), hr["ipd"] / MM_PER_IPD)
    skin = _core(pp) & ~chromophore.invalid_mask(pp, pp["skin"] > 0) & ~_eyelid_mask(pp)
    H, W = skin.shape
    m = np.zeros((H, W), np.uint8)
    cx = float(pp["kp"]["nose"][0])
    left = right = 0
    centers = []
    for x, y, r in lesions:
        fx, fy, fr = x / hr["k"], y / hr["k"], max(1.5, r / hr["k"])
        if not (0 <= fx < W and 0 <= fy < H and skin[int(fy), int(fx)]):
            continue
        cv2.circle(m, (int(round(fx)), int(round(fy))), int(round(fr)), 1, -1)
        centers.append((fx, fy))
        if fx < cx:
            left += 1
        else:
            right += 1
    pp["_acne_ai"] = (m.astype(bool) & skin, left, right, centers)
    return pp["_acne_ai"]


def _detect_red_areas_lab(pp):
    """舊方法：Lab 的 a* 明顯高於自己臉部的中位數。"""
    skin = _core(pp)
    a = cv2.cvtColor(pp["face"], cv2.COLOR_BGR2LAB)[..., 1].astype(np.float32)
    if not skin.any():
        return _pack("red_areas", 0, 0, np.zeros_like(skin), pp["regions"])
    ad = a - np.median(a[skin])
    cand = (ad > 7) & skin
    cand = cv2.morphologyEx(cand.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)) > 0
    mask, _ = _filter_components(cand, 20, 10 ** 7)
    # 小而集中的紅點 → 可能是發炎性痘痘
    papules, n_pap = _filter_components((ad > 11) & skin, 12, 400, max_ecc=0.9)
    raw = 100 * mask.sum() / skin.sum()
    return _pack("red_areas", raw, n_pap, mask, pp["regions"], extra={"inflamed_spots": int(n_pap), "method": "lab"})


def detect_wrinkles(pp):
    """皺紋：有 AI 模型 (U-Net) 就用它畫出的皺紋線計分，否則用傳統 Frangi 濾波。"""
    if wrinkle_seg.available() and WRINKLE_SEG_CALIB is not None:
        return _detect_wrinkles_unet(pp)
    return _detect_wrinkles_frangi(pp)


def _detect_wrinkles_unet(pp):
    """U-Net 畫出皺紋線 → 皺紋量 = 線條像素 ÷ 臉寬² (和人工答案同公式、同換算)。
    FFHQ-Wrinkle 測試組：Dice 0.618 (Frangi 0.108)，皺紋量和人工相關 0.87。"""
    reg = pp["regions"]
    mask = wrinkle_seg.predict_mask(pp["face_unet"])   # U-Net 用訓練時的舊版校色輸入
    kp = pp["kp"]
    face_w = max(float(kp["face_r"][0] - kp["face_l"][0]), 1.0)
    raw = float(mask.sum()) / face_w ** 2
    n, _ = cv2.connectedComponents(mask.astype(np.uint8))
    return _pack("wrinkles", raw, n - 1, mask, reg, calib=WRINKLE_SEG_CALIB,
                 by_region_fn=lambda m, rm, area: 1000 * m.sum() / area,
                 extra={"method": "unet", "length_mm": _length_mm(mask, pp)})


def _length_mm(mask, pp):
    """皺紋總長度 (mm)：線條骨架的像素數 (斜向一步算 √2) ÷ 每公釐像素數 (瞳距 ÷ 63 mm)。報告的絕對分數用。"""
    from skimage.morphology import skeletonize
    sk = skeletonize(mask > 0).astype(np.uint8)
    if not sk.any():
        return 0.0
    h = (sk[:, 1:] & sk[:, :-1]).sum() + (sk[1:] & sk[:-1]).sum()
    d = (sk[1:, 1:] & sk[:-1, :-1]).sum() + (sk[1:, :-1] & sk[:-1, 1:]).sum()
    px = max(float(h + np.sqrt(2) * d), float(sk.sum()))   # 相鄰骨架點的連線長度；孤立點至少算 1 px
    return round(px / (pp["ipd"] / MM_PER_IPD), 1)


def _detect_wrinkles_frangi(pp):
    """傳統方法：Frangi 脊線濾波找暗色細長線條，只在易長皺紋的區域 (額頭、眉間、魚尾、眼下、法令紋)。"""
    reg = pp["regions"]
    zone = np.zeros(pp["skin"].shape, bool)
    for k in ("forehead", "glabella", "crow_l", "crow_r", "under_eye", "nasolabial"):
        zone |= reg[k] > 0
    g = cv2.GaussianBlur(pp["gray_clahe"], (3, 3), 0).astype(np.float32) / 255
    fr = frangi(g, sigmas=(1.5, 2.5, 3.5), black_ridges=True)
    fr = fr / (fr[zone].max() + 1e-9) if zone.any() else fr
    cand = (fr > 0.12) & zone
    mask, n = _filter_components(cand, 25, 10 ** 6, min_ecc=0.96, min_len=22)
    # 用骨架長度當皺紋長度
    from skimage.morphology import skeletonize
    skel = skeletonize(mask)
    raw = 1000 * skel.sum() / max(zone.sum(), 1)
    return _pack("wrinkles", raw, n, mask, reg, extra={"method": "frangi"},
                 by_region_fn=lambda m, rm, area: 1000 * skeletonize(m).sum() / area)


def zone_spec_free(pp, hr):
    """高解析度座標上「不是反光 / 過曝」的像素 (VISIA 用偏光消除油光，手機只能排除)。"""
    if "spec_free" not in hr:
        skin = pp["skin"] > 0
        spec = chromophore.invalid_mask(pp, skin).astype(np.uint8)
        H, W = hr["skin"].shape[:2]
        if spec.shape[:2] != (H, W):
            spec = cv2.resize(spec, (W, H), interpolation=cv2.INTER_NEAREST)
        hr["spec_free"] = spec == 0
    return hr["spec_free"]


def _hr_fold_free(pp, hr):
    """高解析度座標上「不是凹摺陰影」的像素。"""
    if "fold_free" not in hr:
        f = _fold_mask(pp).astype(np.uint8)
        H, W = hr["skin"].shape[:2]
        if f.shape[:2] != (H, W):
            f = cv2.resize(f, (W, H), interpolation=cv2.INTER_NEAREST)
        hr["fold_free"] = f == 0
    return hr["fold_free"]


def _hr_zone(pp, hr, names):
    """高解析度影像上的分析範圍：指定分區、扣掉反光，再從皮膚邊緣往內縮約 3 mm
    (臉的外緣、鼻孔、五官交界的明暗落差會被濾波當成凹凸)。"""
    e = int(3.0 * hr["ipd"] / MM_PER_IPD) | 1
    core = cv2.erode(hr["skin"], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (e, e))) > 0
    return _roi(hr["regions"], names) & core & zone_spec_free(pp, hr) & _hr_fold_free(pp, hr)


def detect_texture(pp):
    """紋理：皮膚表面平滑度 (凹凸、粗糙、痘疤)。仿 VISIA 只看兩頰：
      1. 高解析度臉部 (原圖重取，最多 2.5 倍)，光照平整後取 log 亮度 = 同態濾波：
         亮度變成「相對對比」，亮處、暗處的凹凸一樣大；大範圍的光線漸層已被平整掉
      2. 帶通 (DoG，0.25–1 mm，用瞳距換成像素)：太細的是感光 / JPEG 雜訊，太粗的是臉的輪廓起伏，都不算
      3. 只看兩頰，扣掉反光 (鼻子、額頭的油光和毛孔會干擾)
      4. 量化：帶通殘差的標準差 (× 100，約等於凹凸造成的亮度起伏 %) → 族群校準
    尺度用 mm 定義，臉大臉小、照片解析度不同時量到的是同樣大小的凹凸。
    另記雜訊參考值 (只當校正模型特徵，不改分數)：
      noise       比紋理更細的成分 (log 亮度 − σ 0.7 px 模糊) 的標準差 × 100，主要是感光元件 / JPEG 雜訊與銳利化
      noise_ratio 紋理 ÷ 雜訊。手機的銳利化會讓細節和雜訊一起變強，比值抵銷掉一部分：
                  同一支 iPhone 兩張 3.04 / 2.97 (紋理本身 22 / 36 分)，但換手機會偏移 (小米 2.3)，所以不直接計分"""
    hr = hires(pp)
    zone = _hr_zone(pp, hr, TEXTURE_ROI)
    if zone.sum() < 500:
        return _pack("texture", 0, 0, np.zeros(pp["skin"].shape, bool), {})
    px_mm = hr["ipd"] / MM_PER_IPD
    Y = np.log(np.maximum(hr["lin"] @ np.asarray(color.Y_BGR, np.float32), 1e-4)).astype(np.float32)
    s1 = max(0.7, TEXTURE_BAND_MM[0] * px_mm)
    s2 = TEXTURE_BAND_MM[1] * px_mm
    w = ((hr["skin"] > 0) & zone_spec_free(pp, hr)).astype(np.float32)

    def nblur(s):      # 只用皮膚加權的模糊：頭髮、背景、反光的明暗落差不會滲進來
        return cv2.GaussianBlur(Y * w, (0, 0), s) / np.maximum(cv2.GaussianBlur(w, (0, 0), s), 1e-3)
    dog = nblur(s1) - nblur(s2)

    def rough(sel):
        v = dog[sel]
        lo, hi = np.percentile(v, [0.5, 99.5])      # 少數極端值 (漏網的反光、睫毛) 不影響
        return 100 * float(np.std(np.clip(v, lo, hi)))

    raw = rough(zone)
    noise = 100 * float(np.std((Y - cv2.GaussianBlur(Y, (0, 0), 0.7))[zone]))
    k = int(2 * px_mm) | 1                          # 局部粗糙度：約 2 mm 的範圍
    local = 100 * np.sqrt(np.maximum(cv2.blur(dog ** 2, (k, k)), 0))
    mask = to_face_scale((local > max(1.6 * raw, 1.0)) & zone, pp)
    res = _pack("texture", raw, 0, mask, {})
    # 不做清晰度校正：校正後和年齡、Kaggle 的相關都變低 (清晰度是用臉部細節算的，粗糙皮膚本身細節就多，會連真的紋理一起扣掉)
    res["noise"] = round(noise, 3)
    res["noise_ratio"] = round(raw / max(noise, 1e-3), 3)
    res["by_region"] = {r: round(rough((hr["regions"][r] > 0) & zone), 3) for r in TEXTURE_ROI
                        if ((hr["regions"][r] > 0) & zone).sum() > 200 * hr["k"] ** 2}
    return res


def _pore_response(sh, px_mm):
    """多尺度 LoG：毛孔 = 比周圍暗 (光照成分偏高) 的小圓點。尺度依實際大小 (mm) 換成像素，取各尺度最大值。"""
    best = None
    for r in PORE_R_MM:
        s = max(0.7, r * px_mm / np.sqrt(2))
        resp = -(s ** 2) * cv2.Laplacian(cv2.GaussianBlur(sh, (0, 0), s), cv2.CV_32F)
        best = resp if best is None else np.maximum(best, resp)
    return best


def detect_pores(pp):
    """毛孔：兩頰 + 鼻子的小圓形暗點 (VISIA 的範圍，不含額頭)。
      1. 高解析度臉部 (原圖重取，最多 2.5 倍)：臉寬 600 px 時毛孔只有 1–2 個像素
      2. 去掉色素干擾：用色素分離的「光照 / 凹凸」成分 (雀斑、痘印被分到黑色素 / 血紅素，不會被當成毛孔)，
         不用 CLAHE (各區增強幅度不同，固定門檻會失準)
      3. 多尺度 LoG (毛孔半徑 0.15 / 0.25 / 0.4 mm，用瞳距換成像素)，比自己臉上的雜訊高 PORE_Z 倍以上
      4. 面積 0.03–0.8 mm²、接近圓形；扣掉反光
      5. 量化：每平方公分毛孔數 → 族群校準
    計分用標準解析度 (臉寬 600 px)：解析度越高看得到的小毛孔越多 (同一張臉 2.5 倍時約多一倍)，
    參考族群只有標準解析度，要在同樣條件下比才公平。高解析度的結果用來畫在臉上，
    數值另外記成 pores_hr_per_cm2 (之後有手機照片的參考族群再改用它計分)。"""
    base = _pores_at(pp, base_res(pp))
    if base is None:
        return _pack("pores", 0, 0, np.zeros(pp["skin"].shape, bool), {})
    raw, n, mask, sig, by_region, signal = base
    extra = {"pore_noise": round(100 * sig, 3), "pore_signal": round(signal, 4)}
    hr = hires(pp)
    if hr["k"] > 1.0:
        hi = _pores_at(pp, hr)
        if hi is not None:
            extra["pores_hr_per_cm2"] = round(float(hi[0]), 3)
            mask = hi[2]                      # 畫在臉上的用高解析度的 (位置比較準、小毛孔也看得到)
    res = _pack("pores", raw, n, mask, {}, extra=extra)
    res["by_region"] = by_region
    # 計分用不設門檻的暗點訊號、扣掉清晰度 (每 cm² 顆數在一般解析度下主要反映照片清晰度)；量測值仍是顆數 / cm²
    sev = sharpness.severity("pores", signal, pp["quality"]["blur"])
    if sev is not None:
        res["severity_uncorrected"], res["severity"], res["sharpness_corrected"] = res["severity"], sev, True
    return res


def _pores_at(pp, hr):
    """在指定解析度上偵測毛孔 → (每平方公分毛孔數, 個數, 600 px 座標的遮罩, 雜訊, 各分區密度, 暗點訊號)；範圍太小回傳 None。
    暗點訊號 = 毛孔響應高於中位數部分的平均 × 1000 (不設門檻，解析度不夠、分不出一顆一顆時也量得到)。"""
    zone = _hr_zone(pp, hr, PORE_ROI)
    if zone.sum() < 500 * hr["k"] ** 2:
        return None
    px_mm = hr["ipd"] / MM_PER_IPD
    resp = _pore_response(chromophore.shading(hr["lin"]), px_mm)
    med, sig = chromophore.robust_stats(resp[zone])
    z = (resp - med) / max(sig, PORE_FLOOR)
    cand = (z > PORE_Z) & zone
    a0 = max(2, int(PORE_AREA_MM2[0] * px_mm ** 2))
    a1 = max(a0 + 1, int(PORE_AREA_MM2[1] * px_mm ** 2))
    mask_hr, n = _filter_components(cand, a0, a1, max_ecc=0.9)
    per_cm2 = lambda sel: label(mask_hr & sel).max() / max(sel.sum() / px_mm ** 2 / 100, 1e-6)
    by_region = {r: round(float(per_cm2((hr["regions"][r] > 0) & zone)), 3) for r in PORE_ROI
                 if ((hr["regions"][r] > 0) & zone).sum() > 200 * hr["k"] ** 2}
    signal = float(np.mean(np.clip(resp[zone] - med, 0, None)) * 1000)
    return per_cm2(zone), n, to_face_scale(mask_hr, pp), sig, by_region, signal


# ------------------------------------------------------------------------ UV 光源指標
def detect_uv_spots(pp):
    """紫外線色斑：表皮下的日曬傷害，肉眼看不到，UV 光下會變成暗斑。需上傳 UV 照片。"""
    skin = pp["skin"] > 0
    g = cv2.cvtColor(pp["face"], cv2.COLOR_BGR2GRAY)
    bh = cv2.morphologyEx(g, cv2.MORPH_BLACKHAT, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))
    mask, n = _filter_components((bh > 15) & skin, 15, 3000, max_ecc=0.95)
    return _pack("uv_spots", 100 * mask.sum() / max(skin.sum(), 1), n, mask, pp["regions"])


def detect_porphyrins(pp):
    """紫質：痤瘡桿菌代謝物，UV 光下發橘紅色螢光，常聚集在毛孔(T 字部位)。需上傳 UV 照片。"""
    skin = pp["skin"] > 0
    f = pp["face"].astype(np.int16)
    B, G, R = f[..., 0], f[..., 1], f[..., 2]
    th = cv2.morphologyEx(pp["face"][..., 2], cv2.MORPH_TOPHAT, np.ones((7, 7), np.uint8))
    cand = (R - B > 35) & (R - G > 10) & (th > 18) & skin
    mask, n = _filter_components(cand, 2, 80)
    return _pack("porphyrins", 10000 * n / max(skin.sum(), 1), n, mask, pp["regions"],
                 by_region_fn=lambda m, rm, area: 10000 * label(m).max() / area)


VISIBLE = {"spots": detect_spots, "wrinkles": detect_wrinkles, "texture": detect_texture,
           "pores": detect_pores, "brown_spots": detect_brown_spots, "red_areas": detect_red_areas}
UV = {"uv_spots": detect_uv_spots, "porphyrins": detect_porphyrins}


def analyze_all(pp, lighting="standard"):
    fns = UV if lighting == "uv" else VISIBLE
    return {k: f(pp) for k, f in fns.items()}


def overlay(face, mask, color, alpha=0.65):
    out = face.copy()
    m = mask.astype(bool)
    out[m] = (out[m] * (1 - alpha) + np.array(color) * alpha).astype(np.uint8)
    # 外框讓小點也看得到
    cnts, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(out, cnts, -1, color, 1)
    return out


def feature_vector(results, pp):
    """把所有量測值攤平成一個 dict，給機器學習模型當輸入特徵。"""
    feats = {}
    for k, r in results.items():
        feats[f"{k}.raw"] = r["raw"]
        feats[f"{k}.count"] = r["count"]
        for reg, v in r["by_region"].items():
            feats[f"{k}.{reg}"] = v
        for extra in ("pigment_unevenness", "inflamed_spots", "intensity", "diffuse_pct", "vessel_pct",
                      "brown_count", "red_count", "pore_noise", "pores_hr_per_cm2", "noise", "noise_ratio"):
            if extra in r:
                feats[f"{k}.{extra}"] = r[extra]
    skin = pp["skin"] > 0
    if skin.any():
        lab = cv2.cvtColor(pp["face"], cv2.COLOR_BGR2LAB)[skin].astype(np.float32)
        for i, c in enumerate("Lab"):
            feats[f"color.{c}_mean"] = float(lab[:, i].mean())
            feats[f"color.{c}_std"] = float(lab[:, i].std())
    feats.update({f"quality.{k}": v for k, v in pp["quality"].items() if isinstance(v, (int, float))})
    feats.update(chromophore.features(pp))     # 黑色素 / 血紅素分離與反光 (Tsumura et al. 1999)
    return feats

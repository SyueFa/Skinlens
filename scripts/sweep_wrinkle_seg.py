"""皺紋分割的參數搜尋：只用驗證組挑參數，測試組最後才看一次 (避免「挑過」讓測試分數偏高)。

每組設定呼叫一次 train_wrinkle_seg.py (同樣的 800 / 100 / 100 切分)，結果存在 models/wrinkle_sweep.json。
螢幕上只印驗證組排名；--final 名稱 才印該組的測試組成績。已經跑過的設定會跳過 (可中斷續跑)。

  --stage 1   起點 (沒預訓練 / 1 萬張 / 5 萬張預訓練) × 學習率 (1e-4、3e-4、6e-4)
  --stage 2   第 1 階段驗證組最好的組合，再試皺紋像素權重 (5、20) 與切圖大小 768
  --stage 3   驗證組前 2 名 × 種子 1、2 (加上原本的種子 0 共 3 次)，看贏的是不是運氣
  --report    印出目前全部結果 (只有驗證組；同一設定多個種子取平均)
  --final 名稱  印出該設定 (各種子) 的測試組成績

預訓練權重：models/wrinkle_seg_pretrain10k_stage1.pt、models/wrinkle_seg_pretrain50k_stage1.pt
用法：uv run --extra train python scripts/sweep_wrinkle_seg.py --stage 1
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "models" / "wrinkle_sweep.json"
INITS = {"none": None, "pre10k": "models/wrinkle_seg_pretrain10k_stage1.pt",
         "pre50k": "models/wrinkle_seg_pretrain50k_stage1.pt"}
BASE = {"init": "pre10k", "lr": 3e-4, "pos_weight": 10.0, "crop": 512, "seed": 0}


def name_of(c):
    return f"{c['init']}_lr{c['lr']:g}_pw{c['pos_weight']:g}_c{c['crop']}"


def load():
    return json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}


def run(c):
    res = load()
    key = f"{name_of(c)}_s{c['seed']}"
    if key in res:
        return res[key]
    tag = f"sweep_{key}"
    cmd = [sys.executable, str(ROOT / "scripts" / "train_wrinkle_seg.py"), "--epochs", "60", "--tag", tag,
           "--lr", str(c["lr"]), "--pos-weight", str(c["pos_weight"]), "--crop", str(c["crop"]), "--seed", str(c["seed"])]
    if INITS[c["init"]]:
        cmd += ["--init", INITS[c["init"]]]
    print(f"▶ {key}", flush=True)
    subprocess.run(cmd, cwd=ROOT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    m = json.loads((ROOT / "models" / f"wrinkle_seg_{tag}_metrics.json").read_text(encoding="utf-8"))
    res = load()
    res[key] = {**c, "name": name_of(c), "val_dice": m["best_val_dice"], "threshold": m["threshold"],
                "test": m["test"]["unet"], "model": f"models/wrinkle_seg_{tag}.pt"}
    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"  驗證組 Dice {m['best_val_dice']:.4f}", flush=True)
    return res[key]


def ranking():
    """同一設定 (不同種子) 取驗證組平均，由高到低。"""
    by = {}
    for r in load().values():
        by.setdefault(r["name"], []).append(r)
    return sorted(((n, float(np.mean([r["val_dice"] for r in rs])), len(rs), rs) for n, rs in by.items()), key=lambda t: -t[1])


def report():
    print(f"{'設定':32} {'驗證組 Dice':>11} {'種子數':>6}  各種子")
    for n, v, k, rs in ranking():
        print(f"{n:32} {v:11.4f} {k:>6}  " + ", ".join(f"{r['val_dice']:.4f}" for r in sorted(rs, key=lambda r: r["seed"])))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", type=int, choices=[1, 2, 3])
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--final")
    a = ap.parse_args()
    if a.stage == 1:
        for init in INITS:
            for lr in (1e-4, 3e-4, 6e-4):
                run({**BASE, "init": init, "lr": lr})
    elif a.stage == 2:
        best = next(rs for _, _, _, rs in ranking())[0]
        for change in ({"pos_weight": 5.0}, {"pos_weight": 20.0}, {"crop": 768}):
            run({k: best[k] for k in BASE} | change | {"seed": 0})
    elif a.stage == 3:
        for _, _, _, rs in ranking()[:2]:
            for seed in (1, 2):
                run({k: rs[0][k] for k in BASE} | {"seed": seed})
    if a.final:
        rs = [r for r in load().values() if r["name"] == a.final]
        for r in sorted(rs, key=lambda r: r["seed"]):
            t = r["test"]
            print(f"{r['name']} 種子 {r['seed']}：測試組 Dice {t['dice']:.4f}、容許2px {t['tolerant_dice_2px']:.4f}、皺紋量 r {t['amount_r']:.4f}")
        if rs:
            print(f"平均：Dice {np.mean([r['test']['dice'] for r in rs]):.4f}")
    if a.report or a.stage:
        report()


if __name__ == "__main__":
    main()

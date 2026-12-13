# 模型與資料的授權

Skinlens 的**程式碼**用 MIT 授權 (見 [LICENSE](LICENSE))。
下面這些**不是程式碼**的檔案是用公開資料集算出來或訓練出來的，要照原本資料集的授權，**不能商業使用**。

## 1. 用 CC BY-NC-SA 4.0 授權的檔案

| 檔案 | 用了哪些資料 |
|---|---|
| `models/` 裡的 `.json` 檔 (校準、族群常模、評估結果等) | FFHQ、FFHQ-Aging、FFHQ-Wrinkle，以及下面列的其他資料集 |
| `models/side_norms.json` (側臉計分標準，產生後才有) | FFHQ |
| `wrinkle_seg.onnx` (皺紋 AI 模型，不在 git 裡，發布在 [GitHub Release models-v1](https://github.com/SyueFa/Skinlens/releases/tag/models-v1)) | FFHQ-Wrinkle |
| `docs/images/wrinkle_seg_test.jpg` (範例照片) | FFHQ 照片 + FFHQ-Wrinkle 遮罩 |

這些檔案以 [創用 CC 姓名標示-非商業性-相同方式分享 4.0 國際 (CC BY-NC-SA 4.0)](https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hant) 授權：

- **姓名標示**：使用時要註明出自 Skinlens 團隊，以及下面列的原始資料集
- **非商業性**：不能用在商業用途
- **相同方式分享**：修改後再發布，也要用同樣的授權

`models/` 裡的 `haarcascade_*.xml` 不在此列，見第 3 節。

## 2. 痘痘 AI 模型

`acne_seg.onnx` (不在 git 裡，發布在 [GitHub Release models-v1](https://github.com/SyueFa/Skinlens/releases/tag/models-v1)) 是用 ACNE04 的照片和 Acne04-v2 的標註訓練的。ACNE04 只開放學術用途，所以這個模型**只能用在學術研究和非商業用途**，並要註明下面的原始資料集。

## 3. 第三方檔案

| 檔案 | 授權 |
|---|---|
| `models/haarcascade_eye.xml`、`models/haarcascade_frontalface_default.xml` | OpenCV 附的檔案，照 Intel License Agreement (檔案開頭有全文) |
| MediaPipe 臉部模型、前端的 MediaPipe 程式 (安裝時才下載，不在 git 裡) | Google，Apache License 2.0 |
| 透過 `uv` 安裝的 Python 套件 | 各自的授權 |

## 4. 原始資料集

這些資料集都**沒有放進 git**，要用的話請到原網站下載，並遵守各自的授權。

| 資料集 | 用在哪裡 | 授權 |
|---|---|---|
| [FFHQ](https://github.com/NVlabs/ffhq-dataset) (Karras 等，NVIDIA) | 族群校準、族群常模、側臉計分 | 資料集 CC BY-NC-SA 4.0；每張照片照原作者的 Creative Commons 授權 |
| [FFHQ-Aging](https://github.com/royorel/FFHQ-Aging-Dataset) (Or-El 等) | 年齡、性別標籤 | CC BY-NC-SA 4.0 |
| [FFHQ-Wrinkle](https://github.com/labhai/ffhq-wrinkle-dataset) (Moon 等) | 皺紋 AI 模型的訓練資料 | CC BY-NC-SA 4.0 |
| ACNE04 (Wu 等，ICCV 2019) | 痘痘 AI 模型的照片 | 學術用途 |
| [Acne04-v2](https://github.com/AIpourlapeau/acne04v2) (Gazeau 等，MICCAI 2024) | 痘痘 AI 模型的標註 | 照原作者發布的條款 |
| [Kaggle Facial Skin Analysis](https://www.kaggle.com/datasets/killa92/facial-skin-analysis-and-type-classification) | 只用來評估準確度 | 頁面沒有標示授權，只用在非商業的課堂作品 |
| Roboflow 公開資料集 | 只用來評估準確度 | 依各資料集 (CC BY 4.0、MIT 等) |

## 5. 免責聲明

Skinlens 的分析結果只是保養參考，**不是醫療診斷**，也不能取代皮膚科醫師的判斷。軟體、模型和資料都「照現狀」提供，不附帶任何保證。

"""測試用的臉部照片。有 data/processed (不進 git) 就用裡面的；沒有就用 scikit-image 內附的公眾領域照片，
這樣任何電腦 clone 下來都能跑測試。"""
import tempfile
from pathlib import Path


def face_photos():
    """→ 兩張不同的臉部照片路徑 (字串)。"""
    local = sorted((Path(__file__).resolve().parent.parent / "data" / "processed").glob("*.jpg"))[:2]
    if len(local) == 2:
        return [str(p) for p in local]
    from PIL import Image, ImageOps
    from skimage import data
    out = Path(tempfile.gettempdir()) / "skinlens_test_faces"
    out.mkdir(exist_ok=True)
    im = Image.fromarray(data.astronaut()).crop((90, 0, 350, 300)).resize((1040, 1200), Image.Resampling.BICUBIC)
    paths = [out / "face1.jpg", out / "face2.jpg"]
    for p, photo in zip(paths, (im, ImageOps.mirror(im))):
        photo.save(p, quality=95)
    return [str(p) for p in paths]

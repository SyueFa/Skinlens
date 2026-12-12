"""API 共用的小工具：讀取請求資料、次數限制。"""
import threading
import time
from flask import request


def json_body():
    """請求的 JSON 物件 ({...})；不是 JSON、或是陣列、字串這類其他格式時回傳空的 dict。"""
    d = request.get_json(silent=True)
    return d if isinstance(d, dict) else {}


def text(d, key):
    """d[key] 是文字就去掉前後空白回傳，不是文字 (數字、陣列…) 一律當成空字串。"""
    v = d.get(key)
    return v.strip() if isinstance(v, str) else ""


def client_ip():
    return request.remote_addr or "?"


class RateLimit:
    """在 window 秒內最多 limit 次 (存在記憶體：重新啟動就清空；只有一台伺服器，展示用夠了)。"""

    def __init__(self, limit, window):
        self.limit, self.window = limit, window
        self._hits, self._lock = {}, threading.Lock()

    def _recent(self, key, now):
        hits = [t for t in self._hits.get(key, []) if now - t < self.window]
        if hits:
            self._hits[key] = hits
        else:
            self._hits.pop(key, None)
        return hits

    def wait(self, key):
        """還要等幾秒才能再試；沒超過次數回 0。"""
        now = time.monotonic()
        with self._lock:
            hits = self._recent(key, now)
            return int(self.window - (now - hits[0])) + 1 if len(hits) >= self.limit else 0

    def hit(self, key):
        now = time.monotonic()
        with self._lock:
            if len(self._hits) > 10000:              # 很多不同的人 (IP) 時，清掉已經過期的紀錄，記憶體才不會一直長
                for k in list(self._hits):
                    self._recent(k, now)
            self._hits.setdefault(key, []).append(now)

    def reset(self, key):
        with self._lock:
            self._hits.pop(key, None)


def wait_text(seconds):
    return f"嘗試太多次了，請 {max(1, round(seconds / 60))} 分鐘後再試"

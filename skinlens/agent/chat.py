"""呼叫本機的 Ollama 模型。"""
import json
import logging
import re
import urllib.error
import urllib.request
from ..config import AGENT_MODEL, OLLAMA_URL

log = logging.getLogger(__name__)
TIMEOUT = 55          # 秒；前端最多等 60 秒
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))     # 本機連線，不走 proxy

RULES = """你是 SkinLens 的小幫手，用台灣的繁體中文回答，像朋友一樣簡單講，100 字左右。

規則：
- 只根據下面的資料回答。資料沒有的就說「這我不確定」，不要自己編。
- 分數 0 到 100，越高代表皮膚越好，越低代表皮膚越差。
- 不要說使用者得了什麼病，不推薦品牌。
- 建議最多三點，先講最需要改善的。
- 只回答被問到的事，不用提其他資料。
- 和皮膚、這個網站無關的問題，說你只能回答膚況和網站操作。
- 直接用一般文字，不要用 Markdown 符號。"""


class AgentDown(Exception):
    """模型沒啟動、沒下載，或太久沒回應。"""


def _call(messages, timeout, predict):
    body = {"model": AGENT_MODEL, "messages": messages, "stream": False, "think": False, "keep_alive": "30m",
            "options": {"num_ctx": 4096, "num_predict": predict, "temperature": 0.3}}
    req = urllib.request.Request(f"{OLLAMA_URL}/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        with _opener.open(req, timeout=timeout) as r:
            return json.load(r)
    except (OSError, ValueError) as e:         # 連不上、逾時、模型沒下載 (404)、回傳格式不對
        raise AgentDown(str(e)) from e


# 把分數方向講反的句子 (實測 4B 偶爾會)。「分數低不代表很糟」是對的，不能誤抓
WRONG_WAY = re.compile(r"越高[^，。！？\n]{0,8}(越|愈)(嚴重|差|糟|不好)|越低[^，。！？\n]{0,8}(越|愈)好"
                       r"|(分數|分)(比較|偏|很)?低[^，。！？\n]{0,4}(其實|就)?(代表|表示)[^，。！？\n不沒]{0,8}(不錯|很好|良好|健康)")


def ask(question, data, history=()):
    """問模型一題，回傳純文字。分數方向講反就重問一次，還是錯就改用固定的說明。"""
    for _ in range(2):
        text = _answer(question, data, history)
        if not WRONG_WAY.search(text):
            return text
        log.warning("回答把分數方向講反，重問一次")
    return "分數越高代表皮膚越好，分數低的項目比較需要改善。詳細的建議可以在報告頁點各項來看。"


def _answer(question, data, history):
    messages = [{"role": "system", "content": f"{RULES}\n\n{data}"}, *history, {"role": "user", "content": question}]
    d = _call(messages, TIMEOUT, 300)
    text = clean((d.get("message") or {}).get("content") or "")
    if d.get("done_reason") == "length":       # 太長被切斷：留到最後一個完整句子
        cut = max(text.rfind(c) for c in "。！？\n")
        text = text[:cut + 1].strip() if cut > 0 else text
    if not text:
        raise AgentDown("模型沒有回答")
    return text


def clean(text):
    """前端用純文字顯示，把 Markdown 符號拿掉。"""
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    text = text.replace("**", "").replace("`", "")
    text = re.sub(r"^#+ *", "", text, flags=re.M)
    text = re.sub(r"^[*-] +", "・", text, flags=re.M)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def warm_up():
    """先把模型載入記憶體 (第一次可能要一分多鐘)，失敗不影響網站。"""
    try:
        _call([{"role": "user", "content": "你好"}], 300, 1)
        log.info("AI 小幫手準備好了 (%s)", AGENT_MODEL)
    except AgentDown as e:
        log.warning("AI 小幫手沒有啟動：%s", e)

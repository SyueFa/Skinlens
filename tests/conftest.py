"""所有測試共用的環境設定：一定要在任何測試檔 import skinlens 之前設好
(skinlens.config 只在第一次 import 時讀環境變數，之後再改不會生效)。"""
import os

os.environ["MONGO_DB"] = "skinlens_test"
os.environ["ADMIN_EMAIL"] = "admin@test.local"
os.environ["ADMIN_PASSWORD"] = "admin-pass-123"

import pytest


@pytest.fixture(autouse=True)
def _clear_analyze_limit():
    """每個測試重新計算分析次數 (全部測試加起來會超過同一個 IP 的上限)。"""
    from skinlens.routes.api import ANALYZE_LIMIT
    ANALYZE_LIMIT._hits.clear()
    yield


@pytest.fixture(autouse=True)
def _clear_agent_limit():
    from skinlens.routes.agent import AGENT_LIMIT
    AGENT_LIMIT._hits.clear()
    yield

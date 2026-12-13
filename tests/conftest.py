"""所有測試共用的環境設定：一定要在任何測試檔 import skinlens 之前設好
(skinlens.config 只在第一次 import 時讀環境變數，之後再改不會生效)。"""
import os

# 測試一律用本機資料庫，就算 .env 的 MONGO_URI 指到線上 (Atlas) 也不會在線上建立、清空測試資料。
# 要指定別的測試資料庫可以設 TEST_MONGO_URI
os.environ["MONGO_URI"] = os.environ.get("TEST_MONGO_URI", "mongodb://localhost:27017")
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

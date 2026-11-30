"""所有測試共用的環境設定：一定要在任何測試檔 import skinlens 之前設好
(skinlens.config 只在第一次 import 時讀環境變數，之後再改不會生效)。"""
import os

os.environ["MONGO_DB"] = "skinlens_test"
os.environ["ADMIN_EMAIL"] = "admin@test.local"
os.environ["ADMIN_PASSWORD"] = "admin-pass-123"

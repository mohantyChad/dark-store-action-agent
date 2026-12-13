import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    app_name: str = "Dark-Store & Retail Floor Action Agent"
    store_id: str = os.getenv("STORE_ID", "BLR-KOR-04")
    store_name: str = os.getenv("STORE_NAME", "Koramangala Dark Store #04")
    db_path: str = os.getenv("DB_PATH", "dark_store_wms.db")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    max_price_delta_pct: float = 0.20  # +/- 20% guardrail for substitutions


settings = Settings()

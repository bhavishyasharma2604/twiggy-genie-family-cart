"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


def _parse_origins(raw: str) -> set[str]:
    return {item.strip().rstrip("/") for item in raw.split(",") if item.strip()}


@dataclass(frozen=True)
class Settings:
    app_host: str
    app_port: int
    database_path: Path
    dataset_dir: Path
    dataset_url: str
    dataset_sha256: str
    llm_provider: str
    llm_model: str
    openrouter_api_key: str
    allowed_origins: set[str]
    confirmation_ttl_seconds: int = 600
    high_value_threshold_paise: int = 200_000  # ₹2,000
    gst_bps: int = 500  # 5% GST = 500 basis points
    delivery_fee_paise: int = 3_000  # ₹30 flat delivery fee


def get_settings() -> Settings:
    db_raw = os.getenv("DATABASE_PATH", "twiggy_genie.db")
    db_path = Path(db_raw)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    ds_raw = os.getenv("DATASET_DIR", "twiggy_genie_v1")
    ds_path = Path(ds_raw)
    if not ds_path.is_absolute():
        ds_path = BASE_DIR / ds_path

    default_origins = (
        "http://localhost:8000,http://127.0.0.1:8000,"
        "http://localhost:3000,http://127.0.0.1:3000"
    )
    return Settings(
        app_host=os.getenv("APP_HOST", "0.0.0.0"),
        app_port=int(os.getenv("APP_PORT", "8000")),
        database_path=db_path,
        dataset_dir=ds_path,
        dataset_url=os.getenv(
            "DATASET_URL",
            "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip",
        ),
        dataset_sha256=os.getenv(
            "DATASET_SHA256",
            "c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f",
        ),
        llm_provider=os.getenv("LLM_PROVIDER", "fake").strip().lower(),
        llm_model=os.getenv("LLM_MODEL", "openrouter/free").strip(),
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "").strip(),
        allowed_origins=_parse_origins(os.getenv("ALLOWED_ORIGINS", default_origins)),
    )

"""Shared pytest fixtures using isolated temporary SQLite databases."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import BASE_DIR, Settings
from app.main import create_app


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    return Settings(
        app_host="127.0.0.1",
        app_port=8000,
        database_path=tmp_path / "test_twiggy.db",
        dataset_dir=BASE_DIR / "twiggy_genie_v1",
        dataset_url="https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip",
        dataset_sha256="c05d33d4d9099778d618b759b38c6c995690047e83b50cb12ba56ad35ce5c68f",
        llm_provider="fake",
        llm_model="openrouter/free",
        openrouter_api_key="",
        allowed_origins={"http://localhost:8000", "http://127.0.0.1:8000", "http://testserver"},
    )


@pytest.fixture()
def client(test_settings: Settings) -> TestClient:
    app = create_app(test_settings)
    with TestClient(app) as tc:
        yield tc

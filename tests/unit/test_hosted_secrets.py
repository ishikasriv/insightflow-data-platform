"""The hosted app explains a missing or misplaced DATABASE_URL secret instead of trying localhost."""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import lib

AUTH = {"redirect_uri": "https://x.streamlit.app/oauth2callback", "google": {"client_id": "id"}}


@pytest.fixture
def secrets(monkeypatch):
    def use(value):
        monkeypatch.setattr(lib, "st", types.SimpleNamespace(secrets=value))
    return use


def test_local_mode_without_auth_is_fine(secrets):
    secrets({"DATABASE_URL": "postgresql://localhost:5432/insightflow"})
    assert lib.hosted_database_problem() is None


def test_hosted_with_top_level_url_is_fine(secrets):
    secrets({"DATABASE_URL": "postgresql://h:5432/postgres", "auth": AUTH})
    assert lib.hosted_database_problem() is None


def test_hosted_without_url_says_it_is_missing(secrets):
    secrets({"auth": AUTH})
    assert "no `DATABASE_URL` secret" in lib.hosted_database_problem()


def test_url_under_a_section_is_named(secrets):
    secrets({"auth": {**AUTH, "google": {"client_id": "id", "DATABASE_URL": "postgresql://h/postgres"}}})
    msg = lib.hosted_database_problem()
    assert "inside the `[auth]` section" in msg and "above every" in msg


def test_no_secrets_file_is_fine(monkeypatch):
    class NoFile:
        def __contains__(self, key):
            raise FileNotFoundError
    monkeypatch.setattr(lib, "st", types.SimpleNamespace(secrets=NoFile()))
    assert lib.hosted_database_problem() is None

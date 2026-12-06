"""Guests get a read-only Reviewer session, and the GUEST_ACCESS secret can turn guests off."""
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app"))
import auth


@pytest.fixture
def secrets(monkeypatch):
    def use(value):
        monkeypatch.setattr(auth, "st", types.SimpleNamespace(secrets=value))
    return use


def test_guest_is_a_read_only_reviewer():
    assert auth.GUEST.role == "reviewer" and auth.GUEST.mode == "guest"
    assert auth.GUEST.can("view")
    for action in ("upload", "acknowledge", "approve", "manage_users"):
        assert not auth.GUEST.can(action)


def test_guests_are_on_by_default(secrets):
    secrets({"auth": {}})
    assert auth.guests_allowed()


@pytest.mark.parametrize("value", [False, "false", "no", "0", "off", " False "])
def test_guest_access_can_be_turned_off(secrets, value):
    secrets({"auth": {}, "GUEST_ACCESS": value})
    assert not auth.guests_allowed()


def test_no_secrets_file_allows_guests(monkeypatch):
    class NoFile:
        def get(self, key, default=None):
            raise FileNotFoundError
    monkeypatch.setattr(auth, "st", types.SimpleNamespace(secrets=NoFile()))
    assert auth.guests_allowed()

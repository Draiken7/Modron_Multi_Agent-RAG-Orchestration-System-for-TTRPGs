"""The control panel (settings.py)."""
import pytest
from pydantic import ValidationError

from settings import Settings


def test_environment_replaces_the_default(monkeypatch):
    monkeypatch.setenv("MAX_CHATS", "9")
    assert Settings().max_chats == 9


def test_secrets_are_hidden_when_printed():
    settings = Settings()
    assert "fake-key" not in repr(settings)
    assert settings.google_api_key.get_secret_value() == "fake-key"


def test_missing_secret_stops_the_app_without_showing_the_others(monkeypatch):
    monkeypatch.delenv("MONGODB_URI")
    with pytest.raises(ValidationError) as error:
        Settings()
    assert "mongodb_uri" in str(error.value)
    assert "fake-key" not in str(error.value)

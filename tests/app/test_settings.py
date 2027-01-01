"""The control panel (settings.py)."""
import pytest
from pydantic import ValidationError

from settings import APP_FOLDER, Settings


def test_environment_replaces_the_default(monkeypatch):
    monkeypatch.setenv("MAX_CHATS", "9")
    assert Settings().max_chats == 9


def test_the_dockerfile_marks_the_live_app():
    """Without it, questions from your own computer and from real users would be mixed up."""
    assert Settings().app_env == "local"
    assert "ENV APP_ENV=live" in (APP_FOLDER.parent / "Dockerfile").read_text()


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

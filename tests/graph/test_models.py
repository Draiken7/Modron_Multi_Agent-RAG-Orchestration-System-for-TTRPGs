"""Choosing AI models, and switching to the backup (graph_models.py)."""
import pytest
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableLambda

from src.graph.graph_models import DEFAULT_PROVIDER, PROVIDER_MODELS, ModelManager, ModelWithBackup, get_model_config


class FakeModel(RunnableLambda):
    """A model that answers with its own name, or fails."""
    def __init__(self, name, works=True):
        def answer(_):
            if not works:
                raise TimeoutError(f"{name} did not answer")
            return AIMessage(name)
        super().__init__(answer)

    def with_structured_output(self, schema):
        return self | RunnableLambda(lambda message: {"form": schema, "from": message.content})


def with_backup(main_works, backup_works=True):
    return ModelWithBackup(runnable=FakeModel("main", main_works), fallbacks=[FakeModel("backup", backup_works)])


def test_backup_is_only_used_when_the_main_model_fails():
    assert with_backup(main_works=True).invoke("hi").content == "main"
    assert with_backup(main_works=False).invoke("hi").content == "backup"


def test_backup_also_works_for_answers_in_a_fixed_form():
    model = with_backup(main_works=False).with_structured_output("yes or no")
    assert model.invoke("hi") == {"form": "yes or no", "from": "backup"}


def test_error_is_raised_when_both_fail():
    with pytest.raises(TimeoutError):
        with_backup(main_works=False, backup_works=False).invoke("hi")


def test_every_worker_has_a_model_with_a_backup():
    models = ModelManager()
    for worker in ("router", "summarizer", "memory", "keyexpansion", "gmcritic", "gm", "rcritic", "systemca", "hyde"):
        model = getattr(models, worker)
        assert isinstance(model, ModelWithBackup)
        assert len(model.fallbacks) == 1


def test_missing_key_stops_the_app_at_startup(monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(Exception):
        ModelManager()


def test_default_provider_has_both_models():
    assert set(PROVIDER_MODELS[DEFAULT_PROVIDER]) == {"fast", "strong"}


def test_unknown_provider_is_refused():
    with pytest.raises(ValueError):
        get_model_config("acme", "key")

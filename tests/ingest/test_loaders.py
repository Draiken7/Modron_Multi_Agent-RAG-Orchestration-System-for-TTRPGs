"""Bringing a rulebook into the data folder (data_loader.py)."""
import pytest

from src.data import data_loader
from src.data.config_models import IngestionConfig
from src.env import PersistentVars


@pytest.fixture
def data_folder(tmp_path, monkeypatch):
    folder = tmp_path / "data"
    folder.mkdir()
    monkeypatch.setattr(PersistentVars, "DATA_FOLDER", folder)
    return folder


def config(source, game="dnd"):
    return IngestionConfig(source=str(source), game_name=game, file_name="rules")


@pytest.mark.parametrize("source, loader", [
    ("https://example.com/rules.pdf", data_loader.WebURLLoader),
    ("C:/books/rules.pdf", data_loader.LocalFileLoader),
])
def test_right_loader_is_chosen(data_folder, source, loader):
    assert type(data_loader.Ingestion(config(source)).loader) is loader


def test_google_drive_is_not_ready_yet(data_folder):
    with pytest.raises(data_loader.NotImplementedError):
        data_loader.Ingestion(config("https://drive.google.com/file/123"))


def test_local_file_is_copied_once(data_folder, tmp_path):
    book = tmp_path / "book.pdf"
    book.write_bytes(b"pdf")
    saved = data_loader.LocalFileLoader(config(book)).load_data()
    assert saved == data_folder / "dnd" / "rules.pdf"
    assert saved.read_bytes() == b"pdf"
    with pytest.raises(FileExistsError):
        data_loader.LocalFileLoader(config(book)).load_data()


def test_missing_local_file(data_folder):
    with pytest.raises(FileNotFoundError):
        data_loader.LocalFileLoader(config("nowhere.pdf")).load_data()


class FakeResponse:
    def __init__(self, error=None):
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def iter_content(self, chunk_size):
        yield from (b"p", b"", b"df")


def test_download_is_saved(data_folder, monkeypatch):
    monkeypatch.setattr(data_loader.requests, "get", lambda url, **options: FakeResponse())
    saved = data_loader.WebURLLoader(config("https://example.com/rules.pdf")).load_data()
    assert saved.read_bytes() == b"pdf"


def test_failed_download_leaves_no_file(data_folder, monkeypatch):
    monkeypatch.setattr(data_loader.requests, "get", lambda url, **options: FakeResponse(ConnectionError("404")))
    with pytest.raises(ConnectionError):
        data_loader.WebURLLoader(config("https://example.com/rules.pdf")).load_data()
    assert list(data_folder.iterdir()) == []


@pytest.mark.parametrize("answer, allowed", [("y", True), ("n", False)])
def test_similar_game_name_asks_first(data_folder, monkeypatch, answer, allowed):
    (data_folder / "pathfinder_2e").mkdir()
    monkeypatch.setattr("builtins.input", lambda question: answer)
    if allowed:
        data_loader.Ingestion(config("rules.pdf", game="pathfinder"))
    else:
        with pytest.raises(ValueError):
            data_loader.Ingestion(config("rules.pdf", game="pathfinder"))

"""Small helpers for reading rulebooks (utils.py, config_models.py, manifest_manager.py)."""
import json

import pytest

from src import utils
from src.data.config_models import IngestionConfig
from src.data.manifest_manager import ManifestManager
from src.env import PersistentVars


def write_book(path, sections=12, words=20):
    text = "# Rules\n\n" + "\n\n".join(f"## Section {n}\n\n" + f"rule{n} " * words for n in range(sections))
    path.write_text(text, encoding="utf-8")
    return path


# --- Helpers ----------------------------------------------------------------------------
def test_similar_game_names_are_found():
    names = ["elden_ring", "e l d e n", "The elder scrolls"]
    assert utils.find_scattered_keywords("elden", names) == ["elden_ring", "e l d e n"]


@pytest.mark.parametrize("lines, expected", [([], "None"), (["a"], "a"), (["a", "b"], "a\nb")])
def test_formatted_list(lines, expected):
    assert utils.get_formatted_list(lines) == expected


def test_only_pdfs_are_found(tmp_path, monkeypatch):
    monkeypatch.setattr(PersistentVars, "DATA_FOLDER", tmp_path)
    (tmp_path / "dnd").mkdir()
    for name in ("rules.pdf", "MONSTERS.PDF", "notes.txt"):
        (tmp_path / "dnd" / name).touch()
    assert sorted(path.replace("\\", "/").split("/")[-1] for path in utils.get_game_files()) == ["MONSTERS.PDF", "rules.pdf"]


# --- systems.json -----------------------------------------------------------------------
def test_games_are_added_once(tmp_path):
    for name in ("Blades", "blades", "dnd"):
        utils.register_active_system(name, tmp_path)
    assert utils.get_active_systems(tmp_path / "systems.json") == {"active_systems": ["blades", "dnd"]}


@pytest.mark.parametrize("content", [None, "", "not json", "[]", "{}"])
def test_missing_or_broken_list_of_games_is_empty(tmp_path, content):
    file = tmp_path / "systems.json"
    if content is not None:
        file.write_text(content)
    assert utils.get_active_systems(file) == {}


# --- Splitting a book -------------------------------------------------------------------
def test_book_is_split_at_its_headings(tmp_path):
    chunks = utils.get_semantic_chunks(write_book(tmp_path / "book.md"))
    assert {"Section 0", "Section 11"} <= {chunk.metadata.get("Section") for chunk in chunks}
    assert all(chunk.metadata["Chapter"] == "Rules" for chunk in chunks)


def test_long_sections_are_cut_to_size(tmp_path):
    chunks = utils.get_semantic_chunks(write_book(tmp_path / "book.md", words=900))
    assert max(len(chunk.page_content) for chunk in chunks) <= 1200


def test_short_book_does_not_crash(tmp_path):
    assert utils.get_semantic_chunks(write_book(tmp_path / "book.md", sections=2))


# --- Names and the list of finished books -----------------------------------------------
def test_names_are_cleaned():
    config = IngestionConfig(source="x.pdf", game_name="  Blades in the Dark ", file_name="Core Rules")
    assert (config.game_name, config.file_name) == ("blades_in_the_dark", "core_rules")


def test_finished_books_are_remembered(tmp_path):
    path = tmp_path / "done.json"
    ManifestManager(path).mark_as_processed("dnd/rules.pdf")
    reopened = ManifestManager(path)
    assert reopened.is_processed("dnd/rules.pdf")
    assert not reopened.is_processed("dnd/other.pdf")
    assert json.loads(path.read_text()) == ["dnd/rules.pdf"]


def test_broken_list_of_finished_books_starts_fresh(tmp_path):
    path = tmp_path / "done.json"
    path.write_text("not json")
    assert ManifestManager(path).manifest == set()

"""From PDF to searchable library (batch_parser.py, database_ingestion.py, data_pipeline.py)."""
import json
from types import SimpleNamespace

import pytest
from langchain_core.documents import Document
from pypdf import PdfReader, PdfWriter

from src.data import data_pipeline
from src.data.batch_parser import BatchDoclingParser
from src.data.database_ingestion import IngestionDB
from src.env import PersistentVars


def make_pdf(path, pages):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=100, height=100)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as file:
        writer.write(file)
    return path


class FakeConverter:
    """Stands in for Docling: 'reads' a slice of a PDF and reports how many pages it got."""
    def __init__(self, fail_on=None):
        self.fail_on, self.calls = fail_on, 0

    def convert(self, document):
        self.calls += 1
        if self.calls == self.fail_on:
            raise RuntimeError("Unreadable page")
        text = f"slice {self.calls}: {len(PdfReader(document.stream).pages)} pages"
        return SimpleNamespace(document=SimpleNamespace(export_to_markdown=lambda: text))


def make_parser(**options):
    parser = BatchDoclingParser(chunk_size=5, hold_size=2)
    parser.converter = FakeConverter(**options)
    return parser


# --- Reading PDFs -----------------------------------------------------------------------
def test_big_pdf_is_read_in_slices_and_joined_in_order(tmp_path):
    result = make_parser().parse_to_markdown([make_pdf(tmp_path / "book.pdf", 23)], output_dir=tmp_path)
    slices = [line for line in result.read_text().split("\n") if line]
    assert slices == ["slice 1: 5 pages", "slice 2: 5 pages", "slice 3: 5 pages", "slice 4: 5 pages", "slice 5: 3 pages"]
    assert not (tmp_path / "temp_md_parts").exists()


def test_one_unreadable_slice_does_not_lose_the_rest(tmp_path):
    result = make_parser(fail_on=2).parse_to_markdown([make_pdf(tmp_path / "book.pdf", 15)], output_dir=tmp_path)
    assert "slice 1" in result.read_text()
    assert "slice 3" in result.read_text()


def test_two_pdfs_for_one_game_are_both_kept(tmp_path):
    books = [make_pdf(tmp_path / "a.pdf", 5), make_pdf(tmp_path / "b.pdf", 5)]
    text = make_parser().parse_to_markdown(books, output_dir=tmp_path).read_text()
    assert "slice 1" in text
    assert "slice 2" in text


# --- Saving to the library --------------------------------------------------------------
def test_chunks_are_saved_with_their_game(tmp_path, embeddings):
    db = IngestionDB(db_path=tmp_path / "chromaDB", embedding_model=embeddings)
    db.add_to_vector_store([Document(page_content="A rule", metadata={"Section": "Combat"})], "Test_Game")

    saved = db.vector_db.get()
    assert saved["documents"] == ["A rule"]
    assert saved["metadatas"] == [{"Section": "Combat", "system": "test_game"}]
    assert json.loads((tmp_path / "systems.json").read_text()) == {"active_systems": ["test_game"]}


# --- The whole pipeline -----------------------------------------------------------------
class FakeLibrary:
    def __init__(self, **options):
        self.added = []

    def add_to_vector_store(self, final_chunks, game_name):
        self.added.append((game_name, final_chunks))


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    """A pipeline with two games waiting, a fake Docling and a fake library."""
    monkeypatch.chdir(tmp_path)  # The list of finished books is written to the current folder
    monkeypatch.setattr(PersistentVars, "DATA_FOLDER", tmp_path / "data")
    make_pdf(tmp_path / "data" / "dnd" / "rules.pdf", 1)
    make_pdf(tmp_path / "data" / "blades" / "core.pdf", 1)

    class FakeParser:
        def __init__(self, **options):
            pass

        def parse_to_markdown(self, paths):
            return paths[0]

    monkeypatch.setattr(data_pipeline, "IngestionDB", FakeLibrary)
    monkeypatch.setattr(data_pipeline, "BatchDoclingParser", FakeParser)
    monkeypatch.setattr(data_pipeline, "get_semantic_chunks", lambda path: [f"chunk of {path.name}"])
    return data_pipeline.DataPipelineManager(db_path=tmp_path / "db", embedding_model=None)


def test_new_books_are_added_and_not_read_again(pipeline):
    pipeline.run_pipeline()
    assert sorted(pipeline.db.added) == [("blades", ["chunk of core.pdf"]), ("dnd", ["chunk of rules.pdf"])]
    assert pipeline.discover_unprocessed_files() == {}

    pipeline.run_pipeline()
    assert len(pipeline.db.added) == 2


def test_a_failed_book_is_tried_again_and_does_not_stop_the_others(pipeline, monkeypatch):
    def fail_for_dnd(path):
        if path.name == "rules.pdf":
            raise ValueError("Broken book")
        return ["chunk"]
    monkeypatch.setattr(data_pipeline, "get_semantic_chunks", fail_for_dnd)

    pipeline.run_pipeline()
    assert [game for game, _ in pipeline.db.added] == ["blades"]
    assert list(pipeline.discover_unprocessed_files()) == ["dnd"]

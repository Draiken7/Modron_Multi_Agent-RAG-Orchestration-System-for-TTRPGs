"""Searching a small, real library: 2 games in a temporary ChromaDB (graph_database.py)."""
import pytest
from langchain_core.documents import Document

from src.graph.graph_database import DatabaseOP, RetrievalStrategy

RULES = [
    ("dungeons_and_dragons", "Falling: a creature takes 1d6 damage per 10 feet"),
    ("dungeons_and_dragons", "Grappled: your speed becomes zero"),
    ("dungeons_and_dragons", "Long rest: regain all hit points"),
    ("blades_in_the_dark", "Assist: take 1 stress to give +1d"),
    ("blades_in_the_dark", "Flashback: pay stress for a past action"),
]


@pytest.fixture(scope="module")
def db():
    database = DatabaseOP()
    database.vector_db.add_documents([Document(page_content=text, metadata={"system": game}) for game, text in RULES])
    yield database
    database.vector_db.delete_collection()


def games_in(docs):
    return {doc.metadata["system"] for doc in docs}


def test_only_the_chosen_game_is_searched(db):
    assert games_in(db.retrieve("stress damage", "dungeons_and_dragons")) == {"dungeons_and_dragons"}


def test_exact_words_find_the_right_rule(db):
    texts = [doc.page_content for doc in db.retrieve("Falling: damage", "dungeons_and_dragons", k=1)]
    assert any(text.startswith("Falling") for text in texts)


def test_several_games_and_a_list_of_words(db):
    docs = db.retrieve(["stress", "damage"], ["dungeons_and_dragons", "blades_in_the_dark"])
    assert games_in(docs) == {"dungeons_and_dragons", "blades_in_the_dark"}


def test_unknown_game_gets_more_than_one_rule_from_every_game(db):
    """One rule per game was the bug that hid the Lasers & Feelings helping rule."""
    docs = db.get_unfiltered_top_k("How do I help?", ["dungeons_and_dragons", "blades_in_the_dark"])
    for game in ("dungeons_and_dragons", "blades_in_the_dark"):
        assert len([doc for doc in docs if doc.metadata["system"] == game]) > 1


def test_vector_only_search(db):
    docs = db.retrieve("rest", "dungeons_and_dragons", strategy=RetrievalStrategy.VECTOR_ONLY, k=2)
    assert len(docs) == 2


def test_word_index_is_built_once(db):
    assert db._get_or_create_bm25("blades_in_the_dark", 4) is db._get_or_create_bm25("blades_in_the_dark", 4)


def test_rules_are_labelled_with_their_game(db):
    text = db.format_docs_with_metadata([Document(page_content="A rule", metadata={"system": "blades_in_the_dark"})])
    assert text == "--- [SYSTEM: BLADES_IN_THE_DARK] ---\nA rule"


def test_rules_are_labelled_with_their_headings(db):
    """A long rule is cut into parts, and only the first part contains its own heading."""
    rule = Document(page_content="AC 18", metadata={"system": "dungeons_and_dragons", "Chapter": "Monsters", "Section": "Horned Devil"})
    assert db.format_docs_with_metadata([rule]) == (
        "--- [SYSTEM: DUNGEONS_AND_DRAGONS] ---\n[HEADING: Monsters > Horned Devil]\nAC 18"
    )

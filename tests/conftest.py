"""
Shared setup for every test. pytest runs this file first.

The tests never touch anything real: no Gemini, no MongoDB Atlas, no users, no rulebook library.
"""
import json
import os
import sys
import tempfile
import types
from pathlib import Path
from types import SimpleNamespace

import mongomock
import pytest

# --- 1. Fake settings -------------------------------------------------------------------
# These must be set before Modron is imported. load_dotenv() never replaces a value that is
# already set, so your real .env is ignored while testing.
TEMP = Path(tempfile.mkdtemp(prefix="modron-tests-"))
os.environ.update(
    GOOGLE_API_KEY="fake-key",
    MONGODB_URI="mongodb://localhost:1/?serverSelectionTimeoutMS=100",
    CHAINLIT_AUTH_SECRET="fake-secret-that-is-long-enough-for-tests",
    DATABASE_URI=f"sqlite:///{(TEMP / 'app.sqlite3').as_posix()}",
    LOG_FILE=str(TEMP / "app.log"),
    MAX_CHATS="5",
    LANGSMITH_TRACING="false",
    ANONYMIZED_TELEMETRY="false",
)

# --- 2. A fake Docling ------------------------------------------------------------------
# Docling is large and wants a graphics card. We test our own code around it, not Docling.
def _fake_module(name, **contents):
    module = types.ModuleType(name)
    module.__dict__.update(contents)
    sys.modules[name] = module


class _Anything:
    """Accepts any arguments and any attributes."""
    def __init__(self, *args, **kwargs):
        self.__dict__.update(kwargs)


_fake_module("docling")
_fake_module("docling.document_converter", DocumentConverter=_Anything, PdfFormatOption=_Anything)
_fake_module("docling.datamodel")
_fake_module("docling.datamodel.base_models", InputFormat=SimpleNamespace(PDF="pdf"), DocumentStream=_Anything)
_fake_module("docling.datamodel.pipeline_options", PdfPipelineOptions=_Anything, AcceleratorOptions=_Anything)

# --- 3. A fake rulebook library and log files -------------------------------------------
from src.env import PersistentVars  # noqa: E402

GAMES = ["dungeons_and_dragons", "lasers_and_feelings", "blades_in_the_dark"]

PersistentVars.LOG_FILE = TEMP / "graph_log.txt"
PersistentVars.DATA_LOG_FILES = TEMP / "data_log.txt"
PersistentVars.DB_PATH = TEMP / "vectorDB" / "chromaDB"
PersistentVars.SYSTEMS_MANIFEST = TEMP / "vectorDB" / "systems.json"
PersistentVars.SYSTEMS_MANIFEST.parent.mkdir(parents=True)
PersistentVars.SYSTEMS_MANIFEST.write_text(json.dumps({"active_systems": GAMES}))


class FakeEmbeddings:
    """
    Turns text into numbers by counting letters, so similar words get similar numbers.
    """
    def __init__(self, *args, **kwargs):
        pass

    def embed_query(self, text):
        text = text.lower()
        return [text.count(letter) + 0.01 for letter in "abcdefghijklmnopqrstuvwxyz"]

    def embed_documents(self, texts):
        return [self.embed_query(text) for text in texts]


import src.graph.graph_database as graph_database  # noqa: E402

graph_database.HuggingFaceEmbeddings = FakeEmbeddings


# --- 4. Tools the tests can ask for -----------------------------------------------------
@pytest.fixture
def embeddings():
    return FakeEmbeddings()


@pytest.fixture
def session():
    """A new, empty SQL database that exists only during one test."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from db_models import Base

    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def user_id(session):
    """A registered user."""
    from crud import register_user

    return int(register_user("borin@example.com", "hammer-and-anvil", session))


class FakeCursor:
    """The documents that a search found."""
    def __init__(self, found):
        self.found = found

    def sort(self, field, direction):
        return FakeCursor(self.found.sort(field, direction))

    async def to_list(self):
        return list(self.found)


class FakeMongoCollection:
    """mongomock behaves like MongoDB in memory. This adds the 'await' that our code uses."""
    def __init__(self, name="chats"):
        self.data = mongomock.MongoClient()["modron"][name]

    async def find_one(self, *args, **kwargs):
        return self.data.find_one(*args, **kwargs)

    def find(self, *args, **kwargs):
        return FakeCursor(self.data.find(*args, **kwargs))

    async def insert_one(self, *args, **kwargs):
        return self.data.insert_one(*args, **kwargs)

    async def update_one(self, *args, **kwargs):
        return self.data.update_one(*args, **kwargs)

    async def delete_one(self, *args, **kwargs):
        return self.data.delete_one(*args, **kwargs)


class BrokenMongoCollection:
    """A MongoDB that is always down."""
    def find(self, *args, **kwargs):
        raise ConnectionError("MongoDB is down")

    def __getattr__(self, name):
        async def fail(*args, **kwargs):
            raise ConnectionError("MongoDB is down")
        return fail


@pytest.fixture
def mongo(monkeypatch):
    """Give chat_store an empty fake MongoDB."""
    import chat_store

    collection = FakeMongoCollection()
    monkeypatch.setattr(chat_store, "chats", collection)
    return collection


@pytest.fixture
def health_charts(monkeypatch):
    """Give chat_store an empty place for health charts."""
    import chat_store

    collection = FakeMongoCollection("question_health")
    monkeypatch.setattr(chat_store, "question_health", collection)
    return collection.data


@pytest.fixture
def broken_mongo(monkeypatch):
    import chat_store

    monkeypatch.setattr(chat_store, "chats", BrokenMongoCollection())
    monkeypatch.setattr(chat_store, "question_health", BrokenMongoCollection())


class FakeChain:
    """
    Stands in for a prompt + AI model. It gives the replies you list, in order, and
    remembers what it was asked. A reply that is an exception is raised instead.
    """
    def __init__(self, *replies):
        self.replies = list(replies)
        self.asked = []

    def invoke(self, inputs, config=None):
        self.asked.append(inputs)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def chain():
    return FakeChain


@pytest.fixture
def games():
    return list(GAMES)

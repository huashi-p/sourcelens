import asyncio
from types import SimpleNamespace

import vector_search


class FakeResult:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, rows):
        self.rows = rows
        self.statement = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def execute(self, statement):
        self.statement = statement
        return FakeResult(self.rows)


def test_vector_search_returns_mapped_rows_with_similarity(
    monkeypatch,
):
    embedded = []

    async def fake_embed(texts):
        embedded.extend(texts)
        return [[0.1, 0.2]]

    chunk = SimpleNamespace(
        id=11,
        chunk_index=2,
        content="Semaphore 用于限制并发。",
    )
    document = SimpleNamespace(
        id=3,
        url="https://example.com/docs",
        title="Example Docs",
    )
    session = FakeSession(
        rows=[(chunk, document, 0.25)]
    )

    monkeypatch.setattr(
        vector_search,
        "embed_texts",
        fake_embed,
    )
    monkeypatch.setattr(
        vector_search,
        "Session",
        lambda engine: session,
    )

    result = asyncio.run(
        vector_search.vector_search(
            "Semaphore 用来做什么？",
            top_k=2,
            document_ids=[3, 4],
        )
    )

    sql = str(session.statement)

    assert embedded == ["Semaphore 用来做什么？"]
    assert "source_chunks.document_id IN" in sql
    assert "LIMIT" in sql
    assert result == [
        {
            "chunk_id": 11,
            "document_id": 3,
            "url": "https://example.com/docs",
            "title": "Example Docs",
            "chunk_index": 2,
            "content": "Semaphore 用于限制并发。",
            "distance": 0.25,
            "similarity": 0.75,
        }
    ]


def test_vector_search_short_circuits_for_empty_document_ids(
    monkeypatch,
):
    async def unexpected_embed(texts):
        raise AssertionError("空 document_ids 不应调用 Embedding")

    monkeypatch.setattr(
        vector_search,
        "embed_texts",
        unexpected_embed,
    )

    result = asyncio.run(
        vector_search.vector_search(
            "Semaphore 用来做什么？",
            document_ids=[],
        )
    )

    assert result == []


def test_vector_search_without_document_filter(
    monkeypatch,
):
    async def fake_embed(texts):
        return [[0.1, 0.2]]

    session = FakeSession(rows=[])

    monkeypatch.setattr(
        vector_search,
        "embed_texts",
        fake_embed,
    )
    monkeypatch.setattr(
        vector_search,
        "Session",
        lambda engine: session,
    )

    result = asyncio.run(
        vector_search.vector_search(
            "Semaphore 用来做什么？",
            top_k=5,
        )
    )

    sql = str(session.statement)

    assert result == []
    assert (
            "JOIN source_documents ON "
            "source_chunks.document_id = source_documents.id"
            in sql
    )
    assert "source_chunks.document_id IN" not in sql
    assert "LIMIT" in sql
import asyncio

import rag_index
from rag_models import SourceChunk, SourceDocument
from schemas import SourceStatus


class FakeSession:
    def __init__(self, scalar_result=None):
        self.scalar_result = scalar_result
        self.added = []
        self.executed = []
        self.committed = False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def scalar(self, statement):
        return self.scalar_result

    def add(self, item):
        self.added.append(item)

    def flush(self):
        next_id = 1

        for item in self.added:
            if isinstance(item, SourceDocument) and item.id is None:
                item.id = next_id
                next_id += 1

    def execute(self, statement):
        self.executed.append(statement)

    def commit(self):
        self.committed = True


def test_index_sources_creates_document_and_chunks(monkeypatch):
    async def fake_embed(texts):
        return [[0.1, 0.2] for _ in texts]

    session = FakeSession()
    monkeypatch.setattr(rag_index, "embed_texts", fake_embed)
    monkeypatch.setattr(
        rag_index,
        "Session",
        lambda engine: session,
    )

    source = SourceStatus(
        url="https://example.com/start",
        final_url="https://example.com/final",
        ok=True,
        title="Example Docs",
        text="第一段资料。\n\n第二段资料。",
    )

    result = asyncio.run(
        rag_index.index_sources([source])
    )

    documents = [
        item
        for item in session.added
        if isinstance(item, SourceDocument)
    ]
    chunks = [
        item
        for item in session.added
        if isinstance(item, SourceChunk)
    ]

    assert len(documents) == 1
    assert documents[0].url == "https://example.com/final"
    assert documents[0].title == "Example Docs"
    assert len(chunks) == 1
    assert chunks[0].document_id == 1
    assert chunks[0].embedding == [0.1, 0.2]
    assert session.committed is True

    assert result == {
        "documents": 1,
        "new_documents": 1,
        "chunks": 1,
        "document_ids": [1],
    }


def test_index_sources_replaces_chunks_for_existing_document(
    monkeypatch,
):
    existing = SourceDocument(
        id=7,
        url="https://example.com/final",
        title="Old Title",
        content_hash="old-hash",
    )

    session = FakeSession(scalar_result=existing)

    async def fake_embed(texts):
        return [[0.3, 0.4] for _ in texts]

    monkeypatch.setattr(rag_index, "embed_texts", fake_embed)
    monkeypatch.setattr(
        rag_index,
        "Session",
        lambda engine: session,
    )

    source = SourceStatus(
        url="https://example.com/start",
        final_url="https://example.com/final",
        ok=True,
        title="New Title",
        text="更新后的网页正文。",
    )

    result = asyncio.run(
        rag_index.index_sources([source])
    )

    chunks = [
        item
        for item in session.added
        if isinstance(item, SourceChunk)
    ]

    assert existing.title == "New Title"
    assert existing.content_hash == rag_index.content_hash(
        source.text
    )
    assert len(session.executed) == 1
    assert len(chunks) == 1
    assert chunks[0].document_id == 7
    assert result["new_documents"] == 0
    assert result["document_ids"] == [7]
    assert session.committed is True
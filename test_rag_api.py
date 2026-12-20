import asyncio

from fastapi.testclient import TestClient

import main
from schemas import SourceStatus


client = TestClient(main.app)


def ok_source(url):
    return SourceStatus(
        url=url,
        final_url=url,
        ok=True,
        title="Docs",
        text="Semaphore 用于限制并发。",
    )


def failed_source(url):
    return SourceStatus(
        url=url,
        ok=False,
        error="timeout",
    )


def test_rag_rejects_fewer_than_two_successful_sources(
    monkeypatch,
):
    async def fake_fetch(question, urls):
        return [
            ok_source(str(urls[0])),
            failed_source(str(urls[1])),
        ]

    async def unexpected_index(sources):
        raise AssertionError("来源不足时不应开始索引")

    monkeypatch.setattr(main, "fetch_sources", fake_fetch)
    monkeypatch.setattr(main, "index_sources", unexpected_index)

    response = client.post(
        "/api/rag",
        json={
            "question": "请比较这些来源",
            "urls": [
                "https://example.com/a",
                "https://example.com/b",
            ],
            "top_k": 3,
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"]["error"] == (
        "成功来源少于 2 个"
    )


def test_read_endpoint_processes_single_source(monkeypatch):
    captured = {}

    async def fake_fetch(question, urls):
        return [ok_source(str(urls[0]))]

    async def fake_index(sources):
        captured["indexed"] = len(sources)
        return {
            "documents": 1,
            "new_documents": 1,
            "chunks": 1,
            "document_ids": [9],
        }

    async def fake_search(
        question,
        top_k=5,
        document_ids=None,
    ):
        captured["top_k"] = top_k
        captured["document_ids"] = document_ids
        return [
            {
                "chunk_id": 1,
                "document_id": 9,
                "url": "https://example.com/docs",
                "title": "Docs",
                "chunk_index": 0,
                "content": "Semaphore 用于限制并发。",
                "distance": 0.1,
                "similarity": 0.9,
            }
        ]

    async def fake_answer(question, chunks):
        captured["retrieved"] = len(chunks)
        return {
            "answerable": True,
            "answer": "Semaphore 用于限制并发。",
            "citations": [],
            "limitations": [],
            "verified_citations": 0,
        }

    monkeypatch.setattr(main, "fetch_sources", fake_fetch)
    monkeypatch.setattr(main, "index_sources", fake_index)
    monkeypatch.setattr(main, "vector_search", fake_search)
    monkeypatch.setattr(
        main,
        "answer_with_citations",
        fake_answer,
    )

    response = client.post(
        "/api/read",
        json={
            "question": "Semaphore 用来做什么？",
            "url": "https://example.com/docs",
            "top_k": 3,
        },
    )

    assert response.status_code == 200
    assert captured == {
        "indexed": 1,
        "top_k": 3,
        "document_ids": [9],
        "retrieved": 1,
    }
    assert response.json()["index"]["document_ids"] == [9]
    assert response.json()["failed_sources"] == []


def test_rag_processing_timeout_returns_504(monkeypatch):
    async def fake_fetch(question, urls):
        return [
            ok_source(str(urls[0])),
            ok_source(str(urls[1])),
        ]

    async def slow_index(sources):
        await asyncio.sleep(0.05)
        return {
            "documents": 2,
            "new_documents": 2,
            "chunks": 2,
            "document_ids": [1, 2],
        }

    monkeypatch.setattr(main, "fetch_sources", fake_fetch)
    monkeypatch.setattr(main, "index_sources", slow_index)
    monkeypatch.setattr(
        main,
        "RAG_PROCESSING_TIMEOUT",
        0.01,
    )

    response = client.post(
        "/api/rag",
        json={
            "question": "请比较这些来源",
            "urls": [
                "https://example.com/a",
                "https://example.com/b",
            ],
            "top_k": 3,
        },
    )

    assert response.status_code == 504
    assert response.json()["detail"] == "RAG 检索或回答超时"


def test_rag_internal_error_returns_safe_502(monkeypatch):
    async def fake_fetch(question, urls):
        return [
            ok_source(str(urls[0])),
            ok_source(str(urls[1])),
        ]

    async def failing_index(sources):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(main, "fetch_sources", fake_fetch)
    monkeypatch.setattr(main, "index_sources", failing_index)

    response = client.post(
        "/api/rag",
        json={
            "question": "请比较这些来源",
            "urls": [
                "https://example.com/a",
                "https://example.com/b",
            ],
            "top_k": 3,
        },
    )

    assert response.status_code == 502
    assert response.json()["detail"] == "RAG 检索或回答生成失败"
    assert "secret internal detail" not in response.text
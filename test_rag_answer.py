import asyncio
import json
from types import SimpleNamespace

import pytest

import rag_answer


def test_rag_rejects_non_object_payload():
    with pytest.raises(ValueError, match="JSON 对象"):
        rag_answer.validate_rag_answer([], {})


def test_rag_rejects_non_string_answer():
    payload = {
        "answerable": False,
        "answer": 123,
        "citations": [],
        "limitations": ["资料不足"],
    }

    with pytest.raises(ValueError, match="answer 必须是字符串"):
        rag_answer.validate_rag_answer(payload, {})


def test_rag_answer_retries_malformed_citation(monkeypatch):
    calls = {"count": 0}

    async def fake_create(**kwargs):
        calls["count"] += 1

        if calls["count"] == 1:
            content = json.dumps(
                {
                    "answerable": True,
                    "answer": "Semaphore 用于限制并发。",
                    "citations": ["这不是对象"],
                    "limitations": [],
                },
                ensure_ascii=False,
            )
        else:
            content = json.dumps(
                {
                    "answerable": True,
                    "answer": "Semaphore 用于限制并发。",
                    "citations": [
                        {
                            "text": "限制并发",
                            "source_id": "SOURCE_1",
                            "evidence_quote": "Semaphore 用于限制并发。",
                        }
                    ],
                    "limitations": [],
                },
                ensure_ascii=False,
            )

        message = SimpleNamespace(content=content)
        choice = SimpleNamespace(message=message)
        return SimpleNamespace(choices=[choice])

    fake_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=SimpleNamespace(create=fake_create)
        )
    )

    monkeypatch.setattr(
        rag_answer,
        "get_client",
        lambda: fake_client,
    )

    chunks = [
        {
            "content": "Semaphore 用于限制并发。",
            "url": "https://example.com/docs",
            "title": "Docs",
        }
    ]

    result = asyncio.run(
        rag_answer.answer_with_citations(
            "Semaphore 用来做什么？",
            chunks,
        )
    )

    assert calls["count"] == 2
    assert result["verified_citations"] == 1
    assert result["citations"][0]["url"] == (
        "https://example.com/docs"
    )
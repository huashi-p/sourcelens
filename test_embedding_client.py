import asyncio
from types import SimpleNamespace

import pytest

import embedding_client


def test_embed_texts_skips_blank_input(monkeypatch):
    def unexpected_client():
        raise AssertionError("空输入不应调用 Embedding 服务")

    monkeypatch.setattr(
        embedding_client,
        "get_client",
        unexpected_client,
    )

    assert asyncio.run(
        embedding_client.embed_texts(["", "   ", "\n"])
    ) == []


def test_embed_texts_batches_and_preserves_order(monkeypatch):
    calls = []
    vectors = {
        "one": [1.0, 0.0],
        "two": [0.0, 1.0],
        "three": [0.5, 0.5],
    }

    async def fake_create(*, model, input):
        batch = list(input)
        calls.append((model, batch))

        data = [
            SimpleNamespace(
                index=index,
                embedding=vectors[text],
            )
            for index, text in enumerate(batch)
        ]

        # 故意倒序，确认代码按 index 恢复顺序
        data.reverse()
        return SimpleNamespace(data=data)

    fake_client = SimpleNamespace(
        embeddings=SimpleNamespace(create=fake_create)
    )

    monkeypatch.setattr(
        embedding_client,
        "get_client",
        lambda: fake_client,
    )
    monkeypatch.setattr(
        embedding_client,
        "EMBEDDING_BATCH_SIZE",
        2,
    )
    monkeypatch.setattr(
        embedding_client,
        "EMBEDDING_DIMENSION",
        2,
    )
    monkeypatch.setenv("EMBEDDING_MODEL", "test-model")

    result = asyncio.run(
        embedding_client.embed_texts(["one", "two", "three"])
    )

    assert calls == [
        ("test-model", ["one", "two"]),
        ("test-model", ["three"]),
    ]
    assert result == [
        [1.0, 0.0],
        [0.0, 1.0],
        [0.5, 0.5],
    ]


def test_embed_texts_rejects_wrong_dimension(monkeypatch):
    async def fake_create(*, model, input):
        return SimpleNamespace(
            data=[
                SimpleNamespace(
                    index=0,
                    embedding=[1.0],
                )
            ]
        )

    fake_client = SimpleNamespace(
        embeddings=SimpleNamespace(create=fake_create)
    )

    monkeypatch.setattr(
        embedding_client,
        "get_client",
        lambda: fake_client,
    )
    monkeypatch.setattr(
        embedding_client,
        "EMBEDDING_DIMENSION",
        2,
    )

    with pytest.raises(ValueError, match="配置要求 2"):
        asyncio.run(
            embedding_client.embed_texts(["测试文本"])
        )
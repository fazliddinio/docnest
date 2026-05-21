"""Unit tests for query rewriting."""

import pytest

from app.services import query_rewrite as qr_module
from app.services.query_rewrite import QueryRewriteService


@pytest.mark.asyncio
async def test_rewrite_skips_without_history():
    service = QueryRewriteService()
    result = await service.rewrite("What is PTO?", [])
    assert result == "What is PTO?"


@pytest.mark.asyncio
async def test_rewrite_uses_cache(monkeypatch):
    service = QueryRewriteService()
    history = [{"role": "user", "content": "Tell me about benefits"}]
    qr_module._REWRITE_CACHE.clear()

    async def fake_rewrite(question, conversation_history):
        return "standalone benefits question"

    monkeypatch.setattr(service, "client", None)
    monkeypatch.setattr(
        "app.services.query_rewrite.settings.openai_api_key",
        "",
    )
    result = await service.rewrite("What about dental?", history)
    assert "benefits" in result.lower()

    cached = await service.rewrite("What about dental?", history)
    assert cached == result

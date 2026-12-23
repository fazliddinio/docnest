"""Unit tests for RAG service."""

from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import pytest
from app.schemas.rag_output import RAGGenerationOutput
from app.services.rag import REFUSAL_MESSAGE, RAGAnswer, RAGService
from app.services.search import SearchResultItem


def _source(**kwargs):
    defaults = {
        "chunk_id": uuid4(),
        "doc_id": uuid4(),
        "score": 2.0,
        "text": "Test content with facts",
        "page_number": 1,
        "section_heading": None,
        "is_table": False,
        "document_filename": "test.pdf",
        "document_category": None,
    }
    defaults.update(kwargs)
    return SearchResultItem(**defaults)


@pytest.mark.asyncio
async def test_rag_build_context_xml_via_budgeter():
    service = RAGService()
    sources = [_source(text="Alpha"), _source(text="Beta", score=3.0)]
    selected = service.budgeter.select_chunks(sources, max_chunks=2)
    xml = service.budgeter.build_context_xml(selected)
    assert "<chunk" in xml
    assert "<content>" in xml


@pytest.mark.asyncio
async def test_rag_service_answer_with_valid_json():
    service = RAGService()
    source = _source()
    ref = f"{source.doc_id}:{source.chunk_id}"
    payload = RAGGenerationOutput(
        answer=f"Answer text [{source.doc_id}:{source.chunk_id}]",
        citations=[ref],
        refused=False,
    )

    with (
        patch("app.services.rag.search_service") as mock_search,
        patch("app.services.rag.query_rewrite_service") as mock_rewrite,
        patch.object(service, "client") as mock_client,
    ):
        mock_rewrite.rewrite = AsyncMock(return_value="Test question")
        mock_search.hybrid_search = AsyncMock(return_value=[source])
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content=payload.model_dump_json()))]
        mock_response.usage = MagicMock(prompt_tokens=100, completion_tokens=50)
        mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

        with patch("app.services.rag.settings.openai_api_key", "test-key"):
            result = await service.answer(
                question="Test question",
                org_id=uuid4(),
                db=MagicMock(),
            )

    assert isinstance(result, RAGAnswer)
    assert str(source.doc_id) in result.answer
    assert result.citations == [ref]


@pytest.mark.asyncio
async def test_rag_service_answer_no_sources():
    service = RAGService()

    with (
        patch("app.services.rag.search_service") as mock_search,
        patch("app.services.rag.query_rewrite_service") as mock_rewrite,
    ):
        mock_rewrite.rewrite = AsyncMock(return_value="Test question")
        mock_search.hybrid_search = AsyncMock(return_value=[])

        result = await service.answer(
            question="Test question",
            org_id=uuid4(),
            db=MagicMock(),
        )

    assert isinstance(result, RAGAnswer)
    assert REFUSAL_MESSAGE in result.answer
    assert result.refused
    assert len(result.sources) == 0


@pytest.mark.asyncio
async def test_rag_offline_fallback_without_api_key():
    service = RAGService()
    source = _source(text="PTO accrual rate is ten hours")

    with (
        patch("app.services.rag.search_service") as mock_search,
        patch("app.services.rag.query_rewrite_service") as mock_rewrite,
        patch("app.services.rag.settings.openai_api_key", ""),
    ):
        mock_rewrite.rewrite = AsyncMock(return_value="PTO rate?")
        mock_search.hybrid_search = AsyncMock(return_value=[source])
        result = await service.answer(
            question="PTO rate?",
            org_id=uuid4(),
            db=MagicMock(),
        )

    assert f"[{source.doc_id}:{source.chunk_id}]" in result.answer
    assert len(result.citations) == 1


@pytest.mark.asyncio
async def test_answer_without_a_model_quotes_only_relevant_passages():
    service = RAGService()
    relevant = _source(text="PTO accrues at 1.5 days a month", score=1.0, section_heading="PTO")
    weak = _source(text="Remote access requires MFA", score=0.01)

    with (
        patch("app.services.rag.search_service") as mock_search,
        patch("app.services.rag.query_rewrite_service") as mock_rewrite,
        patch("app.services.rag.settings.openai_api_key", ""),
    ):
        mock_rewrite.rewrite = AsyncMock(return_value="PTO rate?")
        mock_search.hybrid_search = AsyncMock(return_value=[relevant, weak])
        events = [
            event
            async for event in service.answer_stream(
                question="PTO rate?", org_id=uuid4(), db=MagicMock(), model="gpt-4o-mini"
            )
        ]

    done = events[-1]
    assert done["model"] == "no model"
    assert [s["snippet"] for s in done["sources"]] == ["PTO accrues at 1.5 days a month"]
    assert done["sources"][0]["section_heading"] == "PTO"


def test_the_configured_model_is_used_unless_the_request_names_one():
    from app.schemas.search import RAGConfig
    from app.services.prompts import rag_model_name

    with patch("app.services.prompts.settings.openai_chat_model", "llama-3.3-70b-versatile"):
        assert rag_model_name(RAGConfig().model) == "llama-3.3-70b-versatile"
        assert rag_model_name(RAGConfig(model="gpt-4o").model) == "gpt-4o"

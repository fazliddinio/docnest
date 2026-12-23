"""Tests for service layer components.

Tests cover:
- ChunkingService
- ParserFactory and parsers
- EmbeddingsService
- QdrantService
- SearchService
- RAGService
- StorageService
- AuditService
"""

from unittest.mock import patch
from uuid import uuid4

import pytest


class TestChunkingService:
    """Tests for ChunkingService."""

    def test_count_tokens(self):
        """Test token counting."""
        from app.services.chunking import ChunkingService

        service = ChunkingService()
        text = "Hello world, this is a test."
        count = service.count_tokens(text)

        assert count > 0
        assert isinstance(count, int)

    def test_chunk_text_basic(self):
        """Test basic text chunking."""
        from app.services.chunking import ChunkingService

        service = ChunkingService(
            target_size_tokens=100,
            max_size_tokens=150,
            overlap_tokens=10,
        )

        # Create text longer than chunk size
        text = " ".join(["word"] * 500)
        chunks = service.chunk_text(text)

        assert len(chunks) > 1
        for chunk in chunks:
            assert chunk.text
            assert chunk.token_count > 0

    def test_chunk_text_preserves_headings(self):
        """Test chunking preserves section headings."""
        from app.services.chunking import ChunkingService

        service = ChunkingService()
        text = "## Introduction\n\nThis is the intro paragraph."
        chunks = service.chunk_text(text)

        assert len(chunks) >= 1

    def test_chunk_pages(self):
        """Test chunking page-based content."""
        from app.services.chunking import ChunkingService

        service = ChunkingService()
        pages = [
            (1, "Page one content here."),
            (2, "Page two content here."),
        ]
        chunks = service.chunk_pages(pages)

        assert len(chunks) >= 2
        page_numbers = [c.page_number for c in chunks]
        assert 1 in page_numbers
        assert 2 in page_numbers

    def test_empty_text_returns_empty(self):
        """Test empty input returns empty list."""
        from app.services.chunking import ChunkingService

        service = ChunkingService()
        chunks = service.chunk_text("")

        assert chunks == []


class TestParserFactory:
    """Tests for ParserFactory and document parsers."""

    def test_get_pdf_parser(self):
        """Test getting PDF parser."""
        from app.services.parsing import ParserFactory, PDFParser

        parser = ParserFactory.get_parser("application/pdf")
        assert isinstance(parser, PDFParser)

    def test_get_docx_parser(self):
        """Test getting DOCX parser."""
        from app.services.parsing import DOCXParser, ParserFactory

        parser = ParserFactory.get_parser(
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        assert isinstance(parser, DOCXParser)

    def test_get_text_parser(self):
        """Test getting text parser."""
        from app.services.parsing import ParserFactory, TextParser

        parser = ParserFactory.get_parser("text/plain")
        assert isinstance(parser, TextParser)

    def test_unsupported_type_raises_error(self):
        """Test unsupported MIME type raises ValueError."""
        import pytest
        from app.services.parsing import ParserFactory

        with pytest.raises(ValueError) as exc_info:
            ParserFactory.get_parser("application/x-unknown")
        assert "No parser available" in str(exc_info.value)

    def test_text_parser_utf8(self):
        """Test TextParser handles UTF-8."""
        from app.services.parsing import TextParser

        parser = TextParser()
        content = "Hello, 世界! Привет мир!".encode()
        result = parser.parse(content)

        # parse returns ParsedDocument, check first page text
        assert result.page_count == 1
        assert "世界" in result.pages[0].text


class TestEmbeddingsService:
    """Tests for EmbeddingsService."""

    def test_get_cache_key_deterministic(self):
        """Test cache key generation is deterministic."""
        from app.services.embeddings import EmbeddingsService

        with patch("openai.AsyncOpenAI"):
            service = EmbeddingsService()

            key1 = service._get_cache_key("test text")
            key2 = service._get_cache_key("test text")

            assert key1 == key2
            assert "embedding:" in key1

    def test_get_cache_key_different_for_different_text(self):
        """Test different texts produce different cache keys."""
        from app.services.embeddings import EmbeddingsService

        with patch("openai.AsyncOpenAI"):
            service = EmbeddingsService()

            key1 = service._get_cache_key("text one")
            key2 = service._get_cache_key("text two")

            assert key1 != key2


class TestQdrantService:
    """Tests for QdrantService."""

    def test_client_is_created_once_on_first_use(self):
        """Importing the service must not connect; the first use creates one client."""
        from app.services.qdrant import QdrantService

        with patch("app.services.qdrant.QdrantClient") as mock_client:
            service = QdrantService()
            mock_client.assert_not_called()

            assert service.client is service.client
            mock_client.assert_called_once()

    def test_collection_name_from_settings(self):
        """Test collection name comes from settings."""
        from app.core.config import settings
        from app.services.qdrant import QdrantService

        with patch("app.services.qdrant.QdrantClient"):
            service = QdrantService()
            assert service.collection_name == settings.qdrant_collection_name


class TestSearchService:
    """Tests for SearchService."""

    def test_init(self):
        """Test SearchService initialization."""
        from app.services.search import SearchService

        service = SearchService()
        assert service is not None

    def test_search_mode_enum(self):
        """Test search modes are defined."""
        from app.models.logs import SearchMode

        assert SearchMode.SEMANTIC.value == "semantic"
        assert SearchMode.KEYWORD.value == "keyword"
        assert SearchMode.HYBRID.value == "hybrid"


class TestRAGService:
    """Tests for RAGService."""

    def test_build_context(self):
        """Test context building from sources."""
        from dataclasses import dataclass, field
        from uuid import UUID, uuid4

        from app.services.rag import RAGService

        @dataclass
        class MockSource:
            text: str
            document_filename: str
            page_number: int
            section_heading: str = None
            doc_id: UUID = field(default_factory=uuid4)
            chunk_id: UUID = field(default_factory=uuid4)

        service = RAGService()
        sources = [
            MockSource("Text 1", "doc1.pdf", 1),
            MockSource("Text 2", "doc2.pdf", 2, "Section A"),
        ]

        context = service.budgeter.build_context_xml(sources)

        assert "Text 1" in context
        assert "Text 2" in context
        assert "doc1.pdf" in context

    def test_build_prompt(self):
        """Test hardened RAG prompt construction."""
        from app.services.prompts import build_rag_system_prompt, build_rag_user_message

        system = build_rag_system_prompt()
        user = build_rag_user_message(
            "What is the answer?",
            '<chunk index="1" doc_id="d" chunk_id="c"><content>ctx</content></chunk>',
        )

        assert "doc_id:chunk_id" in system
        assert "What is the answer?" in user
        assert "<retrieved_context>" in user


class TestStorageService:
    """Tests for StorageService."""

    def test_init_local_storage(self):
        """Test StorageService initialization with local storage."""
        from app.services.storage import StorageService

        with patch("app.services.storage.settings") as mock_settings:
            mock_settings.storage_type = "local"
            mock_settings.storage_local_path = "/tmp/test_storage"

            service = StorageService()
            assert service.storage_type == "local"

    def test_upload_and_download_local(self, tmp_path):
        """Test local file upload and download."""
        from app.services.storage import StorageService

        with patch("app.services.storage.settings") as mock_settings:
            mock_settings.storage_type = "local"
            mock_settings.storage_local_path = str(tmp_path)

            service = StorageService()

            # Upload
            content = b"test file content"
            key = service.upload_file(content, "test/file.txt", "text/plain")
            assert key == "test/file.txt"

            # Download
            downloaded = service.download_file("test/file.txt")
            assert downloaded == content

    def test_file_exists_local(self, tmp_path):
        """Test file existence check with local storage."""
        from app.services.storage import StorageService

        with patch("app.services.storage.settings") as mock_settings:
            mock_settings.storage_type = "local"
            mock_settings.storage_local_path = str(tmp_path)

            service = StorageService()

            # Upload a file
            service.upload_file(b"content", "exists.txt", "text/plain")

            # Check exists
            assert service.file_exists("exists.txt") is True
            assert service.file_exists("doesnt_exist.txt") is False


class TestAuditService:
    """Tests for AuditService."""

    @pytest.mark.asyncio
    async def test_log_document_uploaded(self, test_db):
        """Test logging document upload event."""
        from app.services.audit import AuditService

        service = AuditService()

        log = await service.log_document_uploaded(
            db=test_db,
            doc_id=uuid4(),
            user_id=uuid4(),
            org_id=uuid4(),
            filename="test.pdf",
        )

        assert log is not None
        assert log.action.value == "document.uploaded"

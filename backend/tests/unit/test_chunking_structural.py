"""Unit tests for structural chunking."""

from app.services.chunking import ChunkingService, PageInput


def test_structural_chunking_preserves_slide_metadata():
    service = ChunkingService(min_size_tokens=1)
    pages = [
        PageInput(
            page_number=3,
            text="Slide body content here.",
            metadata={"structural_unit": "slide", "slide_number": 3, "slide_title": "T"},
        )
    ]
    chunks = service.chunk_pages(pages)
    assert len(chunks) == 1
    assert chunks[0].page_number == 3
    assert chunks[0].metadata["slide_number"] == 3
    assert chunks[0].metadata["slide_title"] == "T"


def test_structural_chunking_splits_headings_within_page():
    service = ChunkingService(min_size_tokens=1)
    pages = [
        (
            1,
            "## Alpha\n\nAlpha body.\n\n## Beta\n\nBeta body.",
            {"type": "text"},
        )
    ]
    chunks = service.chunk_pages(pages)
    assert len(chunks) >= 2
    headings = {c.section_heading for c in chunks}
    assert "Alpha" in headings
    assert "Beta" in headings

"""Unit tests for document parsers."""

import io

from app.services.parsing import (
    DOCXParser,
    PPTXParser,
    TextParser,
    XLSXParser,
)
from docx import Document as DocxDocument
from openpyxl import Workbook
from pptx import Presentation


def _make_docx() -> bytes:
    doc = DocxDocument()
    doc.add_heading("Intro", level=1)
    doc.add_paragraph("First paragraph.")
    doc.add_paragraph("List item", style="List Bullet")
    doc.add_heading("Details", level=2)
    doc.add_paragraph("Second section body.")
    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "A1"
    table.cell(0, 1).text = "B1"
    table.cell(1, 0).text = "A2"
    table.cell(1, 1).text = "B2"
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_pptx() -> bytes:
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "Slide Title"
    slide.placeholders[1].text = "Body text in shape"
    notes = slide.notes_slide.notes_text_frame
    notes.text = "Speaker note content"
    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _make_xlsx(row_count: int = 120) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(["col_a", "col_b"])
    for i in range(1, row_count + 1):
        ws.append([f"a{i}", f"b{i}"])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_docx_parser_preserves_headings_lists_and_tables():
    parsed = DOCXParser().parse(_make_docx())
    assert parsed.page_count >= 3
    intro = next(p for p in parsed.pages if p.metadata.get("heading") == "Intro")
    assert intro.metadata["structural_unit"] == "heading_section"
    assert "First paragraph." in intro.text
    assert intro.metadata.get("has_lists") is True
    table_pages = [p for p in parsed.pages if p.metadata.get("is_table")]
    assert len(table_pages) == 1
    assert "A1" in table_pages[0].text


def test_pptx_parser_slide_order_notes_and_shapes():
    parsed = PPTXParser().parse(_make_pptx())
    assert len(parsed.pages) == 1
    slide = parsed.pages[0]
    assert slide.metadata["slide_number"] == 1
    assert slide.metadata["slide_title"] == "Slide Title"
    assert slide.metadata["has_notes"] is True
    assert "Body text in shape" in slide.text
    assert "Speaker note content" in slide.text


def test_xlsx_parser_sheet_names_and_row_groups(monkeypatch):
    monkeypatch.setattr("app.services.parsing.settings.ingestion_xlsx_row_group_size", 50)
    parsed = XLSXParser().parse(_make_xlsx(row_count=120))
    assert parsed.metadata["type"] == "xlsx"
    groups = [p for p in parsed.pages if p.metadata.get("structural_unit") == "row_group"]
    assert len(groups) == 3
    assert groups[0].metadata["sheet_name"] == "Data"
    assert groups[0].metadata["row_start"] == 1
    assert "col_a" in groups[0].text


def test_text_parser_splits_on_headings():
    content = b"# Title\n\nBody one.\n\n## Section\n\nBody two."
    parsed = TextParser().parse(content)
    assert parsed.page_count == 2
    assert parsed.pages[0].metadata["heading"] == "Title"
    assert parsed.pages[1].metadata["heading"] == "Section"

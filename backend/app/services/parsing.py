"""Document parsing services."""

import io
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import pdfplumber
from docx import Document as DocxDocument
from openpyxl import load_workbook
from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER
from pypdf import PdfReader

from app.core.config import settings
from app.services.injection_defense import (
    merge_security_flags,
    sanitize_document_text,
    sanitize_metadata_value,
)


@dataclass
class ParsedPage:
    """Represents a parsed page from a document."""

    page_number: int
    text: str
    metadata: dict = field(default_factory=dict)


@dataclass
class ParsedDocument:
    """Represents a fully parsed document."""

    pages: list[ParsedPage]
    metadata: dict = field(default_factory=dict)

    @property
    def page_count(self) -> int:
        """Get the number of pages."""
        return len(self.pages)

    @property
    def full_text(self) -> str:
        """Get all text from all pages."""
        return "\n\n".join(page.text for page in self.pages if page.text)


def _heading_level(style_name: str | None) -> int | None:
    if not style_name or not style_name.startswith("Heading"):
        return None
    parts = style_name.split()
    if len(parts) >= 2 and parts[1].isdigit():
        return int(parts[1])
    return 1


def _finalize_text(text: str, existing_flags: list[str] | None = None) -> tuple[str, list[str]]:
    result = sanitize_document_text(text)
    flags = merge_security_flags(existing_flags or [], result.flags)
    return result.text, flags


def _finalize_metadata(metadata: dict) -> dict:
    out = dict(metadata)
    flags: list[str] = list(out.pop("security_flags", []) or [])
    for key in ("heading", "slide_title", "sheet_name"):
        if key in out and isinstance(out[key], str):
            cleaned = sanitize_metadata_value(out[key])
            out[key] = cleaned.text
            flags = merge_security_flags(flags, cleaned.flags)
    if flags:
        out["security_flags"] = flags
    return out


def _docx_run_is_hidden(run) -> bool:
    if not settings.injection_strip_hidden_text:
        return False
    try:
        if run.font.size is not None and run.font.size.pt <= 1:
            return True
        if run.font.color and run.font.color.rgb:
            rgb = run.font.color.rgb
            if rgb[0] > 240 and rgb[1] > 240 and rgb[2] > 240:
                return True
    except Exception:
        return False
    return False


def _docx_paragraph_text(para) -> tuple[str, list[str]]:
    flags: list[str] = []
    parts: list[str] = []
    for run in para.runs:
        if _docx_run_is_hidden(run):
            flags.append("hidden_run_stripped")
            continue
        if run.text:
            parts.append(run.text)
    return "".join(parts).strip(), flags


class BaseParser(ABC):
    """Abstract base class for document parsers."""

    @abstractmethod
    def parse(self, content: bytes) -> ParsedDocument:
        """Parse document content."""
        pass


class PDFParser(BaseParser):
    """Parser for PDF documents."""

    def parse(self, content: bytes) -> ParsedDocument:
        """Parse a PDF document with table extraction and page limits."""
        pages: list[ParsedPage] = []
        metadata: dict = {"type": "pdf"}
        min_text = settings.ingestion_pdf_min_text_chars
        max_pages = settings.ingestion_max_pdf_pages

        pdf_file = io.BytesIO(content)
        reader = PdfReader(pdf_file)

        if reader.metadata:
            for key, pdf_key in (
                ("title", "/Title"),
                ("author", "/Author"),
                ("subject", "/Subject"),
            ):
                raw = reader.metadata.get(pdf_key, "") or ""
                cleaned = sanitize_metadata_value(str(raw))
                metadata[key] = cleaned.text
                if cleaned.flags:
                    metadata.setdefault("security_flags", []).extend(cleaned.flags)

        total_pages = len(reader.pages)
        if total_pages > max_pages:
            metadata["truncated"] = True
            metadata["total_pages"] = total_pages
            metadata["parsed_pages"] = max_pages

        for i, page in enumerate(reader.pages[:max_pages]):
            text = (page.extract_text() or "").strip()
            text, flags = _finalize_text(text)
            page_meta: dict = {"structural_unit": "page", "pdf_page": i + 1}
            if flags:
                page_meta["security_flags"] = flags
            if len(text) < min_text:
                page_meta["low_text"] = True
                page_meta["needs_ocr"] = True
            pages.append(ParsedPage(page_number=i + 1, text=text, metadata=page_meta))

        pdf_file.seek(0)
        try:
            with pdfplumber.open(pdf_file) as pdf:
                for i, plumber_page in enumerate(pdf.pages[:max_pages]):
                    if i >= len(pages):
                        break

                    if pages[i].metadata.get("low_text"):
                        plumber_text = (plumber_page.extract_text() or "").strip()
                        if len(plumber_text) > len(pages[i].text):
                            pages[i].text = plumber_text
                            if len(plumber_text) >= min_text:
                                pages[i].metadata.pop("needs_ocr", None)
                                pages[i].metadata.pop("low_text", None)

                    tables = plumber_page.extract_tables()
                    if tables:
                        table_text = []
                        for table in tables:
                            table_rows = []
                            for row in table:
                                if row:
                                    row_text = " | ".join(str(cell) if cell else "" for cell in row)
                                    table_rows.append(row_text)
                            if table_rows:
                                table_text.append("\n".join(table_rows))

                        if table_text:
                            pages[i].text += "\n\n[Table]\n" + "\n\n".join(table_text)
                            pages[i].metadata["has_tables"] = True
        except Exception:
            pass

        return ParsedDocument(pages=pages, metadata=metadata)


class DOCXParser(BaseParser):
    """Parser for DOCX documents."""

    def parse(self, content: bytes) -> ParsedDocument:
        """Parse DOCX into heading-scoped sections with list/table metadata."""
        doc_file = io.BytesIO(content)
        doc = DocxDocument(doc_file)

        metadata: dict = {"type": "docx"}
        if doc.core_properties:
            for key, val in (
                ("title", doc.core_properties.title),
                ("author", doc.core_properties.author),
                ("subject", doc.core_properties.subject),
            ):
                cleaned = sanitize_metadata_value(val or "")
                metadata[key] = cleaned.text
                if cleaned.flags:
                    metadata.setdefault("security_flags", []).extend(cleaned.flags)

        pages: list[ParsedPage] = []
        heading_stack: list[tuple[int, str]] = []
        current_lines: list[str] = []
        current_heading: str | None = None
        page_num = 0
        doc_flags: list[str] = []

        def flush_section() -> None:
            nonlocal page_num, current_lines, current_heading
            if not current_lines and not current_heading:
                return
            page_num += 1
            heading_path = [h for _, h in heading_stack]
            body = "\n".join(current_lines).strip()
            text = f"## {current_heading}\n\n{body}" if current_heading else body
            text, flags = _finalize_text(text, doc_flags)
            meta = {
                "type": "docx",
                "structural_unit": "heading_section",
                "heading": current_heading,
                "heading_path": heading_path,
                "has_lists": any(line.startswith("- ") for line in current_lines),
            }
            if flags:
                meta["security_flags"] = flags
            pages.append(ParsedPage(page_number=page_num, text=text, metadata=meta))
            current_lines = []

        for para in doc.paragraphs:
            text, hidden_flags = _docx_paragraph_text(para)
            doc_flags = merge_security_flags(doc_flags, hidden_flags)
            if not text:
                continue

            style_name = para.style.name if para.style else ""
            level = _heading_level(style_name)
            if level is not None:
                flush_section()
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, text))
                current_heading = text
                continue

            if style_name and "List" in style_name:
                text = f"- {text}"
            current_lines.append(text)

        flush_section()

        for table_idx, table in enumerate(doc.tables, start=1):
            table_text = []
            for row in table.rows:
                row_text = " | ".join(cell.text.strip() for cell in row.cells)
                table_text.append(row_text)
            if not table_text:
                continue
            page_num += 1
            pages.append(
                ParsedPage(
                    page_number=page_num,
                    text="[Table]\n" + "\n".join(table_text),
                    metadata={
                        "type": "docx",
                        "structural_unit": "table",
                        "table_index": table_idx,
                        "is_table": True,
                    },
                )
            )

        if not pages:
            pages.append(ParsedPage(page_number=1, text="", metadata={"type": "docx"}))

        return ParsedDocument(pages=pages, metadata=metadata)


class PPTXParser(BaseParser):
    """Parser for PPTX documents."""

    def parse(self, content: bytes) -> ParsedDocument:
        """Parse PPTX slide-by-slide with notes and shape text."""
        pptx_file = io.BytesIO(content)
        prs = Presentation(pptx_file)

        pages: list[ParsedPage] = []

        for i, slide in enumerate(prs.slides):
            slide_text: list[str] = []
            slide_title: str | None = None
            has_notes = False
            has_tables = False

            if slide.shapes.title and slide.shapes.title.text:
                slide_title = slide.shapes.title.text.strip()

            for shape in slide.shapes:
                if (
                    not slide_title
                    and shape.is_placeholder
                    and shape.placeholder_format.type == PP_PLACEHOLDER.TITLE
                    and shape.text
                ):
                    slide_title = shape.text.strip()

                if hasattr(shape, "text") and shape.text:
                    slide_text.append(shape.text.strip())

                if shape.has_table:
                    has_tables = True
                    table_text = []
                    for row in shape.table.rows:
                        row_text = " | ".join(cell.text.strip() for cell in row.cells)
                        table_text.append(row_text)
                    if table_text:
                        slide_text.append("[Table]\n" + "\n".join(table_text))

            if slide.has_notes_slide:
                notes_frame = slide.notes_slide.notes_text_frame
                if notes_frame and notes_frame.text:
                    has_notes = True
                    slide_text.append(f"[Notes] {notes_frame.text.strip()}")

            pages.append(
                ParsedPage(
                    page_number=i + 1,
                    text="\n\n".join(slide_text),
                    metadata={
                        "type": "pptx",
                        "structural_unit": "slide",
                        "slide_number": i + 1,
                        "slide_title": slide_title,
                        "has_notes": has_notes,
                        "has_tables": has_tables,
                    },
                )
            )

        return ParsedDocument(pages=pages, metadata={"type": "pptx"})


class XLSXParser(BaseParser):
    """Parser for XLSX documents."""

    def parse(self, content: bytes) -> ParsedDocument:
        """Parse XLSX with read-only mode, row limits, and row-group pages."""
        xlsx_file = io.BytesIO(content)
        wb = load_workbook(xlsx_file, read_only=True, data_only=True)

        pages: list[ParsedPage] = []
        page_num = 0
        max_rows = settings.ingestion_max_xlsx_rows_per_sheet
        group_size = settings.ingestion_xlsx_row_group_size
        doc_meta: dict = {"type": "xlsx"}

        for sheet_name in wb.sheetnames:
            sheet = wb[sheet_name]
            rows: list[str] = []
            truncated = False

            for row_idx, row in enumerate(sheet.iter_rows(values_only=True)):
                if row_idx >= max_rows:
                    truncated = True
                    break
                row_values = [str(cell) if cell is not None else "" for cell in row]
                if any(v.strip() for v in row_values):
                    rows.append(" | ".join(row_values))

            if truncated:
                doc_meta.setdefault("truncated_sheets", []).append(sheet_name)

            if not rows:
                page_num += 1
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=f"Sheet: {sheet_name}",
                        metadata={
                            "sheet_name": sheet_name,
                            "structural_unit": "sheet",
                            "row_count": 0,
                        },
                    )
                )
                continue

            for g_start in range(0, len(rows), group_size):
                group = rows[g_start : g_start + group_size]
                page_num += 1
                pages.append(
                    ParsedPage(
                        page_number=page_num,
                        text=f"Sheet: {sheet_name}\n" + "\n".join(group),
                        metadata={
                            "sheet_name": sheet_name,
                            "structural_unit": "row_group",
                            "row_start": g_start + 1,
                            "row_end": g_start + len(group),
                            "row_count": len(rows),
                            "truncated": truncated,
                        },
                    )
                )

        wb.close()
        return ParsedDocument(pages=pages, metadata=doc_meta)


class TextParser(BaseParser):
    """Parser for plain text documents."""

    def parse(self, content: bytes) -> ParsedDocument:
        """Parse plain text, splitting on markdown-style headings when present."""
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            text = content.decode("latin-1")

        text = text.strip()
        if not text:
            return ParsedDocument(
                pages=[ParsedPage(page_number=1, text="", metadata={"type": "text"})],
                metadata={"type": "text"},
            )

        text, flags = _finalize_text(text)
        sections = re.split(r"(?=^#{1,6}\s+)", text, flags=re.MULTILINE)
        sections = [s for s in sections if s.strip()]
        if not sections:
            sections = [text] if text else []

        pages: list[ParsedPage] = []
        for i, section in enumerate(sections, start=1):
            section = section.strip()
            if not section:
                continue
            heading_match = re.match(r"^#{1,6}\s+(.+?)(?:\n|$)", section)
            heading = heading_match.group(1).strip() if heading_match else None
            page_meta: dict = {
                "type": "text",
                "structural_unit": "heading_section" if heading else "page",
                "heading": heading,
                "heading_path": [heading] if heading else [],
            }
            if flags and i == 1:
                page_meta["security_flags"] = flags
            pages.append(
                ParsedPage(
                    page_number=i,
                    text=section,
                    metadata=page_meta,
                )
            )

        if not pages:
            pages.append(ParsedPage(page_number=1, text=text, metadata={"type": "text"}))

        return ParsedDocument(pages=pages, metadata={"type": "text"})


class ParserFactory:
    """Factory for creating document parsers based on MIME type."""

    _parsers: dict[str, type[BaseParser]] = {
        "application/pdf": PDFParser,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": DOCXParser,
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": PPTXParser,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": XLSXParser,
        "text/plain": TextParser,
    }

    @classmethod
    def get_parser(cls, mime_type: str) -> BaseParser:
        parser_class = cls._parsers.get(mime_type)
        if not parser_class:
            raise ValueError(f"No parser available for MIME type: {mime_type}")
        return parser_class()

    @classmethod
    def parse_document(cls, content: bytes, mime_type: str) -> ParsedDocument:
        parser = cls.get_parser(mime_type)
        return parser.parse(content)

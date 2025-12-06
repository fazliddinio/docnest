"""Document parsing services."""

import io
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import BinaryIO

import pdfplumber
from docx import Document as DocxDocument
from openpyxl import load_workbook
from pptx import Presentation
from pypdf import PdfReader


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


class BaseParser(ABC):
    """Abstract base class for document parsers."""
    
    @abstractmethod
    def parse(self, content: bytes) -> ParsedDocument:
        """Parse document content.
        
        Args:
            content: The raw document content.
            
        Returns:
            ParsedDocument with extracted text and metadata.
        """
        pass


class PDFParser(BaseParser):
    """Parser for PDF documents."""
    
    def parse(self, content: bytes) -> ParsedDocument:
        """Parse a PDF document.
        
        Uses PyPDF2 for basic text extraction and pdfplumber for tables.
        """
        pages = []
        metadata = {}
        
        # Use PyPDF2 for basic extraction
        pdf_file = io.BytesIO(content)
        reader = PdfReader(pdf_file)
        
        # Extract metadata
        if reader.metadata:
            metadata = {
                "title": reader.metadata.get("/Title", ""),
                "author": reader.metadata.get("/Author", ""),
                "subject": reader.metadata.get("/Subject", ""),
            }
        
        # Extract text page by page
        for i, page in enumerate(reader.pages):
            text = page.extract_text() or ""
            pages.append(ParsedPage(
                page_number=i + 1,
                text=text.strip(),
                metadata={},
            ))
        
        # Use pdfplumber to extract tables
        pdf_file.seek(0)
        try:
            with pdfplumber.open(pdf_file) as pdf:
                for i, page in enumerate(pdf.pages):
                    tables = page.extract_tables()
                    if tables:
                        # Convert tables to text and append to page
                        table_text = []
                        for table in tables:
                            table_rows = []
                            for row in table:
                                if row:
                                    row_text = " | ".join(
                                        str(cell) if cell else "" for cell in row
                                    )
                                    table_rows.append(row_text)
                            if table_rows:
                                table_text.append("\n".join(table_rows))
                        
                        if table_text and i < len(pages):
                            pages[i].text += "\n\n[Table]\n" + "\n\n".join(table_text)
                            pages[i].metadata["has_tables"] = True
        except Exception:
            # Continue even if table extraction fails
            pass
        
        return ParsedDocument(pages=pages, metadata=metadata)


class DOCXParser(BaseParser):
    """Parser for DOCX documents."""
    
    def parse(self, content: bytes) -> ParsedDocument:
        """Parse a DOCX document."""
        doc_file = io.BytesIO(content)
        doc = DocxDocument(doc_file)
        
        # Extract metadata
        metadata = {}
        if doc.core_properties:
            metadata = {
                "title": doc.core_properties.title or "",
                "author": doc.core_properties.author or "",
                "subject": doc.core_properties.subject or "",
            }
        
        # Extract text from paragraphs
        # DOCX doesn't have clear page boundaries, so we treat it as one page
        # with sections based on headings
        full_text = []
        current_heading = None
        
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                continue
            
            # Check if this is a heading
            if para.style and para.style.name.startswith("Heading"):
                current_heading = text
                full_text.append(f"\n## {text}\n")
            else:
                full_text.append(text)
        
        # Extract text from tables
        for table in doc.tables:
            table_text = []
            for row in table.rows:
                row_text = " | ".join(
                    cell.text.strip() for cell in row.cells
                )
                table_text.append(row_text)
            if table_text:
                full_text.append("\n[Table]\n" + "\n".join(table_text))
        
        pages = [ParsedPage(
            page_number=1,
            text="\n".join(full_text),
            metadata={"type": "docx"},
        )]
        
        return ParsedDocument(pages=pages, metadata=metadata)


class PPTXParser(BaseParser):
    """Parser for PPTX documents."""
    
    def parse(self, content: bytes) -> ParsedDocument:
        """Parse a PPTX document."""
        pptx_file = io.BytesIO(content)
        prs = Presentation(pptx_file)
        
        pages = []
        
        for i, slide in enumerate(prs.slides):
            slide_text = []
            
            # Extract text from shapes
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text:
                    slide_text.append(shape.text.strip())
                
                # Extract text from tables
                if shape.has_table:
                    table_text = []
                    for row in shape.table.rows:
                        row_text = " | ".join(
                            cell.text.strip() for cell in row.cells
                        )
                        table_text.append(row_text)
                    if table_text:
                        slide_text.append("[Table]\n" + "\n".join(table_text))
            
            # Extract notes
            if slide.has_notes_slide:
                notes_frame = slide.notes_slide.notes_text_frame
                if notes_frame and notes_frame.text:
                    slide_text.append(f"[Notes] {notes_frame.text}")
            
            pages.append(ParsedPage(
                page_number=i + 1,
                text="\n\n".join(slide_text),
                metadata={"slide_number": i + 1},
            ))
        
        return ParsedDocument(pages=pages, metadata={"type": "pptx"})


class XLSXParser(BaseParser):
    """Parser for XLSX documents."""
    
    def parse(self, content: bytes) -> ParsedDocument:
        """Parse an XLSX document."""
        xlsx_file = io.BytesIO(content)
        wb = load_workbook(xlsx_file, data_only=True)
        
        pages = []
        
        for i, sheet_name in enumerate(wb.sheetnames):
            sheet = wb[sheet_name]
            sheet_text = [f"Sheet: {sheet_name}"]
            
            # Convert sheet to text table format
            rows = []
            for row in sheet.iter_rows(values_only=True):
                row_values = [str(cell) if cell is not None else "" for cell in row]
                if any(row_values):  # Skip empty rows
                    rows.append(" | ".join(row_values))
            
            if rows:
                sheet_text.append("\n".join(rows))
            
            pages.append(ParsedPage(
                page_number=i + 1,
                text="\n".join(sheet_text),
                metadata={"sheet_name": sheet_name},
            ))
        
        return ParsedDocument(pages=pages, metadata={"type": "xlsx"})


class TextParser(BaseParser):
    """Parser for plain text documents."""
    
    def parse(self, content: bytes) -> ParsedDocument:
        """Parse a plain text document."""
        # Try UTF-8 first, fall back to latin-1
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            text = content.decode("latin-1")
        
        pages = [ParsedPage(
            page_number=1,
            text=text.strip(),
            metadata={"type": "text"},
        )]
        
        return ParsedDocument(pages=pages, metadata={"type": "text"})


class ParserFactory:
    """Factory for creating document parsers based on MIME type."""
    
    _parsers = {
        "application/pdf": PDFParser,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": DOCXParser,
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": PPTXParser,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": XLSXParser,
        "text/plain": TextParser,
    }
    
    @classmethod
    def get_parser(cls, mime_type: str) -> BaseParser:
        """Get a parser for the given MIME type.
        
        Args:
            mime_type: The MIME type of the document.
            
        Returns:
            An appropriate parser instance.
            
        Raises:
            ValueError: If no parser exists for the MIME type.
        """
        parser_class = cls._parsers.get(mime_type)
        if not parser_class:
            raise ValueError(f"No parser available for MIME type: {mime_type}")
        return parser_class()
    
    @classmethod
    def parse_document(cls, content: bytes, mime_type: str) -> ParsedDocument:
        """Parse a document with the appropriate parser.
        
        Args:
            content: The raw document content.
            mime_type: The MIME type of the document.
            
        Returns:
            ParsedDocument with extracted text and metadata.
        """
        parser = cls.get_parser(mime_type)
        return parser.parse(content)

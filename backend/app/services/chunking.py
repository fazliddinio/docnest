"""Text chunking service for document processing."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

import tiktoken

from app.core.config import settings


@dataclass
class PageInput:
    """Page text plus parser-provided structural metadata."""

    page_number: int
    text: str
    metadata: dict = field(default_factory=dict)


@dataclass
class Chunk:
    """Represents a text chunk for embedding."""

    text: str
    chunk_index: int
    page_number: int | None = None
    section_heading: str | None = None
    is_table_chunk: bool = False
    token_count: int = 0
    metadata: dict = field(default_factory=dict)


class ChunkingService:
    """Structural-first chunking with token-size fallback."""

    def __init__(
        self,
        target_size_tokens: int = settings.chunk_target_size_tokens,
        max_size_tokens: int = settings.chunk_max_size_tokens,
        overlap_tokens: int = settings.chunk_overlap_tokens,
        min_size_tokens: int = settings.chunk_min_size_tokens,
    ):
        self.target_size = target_size_tokens
        self.max_size = max_size_tokens
        self.overlap = overlap_tokens
        self.min_size = min_size_tokens
        self.encoding = tiktoken.get_encoding("cl100k_base")
        self.separators = ["\n\n", "\n", ". ", " "]

    def count_tokens(self, text: str) -> int:
        return len(self.encoding.encode(text))

    def _normalize_pages(
        self,
        pages: Sequence[tuple[int, str] | tuple[int, str, dict] | PageInput],
    ) -> list[PageInput]:
        normalized: list[PageInput] = []
        for item in pages:
            if isinstance(item, PageInput):
                normalized.append(item)
            elif len(item) == 2:
                normalized.append(PageInput(page_number=item[0], text=item[1]))
            else:
                normalized.append(PageInput(page_number=item[0], text=item[1], metadata=item[2]))
        return normalized

    def _split_by_headings(self, text: str, base_meta: dict) -> list[tuple[str, dict]]:
        parts = re.split(r"(?m)(?=^##\s+)", text)
        segments: list[tuple[str, dict]] = []
        for part in parts:
            part = part.strip()
            if not part:
                continue
            heading = self._extract_heading(part)
            meta = {**base_meta}
            if heading:
                meta["heading"] = heading
                path = list(base_meta.get("heading_path") or [])
                if not path or path[-1] != heading:
                    path = path + [heading]
                meta["heading_path"] = path
            segments.append((part, meta))
        return segments or [(text, base_meta)]

    def _structural_segments(self, page: PageInput) -> list[tuple[str, dict]]:
        meta = page.metadata or {}
        unit = meta.get("structural_unit")

        if unit in {"slide", "heading_section", "row_group", "table", "sheet"}:
            return [(page.text, meta)]

        if "## " in page.text:
            return self._split_by_headings(page.text, meta)

        return [(page.text, meta)]

    def _split_text(self, text: str, separator_index: int = 0) -> list[str]:
        token_count = self.count_tokens(text)
        if token_count <= self.max_size:
            return [text] if text.strip() else []

        if separator_index >= len(self.separators):
            chars_per_token = len(text) / token_count if token_count > 0 else 4
            chunk_size = int(self.target_size * chars_per_token)
            pieces = [text[i : i + chunk_size] for i in range(0, len(text), chunk_size)]
            return [piece for piece in pieces if piece.strip()]

        separator = self.separators[separator_index]
        parts = text.split(separator)

        chunks: list[str] = []
        current_chunk: list[str] = []
        current_tokens = 0

        for part in parts:
            part_text = part.strip()
            if not part_text:
                continue

            if current_chunk:
                part_text = separator + part_text

            part_tokens = self.count_tokens(part_text)

            if part_tokens > self.max_size:
                if current_chunk:
                    chunks.append("".join(current_chunk))
                    current_chunk = []
                    current_tokens = 0
                chunks.extend(self._split_text(part_text, separator_index + 1))
                continue

            if current_tokens + part_tokens > self.max_size:
                if current_chunk:
                    chunks.append("".join(current_chunk))
                current_chunk = [part_text.lstrip(separator)]
                current_tokens = self.count_tokens(current_chunk[0])
            else:
                current_chunk.append(part_text)
                current_tokens += part_tokens

        if current_chunk:
            chunks.append("".join(current_chunk))

        return chunks

    def _extract_heading(self, text: str) -> str | None:
        match = re.match(r"^#+\s+(.+?)(?:\n|$)", text)
        if match:
            return match.group(1).strip()

        lines = text.split("\n")
        if lines:
            first_line = lines[0].strip()
            if first_line.isupper() and len(first_line) < 100:
                return first_line

        return None

    def _is_table_chunk(self, text: str, segment_meta: dict | None = None) -> bool:
        if segment_meta and segment_meta.get("is_table"):
            return True
        if "[Table]" in text:
            return True

        lines = text.strip().split("\n")
        if len(lines) >= 2:
            pipe_lines = sum(1 for line in lines if " | " in line)
            if pipe_lines >= len(lines) * 0.5:
                return True

        return False

    def chunk_text(
        self,
        text: str,
        page_number: int | None = None,
        segment_metadata: dict | None = None,
        position: int = 0,
    ) -> list[Chunk]:
        if not text or not text.strip():
            return []

        segment_meta = segment_metadata or {}
        raw_chunks = self._split_text(text)
        if not raw_chunks:
            return []

        chunks: list[Chunk] = []
        previous_chunk_text = ""
        current_heading = segment_meta.get("heading") or self._extract_heading(text)

        for i, chunk_text in enumerate(raw_chunks):
            chunk_text = chunk_text.strip()
            if not chunk_text:
                continue

            heading = self._extract_heading(chunk_text)
            if heading:
                current_heading = heading

            if previous_chunk_text and self.overlap > 0:
                prev_tokens = self.encoding.encode(previous_chunk_text)
                overlap_tokens = (
                    prev_tokens[-self.overlap :] if len(prev_tokens) > self.overlap else prev_tokens
                )
                overlap_text = self.encoding.decode(overlap_tokens)
                chunk_text = overlap_text + "\n" + chunk_text

            token_count = self.count_tokens(chunk_text)
            if token_count < self.min_size and i < len(raw_chunks) - 1:
                continue

            chunk_meta = {
                **segment_meta,
                "position": position + len(chunks),
            }
            if current_heading:
                chunk_meta.setdefault(
                    "heading_path", segment_meta.get("heading_path") or [current_heading]
                )

            chunks.append(
                Chunk(
                    text=chunk_text,
                    chunk_index=len(chunks),
                    page_number=page_number,
                    section_heading=current_heading,
                    is_table_chunk=self._is_table_chunk(chunk_text, segment_meta),
                    token_count=token_count,
                    metadata=chunk_meta,
                )
            )
            previous_chunk_text = raw_chunks[i]

        return chunks

    def chunk_pages(
        self,
        pages: Sequence[tuple[int, str] | tuple[int, str, dict] | PageInput],
    ) -> list[Chunk]:
        all_chunks: list[Chunk] = []

        for page in self._normalize_pages(pages):
            position = 0
            for segment_text, segment_meta in self._structural_segments(page):
                page_chunks = self.chunk_text(
                    segment_text,
                    page_number=page.page_number,
                    segment_metadata=segment_meta,
                    position=position,
                )
                for chunk in page_chunks:
                    chunk.chunk_index = len(all_chunks)
                    chunk.metadata.setdefault("page_number", page.page_number)
                    all_chunks.append(chunk)
                position += len(page_chunks)

        return all_chunks


chunking_service = ChunkingService()

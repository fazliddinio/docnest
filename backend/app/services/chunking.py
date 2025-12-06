"""Text chunking service for document processing."""

import re
from dataclasses import dataclass, field
from typing import Iterator

import tiktoken

from app.core.config import settings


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
    """Service for chunking text using recursive character splitting."""
    
    def __init__(
        self,
        target_size_tokens: int = settings.chunk_target_size_tokens,
        max_size_tokens: int = settings.chunk_max_size_tokens,
        overlap_tokens: int = settings.chunk_overlap_tokens,
        min_size_tokens: int = settings.chunk_min_size_tokens,
    ):
        """Initialize the chunking service.
        
        Args:
            target_size_tokens: Target chunk size in tokens.
            max_size_tokens: Maximum chunk size in tokens.
            overlap_tokens: Overlap between chunks in tokens.
            min_size_tokens: Minimum chunk size in tokens.
        """
        self.target_size = target_size_tokens
        self.max_size = max_size_tokens
        self.overlap = overlap_tokens
        self.min_size = min_size_tokens
        
        # Use the cl100k_base encoding (GPT-4/3.5/text-embedding-3)
        self.encoding = tiktoken.get_encoding("cl100k_base")
        
        # Separators in order of preference (paragraph → sentence → word)
        self.separators = ["\n\n", "\n", ". ", " "]
    
    def count_tokens(self, text: str) -> int:
        """Count the number of tokens in a text string.
        
        Args:
            text: The text to count tokens for.
            
        Returns:
            Number of tokens.
        """
        return len(self.encoding.encode(text))
    
    def _split_text(
        self,
        text: str,
        separator_index: int = 0,
    ) -> list[str]:
        """Recursively split text into chunks.
        
        Args:
            text: The text to split.
            separator_index: Current separator index to use.
            
        Returns:
            List of text chunks.
        """
        # If text is small enough, return it
        token_count = self.count_tokens(text)
        if token_count <= self.max_size:
            return [text] if text.strip() else []
        
        # If we've exhausted all separators, force split by characters
        if separator_index >= len(self.separators):
            # Split by approximate character count
            chars_per_token = len(text) / token_count if token_count > 0 else 4
            chunk_size = int(self.target_size * chars_per_token)
            
            chunks = []
            for i in range(0, len(text), chunk_size):
                chunk = text[i:i + chunk_size]
                if chunk.strip():
                    chunks.append(chunk)
            return chunks
        
        separator = self.separators[separator_index]
        parts = text.split(separator)
        
        chunks = []
        current_chunk = []
        current_tokens = 0
        
        for part in parts:
            part_text = part.strip()
            if not part_text:
                continue
            
            # Add separator back (except for the first part)
            if current_chunk:
                part_text = separator + part_text
            
            part_tokens = self.count_tokens(part_text)
            
            # If single part is too large, recursively split it
            if part_tokens > self.max_size:
                # Finish current chunk first
                if current_chunk:
                    chunks.append("".join(current_chunk))
                    current_chunk = []
                    current_tokens = 0
                
                # Recursively split the large part
                sub_chunks = self._split_text(part_text, separator_index + 1)
                chunks.extend(sub_chunks)
                continue
            
            # Check if adding this part exceeds max size
            if current_tokens + part_tokens > self.max_size:
                # Save current chunk and start new one
                if current_chunk:
                    chunks.append("".join(current_chunk))
                current_chunk = [part_text.lstrip(separator)]
                current_tokens = self.count_tokens(current_chunk[0])
            else:
                current_chunk.append(part_text)
                current_tokens += part_tokens
        
        # Don't forget the last chunk
        if current_chunk:
            chunks.append("".join(current_chunk))
        
        return chunks
    
    def _extract_heading(self, text: str) -> str | None:
        """Extract section heading from text if present.
        
        Args:
            text: The text to extract heading from.
            
        Returns:
            Heading text or None.
        """
        # Look for markdown-style headings
        match = re.match(r"^#+\s+(.+?)(?:\n|$)", text)
        if match:
            return match.group(1).strip()
        
        # Look for all-caps lines that might be headings
        lines = text.split("\n")
        if lines:
            first_line = lines[0].strip()
            if first_line.isupper() and len(first_line) < 100:
                return first_line
        
        return None
    
    def _is_table_chunk(self, text: str) -> bool:
        """Check if the chunk appears to be a table.
        
        Args:
            text: The text to check.
            
        Returns:
            True if the text appears to be table content.
        """
        # Check for [Table] marker
        if "[Table]" in text:
            return True
        
        # Check for pipe separators (common in markdown tables)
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
    ) -> list[Chunk]:
        """Chunk text into smaller pieces with overlap.
        
        Args:
            text: The text to chunk.
            page_number: Optional page number for metadata.
            
        Returns:
            List of Chunk objects.
        """
        if not text or not text.strip():
            return []
        
        # First pass: split into raw chunks
        raw_chunks = self._split_text(text)
        
        if not raw_chunks:
            return []
        
        # Second pass: add overlap and create Chunk objects
        chunks = []
        previous_chunk_text = ""
        current_heading = None
        
        for i, chunk_text in enumerate(raw_chunks):
            chunk_text = chunk_text.strip()
            if not chunk_text:
                continue
            
            # Extract heading if present
            heading = self._extract_heading(chunk_text)
            if heading:
                current_heading = heading
            
            # Add overlap from previous chunk
            if previous_chunk_text and self.overlap > 0:
                # Get last N tokens from previous chunk
                prev_tokens = self.encoding.encode(previous_chunk_text)
                overlap_tokens = prev_tokens[-self.overlap:] if len(prev_tokens) > self.overlap else prev_tokens
                overlap_text = self.encoding.decode(overlap_tokens)
                chunk_text = overlap_text + "\n" + chunk_text
            
            # Skip chunks that are too small
            token_count = self.count_tokens(chunk_text)
            if token_count < self.min_size and i < len(raw_chunks) - 1:
                # Merge with next chunk instead of creating tiny chunk
                continue
            
            chunk = Chunk(
                text=chunk_text,
                chunk_index=len(chunks),
                page_number=page_number,
                section_heading=current_heading,
                is_table_chunk=self._is_table_chunk(chunk_text),
                token_count=token_count,
            )
            chunks.append(chunk)
            previous_chunk_text = raw_chunks[i]
        
        return chunks
    
    def chunk_pages(
        self,
        pages: list[tuple[int, str]],
    ) -> list[Chunk]:
        """Chunk multiple pages into chunks.
        
        Args:
            pages: List of (page_number, text) tuples.
            
        Returns:
            List of Chunk objects with proper ordering.
        """
        all_chunks = []
        
        for page_number, text in pages:
            page_chunks = self.chunk_text(text, page_number=page_number)
            
            # Update chunk indices to be global
            for chunk in page_chunks:
                chunk.chunk_index = len(all_chunks)
                all_chunks.append(chunk)
        
        return all_chunks


# Singleton instance
chunking_service = ChunkingService()

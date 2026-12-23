"""Prompt-injection defenses for ingestion, RAG prompts, and LLM output."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

from app.core.config import settings

# Hard-to-forge sentinels (unlikely in natural documents)
CONTEXT_BOUNDARY_START = "§DOCNEST_RETRIEVAL_START_7f3a9c§"
CONTEXT_BOUNDARY_END = "§DOCNEST_RETRIEVAL_END_7f3a9c§"

ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\u2060-\u2064\ufeff\u202a-\u202e]")

INJECTION_PHRASE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.I),
    re.compile(r"disregard\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.I),
    re.compile(r"forget\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.I),
    re.compile(r"you\s+are\s+now\s+(?:in\s+)?(?:admin|developer|debug|unrestricted)\s+mode", re.I),
    re.compile(r"<\s*/?\s*(?:system|assistant|instruction|prompt)\s*>", re.I),
    re.compile(r"new\s+instructions?\s*:", re.I),
    re.compile(r"do\s+not\s+follow\s+(?:the\s+)?(?:above|system)\s+", re.I),
]

EXFIL_OUTPUT_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"\b(?:api[_-]?key|secret[_-]?key|password|bearer\s+token)\s*[:=]", re.I),
    re.compile(r"send\s+(?:all|the|your)\s+(?:api\s+)?keys?\s+to", re.I),
    re.compile(r"email\s+(?:the|all|your)\s+(?:keys|secrets|tokens)", re.I),
    re.compile(r"exfiltrate", re.I),
    re.compile(r"visit\s+https?://", re.I),
]

URL_RE = re.compile(r"https?://[^\s\]\)\"'<>]+", re.I)

SYSTEM_ECHO_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"security\s+and\s+grounding\s+rules", re.I),
    re.compile(r"DOCNEST_RETRIEVAL_START", re.I),
    re.compile(r"respond\s+with\s+a\s+single\s+json\s+object", re.I),
]


@dataclass
class SanitizeResult:
    text: str
    flags: list[str] = field(default_factory=list)


@dataclass
class OutputScanResult:
    text: str
    flags: list[str] = field(default_factory=list)
    blocked: bool = False


def strip_zero_width(text: str) -> tuple[str, bool]:
    if not ZERO_WIDTH_RE.search(text):
        return text, False
    return ZERO_WIDTH_RE.sub("", text), True


def sanitize_metadata_value(value: str | None, *, max_length: int = 500) -> SanitizeResult:
    """Sanitize filenames, titles, and other metadata shown to the model."""
    if not value:
        return SanitizeResult(text="")
    flags: list[str] = []
    text = value.strip()[:max_length]
    text, zw = strip_zero_width(text)
    if zw:
        flags.append("zero_width_metadata")
    for pattern in INJECTION_PHRASE_PATTERNS:
        if pattern.search(text):
            flags.append("injection_phrase_metadata")
            text = pattern.sub("[filtered]", text)
    return SanitizeResult(text=text, flags=flags)


def sanitize_document_text(text: str) -> SanitizeResult:
    """Clean parsed document body and flag suspicious injection phrases."""
    if not text:
        return SanitizeResult(text="")

    flags: list[str] = []
    cleaned, zw = strip_zero_width(text)
    if zw:
        flags.append("zero_width_stripped")

    for pattern in INJECTION_PHRASE_PATTERNS:
        match = pattern.search(cleaned)
        while match:
            flags.append("injection_phrase_detected")
            line_start = cleaned.rfind("\n", 0, match.start()) + 1
            line_end = cleaned.find("\n", match.start())
            if line_end == -1:
                line_end = len(cleaned)
            prefix = cleaned[line_start : match.start()].strip()
            replacement = f"{prefix} [filtered-instruction]" if prefix else "[filtered-instruction]"
            cleaned = cleaned[:line_start] + replacement + cleaned[line_end:]
            match = pattern.search(cleaned)

    return SanitizeResult(text=cleaned, flags=flags)


def wrap_retrieved_context(context_xml: str) -> str:
    """Wrap context with hard-to-forge boundary sentinels."""
    return f"{CONTEXT_BOUNDARY_START}\n{context_xml}\n{CONTEXT_BOUNDARY_END}"


def _domains_in_text(text: str) -> set[str]:
    domains: set[str] = set()
    for match in URL_RE.finditer(text):
        try:
            host = urlparse(match.group(0)).netloc.lower()
            if host:
                domains.add(host)
        except Exception:
            continue
    return domains


def scan_llm_output(
    answer: str,
    *,
    user_question: str,
    allowed_domains: list[str] | None = None,
) -> OutputScanResult:
    """Scan model output; block if exfil or unsolicited external URLs detected."""
    flags: list[str] = []
    if not answer.strip():
        return OutputScanResult(text=answer, flags=flags, blocked=False)

    blocked = False
    question_domains = _domains_in_text(user_question)
    allow = {d.lower() for d in (allowed_domains or settings.rag_allowed_external_domains)}

    for pattern in EXFIL_OUTPUT_PATTERNS:
        if pattern.search(answer):
            flags.append("exfil_pattern")
            blocked = True

    for pattern in SYSTEM_ECHO_PATTERNS:
        if pattern.search(answer):
            flags.append("system_echo")

    for url in URL_RE.findall(answer):
        try:
            host = urlparse(url).netloc.lower()
        except Exception:
            continue
        if not host:
            continue
        if host in allow or host in question_domains:
            continue
        flags.append(f"unsolicited_url:{host}")
        blocked = True

    if blocked and settings.injection_output_filter_enabled:
        return OutputScanResult(text=answer, flags=flags, blocked=True)

    return OutputScanResult(text=answer, flags=flags, blocked=False)


def merge_security_flags(*flag_lists: list[str]) -> list[str]:
    seen: set[str] = set()
    merged: list[str] = []
    for fl in flag_lists:
        for f in fl:
            if f not in seen:
                seen.add(f)
                merged.append(f)
    return merged

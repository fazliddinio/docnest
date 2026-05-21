"""Shared slug-generation helpers."""

import re


def slugify(name: str) -> str:
    """Convert a free-form name into a URL-friendly slug.

    - Lowercases.
    - Strips non-word characters except hyphens and spaces.
    - Collapses runs of whitespace/underscores into a single hyphen.
    - Collapses runs of hyphens into a single hyphen.
    - Truncates to 100 characters.

    Examples:
        slugify("Acme Corp")              == "acme-corp"
        slugify("  Hello___World!  ")     == "hello-world"
        slugify("Multi   spaces -- bad")  == "multi-spaces-bad"
    """
    slug = name.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[\s_]+", "-", slug)
    slug = re.sub(r"-+", "-", slug)
    return slug[:100]

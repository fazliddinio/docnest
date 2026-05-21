"""Unit tests for the shared slugify helper.

Locks down the behavior the two former in-file copies in
api/v1/auth.py and api/v1/organizations.py used to provide.
"""

from app.core.slugs import slugify


def test_slugify_basic_lowercase():
    assert slugify("Acme Corp") == "acme-corp"


def test_slugify_strips_special_characters():
    assert slugify("Hello, World!") == "hello-world"


def test_slugify_collapses_whitespace_and_underscores():
    assert slugify("  Hello___World!  ") == "hello-world"


def test_slugify_collapses_consecutive_hyphens():
    assert slugify("multi---hyphen") == "multi-hyphen"


def test_slugify_truncates_to_100_chars():
    long_name = "a" * 250
    result = slugify(long_name)
    assert len(result) == 100
    assert result == "a" * 100


def test_slugify_handles_unicode_word_chars():
    # Python's \w matches Unicode word characters; we don't try to
    # transliterate but we do keep them.
    assert slugify("Café Naïve") == "café-naïve"


def test_slugify_empty_input():
    assert slugify("") == ""
    assert slugify("   ") == ""


def test_slugify_alias_in_auth_and_organizations():
    """Both modules expose `generate_slug` as a backward-compat alias."""
    from app.api.v1 import auth, organizations

    assert auth.generate_slug is slugify
    assert organizations.generate_slug is slugify

"""Bilingual text helpers. User-facing text is stored as {"en": ..., "km": ...}."""

from fastapi import Header, Query

SUPPORTED = ("en", "km")


def pick(value: dict | None, lang: str) -> str | None:
    """Return the text in `lang`, falling back to English, then to any language present."""
    if not value:
        return None
    return value.get(lang) or value.get("en") or next(iter(value.values()), None)


def get_lang(
    lang: str | None = Query(default=None, description="en or km; overrides Accept-Language"),
    accept_language: str | None = Header(default=None),
) -> str:
    if lang in SUPPORTED:
        return lang
    if accept_language:
        for part in accept_language.split(","):
            code = part.split(";")[0].strip().lower()[:2]
            if code in SUPPORTED:
                return code
    return "en"

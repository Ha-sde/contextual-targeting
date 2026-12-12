"""The assignment's matching rule, implemented exactly.

An entry matches a URL when the entry is the whole URL, or the start of the URL
ending at a '/'.  So candidate entries for URL 'a.com/b/c' are exactly:
'a.com', 'a.com/b', 'a.com/b/c'.
"""
from __future__ import annotations
from typing import Iterable, Iterator


def prefixes(url: str) -> Iterator[str]:
    """Yield every '/'-boundary prefix of `url`, shortest first, ending with the URL itself."""
    for i, ch in enumerate(url):
        if ch == "/" and i > 0:
            yield url[:i]
    yield url


def normalize_entry(e: str) -> str:
    return e.strip().lower().rstrip("/")


class TargetMatcher:
    def __init__(self, targets: Iterable[str]):
        self.targets = {normalize_entry(t) for t in targets}

    def all_matches(self, url: str) -> list[str]:
        return [p for p in prefixes(url) if p in self.targets]

    def longest(self, url: str) -> str | None:
        m = self.all_matches(url)
        return m[-1] if m else None  # prefixes are ordered short -> long


def entry_level(entry: str) -> str:
    """site = bare domain; otherwise section (page-vs-section is decided from the log in aggregate.py)."""
    return "site" if "/" not in entry else "section"

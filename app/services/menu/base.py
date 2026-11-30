"""Shared interface + JSON helpers reused by the Glovo and Uber Eats
menu extractors."""
from __future__ import annotations

import json
import re
from abc import ABC, abstractmethod

from app.models import MenuItem


class MenuItemExtractor(ABC):
    """One implementation per delivery platform. Each extractor only
    recognises its own saved-page markup and returns an empty list
    otherwise, so a facade can try them in turn to auto-detect the
    platform (see MenuExtractionService)."""

    @abstractmethod
    def extract(self, html: str, html_path: str) -> list[MenuItem]:
        ...


def require_bs4():
    try:
        from bs4 import BeautifulSoup
        return BeautifulSoup
    except ImportError:
        raise RuntimeError(
            "BeautifulSoup4 is required for HTML parsing.\n"
            "Install it with:  pip install beautifulsoup4"
        )


def extract_balanced(text: str, start: int, open_ch: str, close_ch: str):
    """Return the substring of *text* starting at *start* (an opening
    bracket/brace) through its matching closing bracket/brace."""
    depth = 0
    for i in range(start, len(text)):
        c = text[i]
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None

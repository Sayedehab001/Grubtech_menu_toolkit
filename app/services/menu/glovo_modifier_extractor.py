"""
NEW — scrapes the *detailed* modifier breakdown (group name, each
modifier's name, and its price) out of a saved Glovo product-modal HTML
page.

Why this exists as a separate scraper from GlovoItemExtractor: Glovo's
embedded page JSON (used by GlovoItemExtractor) only carries modifier
*group names* — the individual modifiers and their prices are fetched
by the site lazily, only once a shopper opens a product's modal. So the
only place that data appears in a saved page is the rendered DOM of that
modal, which is why this scraper works off CSS classes instead of JSON.

DOM shape assumed (given to us as the site's convention):
    <h3 class="pintxo-typography-title3">¿Quieres un entrante?</h3>   <- modifier GROUP name
    ...
    <span class="pintxo-typography-body1">Entrante: Alga Wakame</span>  <- modifier name
    <div>3,50</div>                                                    <- modifier price, in a
                                                                           <div> under the name

Rather than hard-coding an exact parent/child relationship (which is
fragile if Glovo nests things differently per item), this walks the
document in source order and tracks "current group" / "current pending
modifier" as it goes — so it copes with any reasonable nesting as long
as the three pieces appear in that reading order, which is how the
class names were described. If Glovo's real markup turns out to nest
differently, only `_TITLE_CLASS_RE` / `_MODIFIER_CLASS_RE` /
`_looks_like_price` below need adjusting.
"""
from __future__ import annotations

import re

from app.models import ItemModifiers, ModifierGroup, ModifierOption
from app.services.menu.base import require_bs4

_TITLE_CLASS_RE = re.compile(r"pintxo-typography-title3")
_MODIFIER_CLASS_RE = re.compile(r"pintxo-typography-body1")
# An item-name heading one level up the typographic scale (title1/title2),
# used only as a best-effort guess of which product a modal belongs to.
_ITEM_TITLE_CLASS_RE = re.compile(r"pintxo-typography-title[12]")

# "3,50" / "3.50" / "3,50 €" / "+3,50" — Glovo prices, comma or dot decimal,
# optional leading '+' and/or trailing currency symbol.
_PRICE_RE = re.compile(r"^[+]?\s*\d+[.,]\d{2}\s*(?:€|EGP|\$)?$")


def _looks_like_price(text: str) -> bool:
    return bool(_PRICE_RE.match(text.strip()))


def _to_float(price_text: str):
    """'3,50' / '+3,50 €' -> 3.5 (float) when parseable, else the raw text."""
    cleaned = re.sub(r"[^\d.,]", "", price_text)
    cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return price_text.strip()


class GlovoModifierExtractor:
    """Extracts detailed modifier groups from one saved product-modal
    HTML page. One call = one item's modal (Glovo shows one product's
    modifiers per modal), so the result is a single ItemModifiers."""

    def extract_from_file(self, path: str) -> ItemModifiers:
        with open(path, encoding="utf-8", errors="ignore") as f:
            html = f.read()
        return self.extract(html)

    def extract(self, html: str) -> ItemModifiers:
        BeautifulSoup = require_bs4()
        soup = BeautifulSoup(html, "html.parser")

        item_name = self._guess_item_name(soup)
        item_price = self._guess_item_price(soup)

        groups: list[ModifierGroup] = []
        current_group: ModifierGroup | None = None
        pending_option: ModifierOption | None = None

        for node in soup.descendants:
            cls = self._class_str(node)
            if cls is None:
                continue

            if _TITLE_CLASS_RE.search(cls):
                text = node.get_text(strip=True)
                if text:
                    current_group = ModifierGroup(name=text)
                    groups.append(current_group)
                    pending_option = None
                continue

            if _MODIFIER_CLASS_RE.search(cls):
                text = node.get_text(strip=True)
                if text:
                    if current_group is None:
                        # A modifier appeared before any recognised group
                        # heading — file it under an "Ungrouped" bucket
                        # rather than dropping it silently.
                        current_group = ModifierGroup(name="Ungrouped")
                        groups.append(current_group)
                    pending_option = ModifierOption(name=text)
                    current_group.options.append(pending_option)
                continue

            # A <div> encountered after a modifier name and before its
            # price has been captured — "the div tag under modifier name".
            if pending_option is not None and pending_option.price == "" and node.name == "div":
                text = node.get_text(strip=True)
                if text and _looks_like_price(text):
                    pending_option.price = _to_float(text)
                    pending_option = None   # this option is now complete

        return ItemModifiers(item_name=item_name, item_price=item_price, groups=groups)

    # ── best-effort context (which item this modal belongs to) ─────────

    @staticmethod
    def _guess_item_name(soup) -> str:
        for node in soup.find_all(class_=_ITEM_TITLE_CLASS_RE):
            text = node.get_text(strip=True)
            if text:
                return text
        # Fall back to the page <title>, then the first <h1>.
        if soup.title and soup.title.get_text(strip=True):
            return soup.title.get_text(strip=True)
        h1 = soup.find("h1")
        return h1.get_text(strip=True) if h1 else ""

    @staticmethod
    def _guess_item_price(soup) -> object:
        # Best-effort only — look for the first standalone price-looking
        # text that appears before any modifier-group heading.
        for node in soup.descendants:
            cls = GlovoModifierExtractor._class_str(node)
            if cls and _TITLE_CLASS_RE.search(cls):
                break
            if getattr(node, "name", None) == "div":
                text = node.get_text(strip=True)
                if text and _looks_like_price(text):
                    return _to_float(text)
        return ""

    @staticmethod
    def _class_str(node) -> str | None:
        get = getattr(node, "get", None)
        if get is None:
            return None
        classes = node.get("class")
        if not classes:
            return None
        return " ".join(classes) if isinstance(classes, list) else str(classes)

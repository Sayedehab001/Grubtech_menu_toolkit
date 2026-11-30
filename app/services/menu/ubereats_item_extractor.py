"""Extracts menu items from a saved Uber Eats store page — ported
unchanged from the original script."""
from __future__ import annotations

import json
import re
from urllib.parse import unquote

from app.models import MenuItem
from app.services.menu.base import MenuItemExtractor, extract_balanced, require_bs4


def _decode_state_blob(raw: str) -> str:
    """
    Uber Eats saved pages embed their store data as a JSON string inside
    <script id="__REACT_QUERY_STATE__">. The saved copy is double-escaped:
    literal backslashes were themselves escaped, and the text also carries
    stray "%5C" sequences (a URL-encoded backslash) used as an ad-hoc
    escape for quotes inside nested HTML/JSON snippets (e.g. an item's
    description). Turning every "%5C" into a real backslash *before*
    resolving the \\uXXXX escapes restores those as proper JSON escapes,
    which is what makes the result valid, parseable JSON.
    """
    fixed = raw.replace("%5C", "\\")
    return re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), fixed)


class UberEatsItemExtractor(MenuItemExtractor):
    def extract(self, html: str, html_path: str) -> list[MenuItem]:
        items = self._from_json(html)
        if items:
            return items
        return self._from_cards(html)

    def _from_json(self, html: str) -> list[MenuItem]:
        """
        Pull the full menu out of the embedded __REACT_QUERY_STATE__
        payload. Real modifier-group *names* aren't part of this payload
        (only a hasCustomizations flag, since customizations are fetched
        separately when an item is opened), so 'modifier_groups' carries
        a single "Has customizations: Yes/No" marker per item instead of
        real group names — consistent with what's actually available.
        """
        BeautifulSoup = require_bs4()
        soup = BeautifulSoup(html, "html.parser")
        tag = soup.find("script", id="__REACT_QUERY_STATE__")
        if not tag or not tag.string:
            return []

        try:
            decoded = _decode_state_blob(tag.string.strip())
        except Exception:
            return []

        items: list[MenuItem] = []
        seen_ids: set[str] = set()
        for m in re.finditer(r'"standardItemsPayload":\{"title":\{"text":"(.*?)"', decoded):
            category = unquote(m.group(1))
            arr_key = decoded.find('"catalogItems":[', m.end())
            if arr_key == -1 or arr_key - m.end() > 500:
                continue
            arr_start = arr_key + len('"catalogItems":')
            arr_text = extract_balanced(decoded, arr_start, "[", "]")
            if not arr_text:
                continue
            try:
                catalog_items = json.loads(arr_text)
            except json.JSONDecodeError:
                continue

            for it in catalog_items:
                uid = it.get("uuid")
                if not uid or uid in seen_ids:
                    continue
                seen_ids.add(uid)
                name = unquote(it.get("title") or "").strip()
                if not name:
                    continue
                desc = unquote(it.get("itemDescription") or "")
                desc = re.sub(r"<[^>]+>", " ", desc)
                desc = re.sub(r"\s+", " ", desc).strip()
                price = it.get("price")
                price = price / 100 if isinstance(price, (int, float)) else ""
                has_custom = bool(it.get("hasCustomizations"))
                items.append(MenuItem(
                    name=name, description=desc, price=price, category=category,
                    modifier_groups=[f"Has customizations: {'Yes' if has_custom else 'No'}"],
                ))
        return items

    def _from_cards(self, html: str) -> list[MenuItem]:
        BeautifulSoup = require_bs4()
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.find_all(attrs={"data-testid": re.compile(r"^store-item-")})

        merged: dict[str, MenuItem] = {}
        order: list[str] = []
        for card in cards:
            img = card.find("img")
            if not img:
                continue
            name = img.get("alt", "").strip()
            if not name:
                continue

            price = ""
            labels = card.find_all(attrs={"data-testid": "item-thumbnail-label"})
            for label in labels[1:2]:
                text = label.get_text(strip=True)
                m = re.search(r"[\d.,]+", text)
                if m:
                    price = m.group(0).replace(".", "").replace(",", ".")

            if name not in merged:
                merged[name] = MenuItem(name=name)
                order.append(name)
            entry = merged[name]
            if price and not entry.price:
                entry.price = price

        return [merged[n] for n in order]

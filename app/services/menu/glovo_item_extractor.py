"""
Extracts menu items (name/description/price/category/modifier-group-names)
from a saved Glovo store page. This is the *old*, already-working
behaviour, ported unchanged from the original script so the existing
'MenuItems' sheet export keeps producing identical results.

For the new, detailed per-modifier export (with individual modifier
names and prices), see glovo_modifier_extractor.py — that data isn't
present in this page's embedded JSON, only in the rendered product-modal
DOM, which is why it needs a separate, DOM-based scraper.
"""
from __future__ import annotations

import json
import re

from app.models import MenuItem
from app.services.menu.base import MenuItemExtractor, extract_balanced, require_bs4


def decode_next_flight_chunks(html: str) -> list[str]:
    """
    Glovo's storefront is a Next.js app that streams its page data as
    'React Server Component' chunks: self.__next_f.push([1, "..."]) where
    the string is itself a JSON-escaped blob. Decode every such chunk.
    """
    chunks = []
    for m in re.finditer(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)', html, re.S):
        try:
            chunks.append(json.loads('"' + m.group(1) + '"'))
        except (json.JSONDecodeError, ValueError):
            continue
    return chunks


class GlovoItemExtractor(MenuItemExtractor):
    def extract(self, html: str, html_path: str) -> list[MenuItem]:
        items = self._from_json(html)
        if items:
            return items
        return self._from_cards(html)

    # ── Preferred: embedded Next.js JSON payload ────────────────────────

    def _from_json(self, html: str) -> list[MenuItem]:
        """
        Pull the full menu (name, description, price, category) out of the
        embedded Next.js JSON payload on a saved Glovo store page. Each
        category section looks like:
            {"type": "LIST", "data": {"title": "Nudes Rolls", "elements": [
                {"type": "PRODUCT_ROW", "data": {"name": ..., "description": ...,
                 "price": ..., "priceInfo": {"amount": ...}, ...}}, ...]}}
        Far more reliable than scraping rendered cards, which only reflect
        whichever section happened to be scrolled into view when the page
        was saved and don't retain the category grouping.
        """
        items: list[MenuItem] = []
        seen_ids = set()
        for chunk in decode_next_flight_chunks(html):
            for m in re.finditer(r'"body":\[', chunk):
                body_str = extract_balanced(chunk, m.end() - 1, "[", "]")
                if not body_str:
                    continue
                try:
                    body = json.loads(body_str)
                except json.JSONDecodeError:
                    continue
                for section in body:
                    if section.get("type") != "LIST":
                        continue
                    category = (section.get("data", {}).get("title") or "").strip()
                    for el in section.get("data", {}).get("elements", []):
                        if el.get("type") != "PRODUCT_ROW":
                            continue
                        p = el.get("data", {})
                        name = (p.get("name") or "").strip()
                        if not name:
                            continue
                        uid = p.get("storeProductId") or p.get("externalId") or p.get("id") or name
                        if uid in seen_ids:
                            continue
                        seen_ids.add(uid)
                        price = p.get("priceInfo", {}).get("amount", p.get("price"))
                        groups = [
                            (g.get("name") or "").strip()
                            for g in p.get("attributeGroups", [])
                            if g.get("name")
                        ]
                        items.append(MenuItem(
                            name=name, description=(p.get("description") or "").strip(),
                            price=price, category=category, modifier_groups=groups,
                        ))
        return items

    # ── Fallback: scrape the rendered product cards ─────────────────────

    def _from_cards(self, html: str) -> list[MenuItem]:
        BeautifulSoup = require_bs4()
        soup = BeautifulSoup(html, "html.parser")
        cards = soup.find_all("div", class_=re.compile(r"ListItem_pintxo-list-item__"))

        def in_sidebar_nav(card) -> bool:
            for ancestor in card.parents:
                cls = ancestor.get("class") or []
                if any(c.startswith("StoreMenuItem_storeMenuItem") for c in cls):
                    return True
            return False

        merged: dict[str, MenuItem] = {}
        order: list[str] = []
        current_category = ""
        for card in cards:
            img = card.find("img")
            if img is None:
                h3 = card.find("h3")
                if h3 and not in_sidebar_nav(card):
                    current_category = h3.get_text(strip=True)
                continue

            name = img.get("alt", "").strip()
            if not name:
                continue

            price = ""
            price_el = card.find("div", class_=re.compile(r"ItemRow_priceContainer__"))
            if price_el:
                m = re.search(r"[\d.,]+", price_el.get_text(strip=True))
                if m:
                    price = m.group(0).replace(".", "").replace(",", ".")

            desc_el = card.find("p", class_=re.compile(r"ItemRow_description__"))
            description = desc_el.get_text(strip=True) if desc_el else ""

            if name not in merged:
                merged[name] = MenuItem(name=name)
                order.append(name)
            entry = merged[name]
            if description and not entry.description:
                entry.description = description
            if price and not entry.price:
                entry.price = price
            if current_category and not entry.category:
                entry.category = current_category

        return [merged[n] for n in order]

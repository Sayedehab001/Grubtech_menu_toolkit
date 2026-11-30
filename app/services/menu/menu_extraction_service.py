"""
Platform-agnostic entry point used by the GUI. No source-type selector is
needed: each platform's extractor only recognises its own page markup and
returns an empty list otherwise, so trying Glovo first and falling back
to Uber Eats auto-detects the platform from the file itself.
"""
from __future__ import annotations

from app.models import ItemModifiers, MenuItem
from app.services.menu.glovo_item_extractor import GlovoItemExtractor
from app.services.menu.glovo_modifier_extractor import GlovoModifierExtractor
from app.services.menu.ubereats_item_extractor import UberEatsItemExtractor


class MenuExtractionService:
    def __init__(self):
        self._glovo = GlovoItemExtractor()
        self._ubereats = UberEatsItemExtractor()
        self._glovo_modifiers = GlovoModifierExtractor()

    def extract_items(self, html_path: str) -> list[MenuItem]:
        """Old format's data source — name/description/price/category/
        modifier-group-*names* — unchanged from the original behaviour."""
        with open(html_path, encoding="utf-8", errors="ignore") as f:
            html = f.read()
        items = self._glovo.extract(html, html_path)
        if items:
            return items
        return self._ubereats.extract(html, html_path)

    def extract_detailed_modifiers(self, html_path: str) -> ItemModifiers:
        """New format's data source — one saved Glovo product-modal page
        -> that item's modifier groups, each with its individual
        modifiers and their prices."""
        return self._glovo_modifiers.extract_from_file(html_path)

"""Reads the app's native {'nameEn':..., 'mediaFiles':[...]}-shaped JSON
product catalogs."""
from __future__ import annotations

import json

from app.models import Product
from app.services.naming_service import NamingService


class JsonCatalogService:
    def load_products(self, path: str) -> list[Product]:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        raw = data.get("products", data) if isinstance(data, dict) else data
        if not isinstance(raw, list):
            raise ValueError("Expected a list under 'products' key or a root list.")
        return [Product.from_dict(p) for p in raw]

    def load_sanitized_file_names(self, path: str) -> list[str]:
        """Function 2 (ported) — get_names_from_json(json_path):
        every nameEn turned into its would-be sanitized file name, sorted."""
        names = []
        for p in self.load_products(path):
            if not p.name_en.strip():
                continue
            ext = NamingService.get_extension(p.primary_url) if p.primary_url else ".jpg"
            names.append(NamingService.sanitize_filename(p.name_en) + ext)
        return sorted(names)

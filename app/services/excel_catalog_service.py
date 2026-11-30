"""
Reads a product catalog .xlsx (name + image-URL columns) into Product
objects — the source used by the Download tab's "Excel File" mode. Not
to be confused with app.services.export.*, which *writes* menu/modifier
sheets.
"""
from __future__ import annotations

import re

from app.models import Product
from app.services.google_drive_service import GoogleDriveService

_IMG_RE = re.compile(r"^https?://\S+\.(jpg|jpeg|png|webp|gif|bmp|tiff)(\?\S*)?$", re.I)


class ExcelCatalogService:
    def load_products(
        self,
        path: str,
        name_column: str = "اسم الصنف",
        sheet_name: str | None = None,
    ) -> list[Product]:
        """
        - The item name is taken from the column whose header matches
          *name_column*. If a duplicate name occurs (this column often
          holds a category rather than a unique product name), a ' (2)',
          ' (3)' ... suffix is appended so downloaded files never
          overwrite one another.
        - The image URL column is NOT located by header text (this
          catalog's export doesn't reliably line up headers with what's
          underneath them). Instead every column is scanned and whichever
          one actually contains image URLs (direct links or Google Drive
          share links) is used.
        """
        import openpyxl

        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb[sheet_name] if sheet_name else wb.worksheets[0]
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            return []

        header = [str(h).strip() if h is not None else "" for h in rows[0]]
        data_rows = rows[1:]

        name_idx = self._find_name_column(header, name_column)

        col_count = len(header)
        img_idx, best_hits = None, 0
        for c in range(col_count):
            hits = sum(
                1 for r in data_rows
                if c < len(r) and isinstance(r[c], str)
                and (_IMG_RE.match(r[c].strip()) or GoogleDriveService.is_google_drive_url(r[c].strip()))
            )
            if hits > best_hits:
                best_hits, img_idx = hits, c
        if img_idx is None:
            raise ValueError("Could not find a column containing image URLs.")

        products: list[Product] = []
        seen_counts: dict[str, int] = {}
        for r in data_rows:
            if name_idx >= len(r) or img_idx >= len(r):
                continue
            name, url = r[name_idx], r[img_idx]
            if not name or not url:
                continue
            name = str(name).strip()
            url = str(url).strip()
            if not (_IMG_RE.match(url) or GoogleDriveService.is_google_drive_url(url)):
                continue

            seen_counts[name] = seen_counts.get(name, 0) + 1
            n = seen_counts[name]
            display_name = name if n == 1 else f"{name} ({n})"
            products.append(Product(name_en=display_name, media_files=[url]))

        return products

    @staticmethod
    def _find_name_column(header: list[str], name_column: str) -> int:
        for i, h in enumerate(header):
            if h == name_column:
                return i
        for i, h in enumerate(header):
            if name_column in h:
                return i
        raise ValueError(f"Column '{name_column}' not found. Available headers: {header}")

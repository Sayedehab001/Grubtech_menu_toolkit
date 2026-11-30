"""
The OLD export format — untouched behaviour, just moved into a class.

Writes into the workbook's existing 'MenuItems' sheet, resolving column
positions from the header row by name (so the template's own column
order/formatting is preserved), appending a "Modifier Groups" column if
the template doesn't already have one. This is exactly what
fill_menu_items_template() did in the original script; nothing about
this sheet's layout changes when the new modifier sheet is added
alongside it.
"""
from __future__ import annotations

import copy

from app.models import MenuItem


class LegacyMenuSheetWriter:
    SHEET_NAME = "MenuItems"

    def write(self, wb, items: list[MenuItem]) -> int:
        """Write *items* into wb['MenuItems'] starting at the first empty
        row. Returns the number of rows written. Raises ValueError if the
        sheet or its expected columns are missing."""
        if self.SHEET_NAME not in wb.sheetnames:
            raise ValueError(f"Template has no '{self.SHEET_NAME}' sheet.")
        ws = wb[self.SHEET_NAME]

        headers = {}
        for cell in ws[1]:
            if cell.value:
                headers[str(cell.value).strip()] = cell.column

        modifier_col = headers.get("Modifier Groups")
        if modifier_col is None:
            modifier_col = ws.max_column + 1
            new_header_cell = ws.cell(row=1, column=modifier_col, value="Modifier Groups")
            ref_cell = ws.cell(row=1, column=1)
            if ref_cell.has_style:
                new_header_cell.font = copy.copy(ref_cell.font)
                new_header_cell.fill = copy.copy(ref_cell.fill)
                new_header_cell.border = copy.copy(ref_cell.border)
                new_header_cell.alignment = copy.copy(ref_cell.alignment)
            ws.column_dimensions[new_header_cell.column_letter].width = 40

        col_map = {
            "name": headers.get("Menu Item Name"),
            "description": headers.get("Description"),
            "price": headers.get("Price"),
            "category": headers.get("Tags"),
            "modifier_groups": modifier_col,
        }
        missing = [k for k, v in col_map.items() if v is None]
        if missing:
            raise ValueError(f"Template is missing expected column(s) for: {', '.join(missing)}")

        row = 2
        while ws.cell(row=row, column=col_map["name"]).value not in (None, ""):
            row += 1

        written = 0
        for item in items:
            ws.cell(row=row, column=col_map["name"], value=item.name)
            ws.cell(row=row, column=col_map["description"], value=item.description)
            price = item.price
            if price not in (None, ""):
                try:
                    ws.cell(row=row, column=col_map["price"], value=float(price))
                except (TypeError, ValueError):
                    ws.cell(row=row, column=col_map["price"], value=price)
            ws.cell(row=row, column=col_map["category"], value=item.category)
            ws.cell(row=row, column=col_map["modifier_groups"], value=", ".join(item.modifier_groups))
            row += 1
            written += 1

        return written

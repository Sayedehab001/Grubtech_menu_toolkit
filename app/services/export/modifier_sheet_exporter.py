"""
The NEW export format: a detailed Category / Item / Modifier Group /
Modifier / Modifier Price sheet, written to its own new tab.

Column layout matches the 'Restaurant'-style sheet the user supplied as
the target format (Category Name, Menu Item Name, ..., Modifier Group
Name, Modifier Name, Modifier Price, Sub-Modifier Group Name, ...) so a
filled sheet can be dropped straight into whatever downstream system
expects that layout. The ID / External ID / Sub-Modifier columns aren't
populated — Glovo's storefront doesn't expose internal POS IDs or
sub-modifiers, so those are left blank rather than guessed at; add a
service in app/services/menu/ to source them if a future platform does
carry that data.

This never touches any existing sheet (including a 'MenuItems' sheet or
a 'Restaurant' sheet already in the template) — it only ever adds or
replaces its own tab, identified by SHEET_NAME. One row is written per
modifier option; an item with no modifiers still gets one row so it
isn't silently dropped from the sheet.
"""
from __future__ import annotations

from app.models import ItemModifiers, MenuItem

HEADER = [
    "Category Name",
    "Category ID",
    "Menu Item Name",
    "Menu Item ID",
    "Menu Item External ID",
    "Menu Item Description",
    "Menu Item Price",
    "Modifier Group Name",
    "Modifier Group ID",
    "Modifier Name",
    "Modifier ID",
    "Modifier External ID",
    "Modifier Price",
    "Sub-Modifier Group Name",
    "Sub-Modifier Group ID",
    "Sub-Modifier Name",
    "Sub-Modifier ID",
    "Sub-Modifier External ID",
    "Sub-Modifier Price",
]

# Index of each column we actually populate, by name -> HEADER position.
_COL = {name: i for i, name in enumerate(HEADER)}


def _row(category="", item_name="", item_desc="", item_price="",
         group_name="", mod_name="", mod_price="") -> list:
    row = [""] * len(HEADER)
    row[_COL["Category Name"]] = category
    row[_COL["Menu Item Name"]] = item_name
    row[_COL["Menu Item Description"]] = item_desc
    row[_COL["Menu Item Price"]] = item_price
    row[_COL["Modifier Group Name"]] = group_name
    row[_COL["Modifier Name"]] = mod_name
    row[_COL["Modifier Price"]] = mod_price
    return row


class ModifierSheetWriter:
    SHEET_NAME = "Modifiers (Detailed)"

    def write(
        self,
        wb,
        items: list[MenuItem],
        item_modifiers: list[ItemModifiers],
    ) -> int:
        """Create/replace the SHEET_NAME tab with one row per modifier
        option, joining *item_modifiers* onto *items* by (case-insensitive)
        item name. Any ItemModifiers whose name doesn't match a loaded
        item is still written, with a blank category/description. Returns
        the number of data rows written."""
        if self.SHEET_NAME in wb.sheetnames:
            del wb[self.SHEET_NAME]
        ws = wb.create_sheet(self.SHEET_NAME)

        ws.append(HEADER)
        for cell in ws[1]:
            cell.font = cell.font.copy(bold=True)
        widths = {
            "Category Name": 20, "Menu Item Name": 28, "Menu Item Description": 34,
            "Menu Item Price": 14, "Modifier Group Name": 28, "Modifier Name": 28,
            "Modifier Price": 14,
        }
        for i, name in enumerate(HEADER):
            col_letter = ws.cell(row=1, column=i + 1).column_letter
            ws.column_dimensions[col_letter].width = widths.get(name, 16)

        by_name = {i.name.strip().lower(): i for i in items if i.name}
        matched_names: set[str] = set()
        written = 0

        for im in item_modifiers:
            key = im.item_name.strip().lower()
            item = by_name.get(key)
            if item is not None:
                matched_names.add(key)
            category = item.category if item else ""
            item_desc = item.description if item else ""
            item_price = item.price if item else im.item_price
            item_name = item.name if item else im.item_name

            if not im.groups:
                ws.append(_row(category, item_name, item_desc, item_price))
                written += 1
                continue

            for group in im.groups:
                if not group.options:
                    ws.append(_row(category, item_name, item_desc, item_price, group.name))
                    written += 1
                    continue
                for option in group.options:
                    ws.append(_row(category, item_name, item_desc, item_price,
                                    group.name, option.name, option.price))
                    written += 1

        # Items that were loaded but have no matching modifier page at all
        # still get a row, so the new sheet can double as a full item list.
        for item in items:
            if item.name.strip().lower() not in matched_names:
                ws.append(_row(item.category, item.name, item.description, item.price))
                written += 1

        return written

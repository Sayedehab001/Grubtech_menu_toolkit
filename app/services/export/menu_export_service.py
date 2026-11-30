"""
Single entry point the GUI calls to export. Loads the template once,
applies whichever writer(s) the user picked (Old / New / Both), and
saves once — so both formats can land in the *same* output file, in
separate tabs, without either one disturbing the other or any other
sheet already in the template (e.g. a 'Restaurant' tab).
"""
from __future__ import annotations

from dataclasses import dataclass

from app.models import ExportFormat, ItemModifiers, MenuItem
from app.services.export.legacy_menu_sheet_exporter import LegacyMenuSheetWriter
from app.services.export.modifier_sheet_exporter import ModifierSheetWriter


@dataclass
class ExportResult:
    output_path: str
    old_rows_written: int | None = None
    new_rows_written: int | None = None


class MenuExportService:
    def __init__(self):
        self._legacy_writer = LegacyMenuSheetWriter()
        self._modifier_writer = ModifierSheetWriter()

    def export(
        self,
        template_path: str,
        output_path: str,
        items: list[MenuItem],
        item_modifiers: list[ItemModifiers],
        fmt: ExportFormat,
    ) -> ExportResult:
        import openpyxl

        wb = openpyxl.load_workbook(template_path)
        result = ExportResult(output_path=output_path)

        if fmt.wants_old:
            result.old_rows_written = self._legacy_writer.write(wb, items)

        if fmt.wants_new:
            result.new_rows_written = self._modifier_writer.write(wb, items, item_modifiers)

        wb.save(output_path)
        return result

from collections import defaultdict
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QMessageBox, QPushButton, QRadioButton, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.logging_config import get_logger
from app.models import ExportFormat, ItemModifiers, MenuItem
from app.services.export.menu_export_service import MenuExportService
from app.services.menu.menu_extraction_service import MenuExtractionService

log = get_logger("menu_sheet_tab")


class MenuSheetTab(QWidget):
    """
    Old format: items (name/description/price/category/modifier-group
    names) -> the existing 'MenuItems' sheet — unchanged.

    New format (added): one or more saved Glovo product-modal HTML pages
    -> a detailed 'Modifiers (Detailed)' sheet, with each modifier's own
    name and price, written to a brand-new tab. Which sheet(s) actually
    get written is the user's choice at export time (Old / New / Both) —
    neither one overwrites or removes the other.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[MenuItem] = []
        self._item_modifiers: list[ItemModifiers] = []
        self._extraction = MenuExtractionService()
        self._export = MenuExportService()
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.setContentsMargins(12, 12, 12, 12)

        # ── Source & template ────────────────────────────────────────
        src_grp = QGroupBox("Source & Template")
        src_l = QVBoxLayout(src_grp)

        html_row = QHBoxLayout()
        self.html_edit = QLineEdit()
        self.html_edit.setPlaceholderText("Select saved Glovo or Uber Eats .html menu page…")
        self.html_edit.setReadOnly(True)
        html_btn = QPushButton("Browse HTML")
        html_btn.setFixedWidth(110)
        html_btn.clicked.connect(self._browse_html)
        html_row.addWidget(QLabel("Menu HTML:"))
        html_row.addWidget(self.html_edit)
        html_row.addWidget(html_btn)
        src_l.addLayout(html_row)

        tmpl_row = QHBoxLayout()
        self.tmpl_edit = QLineEdit()
        self.tmpl_edit.setPlaceholderText("Select Excel template (with a MenuItems sheet)…")
        self.tmpl_edit.setReadOnly(True)
        tmpl_btn = QPushButton("Browse Template")
        tmpl_btn.setFixedWidth(110)
        tmpl_btn.clicked.connect(self._browse_template)
        tmpl_row.addWidget(QLabel("Excel Template:"))
        tmpl_row.addWidget(self.tmpl_edit)
        tmpl_row.addWidget(tmpl_btn)
        src_l.addLayout(tmpl_row)

        out_row = QHBoxLayout()
        self.out_edit = QLineEdit()
        self.out_edit.setPlaceholderText("Where to save the filled sheet…")
        out_btn = QPushButton("Browse Output")
        out_btn.setFixedWidth(110)
        out_btn.clicked.connect(self._browse_output)
        out_row.addWidget(QLabel("Save As:"))
        out_row.addWidget(self.out_edit)
        out_row.addWidget(out_btn)
        src_l.addLayout(out_row)

        root.addWidget(src_grp)

        btn_row = QHBoxLayout()
        self.load_btn = QPushButton("⟳  Extract Items from HTML")
        self.load_btn.clicked.connect(self._load_items)
        btn_row.addWidget(self.load_btn)
        btn_row.addStretch()
        root.addLayout(btn_row)

        self.info_lbl = QLabel("Load a Glovo or Uber Eats HTML file to preview the extracted items.")
        self.info_lbl.setStyleSheet("color:#aaa; font-size:11px;")
        root.addWidget(self.info_lbl)

        self.preview = QTreeWidget()
        self.preview.setHeaderLabels(["Name", "Category (Tags)", "Price", "Modifier Groups", "Description"])
        self.preview.setColumnWidth(0, 200)
        self.preview.setColumnWidth(1, 140)
        self.preview.setColumnWidth(2, 60)
        self.preview.setColumnWidth(3, 220)
        self.preview.setMaximumHeight(180)
        root.addWidget(self.preview)

        # ── NEW: Glovo modifier pages ──────────────────────────────────
        mod_grp = QGroupBox("Glovo Modifier Pages  (new format — one saved product-modal page per item)")
        mod_l = QVBoxLayout(mod_grp)

        mod_btn_row = QHBoxLayout()
        add_mod_btn = QPushButton("＋  Add Modifier Page(s)")
        add_mod_btn.clicked.connect(self._add_modifier_pages)
        remove_mod_btn = QPushButton("－  Remove Selected")
        remove_mod_btn.clicked.connect(self._remove_selected_modifier_pages)
        extract_mod_btn = QPushButton("⟳  Extract Modifiers")
        extract_mod_btn.clicked.connect(self._extract_modifiers)
        mod_btn_row.addWidget(add_mod_btn)
        mod_btn_row.addWidget(remove_mod_btn)
        mod_btn_row.addWidget(extract_mod_btn)
        mod_btn_row.addStretch()
        mod_l.addLayout(mod_btn_row)

        self.modifier_pages_list = QListWidget()
        self.modifier_pages_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.modifier_pages_list.setMaximumHeight(80)
        mod_l.addWidget(self.modifier_pages_list)

        self.modifier_info_lbl = QLabel("No modifier pages added yet.")
        self.modifier_info_lbl.setStyleSheet("color:#aaa; font-size:11px;")
        mod_l.addWidget(self.modifier_info_lbl)

        self.modifier_preview = QTreeWidget()
        self.modifier_preview.setHeaderLabels(["Item", "Modifier Group", "Modifier", "Price"])
        self.modifier_preview.setColumnWidth(0, 200)
        self.modifier_preview.setColumnWidth(1, 220)
        self.modifier_preview.setColumnWidth(2, 220)
        mod_l.addWidget(self.modifier_preview)

        root.addWidget(mod_grp)

        # ── Export choice ────────────────────────────────────────────
        export_grp = QGroupBox("Export")
        export_l = QVBoxLayout(export_grp)

        fmt_row = QHBoxLayout()
        fmt_row.addWidget(QLabel("Format:"))
        self.old_rb = QRadioButton("Old (MenuItems sheet only)")
        self.new_rb = QRadioButton("New (Modifiers (Detailed) sheet only)")
        self.both_rb = QRadioButton("Both")
        self.both_rb.setChecked(True)
        for rb in (self.old_rb, self.new_rb, self.both_rb):
            rb.toggled.connect(self._update_export_enabled)
        fmt_row.addWidget(self.old_rb)
        fmt_row.addWidget(self.new_rb)
        fmt_row.addWidget(self.both_rb)
        fmt_row.addStretch()
        export_l.addLayout(fmt_row)

        self.fill_btn = QPushButton("▶  Export")
        self.fill_btn.setEnabled(False)
        self.fill_btn.setStyleSheet(
            "background-color:#2E7D32;color:white;font-weight:bold;padding:6px 18px;border-radius:4px;")
        self.fill_btn.clicked.connect(self._export_sheet)
        export_l.addWidget(self.fill_btn)

        root.addWidget(export_grp)

    # ── Source/template/output browsing ─────────────────────────────

    def _browse_html(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select saved Glovo or Uber Eats HTML page", str(Path.home()), "HTML Files (*.html *.htm)")
        if path:
            self.html_edit.setText(path)

    def _browse_template(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Excel template", str(Path.home()), "Excel Files (*.xlsx)")
        if path:
            self.tmpl_edit.setText(path)
            if not self.out_edit.text().strip():
                p = Path(path)
                self.out_edit.setText(str(p.with_name(p.stem + "_filled.xlsx")))

    def _browse_output(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save filled sheet as",
            self.out_edit.text().strip() or str(Path.home() / "MenuItems_filled.xlsx"),
            "Excel Files (*.xlsx)")
        if path:
            self.out_edit.setText(path)

    # ── Old-format item extraction (unchanged behaviour) ────────────

    def _load_items(self):
        path = self.html_edit.text().strip()
        if not path:
            QMessageBox.warning(self, "No file", "Please select an HTML file first.")
            return
        try:
            self._items = self._extraction.extract_items(path)
        except Exception as exc:
            QMessageBox.critical(self, "Parse Error", str(exc))
            return

        self.preview.clear()
        for item in self._items:
            price = item.price
            price_str = f"{price:.2f}" if isinstance(price, (int, float)) else str(price or "")
            QTreeWidgetItem(self.preview, [
                item.name, item.category, price_str,
                ", ".join(item.modifier_groups), item.description[:80],
            ])

        n_cat = sum(1 for i in self._items if i.category)
        n_price = sum(1 for i in self._items if i.price not in (None, ""))
        n_desc = sum(1 for i in self._items if i.description)
        n_mods = sum(1 for i in self._items if i.modifier_groups)
        info = (
            f"✓ {len(self._items)} item(s) extracted — "
            f"{n_cat} with category, {n_price} with price, "
            f"{n_desc} with description, {n_mods} with modifier groups")

        dup_count = self._log_duplicate_items(self._items)
        if dup_count:
            info += f"  ⚠ {dup_count} duplicate item name(s) — see log / popup for details."
        self.info_lbl.setText(info)
        self._update_export_enabled()

    def _log_duplicate_items(self, items: list[MenuItem]) -> int:
        """Finds item names that show up more than once (whether in the
        same category or across different ones), logs each duplicate
        with the category it was found in, and — if any exist — shows a
        summary popup so it isn't easy to miss. Returns how many
        distinct item names were duplicated."""
        by_name: dict[str, list[MenuItem]] = defaultdict(list)
        for item in items:
            key = item.name.strip().lower()
            if key:
                by_name[key].append(item)

        dup_lines = []
        for occurrences in by_name.values():
            if len(occurrences) <= 1:
                continue
            name = occurrences[0].name
            categories = [o.category or "(no category)" for o in occurrences]
            log.warning(
                "Duplicate menu item %r appears %d time(s) — categories: %s",
                name, len(occurrences), ", ".join(categories),
            )
            dup_lines.append(f"• {name}  →  {', '.join(categories)}")

        if dup_lines:
            shown = dup_lines[:25]
            more = f"\n…and {len(dup_lines) - 25} more (see log file)." if len(dup_lines) > 25 else ""
            QMessageBox.warning(
                self, "Duplicate items found",
                f"{len(dup_lines)} item name(s) appear more than once:\n\n"
                + "\n".join(shown) + more,
            )
        return len(dup_lines)

    # ── NEW: detailed modifier pages ─────────────────────────────────

    def _add_modifier_pages(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Select saved Glovo product-modal HTML page(s)",
            str(Path.home()), "HTML Files (*.html *.htm)")
        for path in paths:
            if not self.modifier_pages_list.findItems(path, Qt.MatchExactly):
                self.modifier_pages_list.addItem(path)

    def _remove_selected_modifier_pages(self):
        for item in self.modifier_pages_list.selectedItems():
            self.modifier_pages_list.takeItem(self.modifier_pages_list.row(item))

    def _extract_modifiers(self):
        count = self.modifier_pages_list.count()
        if count == 0:
            QMessageBox.warning(self, "No modifier pages", "Add at least one saved product-modal HTML page first.")
            return

        results: list[ItemModifiers] = []
        errors: list[str] = []
        for i in range(count):
            path = self.modifier_pages_list.item(i).text()
            try:
                results.append(self._extraction.extract_detailed_modifiers(path))
            except Exception as exc:
                errors.append(f"{Path(path).name}: {exc}")

        self._item_modifiers = results

        self.modifier_preview.clear()
        n_groups = n_options = 0
        for im in results:
            item_node = QTreeWidgetItem(self.modifier_preview, [im.item_name, "", "", ""])
            for group in im.groups:
                n_groups += 1
                group_node = QTreeWidgetItem(item_node, ["", group.name, "", ""])
                for opt in group.options:
                    n_options += 1
                    price_str = f"{opt.price:.2f}" if isinstance(opt.price, (int, float)) else str(opt.price or "")
                    QTreeWidgetItem(group_node, ["", "", opt.name, price_str])
        self.modifier_preview.expandAll()

        msg = f"✓ {len(results)} page(s) parsed — {n_groups} modifier group(s), {n_options} modifier(s)"
        if errors:
            msg += f"  ({len(errors)} error(s))"
        self.modifier_info_lbl.setText(msg)
        if errors:
            QMessageBox.warning(self, "Some pages failed", "\n".join(errors))
        self._update_export_enabled()

    # ── Export ────────────────────────────────────────────────────────

    def _selected_format(self) -> ExportFormat:
        if self.old_rb.isChecked():
            return ExportFormat.OLD
        if self.new_rb.isChecked():
            return ExportFormat.NEW
        return ExportFormat.BOTH

    def _update_export_enabled(self):
        fmt = self._selected_format()
        has_needed_data = (
            (fmt.wants_old and bool(self._items))
            or (fmt.wants_new and bool(self._item_modifiers))
            or (fmt == ExportFormat.BOTH and (self._items or self._item_modifiers))
        )
        self.fill_btn.setEnabled(bool(has_needed_data))

    def _export_sheet(self):
        template = self.tmpl_edit.text().strip()
        output = self.out_edit.text().strip()
        fmt = self._selected_format()

        if not template:
            QMessageBox.warning(self, "No template", "Please select an Excel template first.")
            return
        if not output:
            QMessageBox.warning(self, "No output path", "Please choose where to save the filled sheet.")
            return
        if fmt.wants_old and not self._items:
            QMessageBox.warning(self, "No items", "Please extract items from a menu HTML file first.")
            return
        if fmt.wants_new and not self._item_modifiers:
            QMessageBox.warning(self, "No modifiers", "Please add and extract at least one modifier page first.")
            return

        try:
            result = self._export.export(template, output, self._items, self._item_modifiers, fmt)
        except Exception as exc:
            QMessageBox.critical(self, "Export Error", str(exc))
            return

        parts = []
        if result.old_rows_written is not None:
            parts.append(f"{result.old_rows_written} row(s) to 'MenuItems' (old format)")
        if result.new_rows_written is not None:
            parts.append(f"{result.new_rows_written} row(s) to 'Modifiers (Detailed)' (new format)")
        summary = " and ".join(parts)

        self.info_lbl.setText(f"✓ Wrote {summary} → {Path(output).name}")
        QMessageBox.information(self, "Sheet Exported", f"Wrote {summary}\nto:\n{output}")

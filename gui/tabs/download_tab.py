from pathlib import Path

from PySide6.QtCore import QThreadPool, Slot
from PySide6.QtWidgets import (
    QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QScrollArea, QSpinBox, QVBoxLayout, QWidget,
)

from app.logging_config import get_logger
from app.models import IMAGE_EXTS
from app.services.directory_tree_service import DirectoryTreeService
from app.services.excel_catalog_service import ExcelCatalogService
from app.services.html_product_extractor_service import HtmlProductExtractorService
from app.services.naming_service import NamingService
from gui.widgets import ItemRow
from gui.workers import DownloadRunnable, DownloadSignals, MenuUrlLoadWorker

log = get_logger("download_tab")


class DownloadTab(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.products = []
        self.rows = []
        self.signals = DownloadSignals()
        self.pool = QThreadPool.globalInstance()
        self.pool.setMaxThreadCount(4)
        self.completed = 0
        self.total_items = 0
        self.output_dir = Path.home() / "Downloads"
        self._menu_folder_name = ""    # set when products were loaded via
                                        # the grubtech menu API fast path;
                                        # downloads then nest under a
                                        # subfolder named after the menu.
        self._extraction_report = None   # MenuExtractionReport, when loaded
                                          # via the grubtech API (duplicates
                                          # / missing images found in the
                                          # source data itself).
        self._failed_items: list[tuple[str, str, str]] = []   # (name, category, error) —
                                                                # items whose image failed
                                                                # to download this run.

        self._html_service = HtmlProductExtractorService()
        self._excel_service = ExcelCatalogService()

        self._build_ui()
        self._connect_signals()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setSpacing(10)
        root.setContentsMargins(12, 12, 12, 12)

        ctrl = QGroupBox("Source & Destination")
        ctrl_l = QVBoxLayout(ctrl)

        src_type_row = QHBoxLayout()
        src_type_row.addWidget(QLabel("Source:"))
        self.src_html_rb = QPushButton("HTML File")
        self.src_url_rb = QPushButton("Menu URL")
        self.src_excel_rb = QPushButton("Excel File")
        for btn in (self.src_html_rb, self.src_url_rb, self.src_excel_rb):
            btn.setCheckable(True)
            btn.setFixedWidth(100)
            src_type_row.addWidget(btn)
        self.src_html_rb.setChecked(True)
        src_type_row.addStretch()
        self.src_html_rb.clicked.connect(lambda: self._set_src_mode("html"))
        self.src_url_rb.clicked.connect(lambda: self._set_src_mode("url"))
        self.src_excel_rb.clicked.connect(lambda: self._set_src_mode("excel"))
        ctrl_l.addLayout(src_type_row)

        self._html_row_widget = QWidget()
        html_row = QHBoxLayout(self._html_row_widget)
        html_row.setContentsMargins(0, 0, 0, 0)
        self.html_edit = QLineEdit()
        self.html_edit.setPlaceholderText("Select saved .html menu file…")
        self.html_edit.setReadOnly(True)
        html_btn = QPushButton("Browse HTML")
        html_btn.setFixedWidth(110)
        html_btn.clicked.connect(self._browse_html)
        html_row.addWidget(QLabel("HTML File:"))
        html_row.addWidget(self.html_edit)
        html_row.addWidget(html_btn)
        ctrl_l.addWidget(self._html_row_widget)

        self._url_row_widget = QWidget()
        url_row = QHBoxLayout(self._url_row_widget)
        url_row.setContentsMargins(0, 0, 0, 0)
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText(
            "https://menu-preview.grubtech.io/menu-translated/?menuId=…  "
            "(fetched directly from the menu API — fast & complete)"
        )
        url_row.addWidget(QLabel("Menu URL:"))
        url_row.addWidget(self.url_edit)
        self._url_row_widget.setVisible(False)
        ctrl_l.addWidget(self._url_row_widget)

        self._url_status_lbl = QLabel("")
        self._url_status_lbl.setStyleSheet("color:#aaa; font-size:11px;")
        self._url_status_lbl.setVisible(False)
        ctrl_l.addWidget(self._url_status_lbl)

        self._excel_row_widget = QWidget()
        excel_row = QHBoxLayout(self._excel_row_widget)
        excel_row.setContentsMargins(0, 0, 0, 0)
        self.excel_edit = QLineEdit()
        self.excel_edit.setPlaceholderText("Select products catalog .xlsx file…")
        self.excel_edit.setReadOnly(True)
        excel_btn = QPushButton("Browse Excel")
        excel_btn.setFixedWidth(110)
        excel_btn.clicked.connect(self._browse_excel)
        excel_row.addWidget(QLabel("Excel File:"))
        excel_row.addWidget(self.excel_edit)
        excel_row.addWidget(excel_btn)
        self._excel_row_widget.setVisible(False)
        ctrl_l.addWidget(self._excel_row_widget)

        name_col_row = QHBoxLayout()
        name_col_row.addWidget(QLabel("Name column header:"))
        self.excel_name_col_edit = QLineEdit("اسم الصنف")
        name_col_row.addWidget(self.excel_name_col_edit)
        self._excel_name_col_row_widget = QWidget()
        self._excel_name_col_row_widget.setLayout(name_col_row)
        self._excel_name_col_row_widget.setVisible(False)
        ctrl_l.addWidget(self._excel_name_col_row_widget)

        self._src_mode = "html"

        out_row = QHBoxLayout()
        self.out_edit = QLineEdit(str(self.output_dir))
        out_btn = QPushButton("Browse Folder")
        out_btn.setFixedWidth(110)
        out_btn.clicked.connect(self._browse_out)
        out_row.addWidget(QLabel("Output Folder:"))
        out_row.addWidget(self.out_edit)
        out_row.addWidget(out_btn)

        thread_row = QHBoxLayout()
        thread_row.addWidget(QLabel("Parallel downloads:"))
        self.thread_spin = QSpinBox()
        self.thread_spin.setRange(1, 16)
        self.thread_spin.setValue(4)
        self.thread_spin.valueChanged.connect(lambda v: self.pool.setMaxThreadCount(v))
        thread_row.addWidget(self.thread_spin)
        thread_row.addStretch()

        ctrl_l.addLayout(out_row)
        ctrl_l.addLayout(thread_row)
        root.addWidget(ctrl)

        overall_grp = QGroupBox("Overall Progress")
        overall_l = QVBoxLayout(overall_grp)
        from PySide6.QtWidgets import QProgressBar
        self.overall_bar = QProgressBar()
        self.overall_bar.setRange(0, 100)
        self.overall_bar.setValue(0)
        self.overall_bar.setFixedHeight(22)
        self.overall_bar.setStyleSheet("""
            QProgressBar { border:1px solid #555; border-radius:4px; background:#2a2a2a; font-weight:bold; }
            QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #1565C0,stop:1 #42A5F5); border-radius:4px; }
        """)
        self.overall_lbl = QLabel("0 / 0  items completed")
        overall_l.addWidget(self.overall_bar)
        overall_l.addWidget(self.overall_lbl)
        root.addWidget(overall_grp)

        btn_row = QHBoxLayout()
        self.load_btn = QPushButton("⟳  Load Products")
        self.start_btn = QPushButton("▶  Start Download")
        self.start_btn.setEnabled(False)
        self.start_btn.setStyleSheet("background-color:#1565C0;color:white;font-weight:bold;padding:6px 18px;border-radius:4px;")
        self.load_btn.clicked.connect(self._load_products)
        self.start_btn.clicked.connect(self._start_download)
        btn_row.addWidget(self.load_btn)
        btn_row.addWidget(self.start_btn)
        btn_row.addStretch()
        root.addLayout(btn_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border:1px solid #444; }")
        self.list_widget = QWidget()
        self.list_layout = QVBoxLayout(self.list_widget)
        self.list_layout.setSpacing(2)
        self.list_layout.setContentsMargins(4, 4, 4, 4)
        self.list_layout.addStretch()
        scroll.setWidget(self.list_widget)
        root.addWidget(scroll)

    def _connect_signals(self):
        self.signals.progress.connect(self._on_item_progress)
        self.signals.finished.connect(self._on_item_finished)
        self.signals.overall.connect(self._on_overall_progress)

    def _browse_html(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select saved HTML menu file", str(Path.home()), "HTML Files (*.html *.htm)")
        if path:
            self.html_edit.setText(path)

    def _browse_excel(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select products catalog Excel file", str(Path.home()), "Excel Files (*.xlsx *.xlsm)")
        if path:
            self.excel_edit.setText(path)

    def _set_src_mode(self, mode: str):
        self._src_mode = mode
        self._html_row_widget.setVisible(mode == "html")
        self._url_row_widget.setVisible(mode == "url")
        self._url_status_lbl.setVisible(mode == "url")
        self._excel_row_widget.setVisible(mode == "excel")
        self._excel_name_col_row_widget.setVisible(mode == "excel")
        for btn, m in ((self.src_html_rb, "html"), (self.src_url_rb, "url"), (self.src_excel_rb, "excel")):
            btn.setChecked(m == mode)

    def _browse_out(self):
        path = QFileDialog.getExistingDirectory(self, "Select Output Folder", str(self.output_dir))
        if path:
            self.out_edit.setText(path)

    def _load_products(self):
        mode = self._src_mode
        if mode == "url":
            self._load_products_from_url()
            return

        try:
            if mode == "html":
                path = self.html_edit.text().strip()
                if not path:
                    QMessageBox.warning(self, "No file", "Please select an HTML file first.")
                    return
                products = self._html_service.extract(path)
            else:
                path = self.excel_edit.text().strip()
                if not path:
                    QMessageBox.warning(self, "No file", "Please select an Excel file first.")
                    return
                name_col = self.excel_name_col_edit.text().strip() or "اسم الصنف"
                products = self._excel_service.load_products(path, name_column=name_col)
        except Exception as exc:
            QMessageBox.critical(self, "Parse Error", str(exc))
            return

        self._populate_products(products)

    def _load_products_from_url(self):
        url = self.url_edit.text().strip()
        if not url:
            QMessageBox.warning(self, "No URL", "Please paste a live menu URL first.")
            return
        if not url.startswith(("http://", "https://")):
            QMessageBox.warning(self, "Invalid URL", "The menu URL must start with http:// or https://")
            return

        self.load_btn.setEnabled(False)
        self.start_btn.setEnabled(False)
        self._url_status_lbl.setText("Launching headless browser…")

        self._url_worker = MenuUrlLoadWorker(url)
        self._url_worker.progress.connect(self._on_url_load_progress)
        self._url_worker.finished.connect(self._on_url_load_finished)
        self._url_worker.start()

    @Slot(str)
    def _on_url_load_progress(self, msg: str):
        self._url_status_lbl.setText(msg)

    @Slot(list, str, str, object)
    def _on_url_load_finished(self, products, error: str, menu_folder_name: str, report):
        self.load_btn.setEnabled(True)
        if error:
            self._url_status_lbl.setText("")
            QMessageBox.critical(self, "Load Error", error)
            return

        self._extraction_report = report

        if menu_folder_name:
            status = (
                f"✓ Fetched menu \"{menu_folder_name}\" from the API — "
                f"{len(products)} unique item image(s)."
            )
        else:
            status = f"✓ Rendered page and found {len(products)} product image(s)."

        if report is not None and report.has_issues:
            extra = []
            if report.duplicates:
                extra.append(f"{len(report.duplicates)} duplicate(s) skipped")
            if report.missing_images:
                extra.append(f"{len(report.missing_images)} missing image(s)")
            status += "  ⚠ " + ", ".join(extra) + " — see log for details."

        self._url_status_lbl.setText(status)
        self._populate_products(products, menu_folder_name=menu_folder_name)

        if report is not None and report.has_issues:
            self._show_extraction_report(report)

    def _show_extraction_report(self, report):
        """Summarize duplicate items and missing images found while
        extracting the menu (already logged in full via app.logging_config)
        in a popup so the user notices without having to open the log file."""
        lines = []

        if report.duplicates:
            lines.append(f"Duplicate items skipped ({len(report.duplicates)}) — same dish, another category:")
            for d in report.duplicates[:25]:
                cat = d.category or "(unknown category)"
                first_cat = d.first_seen_category or "(unknown category)"
                lines.append(f"  • {d.name}  →  \"{cat}\"  (already kept under \"{first_cat}\")")
            if len(report.duplicates) > 25:
                lines.append(f"  …and {len(report.duplicates) - 25} more (see log file).")

        if report.missing_images:
            if lines:
                lines.append("")
            lines.append(f"Items with no image in the menu data ({len(report.missing_images)}):")
            for m in report.missing_images[:25]:
                cat = m.category or "(unknown category)"
                lines.append(f"  • {m.name}  →  \"{cat}\"")
            if len(report.missing_images) > 25:
                lines.append(f"  …and {len(report.missing_images) - 25} more (see log file).")

        QMessageBox.warning(self, "Duplicates / missing images found", "\n".join(lines))

    def _populate_products(self, products, menu_folder_name: str = ""):
        self.products = [p for p in products if p.name_en and p.media_files]
        self._menu_folder_name = menu_folder_name
        self._failed_items = []

        for row in self.rows:
            self.list_layout.removeWidget(row)
            row.deleteLater()
        self.rows.clear()
        self.list_layout.takeAt(self.list_layout.count() - 1)

        for i, p in enumerate(self.products):
            row = ItemRow(i, p.name_en, p.media_files[0])
            self.list_layout.addWidget(row)
            self.rows.append(row)

        self.list_layout.addStretch()
        self.total_items = len(self.products)
        self.completed = 0
        self.overall_bar.setValue(0)
        self.overall_lbl.setText(f"0 / {self.total_items}  items loaded — press Start Download")
        self.start_btn.setEnabled(bool(self.products))

    def _start_download(self):
        out_dir = Path(self.out_edit.text().strip())
        if self._menu_folder_name:
            # Grubtech API path: nest images under a subfolder named
            # after the menu itself, e.g. "<chosen folder>/Bombay Biryani - Main/".
            out_dir = out_dir / NamingService.sanitize_filename(self._menu_folder_name)
        out_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir = out_dir
        self.completed = 0
        self.total_items = len(self.products)
        self.start_btn.setEnabled(False)
        self._failed_items = []

        # Two distinct products can share the same display name (e.g. a
        # menu that lists two different photos both literally named
        # "Chicken Dum Biryani In Claypot"). Downloading both to the same
        # sanitized filename would silently let the second overwrite the
        # first, quietly dropping one image. Disambiguate with " (2)",
        # " (3)", ... whenever a name repeats, and log it so it's not a
        # silent surprise later.
        used_names: dict[str, int] = {}

        for i, p in enumerate(self.products):
            url = p.media_files[0]
            if url.startswith("http"):
                ext = NamingService.get_extension(url)
            else:
                ext = Path(url).suffix.lower() or ".jpg"
            base = NamingService.sanitize_filename(p.name_en)

            count = used_names.get(base, 0) + 1
            used_names[base] = count
            if count == 1:
                name = base + ext
            else:
                name = f"{base} ({count})" + ext
                log.warning(
                    "Duplicate item name: %r (category: %r) — saving as %r to avoid overwriting "
                    "the earlier item with the same name.",
                    p.name_en, p.category or "(unknown category)", name,
                )

            dest = out_dir / name
            sig = DownloadSignals()
            sig.progress.connect(self.signals.progress)
            sig.finished.connect(self.signals.finished)
            self.pool.start(DownloadRunnable(i, p.name_en, url, dest, sig))

    @Slot(int, int, str)
    def _on_item_progress(self, index, pct, msg):
        if 0 <= index < len(self.rows):
            self.rows[index].set_progress(pct, msg)

    @Slot(int, bool, str)
    def _on_item_finished(self, index, ok, msg):
        if 0 <= index < len(self.rows):
            if ok:
                self.rows[index].set_progress(100, "Done ✓")
            else:
                self.rows[index].set_error(msg)
        if not ok and 0 <= index < len(self.products):
            p = self.products[index]
            self._failed_items.append((p.name_en, p.category, msg))
            log.warning("Missing image: %r (category: %r) failed to download — %s",
                        p.name_en, p.category or "(unknown category)", msg)

        self.completed += 1
        pct = int(self.completed / self.total_items * 100) if self.total_items else 0
        self.signals.overall.emit(pct)
        self.overall_lbl.setText(f"{self.completed} / {self.total_items}  items completed")
        if self.completed == self.total_items:
            self.start_btn.setEnabled(True)
            self._on_download_batch_complete()

    def _on_download_batch_complete(self):
        ok_count = self.total_items - len(self._failed_items)
        log.info("Download batch complete: %d/%d succeeded, %d failed, folder=%s",
                  ok_count, self.total_items, len(self._failed_items), self.output_dir)

        manifest_line = ""
        try:
            manifest_path = DirectoryTreeService.write_file_list(self.output_dir)
            manifest_line = f"\nImage name list saved to:\n{manifest_path}"
        except Exception as exc:
            log.warning("Could not write image manifest for %s: %s", self.output_dir, exc)

        summary = f"✓ {ok_count} / {self.total_items} image(s) saved to:\n{self.output_dir}"
        if self._failed_items:
            summary += f"\n\n⚠ {len(self._failed_items)} item(s) missing an image (download failed):"
            for name, category, err in self._failed_items[:15]:
                cat = category or "(unknown category)"
                summary += f"\n  • {name}  →  \"{cat}\"  —  {err}"
            if len(self._failed_items) > 15:
                summary += f"\n  …and {len(self._failed_items) - 15} more (see log file)."
        summary += manifest_line

        title = "Download Complete" if not self._failed_items else "Download Finished — some items missing"
        QMessageBox.information(self, title, summary)

    @Slot(int)
    def _on_overall_progress(self, pct):
        self.overall_bar.setValue(pct)

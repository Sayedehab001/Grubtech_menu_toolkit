from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
    QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from app.logging_config import get_logger
from app.services.directory_tree_service import DirectoryTreeService
from gui.common import copy_text, COPY_BTN_STYLE

log = get_logger("browser_tab")


class BrowserTab(QWidget):
    """
    Directory Tree panel — recursive image tree of a chosen folder, with
    single-item copy (click row → copy) and Copy-All support.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tree_service = DirectoryTreeService()
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(8)

        left = QWidget()
        left_l = QVBoxLayout(left)
        left_l.setContentsMargins(0, 0, 0, 0)
        left_l.setSpacing(6)

        tree_grp = QGroupBox("📁  Directory Image Tree")
        tg_l = QVBoxLayout(tree_grp)

        dir_row = QHBoxLayout()
        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText("Select a folder to scan…")
        self.dir_edit.setReadOnly(True)
        dir_btn = QPushButton("Browse")
        dir_btn.setFixedWidth(80)
        dir_btn.clicked.connect(self._browse_dir)
        dir_row.addWidget(self.dir_edit)
        dir_row.addWidget(dir_btn)

        self.tree_info = QLabel("No folder loaded")
        self.tree_info.setStyleSheet("color:#aaa; font-size:11px;")

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Name", "Type", "Path"])
        self.tree.setColumnWidth(0, 280)
        self.tree.setColumnWidth(1, 60)
        self.tree.setAlternatingRowColors(True)
        self.tree.setStyleSheet("""
            QTreeWidget { background:#1a1a1a; border:1px solid #444; color:#ddd; }
            QTreeWidget::item:selected { background:#1565C0; color:white; }
            QTreeWidget::item:alternate { background:#222; }
        """)
        self.tree.itemClicked.connect(self._on_tree_item_clicked)
        self.tree.setToolTip("Click any row to copy its name to the clipboard")

        tree_btn_row = QHBoxLayout()
        self.tree_copy_sel_btn = QPushButton("📋  Copy Selected")
        self.tree_copy_sel_btn.setStyleSheet(COPY_BTN_STYLE)
        self.tree_copy_sel_btn.setToolTip("Copy the selected item's name")
        self.tree_copy_sel_btn.clicked.connect(self._copy_tree_selected)

        self.tree_copy_all_btn = QPushButton("📋  Copy All File Names")
        self.tree_copy_all_btn.setStyleSheet(COPY_BTN_STYLE)
        self.tree_copy_all_btn.setToolTip("Copy every image file name (one per line)")
        self.tree_copy_all_btn.clicked.connect(self._copy_all_tree_files)

        self.tree_export_btn = QPushButton("💾  Export List to .txt")
        self.tree_export_btn.setStyleSheet(COPY_BTN_STYLE)
        self.tree_export_btn.setToolTip("Save every image file name (one per line) to a .txt file in this folder")
        self.tree_export_btn.clicked.connect(self._export_tree_file_list)

        tree_btn_row.addWidget(self.tree_copy_sel_btn)
        tree_btn_row.addWidget(self.tree_copy_all_btn)
        tree_btn_row.addWidget(self.tree_export_btn)
        tree_btn_row.addStretch()

        tg_l.addLayout(dir_row)
        tg_l.addWidget(self.tree_info)
        tg_l.addWidget(self.tree)
        tg_l.addLayout(tree_btn_row)
        left_l.addWidget(tree_grp)

        root.addWidget(left)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color:#90CAF9; font-size:11px; padding:2px 4px;")
        root.addWidget(self.status_lbl)

        self._all_tree_files: list[str] = []

    # ── Directory Tree ────────────────────────────────────────────────

    def _browse_dir(self):
        path = QFileDialog.getExistingDirectory(self, "Select folder to scan")
        if path:
            self.dir_edit.setText(path)
            self._load_dir_tree(Path(path))

    def _load_dir_tree(self, root_path: Path):
        self.tree.clear()
        self._all_tree_files.clear()

        tree_data = self._tree_service.build_tree(root_path)
        total_files = [0]

        def _populate(parent_item, subtree: dict):
            for name, value in subtree.items():
                if isinstance(value, dict):
                    folder_item = QTreeWidgetItem(parent_item, [name, "📁 dir", ""])
                    folder_item.setForeground(0, QColor("#90CAF9"))
                    folder_item.setExpanded(True)
                    _populate(folder_item, value)
                else:
                    file_item = QTreeWidgetItem(parent_item, [name, value.suffix.lower(), str(value)])
                    file_item.setForeground(0, QColor("#A5D6A7"))
                    file_item.setData(0, Qt.UserRole, str(value))
                    self._all_tree_files.append(name)
                    total_files[0] += 1

        root_item = QTreeWidgetItem(self.tree, [root_path.name, "📁 root", str(root_path)])
        root_item.setForeground(0, QColor("#FFD54F"))
        root_item.setExpanded(True)
        _populate(root_item, tree_data)

        self.tree.resizeColumnToContents(0)
        self.tree_info.setText(f"✓ {total_files[0]} image(s) found in  {root_path}")
        self._flash_status(f"Tree loaded — {total_files[0]} image files")

    def _on_tree_item_clicked(self, item: QTreeWidgetItem, _col: int):
        name = item.text(0)
        copy_text(name)
        self._flash_status(f"Copied: {name}")

    def _copy_tree_selected(self):
        items = self.tree.selectedItems()
        if not items:
            self._flash_status("No item selected in tree.")
            return
        name = items[0].text(0)
        copy_text(name)
        self._flash_status(f"Copied: {name}")

    def _copy_all_tree_files(self):
        if not self._all_tree_files:
            self._flash_status("Tree is empty — load a folder first.")
            return
        copy_text("\n".join(self._all_tree_files))
        self._flash_status(f"Copied {len(self._all_tree_files)} file names to clipboard.")

    def _export_tree_file_list(self):
        root = self.dir_edit.text().strip()
        if not root:
            self._flash_status("Load a folder first.")
            return
        try:
            out_path = self._tree_service.write_file_list(Path(root))
        except Exception as exc:
            log.warning("Could not export image list for %s: %s", root, exc)
            QMessageBox.critical(self, "Export Error", str(exc))
            return
        log.info("Exported %d image name(s) from %s to %s", len(self._all_tree_files), root, out_path)
        self._flash_status(f"Exported {len(self._all_tree_files)} name(s) → {out_path.name}")

    # ── Utility ───────────────────────────────────────────────────────

    def _flash_status(self, msg: str):
        self.status_lbl.setText(f"✔  {msg}")

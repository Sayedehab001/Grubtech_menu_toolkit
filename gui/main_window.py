from PySide6.QtWidgets import QApplication, QMainWindow, QStatusBar, QTabWidget

from app.runtime_paths import app_base_dir
from gui.tabs.browser_tab import BrowserTab
from gui.tabs.download_tab import DownloadTab
from gui.tabs.menu_sheet_tab import MenuSheetTab
from gui.tabs.resize_tab import ResizeTab
from gui.theme import apply_dark_theme


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Sla7 El Contet")
        self.resize(1100, 760)
        apply_dark_theme(QApplication.instance())

        tabs = QTabWidget()
        self.dl_tab = DownloadTab()
        self.menu_tab = MenuSheetTab()
        self.rs_tab = ResizeTab()
        self.br_tab = BrowserTab()
        tabs.addTab(self.dl_tab, "Download Images")
        tabs.addTab(self.menu_tab, "Menu Sheet")
        tabs.addTab(self.rs_tab, "Resize Images")
        tabs.addTab(self.br_tab, "Browser")
        self.setCentralWidget(tabs)

        self._autodetect_defaults()

        status = QStatusBar()
        status.showMessage(
            "Ready — use Download to fetch images, Menu Sheet to export items "
            "and detailed Glovo modifiers from saved HTML, Resize to batch-scale "
            "images, or Browser to explore the tree and copy names.")
        self.setStatusBar(status)

    def _autodetect_defaults(self):
        base_dir = app_base_dir()

        default_json = base_dir / "Payload.json"
        if default_json.exists():

            if hasattr(self.dl_tab, "json_edit"):
                self.dl_tab.json_edit.setText(str(default_json))
            if hasattr(self.br_tab, "json_edit"):
                self.br_tab.json_edit.setText(str(default_json))

        for pattern in ("*.html", "*.htm"):
            candidates = list(base_dir.glob(pattern))
            if candidates:
                self.dl_tab.html_edit.setText(str(candidates[0]))
                self.menu_tab.html_edit.setText(str(candidates[0]))
                break

        excel_candidates = list(base_dir.glob("*.xlsx"))
        if excel_candidates:
            self.dl_tab.excel_edit.setText(str(excel_candidates[0]))
            self.dl_tab._set_src_mode("excel")

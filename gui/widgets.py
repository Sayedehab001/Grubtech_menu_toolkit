from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QSizePolicy, QWidget


class ItemRow(QWidget):
    def __init__(self, index, name, url, parent=None):
        super().__init__(parent)
        self.index = index
        self.name = name
        self.url = url

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 3, 6, 3)
        layout.setSpacing(8)

        idx_lbl = QLabel(f"{index + 1:03d}")
        idx_lbl.setFixedWidth(32)
        idx_lbl.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        idx_lbl.setStyleSheet("color: #888; font-size: 11px;")

        self.name_lbl = QLabel(name)
        self.name_lbl.setFixedWidth(320)
        self.name_lbl.setToolTip(name)
        self.name_lbl.setWordWrap(False)
        self.name_lbl.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(True)
        self.bar.setFormat("%p%")
        self.bar.setFixedHeight(18)
        self.bar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self.status_lbl = QLabel("Waiting…")
        self.status_lbl.setFixedWidth(140)
        self.status_lbl.setStyleSheet("color: #aaa; font-size: 11px;")

        layout.addWidget(idx_lbl)
        layout.addWidget(self.name_lbl)
        layout.addWidget(self.bar)
        layout.addWidget(self.status_lbl)

    def set_progress(self, pct, msg):
        self.bar.setValue(pct)
        self.status_lbl.setText(msg)
        color = "#4CAF50" if pct == 100 else "#2196F3"
        self.bar.setStyleSheet(f"""
            QProgressBar {{ border:1px solid #444; border-radius:3px; background:#2a2a2a; }}
            QProgressBar::chunk {{ background-color:{color}; border-radius:3px; }}
        """)

    def set_error(self, msg):
        self.bar.setValue(100)
        self.status_lbl.setText("Error ✗")
        self.status_lbl.setStyleSheet("color:#f44336; font-size:11px;")
        self.bar.setStyleSheet("""
            QProgressBar { border:1px solid #444; border-radius:3px; background:#2a2a2a; }
            QProgressBar::chunk { background-color:#f44336; border-radius:3px; }
        """)
        self.bar.setToolTip(msg)

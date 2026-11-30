from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


def apply_dark_theme(app: QApplication) -> None:
    QApplication.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window,          QColor(30, 30, 30))
    pal.setColor(QPalette.WindowText,      QColor(220, 220, 220))
    pal.setColor(QPalette.Base,            QColor(22, 22, 22))
    pal.setColor(QPalette.AlternateBase,   QColor(38, 38, 38))
    pal.setColor(QPalette.ToolTipBase,     QColor(220, 220, 220))
    pal.setColor(QPalette.ToolTipText,     QColor(20, 20, 20))
    pal.setColor(QPalette.Text,            QColor(220, 220, 220))
    pal.setColor(QPalette.Button,          QColor(50, 50, 50))
    pal.setColor(QPalette.ButtonText,      QColor(220, 220, 220))
    pal.setColor(QPalette.BrightText,      QColor(255, 100, 100))
    pal.setColor(QPalette.Highlight,       QColor(33, 150, 243))
    pal.setColor(QPalette.HighlightedText, QColor(0, 0, 0))
    app.setPalette(pal)
    app.setStyleSheet("""
        QGroupBox {
            border:1px solid #444; border-radius:6px;
            margin-top:10px; font-weight:bold; color:#ccc;
        }
        QGroupBox::title {
            subcontrol-origin:margin; subcontrol-position:top left;
            padding:0 6px; color:#90CAF9;
        }
        QPushButton {
            background:#3a3a3a; color:#ddd; border:1px solid #555;
            border-radius:4px; padding:5px 12px;
        }
        QPushButton:hover   { background:#4a4a4a; }
        QPushButton:pressed { background:#222; }
        QPushButton:disabled { color:#666; }
        QLineEdit, QSpinBox {
            background:#1e1e1e; border:1px solid #555;
            border-radius:3px; color:#ddd; padding:3px 6px;
        }
        QTabWidget::pane { border:1px solid #444; }
        QTabBar::tab {
            background:#2a2a2a; color:#aaa; padding:8px 18px;
            border:1px solid #444; border-bottom:none;
            border-top-left-radius:4px; border-top-right-radius:4px;
        }
        QTabBar::tab:selected { background:#1e1e1e; color:#90CAF9; }
        QScrollBar:vertical { background:#1e1e1e; width:10px; }
        QScrollBar::handle:vertical { background:#555; border-radius:5px; min-height:20px; }
    """)

from PySide6.QtWidgets import QApplication, QListWidget, QPushButton

COPY_BTN_STYLE = (
    "QPushButton { background:#1565C0; color:white; border-radius:4px;"
    " padding:4px 12px; font-size:12px; }"
    " QPushButton:hover { background:#1976D2; }"
    " QPushButton:pressed { background:#0D47A1; }"
)


def copy_text(text: str) -> None:
    """Put text onto the system clipboard."""
    QApplication.clipboard().setText(text)


def make_copy_all_btn(list_widget: QListWidget, label: str = "📋  Copy All") -> QPushButton:
    btn = QPushButton(label)
    btn.setStyleSheet(COPY_BTN_STYLE)
    btn.setToolTip("Copy every name to the clipboard (one per line)")
    btn.clicked.connect(lambda: copy_text(
        "\n".join(list_widget.item(i).text() for i in range(list_widget.count()))
    ))
    return btn

import multiprocessing
import sys

from PySide6.QtWidgets import QApplication

from app.logging_config import setup_logging
from gui.main_window import MainWindow


def main():
    logger = setup_logging()
    try:
        app = QApplication(sys.argv)
        app.setApplicationName("ToYou Image Downloader")
        win = MainWindow()
        win.show()
        sys.exit(app.exec())
    except SystemExit:
        raise
    except Exception:
        logger.exception("Fatal error — application failed to start")
        raise


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()

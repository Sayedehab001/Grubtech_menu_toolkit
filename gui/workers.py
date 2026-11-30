"""
Qt threading glue. These classes contain *no* business logic themselves —
they call into app.services.* and just forward progress/results as Qt
signals so the UI stays responsive.
"""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThread, Signal, Slot

from app.services.grubtech_menu_api_service import GrubtechMenuApiService
from app.services.html_product_extractor_service import HtmlProductExtractorService
from app.services.image_download_service import ImageDownloadService
from app.services.image_resize_service import ImageResizeService, ResizeSettings


class DownloadSignals(QObject):
    progress = Signal(int, int, str)
    finished = Signal(int, bool, str)
    overall = Signal(int)


class DownloadRunnable(QRunnable):
    """Downloads one item on a thread-pool worker, via ImageDownloadService."""

    def __init__(self, index, name, url, dest, signals: DownloadSignals):
        super().__init__()
        self.index = index
        self.name = name
        self.url = url
        self.dest = dest
        self.signals = signals
        self._service = ImageDownloadService()

    @Slot()
    def run(self):
        try:
            actual_dest = self._service.download(
                self.url, Path(self.dest),
                progress_cb=lambda pct, msg: self.signals.progress.emit(self.index, pct, msg),
            )
            self.signals.finished.emit(self.index, True, str(actual_dest))
        except Exception as exc:
            self.signals.finished.emit(self.index, False, str(exc))


class MenuUrlLoadWorker(QThread):
    """Loads Products from a pasted menu URL. Runs on a background
    thread so a multi-second browser launch / API call never freezes
    the UI.

    Two strategies, tried in order:
      1. GrubtechMenuApiService — if the URL is one of grubtech's own
         menu-preview links (?menuId=...), fetch the underlying JSON
         payload directly. No browser needed, and it's *complete*
         (every item is listed explicitly, so nothing gets missed the
         way DOM-scraping can miss lazy-mounted images).
      2. HtmlProductExtractorService.extract_from_url — the original
         headless-browser DOM scrape, used as a fallback for every
         other kind of menu link (Glovo, Uber Eats, etc.).
    """

    progress = Signal(str)                       # status message
    finished = Signal(list, str, str, object)     # (products, error, menu_folder_name, report)
                                                   # error is "" on success;
                                                   # menu_folder_name is "" unless
                                                   # the grubtech API path was used;
                                                   # report is a MenuExtractionReport
                                                   # (duplicates / missing images) when
                                                   # the grubtech path was used, else None.

    def __init__(self, url: str):
        super().__init__()
        self.url = url
        self._grubtech_service = GrubtechMenuApiService()
        self._html_service = HtmlProductExtractorService()

    def run(self):
        try:
            if self._grubtech_service.matches(self.url):
                menu_name, products, report = self._grubtech_service.extract_products(
                    self.url,
                    progress_cb=lambda msg: self.progress.emit(msg),
                )
                self.finished.emit(products, "", menu_name, report)
                return

            products = self._html_service.extract_from_url(
                self.url,
                progress_cb=lambda msg: self.progress.emit(msg),
            )
            self.finished.emit(products, "", "", None)
        except Exception as exc:
            self.finished.emit([], str(exc), "", None)


class ResizeWorker(QThread):
    """Resizes a batch of images on a background thread, via ImageResizeService."""

    progress = Signal(int, int, str)
    finished = Signal(int, int, str)

    def __init__(self, files, width, height, keep_aspect, quality, suffix, overwrite, out_dir,
                 output_format=None):
        super().__init__()
        self.settings = ResizeSettings(
            width=width, height=height, keep_aspect=keep_aspect, quality=quality,
            suffix=suffix, overwrite=overwrite, out_dir=out_dir,
            output_format=output_format,
        )
        self.files = files
        self._service = ImageResizeService()
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        result = self._service.resize_batch(
            self.files, self.settings,
            progress_cb=lambda cur, total, name: self.progress.emit(cur, total, name),
            should_cancel=lambda: self._cancel,
        )
        self.finished.emit(result.success, result.failed, result.message)

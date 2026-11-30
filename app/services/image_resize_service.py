"""
Batch image resizing with OpenCV. Pure Python — the GUI's ResizeWorker
(a QThread) drives this service and forwards progress via Qt signals.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

ProgressCallback = Callable[[int, int, str], None]     # (current, total, filename)
CancelCheck = Callable[[], bool]


#: Supported output image formats, mapped to their canonical file extension.
OUTPUT_FORMATS = {
    "Same as source": None,
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
    "BMP": ".bmp",
    "TIFF": ".tiff",
}


@dataclass
class ResizeSettings:
    width: int
    height: int
    keep_aspect: bool = True
    quality: int = 90
    suffix: str = "_resized"
    overwrite: bool = True
    out_dir: Optional[Path] = None
    #: Target extension (e.g. ".png") to convert every image to, or None to
    #: keep each file's original format.
    output_format: Optional[str] = None


@dataclass
class ResizeResult:
    success: int
    failed: int
    cancelled: bool

    @property
    def message(self) -> str:
        return "Cancelled." if self.cancelled else "Complete."


class ImageResizeService:
    def resize_batch(
        self,
        files: list[Path],
        settings: ResizeSettings,
        progress_cb: Optional[ProgressCallback] = None,
        should_cancel: Optional[CancelCheck] = None,
    ) -> ResizeResult:
        import cv2
        import numpy as np

        progress_cb = progress_cb or (lambda cur, total, name: None)
        should_cancel = should_cancel or (lambda: False)

        success = fail = 0
        total = len(files)
        cancelled = False
        for i, src in enumerate(files):
            if should_cancel():
                cancelled = True
                break
            progress_cb(i + 1, total, src.name)
            try:
                self._resize_one(src, settings, cv2, np)
                success += 1
            except Exception:
                fail += 1
        return ResizeResult(success=success, failed=fail, cancelled=cancelled)

    @staticmethod
    def _resize_one(src: Path, s: ResizeSettings, cv2, np) -> None:
        # Use numpy to read raw bytes so Unicode paths work on Windows
        # (cv2.imread fails silently on non-ASCII paths on Windows).
        raw = np.frombuffer(src.read_bytes(), dtype=np.uint8)
        img = cv2.imdecode(raw, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("cv2 could not decode image")

        h, w = img.shape[:2]
        if s.keep_aspect:
            scale = min(s.width / w, s.height / h)
            new_w, new_h = int(w * scale), int(h * scale)
        else:
            new_w, new_h = s.width, s.height
        resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LANCZOS4)

        # Target extension: the requested output format, or the source's
        # own extension if the user left it as "Same as source".
        target_ext = (s.output_format or src.suffix).lower()
        format_changed = target_ext != src.suffix.lower()

        if s.out_dir:
            dest = s.out_dir / (src.stem + s.suffix + target_ext)
        elif s.overwrite:
            # Keep the same stem (no suffix) to overwrite in place; if the
            # format changed the extension differs, so drop the old file
            # afterwards to avoid leaving a stale duplicate behind.
            dest = src.parent / (src.stem + target_ext)
        else:
            dest = src.parent / (src.stem + s.suffix + target_ext)

        ext = dest.suffix.lower()
        if ext in {".jpg", ".jpeg"}:
            params = [cv2.IMWRITE_JPEG_QUALITY, s.quality]
        elif ext == ".png":
            params = [cv2.IMWRITE_PNG_COMPRESSION, max(0, min(9, (100 - s.quality) // 10))]
        else:
            params = []

        ok, buf = cv2.imencode(ext if ext else ".jpg", resized, params)
        if not ok:
            raise ValueError("cv2 could not encode image")
        dest.write_bytes(buf.tobytes())

        if s.overwrite and format_changed and dest != src and src.exists():
            src.unlink()

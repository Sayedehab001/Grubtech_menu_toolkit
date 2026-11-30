"""
Downloads a single image (HTTP, Google Drive share link, or local copy).

This is pure Python — no Qt. The GUI's DownloadRunnable (a QRunnable)
wraps this service and forwards progress_cb calls to Qt signals, so the
same download logic could equally be driven by a CLI or a background
job queue.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Callable, Optional

import requests

from app.services.google_drive_service import GoogleDriveService, ImageTypeSniffer

ProgressCallback = Callable[[int, str], None]   # (percent, message)


class ImageDownloadService:
    def __init__(self, timeout: int = 30):
        self.timeout = timeout

    def download(self, url: str, dest: Path, progress_cb: Optional[ProgressCallback] = None) -> Path:
        """Download/copy *url* to *dest*. Returns the actual path written
        to (the extension may change if the real file type differs from
        what was guessed from the URL). Raises on failure."""
        progress_cb = progress_cb or (lambda pct, msg: None)

        # ── Local file copy ─────────────────────────────────────────────
        if not (url.startswith("http://") or url.startswith("https://")):
            progress_cb(10, "Copying…")
            src = Path(url)
            if not src.exists():
                raise FileNotFoundError(f"Source image not found:\n{src}")
            shutil.copy2(str(src), str(dest))
            progress_cb(100, "Done ✓")
            return dest

        # ── HTTP download ───────────────────────────────────────────────
        progress_cb(5, "Connecting…")

        if GoogleDriveService.is_google_drive_url(url):
            progress_cb(8, "Resolving Google Drive link…")
            session = requests.Session()
            session.headers.update({"User-Agent": "Mozilla/5.0"})
            resp = GoogleDriveService.fetch_file(url, session, timeout=self.timeout)
        else:
            resp = requests.get(
                url, stream=True, timeout=self.timeout,
                headers={"User-Agent": "Mozilla/5.0"}, allow_redirects=True,
            )
            resp.raise_for_status()

        total = int(resp.headers.get("Content-Length", 0))
        downloaded = 0
        chunks: list[bytes] = []
        for chunk in resp.iter_content(chunk_size=8192):
            if chunk:
                chunks.append(chunk)
                downloaded += len(chunk)
                if total:
                    pct = int(downloaded / total * 90) + 5
                    progress_cb(pct, f"Downloading… {downloaded // 1024} KB")

        if not chunks:
            raise RuntimeError("No data received from the link.")

        real_ext = ImageTypeSniffer.sniff_extension(
            resp.headers.get("Content-Type", ""), chunks[0], dest.suffix.lower()
        )
        if real_ext != dest.suffix.lower():
            dest = dest.with_suffix(real_ext)

        progress_cb(95, "Saving…")
        with open(dest, "wb") as f:
            for chunk in chunks:
                f.write(chunk)

        progress_cb(100, "Done ✓")
        return dest

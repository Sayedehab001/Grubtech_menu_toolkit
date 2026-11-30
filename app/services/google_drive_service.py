"""
Resolves Google Drive "share" links to real file bytes. Ported from the
original module-level functions, unchanged in behaviour.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

import requests

_GDRIVE_HOSTS = ("drive.google.com", "docs.google.com", "drive.usercontent.google.com")

_GDRIVE_ID_PATTERNS = (
    re.compile(r"/file/d/([a-zA-Z0-9_-]{10,})"),
    re.compile(r"/d/([a-zA-Z0-9_-]{10,})"),
    re.compile(r"[?&]id=([a-zA-Z0-9_-]{10,})"),
)


class GoogleDriveService:
    """Detects Google Drive share links and resolves them to direct file bytes."""

    @staticmethod
    def is_google_drive_url(url: str) -> bool:
        host = urlparse(url).netloc.lower()
        return any(h in host for h in _GDRIVE_HOSTS)

    @staticmethod
    def extract_file_id(url: str):
        for pattern in _GDRIVE_ID_PATTERNS:
            m = pattern.search(url)
            if m:
                return m.group(1)
        return None

    @classmethod
    def fetch_file(cls, url: str, session: "requests.Session", timeout: int = 30):
        """
        Resolve a Google Drive "share" link to its actual file bytes.

        Returns a streaming requests.Response positioned at the real file
        content, transparently handling the large-file "virus scan" warning
        page Google inserts before the real download link. Raises
        RuntimeError if no file id could be found or the link isn't
        resolvable (e.g. permission-gated).
        """
        file_id = cls.extract_file_id(url)
        if not file_id:
            raise RuntimeError(
                "Could not find a file ID in this Google Drive link. Make sure "
                "the link points to a single file (not a folder) and is shared "
                "as 'Anyone with the link'."
            )

        endpoint = "https://drive.google.com/uc"
        params = {"id": file_id, "export": "download"}
        resp = session.get(endpoint, params=params, stream=True, timeout=timeout)
        resp.raise_for_status()

        content_type = resp.headers.get("Content-Type", "")
        if "text/html" in content_type:
            html = resp.text

            m = re.search(r'href="(/uc\?export=download[^"]+confirm=[^"]+)"', html)
            if m:
                confirm_url = "https://drive.google.com" + m.group(1).replace("&amp;", "&")
                resp = session.get(confirm_url, stream=True, timeout=timeout)
                resp.raise_for_status()
            else:
                m = re.search(r"confirm=([0-9A-Za-z_-]+)", html)
                token = m.group(1) if m else None
                if not token:
                    for key, value in resp.cookies.items():
                        if key.startswith("download_warning"):
                            token = value
                            break
                if token:
                    params["confirm"] = token
                    resp = session.get(endpoint, params=params, stream=True, timeout=timeout)
                    resp.raise_for_status()

            content_type = resp.headers.get("Content-Type", "")
            if "text/html" in content_type:
                raise RuntimeError(
                    "Google Drive returned a web page instead of the file. The "
                    "file is likely not shared publicly ('Anyone with the link') "
                    "or the link is to a folder rather than a single file."
                )

        return resp


_CONTENT_TYPE_TO_EXT = {
    "image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png",
    "image/webp": ".webp", "image/gif": ".gif", "image/bmp": ".bmp",
    "image/tiff": ".tiff",
}

_MAGIC_SIGNATURES = (
    (b"\xff\xd8\xff", ".jpg"),
    (b"\x89PNG\r\n\x1a\n", ".png"),
    (b"GIF87a", ".gif"),
    (b"GIF89a", ".gif"),
    (b"BM", ".bmp"),
    (b"RIFF", ".webp"),   # WEBP files start with RIFF....WEBP
)


class ImageTypeSniffer:
    """Best-effort real image extension from response headers/bytes —
    needed because Google Drive (and some CDNs) don't send a trustworthy
    Content-Type header."""

    @staticmethod
    def sniff_extension(content_type: str, first_bytes: bytes, fallback: str) -> str:
        ct = (content_type or "").split(";")[0].strip().lower()
        if ct in _CONTENT_TYPE_TO_EXT:
            return _CONTENT_TYPE_TO_EXT[ct]
        for sig, ext in _MAGIC_SIGNATURES:
            if first_bytes.startswith(sig):
                if ext == ".webp" and first_bytes[8:12] != b"WEBP":
                    continue
                return ext
        return fallback

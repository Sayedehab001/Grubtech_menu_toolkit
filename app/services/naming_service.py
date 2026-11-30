"""File-naming helpers, ported 1:1 from the original module-level
functions into a stateless service class."""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from app.models import IMAGE_EXTS


class NamingService:
    """Turns arbitrary product names / URLs into safe local file names."""

    @staticmethod
    def sanitize_filename(name: str) -> str:
        name = name.strip()
        # Normalise typographic apostrophes/quotes to plain ASCII so
        # Windows/cv2 can handle the resulting path without mojibake errors.
        name = name.replace("\u2019", "'").replace("\u2018", "'")   # curly single quotes
        name = name.replace("\u201c", '"').replace("\u201d", '"')   # curly double quotes
        name = name.replace("\u00b4", "'").replace("\u0060", "'")   # acute accent / grave
        name = name.replace("\u00b8", ",")                          # cedilla-comma
        name = re.sub(r'[\\/*?:"<>|]', "_", name)                   # illegal on Windows
        name = re.sub(r"\s+", " ", name)
        return name[:180]

    @staticmethod
    def get_extension(url: str) -> str:
        path = url.split("?")[0]
        ext = Path(path).suffix.lower()
        return ext if ext in IMAGE_EXTS else ".jpg"


@dataclass
class RenameResult:
    """Outcome of a single file rename."""
    src: Path
    dest: Optional[Path]
    success: bool
    error: str = ""


class ImageRenameService:
    """Batch-renames images already on disk (e.g. just downloaded, or any
    folder of images) by adding a prefix and/or suffix to each file name,
    keeping the original extension. Pure Python — no Qt."""

    @staticmethod
    def build_new_name(original_stem: str, prefix: str = "", suffix: str = "") -> str:
        return f"{prefix}{original_stem}{suffix}"

    def rename_batch(
        self,
        files: list[Path],
        prefix: str = "",
        suffix: str = "",
    ) -> list[RenameResult]:
        """Renames every file in *files* in place (same folder), inserting
        *prefix* before and *suffix* after the existing file stem. Skips
        (and reports) files whose target name would collide with another
        file already on disk. Returns one RenameResult per input file."""
        prefix = prefix or ""
        suffix = suffix or ""
        results: list[RenameResult] = []

        for src in files:
            if not prefix and not suffix:
                results.append(RenameResult(src=src, dest=src, success=True))
                continue
            try:
                if not src.exists():
                    raise FileNotFoundError(f"File not found:\n{src}")
                new_name = self.build_new_name(src.stem, prefix, suffix) + src.suffix
                dest = src.with_name(new_name)
                if dest.exists() and dest != src:
                    raise FileExistsError(f"Target file already exists:\n{dest}")
                if dest != src:
                    src.rename(dest)
                results.append(RenameResult(src=src, dest=dest, success=True))
            except Exception as exc:
                results.append(RenameResult(src=src, dest=None, success=False, error=str(exc)))

        return results

"""Recursive directory-of-images tree scanning."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from app.logging_config import get_logger
from app.models import IMAGE_EXTS

log = get_logger("directory_tree")


class DirectoryTreeService:
    def build_tree(self, root: Path) -> dict:
        """Recursively build a nested dict representing the directory tree.
        Leaf values are file Path objects; sub-dirs are nested dicts."""
        tree: dict = {}
        try:
            entries = sorted(root.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except PermissionError:
            return tree
        for entry in entries:
            if entry.is_dir():
                subtree = self.build_tree(entry)
                if subtree is not None:      # include even empty dirs
                    tree[entry.name] = subtree
            elif entry.suffix.lower() in IMAGE_EXTS:
                tree[entry.name] = entry
        return tree

    @staticmethod
    def flatten_file_names(tree: dict) -> list[str]:
        names: list[str] = []
        for name, value in tree.items():
            if isinstance(value, dict):
                names.extend(DirectoryTreeService.flatten_file_names(value))
            else:
                names.append(name)
        return names

    @staticmethod
    def write_file_list(root: Path, output_path: Optional[Path] = None, recursive: bool = True) -> Path:
        """Scan *root* for image files and write their names (sorted,
        one per line) to a manifest .txt file — a plain record of every
        image that's in the folder, handy for a QA pass or for pasting
        into a ticket. Defaults to '<root>/image_list.txt' when
        *output_path* isn't given. Returns the path written to."""
        if recursive:
            tree = DirectoryTreeService().build_tree(root)
            names = DirectoryTreeService.flatten_file_names(tree)
        else:
            names = [
                p.name for p in root.iterdir()
                if p.is_file() and p.suffix.lower() in IMAGE_EXTS
            ]

        names = sorted(set(names), key=str.lower)
        output_path = output_path or (root / "image_list.txt")
        output_path.write_text("\n".join(names), encoding="utf-8")
        log.info("Wrote image manifest (%d file name(s)) to %s", len(names), output_path)
        return output_path

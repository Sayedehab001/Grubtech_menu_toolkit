"""
Plain data containers shared by every service. Keeping these separate
from the services themselves avoids circular imports and gives the GUI
layer one place to import types from.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp", ".tiff"}


@dataclass
class Product:
    """An image-source product — the shape used by DownloadService.
    Equivalent to the old {'nameEn': ..., 'mediaFiles': [...]} dicts."""
    name_en: str
    media_files: list[str] = field(default_factory=list)
    category: str = ""    # optional — only populated when the source
                           # actually knows a category (e.g. the grubtech
                           # menu API); "" elsewhere.

    @property
    def primary_url(self) -> Optional[str]:
        return self.media_files[0] if self.media_files else None

    @classmethod
    def from_dict(cls, d: dict) -> "Product":
        return cls(
            name_en=d.get("nameEn", ""),
            media_files=list(d.get("mediaFiles", [])),
            category=d.get("category", ""),
        )

    def to_dict(self) -> dict:
        return {"nameEn": self.name_en, "mediaFiles": self.media_files, "category": self.category}


@dataclass
class MenuItem:
    """One product on a delivery-platform menu page (Glovo / Uber Eats).
    This is the *old* shape the app already understood — unchanged, so
    the existing 'MenuItems' sheet export keeps working exactly as before.
    """
    name: str
    description: str = ""
    price: object = ""            # number or "" — kept loose, mirrors the original code
    category: str = ""
    modifier_groups: list[str] = field(default_factory=list)   # group *names* only

    @classmethod
    def from_dict(cls, d: dict) -> "MenuItem":
        return cls(
            name=d.get("name", ""),
            description=d.get("description", ""),
            price=d.get("price", ""),
            category=d.get("category", ""),
            modifier_groups=list(d.get("modifier_groups", [])),
        )

    def to_dict(self) -> dict:
        return {
            "name": self.name, "description": self.description, "price": self.price,
            "category": self.category, "modifier_groups": self.modifier_groups,
        }


@dataclass
class ModifierOption:
    """A single selectable modifier, e.g. 'Entrante: Alga Wakame' — 3,50."""
    name: str
    price: object = ""    # float when parseable, otherwise the raw string


@dataclass
class ModifierGroup:
    """A modifier group, e.g. '¿Quieres un entrante?', holding its options."""
    name: str
    options: list[ModifierOption] = field(default_factory=list)


@dataclass
class ItemModifiers:
    """The detailed modifier breakdown for one menu item, scraped from a
    saved Glovo product-modal HTML page (the new, detailed format)."""
    item_name: str
    item_price: object = ""
    groups: list[ModifierGroup] = field(default_factory=list)


class ExportFormat(str, Enum):
    """Which sheet(s) the user wants written on export — this is the
    'depends on my choice' switch: Old, New, or Both."""
    OLD = "old"
    NEW = "new"
    BOTH = "both"

    @property
    def wants_old(self) -> bool:
        return self in (ExportFormat.OLD, ExportFormat.BOTH)

    @property
    def wants_new(self) -> bool:
        return self in (ExportFormat.NEW, ExportFormat.BOTH)

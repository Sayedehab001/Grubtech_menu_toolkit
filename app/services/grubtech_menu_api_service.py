"""
Fast, *complete* extraction for grubtech's own menu-preview app
(e.g. https://menu-preview.grubtech.io/menu-translated/?menuId=...&locale=en-us).

Why this exists
----------------
HtmlProductExtractorService.extract_from_url() has to launch a headless
browser for this page because the raw HTML is just a React bootstrap
shell — the real content is client-rendered. That works, but it only
sees whatever ended up mounted in the DOM after render, which is a
lossy view of the menu: on a 43-item menu it was only finding 36 images.

The preview app itself is just a thin viewer over one JSON menu payload
fetched from grubtech's API:
    GET https://tfeq3b4qa7.execute-api.eu-west-2.amazonaws.com/prod-v2/test/menus/{menuId}
Going straight to that JSON is faster (no browser launch), doesn't need
Playwright installed at all, and is complete — every item is listed
explicitly in the payload, nothing depends on what happened to render.

One wrinkle: the same dish can appear more than once in the payload —
once per category it's listed under (e.g. "Chicken Biryani" shows up
under both "Signature Dishes" and "Biryani's") as separate item ids
that share the exact same imageUrl. We de-duplicate by imageUrl so
every distinct picture is still returned exactly once, however many
categories reference it.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse

import requests

from app.logging_config import get_logger
from app.models import Product

API_URL_TEMPLATE = "https://tfeq3b4qa7.execute-api.eu-west-2.amazonaws.com/prod-v2/test/menus/{menu_id}"

# grubtech menu ids are 24-char hex Mongo ObjectIds, e.g. 5fffd51de0601639011f5102
_MENU_ID_RE = re.compile(r"^[0-9a-fA-F]{24}$")

# Candidate keys grubtech's payload might use to name the category an
# item belongs to. Tried in order; the first that resolves to a
# non-empty string wins. Some of these may be translation objects (the
# same {"translations": {...}} shape as item/menu names), handled below.
_CATEGORY_KEYS = ("categoryName", "category", "sectionName", "menuCategoryName", "parentCategoryName")

ProgressCallback = Callable[[str], None]

log = get_logger("grubtech_api")


@dataclass
class DuplicateItem:
    """One item that was skipped because it's the same picture as an
    item already added — i.e. the same dish listed again under a
    second (or third...) category."""
    name: str
    category: str
    first_seen_category: str


@dataclass
class MissingImageItem:
    """One item in the menu payload that has no imageUrl at all, so no
    picture could be downloaded for it."""
    name: str
    category: str


@dataclass
class MenuExtractionReport:
    """Everything worth telling the user about beyond the plain product
    list: duplicate items (same dish, multiple categories) and items
    with no image in the source data."""
    duplicates: list[DuplicateItem] = field(default_factory=list)
    missing_images: list[MissingImageItem] = field(default_factory=list)

    @property
    def has_issues(self) -> bool:
        return bool(self.duplicates or self.missing_images)


class GrubtechMenuApiService:
    """Recognises grubtech menu-preview links and, when matched, reads
    the underlying menu JSON directly instead of rendering the page."""

    # ── URL recognition ──────────────────────────────────────────────

    @staticmethod
    def matches(url: str) -> bool:
        return GrubtechMenuApiService.extract_menu_id(url) is not None

    @staticmethod
    def extract_menu_id(url: str) -> Optional[str]:
        """Pulls the menu id out of either:
          - a menu-preview.grubtech.io URL's ?menuId=... query param, or
          - a direct .../menus/<menuId> API URL.
        Returns None if the URL doesn't contain a recognisable menu id.
        """
        try:
            parsed = urlparse(url)
        except ValueError:
            return None

        candidate = (parse_qs(parsed.query).get("menuId") or [None])[0]
        if not candidate:
            m = re.search(r"/menus/([0-9a-fA-F]{24})\b", parsed.path)
            if m:
                candidate = m.group(1)

        if candidate and _MENU_ID_RE.match(candidate):
            return candidate
        return None

    @staticmethod
    def _extract_locale(url: str) -> str:
        qs = parse_qs(urlparse(url).query)
        raw = (qs.get("locale") or ["en-US"])[0]
        # grubtech URLs use lowercase locales (en-us); the payload's
        # translation keys use mixed case (en-US) — normalise so lookups hit.
        if "-" in raw:
            lang, _, region = raw.partition("-")
            return f"{lang.lower()}-{region.upper()}"
        return raw

    # ── payload access ───────────────────────────────────────────────

    def fetch_menu(self, menu_id: str, timeout: int = 30) -> dict:
        api_url = API_URL_TEMPLATE.format(menu_id=menu_id)
        resp = requests.get(api_url, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        return resp.json()

    @staticmethod
    def _get_translation(translations_obj: Optional[dict], locale: str, fallback: str) -> str:
        if not translations_obj:
            return fallback
        translations = translations_obj.get("translations") or {}
        if translations.get(locale):
            return translations[locale]
        if translations.get("en-US"):
            return translations["en-US"]
        for value in translations.values():
            if value:
                return value
        return fallback

    def _get_category(self, item: dict, locale: str) -> str:
        """Best-effort category name for *item*, tried against several
        possible payload shapes since grubtech's own key isn't
        documented. Returns "" if none of them resolve — callers must
        cope with an unknown category rather than fail."""
        for key in _CATEGORY_KEYS:
            val = item.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
            if isinstance(val, dict):
                resolved = self._get_translation(val, locale, fallback="")
                if resolved:
                    return resolved
        return ""

    # ── public entry point ───────────────────────────────────────────

    def extract_products(
        self, url: str, progress_cb: Optional[ProgressCallback] = None,
    ) -> tuple[str, list[Product], MenuExtractionReport]:
        """Given a grubtech menu-preview URL, returns
        (menu_name, products, report):

        - *products* has exactly one Product per distinct image,
          de-duplicated by imageUrl across every category listing that
          references it.
        - *report* lists what got left out and why: items skipped as
          duplicates (with the item name and the category each
          occurrence was found in), and items that had no imageUrl at
          all in the payload. Every one of these is also written to the
          app log (see app.logging_config) as it's found.

        Raises ValueError if *url* isn't a recognisable grubtech menu
        link, or requests.HTTPError if the API call fails."""
        progress_cb = progress_cb or (lambda msg: None)

        menu_id = self.extract_menu_id(url)
        if not menu_id:
            raise ValueError("Couldn't find a menuId in that URL.")
        locale = self._extract_locale(url)

        progress_cb(f"Fetching menu payload ({menu_id})…")
        data = self.fetch_menu(menu_id)

        menu_name = self._get_translation(data.get("name"), locale, fallback=menu_id)
        log.info("Extracting menu %r (id=%s, locale=%s)", menu_name, menu_id, locale)

        seen_by_url: dict[str, tuple[str, str]] = {}   # imageUrl -> (name, category)
        products: list[Product] = []
        report = MenuExtractionReport()

        for item in data.get("items", []):
            if item.get("type") != "ITEM":
                continue

            name = self._get_translation(item.get("name"), locale, fallback=item.get("id", "item"))
            category = self._get_category(item, locale)
            image_url = (item.get("imageUrl") or "").strip()

            if not image_url:
                report.missing_images.append(MissingImageItem(name=name, category=category))
                log.warning(
                    "Missing image: item %r in category %r has no imageUrl in the menu payload.",
                    name, category or "(unknown category)",
                )
                continue

            if image_url in seen_by_url:
                first_name, first_category = seen_by_url[image_url]
                report.duplicates.append(
                    DuplicateItem(name=name, category=category, first_seen_category=first_category)
                )
                log.info(
                    "Duplicate item skipped: %r also appears in category %r "
                    "(already added under category %r).",
                    name, category or "(unknown category)", first_category or "(unknown category)",
                )
                continue

            seen_by_url[image_url] = (name, category)
            products.append(Product(name_en=name, media_files=[image_url], category=category))

        progress_cb(f"✓ Found {len(products)} unique item image(s) in the menu payload.")
        if report.duplicates:
            progress_cb(
                f"⚠ {len(report.duplicates)} duplicate item(s) skipped "
                f"(same dish listed under more than one category)."
            )
        if report.missing_images:
            progress_cb(f"⚠ {len(report.missing_images)} item(s) have no image in the menu payload.")

        log.info(
            "Extraction done: %d product(s), %d duplicate(s), %d missing image(s).",
            len(products), len(report.duplicates), len(report.missing_images),
        )
        return menu_name, products, report

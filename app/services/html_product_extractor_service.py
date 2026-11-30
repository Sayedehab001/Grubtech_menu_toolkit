"""
Parses a menu into Product(name, image url/path) pairs — the source used
by the Download tab's "HTML File" and "Menu URL" modes. This is about
*images*; menu-item metadata (price/category/modifiers) lives in
app.services.menu instead.

Two entry points:
  - extract(source)        parses a saved HTML file on disk (Glovo / a
                            generic 'ls-menu-item-details' layout / Uber
                            Eats / grubtech "Save As" pages). Image <img>
                            src attributes on these pages are frequently
                            *relative paths* into a companion "_files"
                            folder saved alongside the HTML — those are
                            resolved against the HTML's own directory.
  - extract_from_url(url)  renders a *live* menu page with a headless
                            browser first (the grubtech preview app, for
                            example, is a client-rendered React app whose
                            raw HTML is just a JS bootstrap shell) and
                            then runs the exact same parsing strategies
                            against the rendered DOM. Because the page
                            renders for real, <img> src attributes come
                            back as genuine https:// CDN URLs instead of
                            dead local paths, so every image resolves.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional

from app.models import Product


class HtmlProductExtractorService:
    # ── public entry points ────────────────────────────────────────────

    def extract(self, source: str) -> list[Product]:
        """Parse a saved HTML file on disk."""
        with open(source, encoding="utf-8", errors="ignore") as f:
            html = f.read()
        html_dir = Path(source).parent
        return self._extract_from_html(html, html_dir)

    def extract_from_url(
        self,
        url: str,
        wait_selector: str = ".ls-menu-item-details, .ls-menu-item, [data-testid^='store-item-']",
        timeout_ms: int = 25000,
        progress_cb=None,
    ) -> list[Product]:
        """Render *url* with a headless browser and parse the resulting
        DOM. Use this for live JS-rendered menu pages (e.g. grubtech's
        menu-preview app) where a plain HTTP GET would only return an
        empty app shell. Raises RuntimeError with an install hint if
        Playwright isn't available."""
        progress_cb = progress_cb or (lambda msg: None)
        html = self._render_with_playwright(url, wait_selector, timeout_ms, progress_cb)
        return self._extract_from_html(html, html_dir=None)

    # ── shared parsing core ─────────────────────────────────────────────

    def _extract_from_html(self, html: str, html_dir: Optional[Path]) -> list[Product]:
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            raise RuntimeError(
                "BeautifulSoup4 is required for HTML parsing.\n"
                "Install it with:  pip install beautifulsoup4"
            )

        soup = BeautifulSoup(html, "html.parser")

        for strategy in (
            self._glovo_cards, self._menu_item_details, self._ubereats_cards, self._image_recipe_fallback,
        ):
            products = strategy(soup, html_dir)
            if products:
                return products
        return []

    # ── headless rendering ───────────────────────────────────────────────

    @staticmethod
    def _render_with_playwright(url: str, wait_selector: str, timeout_ms: int, progress_cb) -> str:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise RuntimeError(
                "Playwright is required for live-URL extraction.\n"
                "Install it with:\n"
                "    pip install playwright\n"
                "    playwright install chromium"
            )

        progress_cb("Launching headless browser…")
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(
                    user_agent=(
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                    )
                )
                progress_cb("Loading page…")
                page.goto(url, wait_until="networkidle", timeout=timeout_ms)
                try:
                    progress_cb("Waiting for menu items to render…")
                    page.wait_for_selector(wait_selector, timeout=timeout_ms)
                except Exception:
                    # Selector never showed up — fall through anyway and
                    # let _extract_from_html decide (it'll just return []
                    # if nothing matches, same as a bad local file).
                    pass
                # Give any lazy-loaded <img> a moment to populate their
                # real src (many storefronts swap in the CDN URL only
                # once the element scrolls into view / after mount).
                page.wait_for_timeout(1000)
                html = page.content()
            finally:
                browser.close()
        return html

    # ── strategies ──────────────────────────────────────────────────────

    @staticmethod
    def _resolve_local(html_dir: Optional[Path], raw_src: str):
        if not html_dir or not raw_src:
            return None
        local_path = (html_dir / raw_src.lstrip("./").replace("/", os.sep)).resolve()
        return str(local_path) if local_path.exists() else None

    def _glovo_cards(self, soup, html_dir: Optional[Path]) -> list[Product]:
        cards = soup.find_all("div", class_=re.compile(r"ListItem_pintxo-list-item__"))
        products, seen = [], set()
        for card in cards:
            img = card.find("img")
            if not img:
                continue
            name = img.get("alt", "").strip()
            if not name or name in seen:
                continue
            raw_src = img.get("src", "")
            img_url = raw_src if raw_src.startswith(("http://", "https://")) else self._resolve_local(html_dir, raw_src)
            if not img_url:
                continue
            seen.add(name)
            products.append(Product(name_en=name, media_files=[img_url]))
        return products

    def _menu_item_details(self, soup, html_dir: Optional[Path]) -> list[Product]:
        blocks = soup.find_all(class_=re.compile(r"\bls-menu-item-details\b"))
        products, seen = [], set()
        for block in blocks:
            h6 = block.find("h6")
            if not h6:
                continue
            name = h6.get_text(strip=True)
            if not name:
                continue

            img, node = None, block
            for _ in range(6):
                if node is None:
                    break
                img = node.find("img")
                if img:
                    break
                node = node.parent
            if img is None:
                continue

            raw_src = img.get("src") or img.get("data-src") or ""
            if not raw_src:
                continue
            img_url = raw_src if raw_src.startswith(("http://", "https://")) else self._resolve_local(html_dir, raw_src)
            if not img_url or name in seen:
                continue
            seen.add(name)
            products.append(Product(name_en=name, media_files=[img_url]))
        return products

    def _ubereats_cards(self, soup, html_dir: Optional[Path]) -> list[Product]:
        cards = soup.find_all(attrs={"data-testid": re.compile(r"^store-item-")})
        products, seen = [], set()
        for card in cards:
            img = card.find("img")
            if not img:
                continue
            name = img.get("alt", "").strip()
            if not name:
                continue
            raw_src = img.get("src", "")
            img_url = None
            if raw_src.startswith(("http://", "https://")):
                img_url = raw_src
            elif raw_src:
                img_url = self._resolve_local(html_dir, raw_src)
            if img_url is None:
                source_tag = card.find("source")
                if source_tag and source_tag.get("srcset"):
                    img_url = source_tag["srcset"].split()[0].strip()
            if not img_url or name in seen:
                continue
            seen.add(name)
            products.append(Product(name_en=name, media_files=[img_url]))
        return products

    def _image_recipe_fallback(self, soup, html_dir: Optional[Path]) -> list[Product]:
        products, seen = [], set()
        for img in soup.find_all("img", src=re.compile(r"IMAGE_RECIPE", re.I)):
            raw_src = img.get("src", "")
            img_url = raw_src if raw_src.startswith(("http://", "https://")) else self._resolve_local(html_dir, raw_src)
            if not img_url:
                continue
            name = ""
            parent = img.parent
            for _ in range(8):
                if parent is None:
                    break
                for tag in ("p", "h1", "h2", "h3", "h4", "span"):
                    el = parent.find(tag)
                    if el:
                        candidate = el.get_text(strip=True)
                        if candidate and len(candidate) > 3 and not re.match(
                            r"^[\d,.\s]+(?:SAR|€|\$|﷼)?$", candidate
                        ):
                            name = candidate
                            break
                if name:
                    break
                parent = parent.parent
            if not name or name in seen:
                continue
            seen.add(name)
            products.append(Product(name_en=name, media_files=[img_url]))
        return products

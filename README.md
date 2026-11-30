<<<<<<< HEAD
# Sla7 El Contet — Toolkit

This is your original single-file `image_downloader.py` script, rebuilt
as a proper OOP package with a clear service layer, plus the new Glovo
modifier export.

## "Microservices" — what that means for a desktop app

A literal network-microservices split (separate processes/containers
talking over HTTP) doesn't fit a single-user desktop GUI tool. What's
been done instead is the practical equivalent: every piece of real logic
(downloading, resizing, scraping, exporting) lives in its own small,
single-responsibility, Qt-free class under `app/services/`. Each one:

- has no dependency on the GUI or on any other service,
- can be imported and used standalone (from a script, a test, a future
  CLI, or wrapped behind an actual HTTP endpoint later with zero
  rewriting),
- is unit-testable in isolation (see the ad-hoc tests run during
  development — happy to add real `pytest` files if useful).

The `gui/` package is a thin PySide6 layer: every tab just builds
widgets and calls into `app/services/*`. If you ever do want this split
into literal microservices (e.g. a scraping service + an export service
behind an API for a team to share), this structure is what makes that
a small step rather than a rewrite.

## Project layout

```
main.py                          entry point — python main.py
app/
  models.py                      Product, MenuItem, ModifierGroup, ModifierOption,
                                  ItemModifiers, ExportFormat
  services/
    naming_service.py            filename sanitizing / extension guessing
    google_drive_service.py      Drive share-link resolution + image-type sniffing
    image_download_service.py    single-image download/copy (used by DownloadTab)
    image_resize_service.py      OpenCV batch resize (used by ResizeTab)
    directory_tree_service.py    recursive image-folder scan (used by BrowserTab)
    json_catalog_service.py      reads nameEn/mediaFiles JSON catalogs
    excel_catalog_service.py     reads a product-catalog .xlsx (name + image URL cols)
    html_product_extractor_service.py   saved-page -> Product (image) extraction
    menu/
      glovo_item_extractor.py    OLD, unchanged: items from Glovo's embedded JSON
      ubereats_item_extractor.py items from Uber Eats' embedded JSON
      glovo_modifier_extractor.py   NEW: detailed modifiers from a Glovo modal page
      menu_extraction_service.py    facade — platform auto-detect + both extractors
    export/
      legacy_menu_sheet_exporter.py   OLD, unchanged: fills the 'MenuItems' sheet
      modifier_sheet_exporter.py      NEW: fills a fresh 'Modifiers (Detailed)' tab
      menu_export_service.py          facade — Old / New / Both, one output file
gui/
  main_window.py, theme.py, common.py, workers.py, widgets.py
  tabs/
    download_tab.py, menu_sheet_tab.py, resize_tab.py, browser_tab.py
```

## Install

```bash
pip install -r requirements.txt
python main.py
```

## What's new: Glovo modifier export

### The problem this solves

The old code could already read a saved Glovo menu page and pull out
each item's **modifier *group* names** (e.g. "¿Quieres un entrante?")
from the page's embedded JSON — but not the individual modifiers or
their prices. That's because Glovo only loads that detail when a
shopper actually opens a product's modal; it isn't in the page's
initial JSON payload at all.

### The new scraper

`GlovoModifierExtractor` (`app/services/menu/glovo_modifier_extractor.py`)
reads a **saved product-modal HTML page** (one per item — save the page
after opening that item's modifier popup) and walks the DOM in reading
order, using the class names you described:

- `pintxo-typography-title3` → a modifier **group** name
- `pintxo-typography-body1` → a modifier **name**
- the next `<div>` after a modifier name whose text looks like a price
  (e.g. `3,50`, `+3,50 €`) → that modifier's **price**

This walk is deliberately structure-agnostic (it doesn't assume an exact
parent/child relationship) so it should tolerate Glovo nesting things
slightly differently per item, as long as group → modifier → price
appear in that reading order. It's been verified against a hand-built
sample page using exactly your class names and produces correct groups/
prices (see the worked example below).

**I don't have a real saved Glovo modal page to test against**, so
treat this as a strong first pass rather than guaranteed-correct. If it
mis-parses a real page, send me one saved page and I'll adjust
`_TITLE_CLASS_RE` / `_MODIFIER_CLASS_RE` / `_looks_like_price` in that
one file — nothing else needs to change.

### Using it (Menu Sheet tab)

1. **Menu HTML** — saved Glovo/Uber Eats menu-listing page → gives items
   (name, price, category, description) exactly as before.
2. **Glovo Modifier Pages** (new panel) — add one or more saved
   product-modal HTML pages (one per item whose modifiers you want).
   Click **Extract Modifiers** to preview them (Item → Group →
   Modifier → Price tree).
3. **Format**: choose **Old** (fills `MenuItems` only, exactly as
   before), **New** (fills a new `Modifiers (Detailed)` tab only), or
   **Both** (does both, into the same output file). Neither format ever
   deletes or edits the other's sheet, or any other sheet already in
   your template (e.g. a `Restaurant` tab).

### New sheet's columns

Matched to the `Restaurant`-sheet layout you supplied
(`new.xlsx`): `Category Name, Category ID, Menu Item Name, Menu Item ID,
Menu Item External ID, Menu Item Description, Menu Item Price, Modifier
Group Name, Modifier Group ID, Modifier Name, Modifier ID, Modifier
External ID, Modifier Price, Sub-Modifier Group Name, Sub-Modifier Group
ID, Sub-Modifier Name, Sub-Modifier ID, Sub-Modifier External ID,
Sub-Modifier Price`.

Only the non-ID columns are filled in (Glovo's storefront doesn't expose
internal POS/category IDs or sub-modifiers) — the ID/Sub-Modifier
columns are left blank rather than guessed at, so the sheet drops
straight into a system expecting that exact header row.

Verified against your actual `new.xlsx`: exporting with **Both** leaves
the existing `Restaurant` sheet byte-for-byte identical and adds
`Modifiers (Detailed)` as a new tab alongside it.

## Everything else

Download tab, Resize tab, and Browser tab behave exactly as before —
they were ported to call the new services but no functionality changed.

## New: duplicate / missing-image logging

Every extraction path that can produce duplicate items or items with no
picture now logs it (see `app/logging_config.py` — a rotating log file
under a real per-user data folder, e.g. `%LOCALAPPDATA%\MenuToolkit\logs`
on Windows) and surfaces a summary in the GUI:

- **Menu URL (grubtech API)** — `GrubtechMenuApiService` returns a
  `MenuExtractionReport` alongside the products: every duplicate item
  (same dish, listed again under a second category) with both category
  names, and every item that had no `imageUrl` in the payload. The
  Download tab pops this up after loading.
- **Menu Sheet tab** — after extracting items from a saved HTML page,
  duplicate item names are logged and shown in a popup, each with the
  category (or categories) they appear under.
- **Download tab** — if two different items sanitize to the same file
  name, the collision (and which suffix was assigned) is logged instead
  of silently happening. Any image that fails to download is logged and
  summarized at the end as a missing image, with the item's category
  when known.

## New: image-name manifest export

`DirectoryTreeService.write_file_list(folder)` scans a folder for image
files and writes their names (sorted, one per line) to
`<folder>/image_list.txt`. The Download tab writes this automatically
into the output folder after every batch finishes; the Browser tab has
an "Export List to .txt" button to do the same for any folder you're
browsing.

## Packaging with PyInstaller

```bash
pip install -r requirements.txt -r requirements-dev.txt
pyinstaller menu_toolkit.spec
```

Output lands in `dist/MenuToolkit/`. A few things `menu_toolkit.spec`
and `main.py`/`app/runtime_paths.py` already take care of:

- Logs, the image-name manifest, and downloaded images all go to a real
  writable per-user folder — never inside the PyInstaller temp bundle,
  which is read-only-ish and wiped after the app closes.
- `gui/main_window.py`'s auto-detect of a `Payload.json`/`.html`/`.xlsx`
  sitting next to the app looks next to the actual `.exe` when frozen,
  not inside the bundle.
- A global exception hook logs any crash to the log file — important
  once the build is windowed (`console=False`), since there's no
  console left for a traceback to print to.
- The "Menu URL" source mode's Playwright fallback (for menu links that
  aren't grubtech's own API) still needs `playwright install chromium`
  run once on the target machine — PyInstaller can't bundle a browser
  for you. See the comments in `menu_toolkit.spec` for details.
#   G r u b t e c h _ m e n u _ t o o l k i t  
 
=======
# Grubtech_menu_toolkit
>>>>>>> 8b6e6a621f717fa1aa2d7ab46a69f21c6ac25d41

"""
Thin PySide6 layer. Every tab is a QWidget that only talks to
`app.services.*` classes for actual work — no scraping, file I/O, or
image-processing logic lives here.
"""

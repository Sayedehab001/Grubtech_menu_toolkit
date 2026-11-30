"""
Core, GUI-independent business logic.

Everything under `app/` is a plain-Python "service" — no PySide6 imports
anywhere in this package. Each service is a small, single-purpose class
that can be unit-tested, reused from a CLI, or wrapped behind an HTTP
endpoint without touching the desktop app. The `gui/` package is a thin
Qt layer that only calls into these services.
"""

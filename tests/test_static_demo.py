"""Guardrail test for the static GitHub Pages demo.

This test does not require Docker, a browser, or a Gemini key. It only reads
``demo/index.html`` as text and asserts that the public static artifact never
regains a backend, Socket.IO, access-key header, or Gemini-key coupling. It
also checks that the required Static Demo Mode disclosure is present.
"""

from pathlib import Path

DEMO_FILE = Path(__file__).resolve().parents[1] / "demo" / "index.html"

# These markers check for functional coupling (actual code), not prose that
# merely explains what the static demo intentionally does not do.
FORBIDDEN_MARKERS = (
    "<script src",  # no external CDN scripts (e.g. Socket.IO client)
    "io(",  # no socket.io-client connection call
    "fetch(",
    "xmlhttprequest",
    "x-app-key",
    "gemini_api_key",
    "/api/v1",
    '"/chat"',
    "'/chat'",
)


def _read_demo_html() -> str:
    assert DEMO_FILE.exists(), f"Static demo file is missing: {DEMO_FILE}"
    return DEMO_FILE.read_text(encoding="utf-8")


def test_static_demo_file_exists():
    _read_demo_html()


def test_static_demo_has_no_backend_or_secret_coupling():
    html = _read_demo_html().lower()
    for marker in FORBIDDEN_MARKERS:
        assert marker not in html, f"Static demo must not contain functional marker '{marker}'"


def test_static_demo_discloses_it_is_a_simulation():
    html = _read_demo_html()
    assert "Static Demo Mode" in html
    assert "بدون أي طلب شبكة" in html or "لا يوجد أي اتصال بأي خادم" in html

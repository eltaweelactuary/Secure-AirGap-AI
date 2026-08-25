"""Guardrail test for the static GitHub Pages demo.

This test does not require Docker, a browser, or a Gemini key. It only reads
``demo/index.html`` as text and asserts that the public static artifact never
regains a backend, Socket.IO, access-key header, or Gemini-key coupling. It
also checks that the required Static Demo Mode disclosure is present.
"""

import re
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


def _external_urls(html):
    return set(re.findall(r'https?://[^\s"<>)]+', html))


def _anchor_urls(html):
    return set(re.findall(r'<a[^>]*href="([^"]+)"', html, flags=re.IGNORECASE))


def test_external_origins_appear_only_in_anchor_links():
    """The demo may LINK to GitHub, but must never LOAD anything off-site.

    FORBIDDEN_MARKERS above is a denylist of constructs and would not catch,
    say, a stylesheet <link> or an <img> pointing at a CDN. This is the
    positive form: every absolute URL on the page must be a user-clickable
    <a href>, never a resource the browser fetches on load.
    """
    html = _read_demo_html()
    loaded_off_site = sorted(_external_urls(html) - _anchor_urls(html))
    assert not loaded_off_site, (
        "the static demo must not load anything from a third-party origin "
        f"(links are fine, loads are not): {loaded_off_site}"
    )


def test_that_guard_would_catch_an_off_site_resource():
    """Prove the check above can fail; a guard never shown failing is decorative."""
    bad = '<link rel="stylesheet" href="https://cdn.example.com/x.css">'
    assert _external_urls(bad) - _anchor_urls(bad), "an off-site <link> must be detected"


def test_that_guard_permits_a_plain_github_link():
    ok = '<a href="https://github.com/owner/repo" rel="noopener">code</a>'
    assert not (_external_urls(ok) - _anchor_urls(ok))

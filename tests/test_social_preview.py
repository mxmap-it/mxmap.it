"""Social previews (#44): every public page has complete og/twitter tags, in its own
language, pointing to a committed 1200x630 image under 300 KB."""

import re
import struct
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = {
    "index.html": "it_IT",
    "statistiche.html": "it_IT",
    "report.html": "it_IT",
    "anomalie.html": "it_IT",
    "storia.html": "it_IT",
    "methodology.html": "it_IT",
    "eu-security/index.html": "en_GB",
}
REQUIRED_OG = [
    "og:title",
    "og:description",
    "og:image",
    "og:image:width",
    "og:image:height",
    "og:image:alt",
    "og:locale",
]


def meta(html: str, key: str) -> str | None:
    m = re.search(
        rf'<meta (?:property|name)="{re.escape(key)}" content="([^"]*)"', html
    )
    return m.group(1) if m else None


def png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG"
    return struct.unpack(">II", head[16:24])


@pytest.mark.parametrize("page,locale", PAGES.items())
def test_page_has_complete_social_tags(page, locale):
    html = (ROOT / page).read_text(encoding="utf-8")
    for key in REQUIRED_OG:
        assert meta(html, key), f"{page}: missing {key}"
    assert meta(html, "og:locale") == locale
    assert meta(html, "twitter:card") == "summary_large_image"
    assert meta(html, "twitter:image") == meta(html, "og:image")
    assert "MxMap.it —" not in meta(html, "og:title"), (
        "public brand is the Osservatorio"
    )


@pytest.mark.parametrize("page", PAGES)
def test_preview_image_is_1200x630_under_300kb(page):
    url = meta((ROOT / page).read_text(encoding="utf-8"), "og:image")
    assert url.startswith("https://mxmap.it/")
    img = ROOT / url.removeprefix("https://mxmap.it/")
    assert img.exists(), f"{page}: {img} not committed"
    assert png_size(img) == (1200, 630)
    assert img.stat().st_size < 300 * 1024

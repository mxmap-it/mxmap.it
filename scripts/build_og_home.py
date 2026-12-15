"""Anteprima social della home di mxmap.it (Open Graph 1200x630), dai KPI live.

Legge kpi.json (verificato da build_kpi.py) e scrive `og-home.png` alla root:
cosa misuriamo + sintesi dei risultati. Dipendenza opzionale Pillow
(`uv run --with pillow ...`), fuori dal percorso critico della nightly.
Esclude PA Centrale dagli estremi per scelta editoriale (CLAUDE.md, SPOTLIGHT).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
KPI = ROOT / "kpi.json"
OUT = ROOT / "og-home.png"

W, H = 1200, 630
BG = (14, 20, 33)
FG = (236, 239, 244)
MUT = (148, 160, 178)
US = (251, 146, 60)
NAT = (74, 222, 128)
LINE = (40, 50, 68)
IT_G, IT_W, IT_R = (0, 140, 69), (230, 230, 230), (205, 33, 42)
SPOTLIGHT_EXCLUDE = {"PA Centrale"}
SHORT = {
    "Previdenza e Assistenza Sociale": "Previdenza",
    "Gestori di pubblici servizi": "Servizi pubblici",
    "Ordini professionali e Camere": "Ordini e Camere",
    "Consorzi e Unioni di enti locali": "Consorzi e Unioni",
    "Welfare e politiche sociali": "Welfare",
}

FONTS = {
    "bold": ["C:/Windows/Fonts/segoeuib.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "regular": ["C:/Windows/Fonts/segoeui.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    for p in FONTS[kind]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def fit(d: ImageDraw.ImageDraw, text: str, kind: str, size: int, max_w: int, min_size: int = 24) -> ImageFont.FreeTypeFont:
    """Largest font <= size whose rendering of text fits max_w (never below min_size)."""
    while size > min_size and d.textlength(text, font=font(kind, size)) > max_w:
        size -= 1
    return font(kind, size)


def it_int(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def it_pct(x: float) -> str:
    return f"{round(x)}%"


def main() -> int:
    k = json.loads(KPI.read_text(encoding="utf-8"))
    n = k["totals"]["n_entities"]
    sov = k["sovereignty"]
    clusters = [
        c
        for c in k["by_cluster"]
        if c["cluster"] not in SPOTLIGHT_EXCLUDE and c["n_entities"] >= 100
    ]
    clusters.sort(key=lambda c: -c["usa_pct"])
    top = clusters[:5]

    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    pad = 56
    # Thumbnail-legible (#44): nothing under 24 px, secondary lines dropped.
    for i, col in enumerate((IT_G, IT_W, IT_R)):
        d.rectangle((pad + i * 34, 38, pad + i * 34 + 30, 44), fill=col)
    d.text((pad, 56), "OSSERVATORIO NAZIONALE SOVRANITÀ DIGITALE", font=font("bold", 25), fill=US)
    title = "Dove la PA italiana tiene la posta elettronica"
    d.text((pad, 92), title, font=fit(d, title, "bold", 48, W - 2 * pad), fill=FG)
    d.text((pad, 156), f"{it_int(n)} enti pubblici · analisi DNS quotidiana", font=font("regular", 28), fill=MUT)

    y = 222
    d.text((pad, y), it_pct(sov["extra_eu"]["pct"]), font=font("bold", 112), fill=US)
    d.text((pad, y + 130), "su provider extra-UE", font=font("bold", 27), fill=FG)
    d.text((pad, y + 170), f"{it_int(sov['extra_eu']['count'])} enti", font=font("regular", 26), fill=MUT)
    x2 = pad + 372
    d.text((x2, y), it_pct(sov["it"]["pct"]), font=font("bold", 112), fill=NAT)
    d.text((x2, y + 130), "su provider italiani", font=font("bold", 27), fill=FG)
    d.text((x2, y + 170), f"{it_int(sov['it']['count'])} enti", font=font("regular", 26), fill=MUT)

    d.text(
        (pad, y + 232),
        f"Europei {str(sov['eu_non_it']['pct']).replace('.', ',')}% · "
        f"non determinabili {str(sov['unknown']['pct']).replace('.', ',')}%",
        font=font("regular", 24),
        fill=MUT,
    )

    rx = 770
    d.line((rx - 28, 214, rx - 28, 520), fill=LINE, width=2)
    d.text((rx, 208), "Quota su provider USA", font=font("bold", 28), fill=FG)
    bar_w = 270
    for i, c in enumerate(top[:4]):
        yy = 260 + i * 66
        name = SHORT.get(c["cluster"], c["cluster"])
        d.text((rx, yy), name, font=fit(d, name, "regular", 26, bar_w), fill=FG)
        by = yy + 37
        d.rounded_rectangle((rx, by, rx + bar_w, by + 11), radius=5, fill=LINE)
        w = int(bar_w * c["usa_pct"] / 100)
        if w > 0:
            d.rounded_rectangle((rx, by, rx + w, by + 11), radius=5, fill=US)
        d.text((rx + bar_w + 14, yy + 16), it_pct(c["usa_pct"]), font=font("bold", 28), fill=US)

    d.line((pad, 544, W - pad, 544), fill=LINE, width=2)
    d.text((pad, 562), "Dati aperti CC BY-SA 4.0", font=font("regular", 26), fill=MUT)
    f_url = font("bold", 34)
    tw = d.textlength("mxmap.it", font=f_url)
    d.text((W - pad - tw, 556), "mxmap.it", font=f_url, fill=FG)

    im.save(OUT, optimize=True)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

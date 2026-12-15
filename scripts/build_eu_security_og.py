"""EU Security Map (#33): immagine di anteprima social (Open Graph 1200x630).

Legge eu-security/kpi.json (già verificato da build_eu_security_page.py) e
disegna `eu-security/og.png` con cosa misuriamo + sintesi dei risultati.
Dipendenza opzionale: Pillow (`uv run --with pillow ...`); non è richiesta dal
resto della pipeline.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
KPI = ROOT / "eu-security" / "kpi.json"
OUT = ROOT / "eu-security" / "og.png"

W, H = 1200, 630
BG = (14, 20, 33)
FG = (236, 239, 244)
MUT = (148, 160, 178)
US = (251, 146, 60)
NAT = (74, 222, 128)
LINE = (40, 50, 68)

FONT_CANDIDATES = {
    "bold": [
        "C:/Windows/Fonts/segoeuib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ],
    "regular": [
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ],
}


def font(kind: str, size: int) -> ImageFont.FreeTypeFont:
    for p in FONT_CANDIDATES[kind]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


def main() -> int:
    k = json.loads(KPI.read_text(encoding="utf-8"))
    n = k["n_entities"]
    unk = k["overall"]["unknown"]
    cls = n - unk
    us = k["overall"]["us"]
    nat = k["overall"]["national"]
    us_pct = round(100 * us / cls) if cls else 0
    nat_pct = round(100 * nat / cls) if cls else 0
    n_countries = len([c for c in k["countries"] if c["country"] != "EU"])
    top = [c for c in k["countries"] if c["ranking_eligible"]][:5]

    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    pad = 56

    # Thumbnail-legible (#44): title must fit, nothing under 22 px.
    def fit(text: str, kind: str, size: int, max_w: int, min_size: int = 22):
        while size > min_size and d.textlength(text, font=font(kind, size)) > max_w:
            size -= 1
        return font(kind, size)

    d.text((pad, 40), "EU SECURITY MAIL MAP", font=font("bold", 25), fill=US)
    title = "Where Europe's security bodies host their email"
    d.text((pad, 76), title, font=fit(title, "bold", 48, W - 2 * pad), fill=FG)
    sub = f"{n} police, intelligence, defence, border & cyber bodies · {n_countries} countries + EU"
    d.text((pad, 140), sub, font=fit(sub, "regular", 27, W - 2 * pad), fill=MUT)

    y = 196
    d.text((pad, y), f"{us_pct}%", font=font("bold", 104), fill=US)
    d.text((pad, y + 120), "on US providers", font=font("bold", 27), fill=FG)
    d.text((pad, y + 158), f"{us} bodies", font=font("regular", 25), fill=MUT)
    x2 = pad + 345
    d.text((x2, y), f"{nat_pct}%", font=font("bold", 104), fill=NAT)
    d.text((x2, y + 120), "national jurisdiction", font=font("bold", 27), fill=FG)
    d.text((x2, y + 158), f"{nat} bodies", font=font("regular", 25), fill=MUT)

    # US share by sector: 4 most exposed sectors, larger tiles
    fam_label = {
        "police": "Police",
        "defence": "Defence",
        "intelligence": "Intel",
        "border": "Border",
        "interior_justice": "Interior",
        "cyber": "Cyber",
        "civil_other": "Civil",
    }
    fams = []
    for fam, fk in k.get("by_family", {}).items():
        c_cls = fk["n_entities"] - fk["overall"]["unknown"]
        fams.append((round(100 * fk["overall"]["us"] / c_cls) if c_cls else 0, fam))
    fams.sort(key=lambda t: -t[0])
    cw, ch, gap = 152, 86, 10
    for i, (pct, fam) in enumerate(fams[:4]):
        cx = pad + i * (cw + gap)
        d.rounded_rectangle((cx, 412, cx + cw, 412 + ch), radius=12, fill=LINE)
        f_p = font("bold", 34)
        t = f"{pct}%"
        d.text((cx + (cw - d.textlength(t, font=f_p)) / 2, 420), t, font=f_p, fill=US)
        f_l = font("regular", 23)
        lab = fam_label.get(fam, fam)
        d.text((cx + (cw - d.textlength(lab, font=f_l)) / 2, 463), lab, font=f_l, fill=FG)

    rx = 770
    d.line((rx - 28, 200, rx - 28, 520), fill=LINE, width=2)
    d.text((rx, 194), "Highest US exposure", font=font("bold", 28), fill=FG)
    bar_w = 270
    for i, c in enumerate(top[:4]):
        yy = 246 + i * 66
        name = c.get("name", c["country"])
        d.text((rx, yy), name, font=fit(name, "regular", 26, bar_w), fill=FG)
        by = yy + 37
        d.rounded_rectangle((rx, by, rx + bar_w, by + 11), radius=5, fill=LINE)
        w = int(bar_w * c["us_exposure_pct"] / 100)
        if w > 0:
            d.rounded_rectangle((rx, by, rx + w, by + 11), radius=5, fill=US)
        d.text((rx + bar_w + 12, yy + 16), f"{c['us_exposure_pct']:.0f}%", font=font("bold", 28), fill=US)

    d.line((pad, 544, W - pad, 544), fill=LINE, width=2)
    d.text((pad, 562), "Open data CC BY-SA · weekly update", font=font("regular", 26), fill=MUT)
    url = "mxmap.it/eu-security"
    f_url = font("bold", 32)
    tw = d.textlength(url, font=f_url)
    d.text((W - pad - tw, 557), url, font=f_url, fill=FG)

    im.save(OUT, optimize=True)
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

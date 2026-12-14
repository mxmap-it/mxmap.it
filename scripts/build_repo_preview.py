"""Static GitHub social preview for the repository (1280x640, #43).

No numbers on purpose: the image is uploaded by hand (GitHub has no API for it),
so it must not go stale. Same palette and fonts as build_og_home.py.
Output: assets/brand/github-social-preview.png
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_og_home import BG, FG, IT_G, IT_R, IT_W, LINE, MUT, NAT, US, font  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "assets" / "brand" / "github-social-preview.png"
W, H, M = 1280, 640, 72


def main() -> int:
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    for i, c in enumerate((IT_G, IT_W, IT_R)):
        d.rectangle([M + i * 40, 64, M + i * 40 + 34, 71], fill=c)
    d.text((M, 96), "OSSERVATORIO NAZIONALE SOVRANITÀ DIGITALE", font=font("bold", 30), fill=US)
    d.text((M, 150), "Dove la PA italiana", font=font("bold", 72), fill=FG)
    d.text((M, 236), "tiene la posta elettronica", font=font("bold", 72), fill=FG)
    sub = font("regular", 32)
    d.text((M, 346), "~23.000 enti pubblici · provider reale da analisi DNS", font=sub, fill=MUT)
    d.text((M, 392), "Mappa della sicurezza europea · aggiornamento quotidiano", font=sub, fill=MUT)
    # legend dots: the three readings of the map
    x = M
    for label, c in (("extra-UE", US), ("italiani", NAT), ("non determinabili", MUT)):
        d.ellipse([x, 468, x + 22, 490], fill=c)
        d.text((x + 34, 462), label, font=font("regular", 28), fill=FG)
        x += 34 + d.textlength(label, font=font("regular", 28)) + 48
    d.line([M, 548, W - M, 548], fill=LINE, width=2)
    d.text((M, 566), "Open source · misura passiva · dati aperti CC BY-SA 4.0", font=font("regular", 28), fill=MUT)
    f = font("bold", 40)
    d.text((W - M - d.textlength("mxmap.it", font=f), 560), "mxmap.it", font=f, fill=FG)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    im.save(OUT, optimize=True)
    print(f"wrote {OUT.relative_to(ROOT)} ({W}x{H})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

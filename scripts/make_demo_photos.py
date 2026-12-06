"""Build the demo shops' sample photos (S23) from Wikimedia Commons.

Not part of the app or the tests: run it only to rebuild `backend/app/sites/demo_photos/`. It reads
`backend/app/sites/demo_photos/sources.json` (for each demo shop: the shop's photos and one photo per item, each a Commons
file title plus the alt text we show), looks every file up on Commons, keeps it ONLY if its licence is public domain,
CC0, CC BY or CC BY-SA (never NC / ND), downloads a 960 px rendition (a standard Commons thumbnail size: other sizes
are throttled), and writes two WebP files per photo (named -1200 and -480: at most 1200 px and 480 px wide; metadata
stripped) plus `manifest.json` (sizes, alt text and the credit line for each photo: title, author, licence, source
page). The demo pages show those credits in a "Photo credits" box.

    .venv/bin/python scripts/make_demo_photos.py [--cache <dir>]

Needs network access to commons.wikimedia.org and upload/thumb.wikimedia.org. Polite: one request at a time, a short
pause between downloads, a generic client name.
"""

import html
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backend" / "app" / "sites" / "demo_photos"
API = "https://commons.wikimedia.org/w/api.php"
UA = {"User-Agent": "DemoAssetFetcher/1.0 (small image download script)"}
ALLOWED = re.compile(r"^(cc0|public domain|pd|cc[- ]by(-sa)?[- ]\d)", re.I)
LARGE, SMALL = 1200, 480


def get(url: str) -> bytes:
    for attempt in range(5):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()
        except Exception:  # noqa: BLE001 - retried, then raised below
            time.sleep(5 * (attempt + 1))
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read()


def lookup(titles: list[str]) -> dict[str, dict]:
    """Commons facts for each title: rendition URL, licence, author, page."""
    found = {}
    for i in range(0, len(titles), 40):
        q = {"action": "query", "titles": "|".join(titles[i:i + 40]), "prop": "imageinfo", "format": "json",
             "iiprop": "url|extmetadata|size", "iiurlwidth": 960}
        data = json.loads(get(API + "?" + urllib.parse.urlencode(q)))
        norm = {n["to"]: n["from"] for n in data["query"].get("normalized", [])}
        for page in data["query"]["pages"].values():
            if "imageinfo" not in page:
                raise SystemExit(f"not on Commons: {page.get('title')}")
            ii = page["imageinfo"][0]
            md = ii["extmetadata"]
            licence = md.get("LicenseShortName", {}).get("value", "").strip()
            if not ALLOWED.match(licence) or re.search(r"\b(nc|nd)\b", licence, re.I):
                raise SystemExit(f"licence not allowed ({licence}): {page['title']}")
            author = html.unescape(re.sub(r"<[^>]+>", "", md.get("Artist", {}).get("value", ""))).strip()
            found[norm.get(page["title"], page["title"])] = {
                "url": ii.get("thumburl") or ii["url"], "license": licence, "author": re.sub(r"\s+", " ", author)[:120],
                "source": ii["descriptionurl"]}
        time.sleep(1)
    return found


def webp(img: Image.Image, width: int, quality: int) -> tuple[bytes, int, int]:
    if img.width > width:
        img = img.resize((width, round(img.height * width / img.width)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "WEBP", quality=quality, method=6)
    return buf.getvalue(), img.width, img.height


def main(args: list[str]) -> int:
    cache = Path(args[args.index("--cache") + 1]) if "--cache" in args else None
    sources = json.loads((OUT / "sources.json").read_text(encoding="utf-8"))
    titles = sorted({p["title"] for d in sources.values() for p in [*d["shop"], *d["items"].values()]})
    facts = lookup(titles)
    manifest = {}
    for demo, d in sources.items():
        folder = OUT / demo
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.webp"):
            old.unlink()
        credits: list[dict] = []
        made: dict[str, str] = {}  # title -> file stem, so a photo used twice in one shop is stored once

        def build(p: dict, stem: str) -> dict:
            t = p["title"]
            if t not in made:
                f = facts[t]
                key = re.sub(r"[^\w.-]", "_", t)[:150]
                raw = cache.joinpath(key).read_bytes() if cache and cache.joinpath(key).exists() else None
                if raw is None:
                    raw = get(f["url"])
                    time.sleep(1.2)
                    if cache:
                        cache.mkdir(parents=True, exist_ok=True)
                        cache.joinpath(key).write_bytes(raw)
                img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert("RGB")
                big, bw, bh = webp(img, LARGE, 72)
                small, sw, sh = webp(img, SMALL, 70)
                (folder / f"{stem}-{LARGE}.webp").write_bytes(big)
                (folder / f"{stem}-{SMALL}.webp").write_bytes(small)
                made[t] = stem
                name = re.sub(r"\.(jpe?g|png|webp|tiff?)$", "", t.removeprefix("File:"), flags=re.I)
                credits.append({"title": name, "author": f["author"], "license": f["license"], "source": f["source"],
                                "changes": "resized, converted to WebP"})
                sizes[t] = (bw, bh, sw, sh)
            bw, bh, sw, sh = sizes[t]
            return {"file": made[t], "alt": p["alt"], "large_w": bw, "large_h": bh, "small_w": sw, "small_h": sh}

        sizes: dict[str, tuple] = {}
        shop = [build(p, f"{demo}-s{i + 1}") for i, p in enumerate(d["shop"])]
        items = {name: build(p, f"{demo}-i{i + 1}") for i, (name, p) in enumerate(d["items"].items())}
        manifest[demo] = {"shop": shop, "items": items, "credits": credits}
        print(f"{demo:12} {len(made):3} photos")
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

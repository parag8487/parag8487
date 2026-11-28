#!/usr/bin/env python3
"""One-time: copy the brand logos the stack card uses into assets/icons.json.

    python scripts/vendor_icons.py

Logos come from Simple Icons (https://simpleicons.org), released under CC0.
Run this again after adding a skill to ICONS in generate.py.
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generate import ASSETS, ICONS  # noqa: E402

VERSION = "16.37.0"  # pinned Simple Icons release
CDN = f"https://cdn.jsdelivr.net/npm/simple-icons@{VERSION}"


def get(path: str) -> bytes:
    with urllib.request.urlopen(f"{CDN}/{path}", timeout=30) as r:
        return r.read()


def main() -> None:
    meta = {i["slug"]: i["hex"] for i in json.loads(get("data/simple-icons.json"))}
    out = {}
    for slug in sorted(set(ICONS.values())):
        svg = get(f"icons/{slug}.svg").decode()
        out[slug] = {"d": re.search(r' d="([^"]+)"', svg).group(1), "hex": meta[slug]}
    (ASSETS / "icons.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"vendored {len(out)} logos from Simple Icons {VERSION}")


if __name__ == "__main__":
    main()

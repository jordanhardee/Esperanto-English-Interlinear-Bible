#!/usr/bin/env python3
"""Deploy just the About page and its navigation to an existing static Biblio site."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import stat
import tempfile

LINK = '<p id="biblio-about-link" style="margin:.65rem 0;text-align:center;font: .9rem Georgia,serif"><a href="about.html">About Biblio</a></p>'
HOME = re.compile(r'<section\b(?=[^>]*\bid=["\x27]home["\x27])[^>]*>', re.I)
FOOTER = re.compile(r'<footer\b[^>]*>', re.I)
BODY = re.compile(r'<body\b[^>]*>', re.I)
CACHE = re.compile(r"(\bcacheName\s*=\s*prefix\s*\+\s*)(['\"])([^'\"]+)\2")

def with_link(html):
    if 'id="biblio-about-link"' in html:
        if 'href="about.html"' not in html:
            raise ValueError("Found an unexpected existing About link.")
        return html
    marker = HOME.search(html) or FOOTER.search(html) or BODY.search(html)
    if not marker:
        raise ValueError("No recognized navigation insertion point.")
    return html[:marker.end()] + "\n" + LINK + "\n" + html[marker.end():]

def with_cache(sw, digest):
    if not CACHE.search(sw):
        raise ValueError("Unrecognized service worker cache format; no files changed.")
    def version(match):
        base = re.sub(r'-about-[0-9a-f]{12}$', '', match[3])
        return match[1] + match[2] + base + '-about-' + digest + match[2]
    sw = CACHE.sub(version, sw, count=1)
    # Both known Biblio versions list Interactive.html in the pre-cache
    # and in the cache-first fetch handler. Preserve all existing entries.
    if "'about.html'" not in sw and "'Interactive.html'," in sw:
        sw = sw.replace("'Interactive.html',", "'Interactive.html','about.html',")
    return sw

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path, help="Existing static website directory")
    parser.add_argument("--check", action="store_true", help="Validate without writing")
    args = parser.parse_args()
    site = args.site.resolve(strict=True)
    page = Path(__file__).resolve().with_name("about.html").read_bytes()
    assert b'30,839 verses' in page and b'263 verses' in page
    digest = hashlib.sha256(page).hexdigest()[:12]
    if not (site / "index.html").is_file():
        raise SystemExit("Missing existing index.html; refusing to deploy.")
    edits = {}
    for name in ("index.html", "Interactive.html"):
        path = site / name
        if path.is_symlink():
            raise SystemExit(f"Unexpected symlink: {path}")
        if path.is_file():
            html = path.read_bytes().decode("utf-8")
            if "const DATA=" not in html and "La Sankta Biblio" not in html:
                raise SystemExit(f"Not a recognized Biblio reader: {path}")
            edits[path] = with_link(html).encode("utf-8")
    sw = site / "sw.js"
    if sw.is_symlink():
        raise SystemExit(f"Unexpected symlink: {sw}")
    if sw.is_file():
        edits[sw] = with_cache(sw.read_bytes().decode("utf-8"), digest).encode("utf-8")
    about = site / "about.html"
    if about.is_symlink():
        raise SystemExit(f"Unexpected symlink: {about}")
    # Install page before its links, service worker last.
    edits = {about: page, **edits}
    if sw in edits:
        edits[sw] = edits.pop(sw)
    for path in edits:
        if path.exists() and not path.is_file():
            raise SystemExit(f"Not a regular file: {path}")
    changed = {p: data for p, data in edits.items()
               if not p.exists() or p.read_bytes() != data}
    if args.check:
        print("Validated; would update:", ", ".join(p.name for p in changed) or "nothing")
        return
    staged = {}
    try:
        # Prepare all writes before touching any live file.
        for path, data in changed.items():
            mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
            with tempfile.NamedTemporaryFile(dir=site, prefix=".biblio-about-", delete=False) as f:
                temp = Path(f.name)
                staged[path] = temp
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(temp, mode)
        for path, temp in staged.items():
            os.replace(temp, path)
            print(f"Updated {path}")
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)
    print("About page deployed. Audio, manifests, Scripture data and server configuration untouched.")

if __name__ == "__main__":
    main()

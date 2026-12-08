#!/usr/bin/env python3
"""
Generate Jekyll pages from extracted content.

- Rewrites images.squarespace-cdn.com URLs -> self-hosted assets/images/...
- Writes one .html file per original page, with directory-style permalinks
  so /lucida/ etc. keep working (a smart 404.html rescues slash-less URLs
  on hosts that don't do directory-index resolution).
- Generates sitemap.xml and robots.txt.

Usage: python3 generate_pages.py [--out DIR] [--repo REPO]
"""
import argparse, json, os, re, sys
from urllib.parse import unquote

HERE = os.path.dirname(os.path.abspath(__file__))
CDN_ANY_RE = re.compile(r"https://images\.squarespace-cdn\.com/[^\s\"'<>)]+")

# Scripts inside the Mailchimp embed that depend on jQuery (not present on the
# static site) - drop them; the form itself posts to Mailchimp and still works.
DROP_SCRIPT_PATTERNS = [
    r'<script[^>]*mc-validate\.js[^>]*>\s*</script>',
    r'<script[^>]*>\s*\(function\(\$\)\s*\{window\.fnames[^<]*</script>',
]


def rewrite_images(html_text, img_map):
    missing = []

    def repl(m):
        url = m.group(0)
        base = url.split("?")[0]
        if base in img_map:
            # root-relative so it resolves from any page depth (e.g. /about-us/)
            p = img_map[base]
            return p if p.startswith("/") else "/" + p
        missing.append(base)
        return url  # leave as-is; reported at the end

    out = CDN_ANY_RE.sub(repl, html_text)
    return out, missing


def y(s):
    """YAML-safe double-quoted scalar (JSON strings are valid YAML)."""
    return json.dumps(s or "", ensure_ascii=False)


def front_matter(title, description, permalink=None):
    lines = ["---", "layout: default"]
    if title:
        lines.append(f"title: {y(title)}")
    if description:
        lines.append(f"description: {y(description)}")
    if permalink:
        lines.append(f"permalink: {permalink}")
    lines.append("---")
    return "\n".join(lines)


def clean_scripts(html_text):
    for pat in DROP_SCRIPT_PATTERNS:
        html_text = re.sub(pat, "", html_text, flags=re.S)
    return html_text


SQ_HREF = re.compile(r'href="(https?://[^"]*squarespace\.com[^"]*)"')


def rewrite_internal_links(html_text, known):
    """Point stale *.squarespace.com internal links at the new site.

    - De-link the Squarespace '/config' editor artifact (keep its text).
    - Rewrite links whose path is a real page to the new root-relative URL.
    - Any other squarespace.com link is de-linked (href removed) rather than
      left pointing at a host that will be deleted.
    """
    # de-link the /config# artifact but keep the visible text
    html_text = re.sub(
        r'<a\b[^>]*?href="https?://[^"]*squarespace\.com/config[^"]*"[^>]*>(.*?)</a>',
        r"\1", html_text, flags=re.S)

    def repl(m):
        url = m.group(1)
        path = url.split("squarespace.com", 1)[1] if "squarespace.com" in url else ""
        path = path.split("#", 1)[0].split("?", 1)[0]
        base = ("/" + path.strip("/")).rstrip("/") or "/"
        if base in known:
            return f'href="{known[base]}"'
        return ""  # drop the href attribute entirely (de-link)

    return SQ_HREF.sub(repl, html_text)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--repo", default=os.path.abspath(os.path.join(HERE, "..", "..")))
    ap.add_argument("--pages", default=os.path.join(HERE, "pages.json"))
    args = ap.parse_args()

    manifest = json.load(open(args.pages))
    converted = {c["slug"]: c for c in json.load(open(os.path.join(args.out, "converted.json")))}
    img_map = json.load(open(os.path.join(args.out, "images_map.json")))

    all_missing = {}
    written = 0
    site_paths = []

    # map of real page base-paths -> canonical (trailing-slash) URLs, used to
    # repoint stale *.squarespace.com internal links
    known = {}
    for m in manifest:
        if m.get("status") != 200:
            continue
        base = m["path"].rstrip("/")
        if base:
            known[base] = base + "/"

    for m in manifest:
        if m.get("status") != 200:
            continue
        slug = m["slug"]
        path = m["path"]  # e.g. "/" or "/about-us"
        c = converted.get(slug)
        if c is None:
            print(f"!! no converted data for {slug}", file=sys.stderr)
            continue
        html_text, missing = rewrite_images(c["html"], img_map)
        for u in missing:
            all_missing.setdefault(u, []).append(slug)
        html_text = clean_scripts(html_text)
        html_text = rewrite_internal_links(html_text, known)

        if path == "/":
            outfile = os.path.join(args.repo, "index.html")
            fm = front_matter(c["title"] or "Verdensteatret", c["description"])
        else:
            permalink = path.rstrip("/") + "/"
            site_paths.append(path.rstrip("/") + "/")
            outfile = os.path.join(args.repo, f"{slug}.html")
            fm = front_matter(c["title"], c["description"], permalink)

        body = html_text.strip()
        if not body:
            body = "<p>&nbsp;</p>"
        with open(outfile, "w", encoding="utf-8") as f:
            f.write(fm + "\n\n" + body + "\n")
        written += 1

    print(f"Wrote {written} pages to {args.repo}")

    if all_missing:
        print(f"\n!! {len(all_missing)} image URLs had no local copy (left remote!):")
        for u, pages in sorted(all_missing.items()):
            print(f"   {u}  (on: {', '.join(pages[:4])}{'...' if len(pages)>4 else ''})")

    # sitemap.xml
    site_url = "https://verdensteatret.com"
    sm = ['<?xml version="1.0" encoding="UTF-8"?>',
          '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    sm.append(f"  <url><loc>{site_url}/</loc></url>")
    for p in sorted(site_paths):
        sm.append(f"  <url><loc>{site_url}{p}</loc></url>")
    sm.append("</urlset>")
    with open(os.path.join(args.repo, "sitemap.xml"), "w") as f:
        f.write("\n".join(sm) + "\n")
    print(f"Wrote sitemap.xml with {len(site_paths)+1} URLs")

    # robots.txt
    with open(os.path.join(args.repo, "robots.txt"), "w") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {site_url}/sitemap.xml\n")
    print("Wrote robots.txt")


if __name__ == "__main__":
    main()

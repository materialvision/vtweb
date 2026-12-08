#!/usr/bin/env python3
"""Crawl verdensteatret.com (Squarespace) pages -> raw HTML + manifest."""
import json, os, re, subprocess, sys, time
from urllib.parse import urljoin, urlsplit
import requests

BASE = "https://verdensteatret.com"
HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
os.makedirs(RAW, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) vtweb-migration/1.0 (personal site migration)"}

def fetch(url, dest):
    for attempt in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=45, allow_redirects=True)
            if r.status_code == 200:
                with open(dest, "wb") as f:
                    f.write(r.content)
                return r.status_code, r.url, len(r.content)
            return r.status_code, r.url, len(r.content)
        except requests.RequestException as e:
            if attempt == 2:
                return None, str(e), 0
            time.sleep(2 * (attempt + 1))

# 1) Collect URLs: sitemap + navigation links from homepage
urls = set()
sm = os.path.join(RAW, "sitemap.xml")
if not os.path.exists(sm):
    r = requests.get(BASE + "/sitemap.xml", headers=UA, timeout=30)
    open(sm, "w").write(r.text)
locs = re.findall(r"<loc>(.*?)</loc>", open(sm).read())
for loc in locs:
    loc = loc.strip()
    if loc.startswith(BASE):
        urls.add(loc)

# homepage nav links
home = os.path.join(RAW, "probe-.html")
if os.path.exists(home):
    html = open(home, encoding="utf-8", errors="replace").read()
    for href in re.findall(r'href="(/[^"#?]*)"', html):
        if href.startswith("//") or href.startswith("/?"):
            continue
        urls.add(BASE + href)

# normalize: dedupe trailing-slash variants, drop /index
norm = {}
for u in urls:
    p = urlsplit(u).path
    p = re.sub(r"/+$", "", p) or "/"
    if p == "/index":
        p = "/"
    norm.setdefault(p, u)

paths = sorted(norm)
print(f"{len(paths)} unique paths to crawl")

manifest = []
for i, p in enumerate(paths, 1):
    url = norm[p]
    slug = p.strip("/").replace("/", "_") or "index"
    dest = os.path.join(RAW, f"{slug}.html")
    status, final, size = fetch(url, dest)
    title = ""
    if status == 200:
        m = re.search(rb"<title>(.*?)</title>", open(dest, "rb").read(), re.S)
        if m:
            title = m.group(1).decode("utf-8", "replace").strip()
    manifest.append({"path": p, "url": url, "slug": slug, "status": status, "bytes": size, "title": title})
    print(f"[{i}/{len(paths)}] {p} -> {status} ({size}b) {title[:50]}")
    time.sleep(0.25)

with open(os.path.join(HERE, "pages.json"), "w") as f:
    json.dump(manifest, f, indent=1)
ok = sum(1 for m in manifest if m["status"] == 200)
print(f"\nDone: {ok}/{len(manifest)} pages OK")

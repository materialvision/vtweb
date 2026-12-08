#!/usr/bin/env python3
"""
Download all images.squarespace-cdn.com images found during extraction and
save them into the repo for self-hosting.

Naming: /content/v1/{site}/{asset-id}/{filename}
      -> assets/images/{asset-id[:8]}_{sanitized-filename}

Writes out/images_map.json mapping original URL -> repo-relative path.

Usage: python3 download_images.py [--out DIR] [--repo REPO] [--workers N]
"""
import argparse, hashlib, json, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import unquote, urlsplit
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) vtweb-migration/1.0"}
IMG_EXT = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".JPG", ".JPEG", ".PNG", ".GIF")


def local_name(url, used):
    path = urlsplit(url).path  # /content/v1/{site}/{asset}/{filename}
    parts = [p for p in path.split("/") if p]
    asset = parts[-2] if len(parts) >= 2 else "img"
    fname = unquote(parts[-1]) if parts else "img"
    # sanitize: keep alnum . _ + -, everything else -> _
    fname = re.sub(r"[^A-Za-z0-9._+-]", "_", fname)
    fname = re.sub(r"_{2,}", "_", fname).strip("_")
    if not os.path.splitext(fname)[1]:
        fname += ".jpg"
    prefix = asset[:8]
    name = f"{prefix}_{fname}"
    if name in used and used[name] != url:
        name = f"{prefix}_{hashlib.md5(url.encode()).hexdigest()[:6]}_{fname}"
    used[name] = url
    return name


def download(url, dest, retries=3):
    for attempt in range(retries):
        try:
            r = requests.get(url, headers=UA, timeout=90)
            if r.status_code == 200 and r.content:
                ctype = r.headers.get("Content-Type", "")
                if not ctype.startswith("image/") and not r.content[:4] in (b"\xff\xd8\xff\xe0", b"\xff\xd8\xff\xe1", b"RIFF", b"\x89PNG"):
                    return False, f"non-image content-type {ctype}", 0
                with open(dest, "wb") as f:
                    f.write(r.content)
                return True, ctype, len(r.content)
            if r.status_code in (403, 404, 410):
                return False, f"HTTP {r.status_code}", 0
            last = f"HTTP {r.status_code}"
        except requests.RequestException as e:
            last = str(e)[:80]
        time.sleep(1.5 * (attempt + 1))
    return False, last, 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--repo", default=os.path.abspath(os.path.join(HERE, "..", "..")))
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    imgs = json.load(open(os.path.join(args.out, "images_all.json")))
    imgdir = os.path.join(args.repo, "assets", "images")
    os.makedirs(imgdir, exist_ok=True)

    used = {}
    plan = []  # (url, filename)
    for u in imgs:
        plan.append((u, local_name(u, used)))

    results = {}
    fails = []
    total = 0
    t0 = time.time()
    done = 0

    def work(item):
        u, name = item
        ok, info, size = download(u, os.path.join(imgdir, name))
        return u, name, ok, info, size

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(work, it) for it in plan]
        for fut in as_completed(futs):
            u, name, ok, info, size = fut.result()
            done += 1
            if ok:
                results[u] = f"assets/images/{name}"
                total += size
            else:
                fails.append((u, info))
            if done % 50 == 0:
                print(f"  {done}/{len(plan)} downloaded ({total/1e6:.1f} MB, {time.time()-t0:.0f}s)")

    json.dump(results, open(os.path.join(args.out, "images_map.json"), "w"), indent=1)
    print(f"\nDownloaded {len(results)}/{len(plan)} images, {total/1e6:.1f} MB total, in {time.time()-t0:.0f}s")
    if fails:
        print(f"FAILURES ({len(fails)}):")
        for u, info in fails:
            print(f"  {info}  {u}")
        sys.exit(1)


if __name__ == "__main__":
    main()

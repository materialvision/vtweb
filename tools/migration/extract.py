#!/usr/bin/env python3
"""
Extract clean, static HTML content from crawled Squarespace pages.

Reads raw page HTML (produced by crawler.py) and converts each page's
header block, main section and footer block into clean HTML suitable for
Jekyll pages, classifying every Squarespace block type:

  text (html-block)   -> inner HTML, cleaned
  image-classic       -> <figure class="vt-figure"> + caption
  video               -> materialised <iframe> from data-html (Vimeo)
  gallery             -> grid / stacked / slideshow -> vt-gallery markup
  code                -> kept as-is (footnotes / embedded code)
  embed               -> kept as-is (Mailchimp form etc.), // -> https:
  map                 -> Google Maps embed iframe from data-context
  line (horizontalrule) -> <hr class="vt-hr">
  spacer              -> dropped

All images.squarespace-cdn.com URLs are kept as-is here; a later pass
(generate_pages.py + download_images.py) rewrites them to self-hosted paths.

Usage: python3 extract.py [--raw DIR] [--out DIR]
"""
import argparse, html as ihtml, json, os, re, sys
from bs4 import BeautifulSoup, Comment

HERE = os.path.dirname(os.path.abspath(__file__))
CDN_RE = re.compile(r"https://images\.squarespace-cdn\.com/[^\s\"'<>)]+")

ALLOWED_IMG_CHARS = re.compile(r"[^A-Za-z0-9._+-]")


def clean_node(node, keep_scripts=False):
    """Strip Squarespace editor cruft from a parsed element (in place)."""
    if node is None:
        return node
    for el in node.find_all(True):
        for attr in list(el.attrs):
            if attr.startswith("data-") or attr in (
                "elementtiming", "contenteditable", "spellcheck", "draggable",
            ):
                del el.attrs[attr]
            if attr == "class" and not el.attrs.get("class"):
                del el.attrs[attr]
        if el.name in ("script", "iframe") and not keep_scripts:
            el.decompose()
    for c in node.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    return node


def inner_html(el):
    if el is None:
        return ""
    return el.decode_contents() if hasattr(el, "decode_contents") else str(el)


def has_visible_text(frag_html):
    text = re.sub(r"<[^>]+>", "", frag_html)
    return bool(text.strip())


def convert_text(block):
    content = block.select_one(".sqs-html-content")
    if content is None:
        return ""
    clean_node(content, keep_scripts=False)
    return inner_html(content).strip()


def convert_image_classic(block):
    fig = block.select_one("figure")
    if fig is None:
        return ""
    img = fig.select_one("img[data-src]") or fig.select_one("img")
    if img is None:
        return ""
    src = img.get("src") or img.get("data-src") or img.get("data-image") or ""
    if not src:
        return ""
    src = src.split("?")[0] if "images.squarespace-cdn.com" in src else src
    alt = img.get("alt") or ""
    w, h = img.get("width") or "", img.get("height") or ""
    stretch = "true" in str(block.select_one('[data-stretch="true"]') is not None)
    style = fig.get("style") or ""
    mw = re.search(r"max-width:\s*([\d.]+px)", style)
    mw = mw.group(1) if mw else ""
    cap = fig.select_one(".image-caption")
    cap_html = ""
    if cap is not None:
        clean_node(cap)
        cap_html = inner_html(cap).strip()
        if not has_visible_text(cap_html) and "<" not in cap_html:
            cap_html = ""
    cls = "vt-figure" + (" vt-stretch" if stretch else "")
    attrs = f'class="{cls}"'
    if mw:
        attrs += f' style="max-width:{mw}"'
    imgattrs = f'src="{src}" loading="lazy"'
    if alt:
        imgattrs += f' alt="{ihtml.escape(alt, quote=True)}"'
    if w and h:
        imgattrs += f' width="{w}" height="{h}"'
    out = f"<figure {attrs}><img {imgattrs}>"
    if cap_html:
        out += f"<figcaption>{cap_html}</figcaption>"
    out += "</figure>"
    return out


def convert_video(block):
    # data-html lives on the inner .sqs-video-wrapper, not the outer block
    holder = block.find(attrs={"data-html": True}) or block
    data_html = holder.get("data-html")
    iframe = ""
    if data_html:
        # bs4 already decoded one level; unescape again to get real <iframe>
        decoded = ihtml.unescape(data_html)
        m = re.search(r"<iframe[^>]*>.*?</iframe>|<iframe[^>]*/?>", decoded, re.S)
        if m:
            iframe = m.group(0)
    if not iframe:
        f = block.select_one("iframe")
        if f is not None:
            clean_node(f, keep_scripts=True)
            iframe = str(f)
    if not iframe:
        return ""
    return f'<div class="vt-video">{iframe}</div>'


def convert_gallery(block):
    cont = block.select_one(".sqs-gallery-container")
    classes = cont.get("class", []) if cont else []
    cols = 4
    m = next((re.search(r"thumbnails-per-row-(\d+)", c) for c in classes if "thumbnails-per-row" in c), None)
    if m:
        cols = int(m.group(1))
    square = any("aspect-ratio-square" in c for c in classes)
    if any("block-stacked" in c for c in classes):
        design = "stacked"
    elif any("block-slideshow" in c for c in classes):
        design = "slideshow"
    else:
        design = "grid"

    items = []
    for slide in block.select(".slide, .image-wrapper"):
        imgs = slide.select("img")
        img = None
        for cand in imgs:  # prefer real img with data-src / thumb-image over noscript
            if cand.get("data-src") or "thumb-image" in (cand.get("class") or []):
                img = cand
                break
        if img is None and imgs:
            img = imgs[-1]
        if img is None:
            continue
        src = img.get("data-src") or img.get("src") or ""
        if not src:
            continue
        src = src.split("?")[0]
        a = slide.select_one("a[href]")
        href = src
        title = ""
        desc = ""
        if a is not None:
            h = a.get("href") or ""
            if "images.squarespace-cdn.com" in h or h.endswith((".jpg", ".jpeg", ".png", ".gif", ".JPG", ".PNG")):
                href = h.split("?")[0]
            title = (a.get("data-title") or "").strip()
            desc = (a.get("data-description") or "").strip()
        items.append({"src": src, "href": href, "title": title, "desc": desc})

    if not items:
        return ""

    if design == "grid":
        out = [f'<div class="vt-gallery vt-grid" style="--cols:{cols}">']
        for it in items:
            sq = " square" if square else ""
            alt = ihtml.escape(it["title"] or it["desc"] or "", quote=True)
            out.append(
                f'<a class="vt-gitem{sq}" href="{it["href"]}" '
                f'data-title="{ihtml.escape(it["title"], quote=True)}" '
                f'data-desc="{ihtml.escape(it["desc"], quote=True)}">'
                f'<img src="{it["src"]}" alt="{alt}" loading="lazy"></a>'
            )
        out.append("</div>")
        return "\n".join(out)

    # stacked + slideshow: vertical full-width stack (lightbox via JS)
    out = ['<div class="vt-gallery vt-stacked">']
    for it in items:
        alt = ihtml.escape(it["title"] or it["desc"] or "", quote=True)
        out.append(
            f'<figure class="vt-sitem"><a href="{it["href"]}" '
            f'data-title="{ihtml.escape(it["title"], quote=True)}" '
            f'data-desc="{ihtml.escape(it["desc"], quote=True)}">'
            f'<img src="{it["src"]}" alt="{alt}" loading="lazy"></a></figure>'
        )
    out.append("</div>")
    return "\n".join(out)


def convert_code(block):
    cont = block.select_one(".sqs-code-container")
    if cont is None:
        return ""
    clean_node(cont, keep_scripts=True)
    for st in cont.find_all("style"):
        if "transform-overrides" in " ".join(st.get("class") or []) and not (st.text or "").strip():
            st.decompose()
    inner = inner_html(cont).strip()
    if not inner:
        return ""
    return f'<div class="vt-code">{inner}</div>'


def convert_embed(block):
    cont = block.select_one(".sqs-embed-container")
    if cont is None:
        return ""
    clean_node(cont, keep_scripts=True)
    out = inner_html(cont)
    out = out.replace('href="//', 'href="https://').replace('src="//', 'src="https://')
    out = out.strip()
    if not out:
        return ""
    return f'<div class="vt-embed">{out}</div>'


def convert_map(block):
    # data-context lives on an inner div, not the outer block
    holder = block.find(attrs={"data-context": True}) or block
    ctx = holder.get("data-context")
    loc = {}
    if ctx:
        try:
            data = json.loads(ctx)
            loc = data.get("location", {}) or {}
        except Exception:
            loc = {}
    lat, lng = loc.get("markerLat") or loc.get("mapLat"), loc.get("markerLng") or loc.get("mapLng")
    zoom = loc.get("mapZoom") or 14
    title = loc.get("addressTitle") or "Map"
    addr = " ".join(x for x in (loc.get("addressLine1"), loc.get("addressLine2")) if x)
    out = ""
    if lat and lng:
        out += (
            f'<div class="vt-map"><iframe loading="lazy" referrerpolicy="no-referrer-when-downgrade" '
            f'src="https://www.google.com/maps?q={lat},{lng}&z={zoom}&output=embed" '
            f'title="{ihtml.escape(title, quote=True)}"></iframe></div>'
        )
    if addr.strip():
        out += f'<p class="vt-map-address">{ihtml.escape(addr.strip())}</p>'
    return out


SPACER_DEFS = {"website.components.spacer"}


def convert_block(block):
    sqsp = block.get("data-sqsp-block", "") or ""
    defn = block.get("data-definition-name", "") or ""
    classes = block.get("class") or []
    try:
        if defn in SPACER_DEFS:
            return ""
        if sqsp == "text" or "html-block" in classes:
            return convert_text(block)
        if sqsp == "image-classic":
            return convert_image_classic(block)
        if sqsp == "video":
            return convert_video(block)
        if sqsp == "gallery":
            return convert_gallery(block)
        if sqsp == "code":
            return convert_code(block)
        if sqsp == "embed":
            return convert_embed(block)
        if defn == "website.components.map":
            return convert_map(block)
        if sqsp == "line" or defn == "website.components.horizontalrule":
            return '<hr class="vt-hr">'
        # fallback: any other website-component block -> its rendered content
        cont = block.select_one(".sqs-block-content")
        if cont is not None:
            clean_node(cont)
            s = inner_html(cont).strip()
            if s:
                return s
        return ""
    except Exception as e:  # never lose a page over one block
        print(f"  ! block conversion failed ({defn}/{sqsp}): {e}", file=sys.stderr)
        return ""


def convert_legacy_slideshow(section):
    """Old Squarespace gallery pages: #slideshow > .slide > img[data-src]."""
    items = []
    for s in section.select("#slideshow .slide"):
        img = s.select_one("img[data-src]") or s.select_one("img")
        if img is None:
            continue
        src = (img.get("data-src") or img.get("src") or "").split("?")[0]
        if not src:
            continue
        dims = img.get("data-image-dimensions") or ""
        wh = dims.lower().split("x") if "x" in dims.lower() else []
        w, h = (wh[0], wh[1]) if len(wh) == 2 else ("", "")
        alt = img.get("alt") or ""
        items.append((src, w, h, alt))
    if not items:
        return ""
    out = ['<div class="vt-gallery vt-stacked vt-legacy-gallery">']
    for src, w, h, alt in items:
        imgattrs = f'src="{src}" loading="lazy"'
        if alt:
            imgattrs += f' alt="{ihtml.escape(alt, quote=True)}"'
        if w and h:
            imgattrs += f' width="{w}" height="{h}"'
        out.append(f"<figure class=\"vt-sitem\"><img {imgattrs}></figure>")
    out.append("</div>")
    return "\n".join(out)


def blocks_html(root):
    if root is None:
        return ""
    out = []
    for b in root.select(".sqs-block"):
        if b.find_parent(class_="sqs-block") is not None:
            continue  # nested; handled by parent
        c = convert_block(b)
        if c:
            out.append(c)
    leg = convert_legacy_slideshow(root)
    if leg:
        out.append(leg)
    return "\n".join(out)


def extract_page(path):
    slug, fname = path
    html_txt = open(os.path.join(RAW, fname), encoding="utf-8", errors="replace").read()
    soup = BeautifulSoup(html_txt, "lxml")

    title = ""
    if soup.title:
        title = ihtml.unescape(soup.title.get_text()).strip()
        title = re.sub(r"\s*[—\-]\s*Verdensteatret\s*$", "", title).strip() or title
    desc = ""
    m = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", attrs={"property": "og:description"})
    if m and m.get("content"):
        desc = ihtml.unescape(m["content"]).strip()

    header = blocks_html(soup.select_one(".extra-wrapper.page-header"))
    main = blocks_html(soup.select_one("section#page"))
    footer = blocks_html(soup.select_one(".extra-wrapper.page-footer"))

    body = "\n".join(x for x in (header, main, footer) if x)
    images = sorted(set(CDN_RE.findall(body)))
    return {
        "slug": slug, "title": title, "description": desc,
        "html": body, "images": images,
    }


def main():
    global RAW
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=os.path.join(HERE, "raw-cache"))
    ap.add_argument("--out", default=os.path.join(HERE, "out"))
    ap.add_argument("--pages", default=None, help="pages.json manifest from crawler")
    args = ap.parse_args()
    RAW = args.raw
    os.makedirs(args.out, exist_ok=True)

    # manifest of crawled paths (slug -> filename)
    manifest = None
    pages_json = args.pages or os.path.join(HERE, "pages.json")
    if os.path.exists(pages_json):
        manifest = json.load(open(pages_json))

    results = []
    all_images = set()
    if manifest:
        entries = [(m["slug"], f'{m["slug"]}.html') for m in manifest if m.get("status") == 200]
    else:
        entries = []
        for fn in sorted(os.listdir(RAW)):
            if fn.endswith(".html") and not fn.startswith("probe-") and fn != "sitemap.xml":
                entries.append((fn[:-5], fn))

    for slug, fname in entries:
        fpath = os.path.join(RAW, fname)
        if not os.path.exists(fpath):
            print(f"MISSING {fname}", file=sys.stderr)
            continue
        r = extract_page((slug, fname))
        results.append(r)
        all_images.update(r["images"])
        print(f"{slug}: {len(r['html'])}b html, {len(r['images'])} images, title={r['title'][:40]!r}")

    json.dump(results, open(os.path.join(args.out, "converted.json"), "w"), indent=1)
    json.dump(sorted(all_images), open(os.path.join(args.out, "images_all.json"), "w"), indent=0)
    print(f"\n{len(results)} pages -> {args.out}/converted.json")
    print(f"{len(all_images)} unique images -> {args.out}/images_all.json")


if __name__ == "__main__":
    main()

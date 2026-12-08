# Verdensteatret — static Jekyll site

Static rebuild of **verdensteatret.com**, migrated from Squarespace to a plain
[Jekyll](https://jekyllrb.com/) site so it can be served as a self-hosted static
site on **DigitalOcean App Platform** (or any static host).

The build is fully self-contained: all images are downloaded and served from
`/assets/images`, videos are standard Vimeo embeds, and there are **no**
Squarespace assets, fonts, or JavaScript dependencies. System fonts only
(Georgia / Helvetica Neue / Times New Roman).

## Structure

```
_config.yml          site settings (title, description, url)
_data/navigation.yml the site menu (Home / About / Productions▾ / Text▾ / …)
_layouts/default.html  page wrapper (header + nav + content + footer)
_includes/           head, navigation, footer, lightbox
assets/css/site.css  the whole design (responsive, faithful to the original)
assets/js/gallery.js dependency-free image lightbox
assets/images/       all site images (self-hosted)
*.html               one page per original URL (80 pages)
404.html             custom 404 that also rescues legacy slash-less URLs
sitemap.xml, robots.txt
.do/                 DigitalOcean App Platform specs
tools/migration/     the scraper/generator scripts used for the migration
```

## URLs

Every original page keeps its path (e.g. `/lucida`, `/about-us`, `/conntact`).
Pages are generated as directory-style permalinks (`/lucida/` →
`lucida/index.html`), which preserves the original extension-less URLs on
DigitalOcean App Platform. Internal links are root-relative, so trailing-slash
differences never break assets or navigation.

## Local development

Requires Ruby + Bundler.

```bash
bundle install
bundle exec jekyll serve        # http://localhost:4000
```

Build the static site:

```bash
bundle exec jekyll build -d ./public
```

## Deploy (DigitalOcean App Platform)

1. Push this repo to GitHub (`materialvision/vtweb`).
2. In the DigitalOcean control panel → **Create App** → connect the repo →
   branch `main`. App Platform detects Jekyll and builds with
   `bundle exec jekyll build -d ./public`.
3. Or apply the spec directly: `doctl apps create --spec .do/app.yaml`.
4. Point your domain (DNS) at the app when ready.

`.do/app.yaml` sets the build command, the `jekyll` environment, and uses
`404.html` as the error document.

## Migration notes

`tools/migration/` contains the scripts used to convert the live Squarespace
site: `crawler.py` (fetch pages) → `extract.py` (parse Squarespace blocks into
clean HTML) → `download_images.py` (mirror images) → `generate_pages.py`
(rewrite image paths + emit Jekyll pages, sitemap, robots). The raw crawl cache
and intermediate outputs are git-ignored (regenerable).

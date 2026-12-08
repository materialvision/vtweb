source "https://rubygems.org"

# Pin the Ruby line DigitalOcean's buildpack uses (3.3.x — verified locally).
ruby "~> 3.3.0"

# Jekyll static site generator (Verdensteatret site, migrated from Squarespace).
# Custom layout in _layouts/ — no remote theme dependency.
gem "jekyll", "~> 4.4.0"

# Optional: uncomment to publish an RSS feed.
# group :jekyll_plugins do
#   gem "jekyll-feed", "~> 0.17"
# end

# Windows and JRuby do not include zoneinfo files, so bundle the tzinfo-data gem.
install_if -> { RUBY_PLATFORM =~ %r!mingw|mswin|java! } do
  gem "tzinfo", "~> 1.2"
  gem "tzinfo-data"
end

# Performance-booster for watching directories on Windows.
gem "wdm", "~> 0.1.1", :install_if => Gem.win_platform?

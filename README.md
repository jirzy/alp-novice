# Alpinistične novice

News from Slovenian alpinist clubs in one searchable page.

    pip install -r requirements.txt
    python3 app.py            # http://localhost:8765

It reads every club site at start and then hourly, and keeps news in `news.db`. Delete that file to start over.
The first time it sees a club it also reads the club's older pages, back to 2015 (`ARCHIVE_FROM` in `fetcher.py`); that run takes a while.

- `sources.py`: the club list. Add a club here.
- `fetcher.py`: readers for WordPress, RSS and the sites that need their own scraper.
- `app.py`: database, search and web server (local access only).
- `static/`: the page.

Search ignores č/š/ž and word endings. Use "quotes" for an exact phrase.

## Hosted copy

https://jirzy.github.io/alp-novice/

`.github/workflows/publish.yml` runs `build.py` about every hour and publishes the result on GitHub Pages. There is no server there: `static/hosted.js` does the search in the browser.

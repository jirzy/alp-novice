#!/usr/bin/env python3
"""Builds the hosted copy into site/: refresh the news, then write it as files the page searches by itself.
Options: --no-refresh uses news.db as it is."""
import hashlib, json, shutil, sys
import app

MIN_ITEMS = 500        # fewer means most sites failed; keep the copy that is already online

def main():
    app.init()
    if "--no-refresh" not in sys.argv: app.refresh_all()
    c = app.db()
    rows = c.execute("select * from items order by date desc, id desc").fetchall()
    c.close()
    clubs = app.clubs({})
    bad = [f"{k['id']}: {k['error']}" for k in clubs["clubs"] if k["error"] or not k["count"]]
    print(f"{len(rows)} items, {len(bad)} clubs with problems", *bad, sep="\n  ")
    if len(rows) < MIN_ITEMS: sys.exit("Too few items, not publishing.")

    out = app.ROOT / "site"
    shutil.rmtree(out, ignore_errors=True)
    shutil.copytree(app.ROOT / "static", out)
    page = (out / "index.html").read_text(encoding="utf-8")
    tag = '<script src="app.js"></script>'
    assert tag in page
    page = page.replace(tag, '<script src="hosted.js"></script>\n' + tag)
    # Browsers keep these files for 10 minutes; a new version gets a new address.
    for f in ("app.js", "hosted.js", "style.css"):
        v = hashlib.sha256((out / f).read_bytes()).hexdigest()[:10]
        assert f'"{f}"' in page
        page = page.replace(f'"{f}"', f'"{f}?v={v}"')
    (out / "index.html").write_text(page, encoding="utf-8")
    def write(name, data):
        raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
        if name.endswith("-"): name += hashlib.sha256(raw).hexdigest()[:10] + ".json"   # unchanged years stay cached
        (out / name).write_bytes(raw)
        return name
    # Article texts, one file per year, in the same order as the items. The page loads them only when it needs them.
    years = {}
    for r in rows: years.setdefault(r["date"][:4], []).append(r["body"])
    write("news.json", {"updated": app.now(), **clubs,
        "years": {y: write(f"bodies-{y}-", b) for y, b in years.items()},
        "items": [[r["club"], r["url"], r["title"], r["date"], r["image"]] for r in rows]})

if __name__ == "__main__": main()

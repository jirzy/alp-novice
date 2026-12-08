#!/usr/bin/env python3
"""Builds the hosted copy into site/: refresh the news, then write it as files the page searches by itself.
Options: --no-refresh uses news.db as it is."""
import json, shutil, sys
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
    (out / "index.html").write_text(page.replace(tag, '<script src="hosted.js"></script>\n' + tag), encoding="utf-8")
    def write(name, data):
        (out / name).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    stamp = app.now()
    write("news.json", {"updated": stamp, **clubs,
        "items": [[r["club"], r["url"], r["title"], r["date"], r["image"], r["body"][:260]] for r in rows]})
    write("bodies.json", {"updated": stamp, "bodies": [r["body"] for r in rows]})

if __name__ == "__main__": main()

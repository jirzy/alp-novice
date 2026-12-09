#!/usr/bin/env python3
"""Alpinist club news. Run: python3 app.py, then open http://localhost:8765"""
import json, multiprocessing, os, re, sqlite3, sys, threading, time, traceback
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
import fetcher
from sources import CLUBS, NO_NEWS

ROOT = Path(__file__).parent
DB = os.environ.get("ALP_DB", ROOT / "news.db")
PORT = int(os.environ.get("PORT", 8765))
EVERY = 60 * 60                       # refresh interval, seconds
PAGE = 30
NAMES = {c["id"]: c["name"] for c in CLUBS}

def db():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    return c

def init():
    c = db()
    c.executescript("""
      pragma journal_mode=wal;
      create table if not exists items(id integer primary key, club text not null, url text unique not null,
        title text not null, body text not null, date text not null, image text);
      create index if not exists items_date on items(date desc, id desc);
      create table if not exists checks(club text primary key, at text, ok_at text, error text);
      create virtual table if not exists fts using fts5(title, body, tokenize="unicode61 remove_diacritics 2");
    """)
    cols = {r["name"] for r in c.execute("pragma table_info(checks)")}
    # archived_at: when the one-time pass for older news (fetcher.ARCHIVE_FROM) finished; tries: how often it was attempted
    if "archived_at" not in cols: c.executescript("alter table checks add archived_at text; alter table checks add archive_tries integer default 0;")
    c.close()

# ---- refresh ----
state = {"running": False, "done": 0, "total": len(CLUBS), "finished": None}
lock = threading.Lock()
writing = threading.Lock()

def now(): return datetime.now(fetcher.TZ).strftime("%Y-%m-%dT%H:%M:%S")

def save(c, club, items):
    for it in items:
        old = c.execute("select * from items where url=?", (it["url"],)).fetchone()
        # Undated or future-dated posts (event dates) count as published when first seen.
        seen = old["date"] if old else now()
        date = it["date"] if it["date"] and it["date"] <= now() else seen
        if old: date = min(date, old["date"])          # an event post must not resurface on the event day
        body = it["body"] if it["body"] is not None else (old["body"] if old else "")
        image = it["image"] or (old["image"] if old else None)
        if old:
            if (old["title"], old["body"], old["date"], old["image"]) == (it["title"], body, date, image): continue
            c.execute("update items set title=?, body=?, date=?, image=? where id=?", (it["title"], body, date, image, old["id"]))
            c.execute("delete from fts where rowid=?", (old["id"],))
            rid = old["id"]
        else:
            rid = c.execute("insert into items(club,url,title,body,date,image) values(?,?,?,?,?,?)",
                            (club, it["url"], it["title"], body, date, image)).lastrowid
        c.execute("insert into fts(rowid,title,body) values(?,?,?)", (rid, it["title"], body))

def refresh_club(club, workers):
    c = db()
    try:
        known = {r["url"] for r in c.execute("select url from items where club=? and length(body)>0", (club["id"],))}
        ck = c.execute("select * from checks where club=?", (club["id"],)).fetchone()
        archive = not (ck and (ck["archived_at"] or ck["archive_tries"] >= 3))
        items, errors = workers.submit(fetcher.fetch, club, known, not (ck and ck["ok_at"]), archive).result()
        if not items and not errors: errors = ["ni najdenih novic"]
        with writing, c:
            save(c, club["id"], items)
            c.execute("""insert into checks(club, at, ok_at, error, archived_at, archive_tries) values(?,?,?,?,?,?)
                         on conflict(club) do update set at=excluded.at, ok_at=coalesce(excluded.ok_at, ok_at), error=excluded.error,
                         archived_at=coalesce(archived_at, excluded.archived_at), archive_tries=archive_tries+excluded.archive_tries""",
                      (club["id"], now(), None if errors else now(), "; ".join(errors) or None,
                       now() if archive and not errors else None, int(archive)))
        if archive: print(f"[{club['id']}] archive: {len(items)} items", file=sys.stderr, flush=True)
        if errors: print(f"[{club['id']}]", *errors, file=sys.stderr, flush=True)
    except Exception:
        traceback.print_exc()
    finally:
        c.close()
        with lock: state["done"] += 1

def refresh_all():
    try:
        # Parsing is CPU-heavy, so it runs in other processes and the page stays responsive.
        with ProcessPoolExecutor(6, multiprocessing.get_context("spawn")) as w, ThreadPoolExecutor(6) as t:
            list(t.map(lambda c: refresh_club(c, w), CLUBS))
    except Exception:
        traceback.print_exc()
    finally:
        with lock: state.update(running=False, finished=now())

def refresh():
    """Start a refresh in the background, unless one is running."""
    with lock:
        if state["running"]: return
        state.update(running=True, done=0)
    threading.Thread(target=refresh_all, daemon=True).start()

def loop():
    while True:
        refresh()
        time.sleep(EVERY)

# ---- search ----
def match(q, scope):
    """User text -> FTS5 query. Words match by prefix, minus the final vowel, so 'Paklenica' finds 'Paklenici'."""
    parts = []
    for phrase, word in re.findall(r'"([^"]+)"|([^\s"]+)', q):
        if phrase:
            w = re.findall(r"\w+", phrase)
            if w: parts.append('"' + " ".join(w) + '"')
        else:
            for w in re.findall(r"\w+", word):
                if len(w) >= 4 and w[-1].lower() in "aeiou": w = w[:-1]
                parts.append(f'"{w}"*')
    if not parts: return None
    col = {"title": "{title} : ", "content": "{body} : "}.get(scope, "")
    return f"{col}({' AND '.join(parts)})"

def news(p):
    q, scope = p.get("q", "").strip()[:200], p.get("scope", "all")
    clubs = [x for x in p.get("clubs", "").split(",") if x in NAMES]
    off = int(p["offset"]) if p.get("offset", "").isdecimal() and len(p["offset"]) < 9 else 0
    where, args, cols, frm = [], [], "substr(i.body,1,260) ex, i.title ht", "items i"
    if q:
        m = match(q, scope)
        if not m: return {"items": [], "total": 0}
        frm = "fts join items i on i.id=fts.rowid"
        cols = "snippet(fts,1,char(1),char(2),'…',36) ex, highlight(fts,0,char(1),char(2)) ht"
        where.append("fts match ?"); args.append(m)
    if clubs:
        where.append(f"i.club in ({','.join('?' * len(clubs))})"); args += clubs
    w = " where " + " and ".join(where) if where else ""
    c = db()
    try:
        total = c.execute(f"select count(*) from {frm}{w}", args).fetchone()[0]
        rows = c.execute(f"select i.club,i.url,i.date,i.image,{cols} from {frm}{w} order by i.date desc, i.id desc limit ? offset ?",
                         args + [PAGE, off]).fetchall()
    finally: c.close()
    return {"total": total, "items": [dict(club=NAMES.get(r["club"], r["club"]), url=r["url"], date=r["date"], image=r["image"],
                                           title=r["ht"], excerpt=r["ex"]) for r in rows]}

def clubs(_):
    c = db()
    try:
        st = {r["club"]: r for r in c.execute("select club, count(*) n, max(date) latest from items group by club")}
        ck = {r["club"]: r for r in c.execute("select * from checks")}
    finally: c.close()
    out = [dict(id=k["id"], name=k["name"], site=k["site"], count=st[k["id"]]["n"] if k["id"] in st else 0,
                latest=st[k["id"]]["latest"] if k["id"] in st else None, error=ck[k["id"]]["error"] if k["id"] in ck else None) for k in CLUBS]
    return {"clubs": out, "noNews": [{"reason": r, "names": n} for r, n in NO_NEWS]}

API = {"/api/news": news, "/api/clubs": clubs, "/api/status": lambda _: dict(state)}
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css")}

class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, ctype="application/json"):
        if not isinstance(body, bytes): body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (("Content-Type", ctype + "; charset=utf-8"), ("Content-Length", str(len(body))),
                     ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")): self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        ok = (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("localhost", "127.0.0.1")
        if not ok: self.reply(403, {"error": "forbidden"})
        return ok

    def do_GET(self):
        if not self.local(): return
        u = urlsplit(self.path)
        if u.path in STATIC:
            f, t = STATIC[u.path]
            return self.reply(200, (ROOT / "static" / f).read_bytes(), t)
        if u.path not in API: return self.reply(404, {"error": "not found"})
        try: self.reply(200, API[u.path]({k: v[0] for k, v in parse_qs(u.query).items()}))
        except BrokenPipeError: pass
        except Exception:
            traceback.print_exc()
            self.reply(500, {"error": "server error"})

    def do_POST(self):
        if not self.local(): return
        if self.path == "/api/refresh":
            refresh()
            return self.reply(202, dict(state))
        self.reply(404, {"error": "not found"})

    def log_message(self, *a): pass

if __name__ == "__main__":
    init()
    threading.Thread(target=loop, daemon=True).start()
    print(f"http://localhost:{PORT}", flush=True)
    try: ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
    except KeyboardInterrupt: pass

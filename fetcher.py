"""Reads club sites and yields news items: dict(url, title, body, date, image)."""
import html, json, re, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import feedparser
from bs4 import BeautifulSoup

TZ = ZoneInfo("Europe/Ljubljana")
UA = "Mozilla/5.0 (compatible; AlpNovice/1.0)"
MAX_BYTES = 12_000_000
DETAIL_LIMIT = 40          # article pages opened per feed in one refresh
ARCHIVE_FROM = "2015-01-01"  # the one-time archive pass reads back to here
ARCHIVE_DETAILS = 3000     # article pages opened per feed in the archive pass
MAX_PAGES = 500

def quote_url(u):
    return urllib.parse.quote(u, safe="%/:=&?~#+!$,;'@()*[]")

def get(url, tries=2):
    for n in range(tries):
        try:
            req = urllib.request.Request(quote_url(url.split("#")[0]), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read(MAX_BYTES)
        except urllib.error.HTTPError as e:
            if e.code < 500 or n == tries - 1: raise
        except OSError:
            if n == tries - 1: raise
        time.sleep(2)

def soup(data): return BeautifulSoup(data, "html.parser")

BLOCKS = re.compile(r"(?=</?(?:p|br|div|li|tr|td|h[1-6]|blockquote|figcaption|hr)\b)", re.I)
def text(node):
    """Plain text of an HTML string or element, one space between words."""
    s = soup(BLOCKS.sub("\n", str(node or "")))
    for x in s(["script", "style", "noscript", "iframe", "form"]): x.decompose()
    return re.sub(r"\s+", " ", s.get_text()).strip()

def first_image(markup, base):
    for img in soup(str(markup or ""))("img"):
        src = img.get("data-src") or img.get("src") or ""
        if src and not re.search(r"^data:|emoji|smil|s\.w\.org|\.gif|pixel|/p\.png", src):
            u = urllib.parse.urljoin(base, src)
            if u.startswith("http"): return quote_url(u)

MONTHS = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "avg", "sep", "okt", "nov", "dec"]
def parse_date(s):
    """Slovenian dates: 24.11.2026 or 13. oktober 2026, with optional '- 17:50'. Returns the last one found."""
    found = [(int(y), int(m), int(d), rest) for d, m, y, rest in
             re.findall(r"(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4})()", s)]
    for d, m, y, hm in re.findall(r"(\d{1,2})\.\s*([a-zA-Zč]{3,})\,?\s+(\d{4})(?:\s*-\s*(\d{1,2}:\d{2}))?", s):
        if m.lower()[:3] in MONTHS: found.append((int(y), MONTHS.index(m.lower()[:3]) + 1, int(d), hm))
    if not found: return None
    y, m, d, hm = found[-1]
    try: return f"{datetime(y, m, d):%Y-%m-%d}T{(hm or '00:00').zfill(5)}:00"
    except ValueError: return None

def item(url, title, body, date, image=None):
    return {"url": url, "title": text(title) or "(brez naslova)", "body": body, "date": date, "image": image}

# ---- standard feeds ----

def more(known, page, dates, pages=1):
    """Whether to read the next page of a list: normally the first `pages`; in the archive pass, until ARCHIVE_FROM."""
    dates = [d for d in dates if d]
    if page + 1 >= (MAX_PAGES if known.since else pages) or not dates: return False
    if known.since: time.sleep(.3)
    return not known.since or max(dates) >= known.since    # some feeds are not in date order

def wp(o, known, full):
    # Smaller pages in the archive pass: 100 full posts at once can take a slow site past the timeout.
    q = {"per_page": 50 if known.since else 100 if full else 20, "_fields": "date,link,title,content,jetpack_featured_media_url,yoast_head_json.og_image"}
    if o.get("categories"): q["categories"] = o["categories"]
    def load(page, per_page):
        data = get(f"{o['base']}/wp-json/wp/v2/{o.get('type', 'posts')}?{urllib.parse.urlencode({**q, 'per_page': per_page, 'page': page})}")
        return json.loads(data.decode("utf-8-sig"))
    for page in range(1, MAX_PAGES + 1):
        skipped = 0
        try: posts = load(page, q["per_page"])
        except urllib.error.HTTPError as e:
            if page > 1 and e.code == 400: return         # past the last page
            raise
        except OSError:
            if not known.since: raise
            # Some posts are slow to render. Read the page in pieces of 10 and skip a piece that still fails.
            posts, n = [], q["per_page"] // 10
            for sub in range((page - 1) * n + 1, page * n + 1):
                try: posts += load(sub, 10)
                except urllib.error.HTTPError as e:
                    if e.code == 400: break                # past the last page
                    raise
                except OSError: skipped += 10
            if skipped == q["per_page"]: raise
        for p in posts:
            c = p.get("content", {}).get("rendered", "")
            og = (p.get("yoast_head_json") or {}).get("og_image") or [{}]
            yield item(p["link"], p["title"]["rendered"], text(c), p["date"],
                       p.get("jetpack_featured_media_url") or first_image(c, p["link"]) or og[0].get("url"))
        if len(posts) + skipped < q["per_page"] or not more(known, page - 1, [p["date"] for p in posts]): return

def rss(o, known, full):
    """Older entries, if the feed has them: o["older"] is "limitstart" (Joomla, counts entries) or "paged" (WordPress, counts pages)."""
    offset = 0
    for page in range(MAX_PAGES):
        url = o["url"]
        if page and o.get("older"):
            url += ("&" if "?" in url else "?") + f"{o['older']}={offset if o['older'] == 'limitstart' else page + 1}"
        try: f = feedparser.parse(get(url))
        except urllib.error.HTTPError as e:
            if page and e.code == 404: return             # WordPress: past the last page
            raise
        if not f.entries and f.bozo: raise ValueError(f"neveljaven vir: {f.bozo_exception}")
        dates = []
        for e in f.entries:
            c = e.content[0].value if e.get("content") else e.get("summary", "")
            t = e.get("published_parsed") or e.get("updated_parsed")
            date = datetime(*t[:6], tzinfo=timezone.utc).astimezone(TZ).strftime("%Y-%m-%dT%H:%M:%S") if t else None
            title, link = e.get("title", ""), urllib.parse.urljoin(o["url"], e.link)
            # Some feeds prefix the title with the date; keep it only for upcoming events.
            if date and date[:10] <= f"{datetime.now(TZ):%Y-%m-%d}":
                title = re.sub(r"^\d{1,2}\.\d{1,2}\.\d{4}\s+", "", title)
            dates.append(date)
            yield detail(item(link, title, text(c), date, first_image(c, link)), o.get("detail"), known)
        offset += len(f.entries)
        if not o.get("older") or not more(known, page, dates): return

# ---- custom scrapers ----

def detail(it, selector, known):
    """Swap the teaser for the whole article, unless we already have it."""
    if not selector: return it
    if it["url"] in known: it["body"] = None; return it          # None = keep the stored text
    if known.budget <= 0: return it
    known.budget -= 1
    time.sleep(.3)
    try: n = soup(get(it["url"], tries=1)).select_one(selector)
    except OSError: return it
    if n:
        for x in n.select(".avtor, h1, h2.title"): x.decompose()
        t = text(n)
        if len(t) > len(it["body"] or ""): it["body"] = t
        it["image"] = it["image"] or first_image(n, it["url"])
    return it

def join(o, a): return urllib.parse.urljoin(o["url"], a["href"])

def aao(o, known, full):
    for p in range(MAX_PAGES):
        dates = []
        for td in soup(get(f"{o['url']}?page={p}")).select("td"):
            a, d = td.select_one(".views-field-title a"), td.select_one(".views-field-created")
            if not a: continue
            dates.append(parse_date(text(d)))
            yield detail(item(join(o, a), a, text(td.select_one(".views-field-body")), dates[-1],
                              first_image(td, o["url"])), "div.full-node > .content", known)
        if not more(known, p, dates, 3 if full else 1): return

def pak(o, known, full):
    url = o["url"] + ("&MaksimalnoSteviloPrikazanih=5000" if known.since else "")   # the archive: all on one page
    for t in soup(get(url)).select("div.NaslovPrispevka"):
        a, head = t.find("a", href=True), t.find_previous_sibling("div")
        body = t.find_next_sibling("div", class_="DinamicnaVsebina")
        pic = t.find_next_sibling("div")
        while pic and "OkvircekFotografije" not in pic.get("class", []) and "NaslovPrispevka" not in pic.get("class", []):
            pic = pic.find_next_sibling("div")
        if a: yield item(join(o, a), a, text(body), parse_date(text(head)),
                         first_image(pic, o["url"]) if pic and "OkvircekFotografije" in pic["class"] else None)

def grmada(o, known, full):
    for p in range(MAX_PAGES):
        dates = []
        for td in soup(get(f"{o['url']}?pid=&iskanec=&page={p + 1}")).select("td.content"):
            a, body = td.find("a", class_="naslov_vse", href=re.compile("novica_prikazi")), td.find("a", class_="nolink")
            if a and body:
                dates.append(parse_date(td.get_text()[:30]))
                yield item(join(o, a), a, text(body), dates[-1], first_image(td, o["url"]))
        if not more(known, p, dates): return

def tam(o, known, full):
    for p in range(MAX_PAGES):
        dates = []
        for c in soup(get(f"{o['url']}/?stran={p + 1}")).select(".layout_post_1"):
            a, cat = c.select_one("h4 a"), c.select_one(".category")
            if not a: continue
            dates.append(parse_date(text(c.select_one(".meta_date"))))
            if "AO" not in text(cat): continue                   # the rest is general PD news
            url = urllib.parse.urljoin("https://www.pdtam.org/", a["href"])
            yield detail(item(url, a, text(c.select_one(".item_content")), dates[-1],
                              first_image(c.select_one(".item_thumb"), "https://www.pdtam.org/")), ".entry_content", known)
        if not more(known, p, dates): return

def crnuce(o, known, full):
    for p in range(MAX_PAGES):
        dates = []
        for a in soup(get(f"{o['url']}?currentpage={p + 1}")).select("h3.naslov a[href]"):
            box = a.find_parent("div", class_="grid-x")
            dates.append(parse_date(text(box.select_one(".avtor"))))
            yield detail(item(join(o, a), a, text(box.select_one(".besedilo")), dates[-1],
                              first_image(box.select_one(".slika"), o["url"])), "main", known)
        if not more(known, p, dates): return

def obalni(o, known, full):
    for a in soup(get(o["url"])).select('a[href^="/news/"]'):
        h = a.find("h3")
        if not h: continue
        d = a.find(string=re.compile(r"\d{4}$"))
        yield detail(item(join(o, a), h, text(a.select_one("p.line-clamp-4")), parse_date(a.get_text(" ")) if d else None,
                          first_image(a, o["url"])), "p.whitespace-pre-line", known)

def rifnik(o, known, full):
    for d in soup(get(o["url"])).select("div#archiveNews"):
        a = d.find("a", href=True)
        yield detail(item(join(o, a), d.h2, text(d.p), parse_date(text(d.select_one(".date")))), "#showNews", known)

def litija(o, known, full):
    url = o["url"]
    for _ in range(MAX_PAGES if known.since else 9 if full else 1):
        data = json.loads(get(url))
        for p in data["results"]:
            date = datetime.fromisoformat(p["created"]).astimezone(TZ).strftime("%Y-%m-%dT%H:%M:%S")
            yield item(f"http://www.ao-litija.si/article/{p['id']}", html.escape(p["title"]), text(p["body"]), date, p.get("titleImage"))
        url = data.get("next")
        if not url or not url.startswith(o["url"]): break

KINDS = dict(wp=wp, rss=rss, aao=aao, pak=pak, grmada=grmada, tam=tam, crnuce=crnuce, obalni=obalni, rifnik=rifnik, litija=litija)

class Known(set):
    """URLs whose full text we have, plus how many article pages this feed may still open."""
    def __init__(self, urls, archive):
        super().__init__(urls)
        self.budget = ARCHIVE_DETAILS if archive else DETAIL_LIMIT
        self.since = ARCHIVE_FROM if archive else None

def fetch(club, known_urls, full, archive=False):
    """Returns (items, errors) for one club. archive=True also reads older pages, back to ARCHIVE_FROM."""
    items, errors = {}, []
    for kind, o in club["feeds"]:
        if o.get("archive_only") and not archive: continue
        try:
            for it in KINDS[kind](o, Known(known_urls, archive), full or archive):
                # An undated old post would show up as today's news.
                if archive and not it["date"] and it["url"] not in known_urls: continue
                if it["url"].startswith("http"): items.setdefault(it["url"], it)
        except Exception as e:
            errors.append(f"{type(e).__name__}: {e}"[:200])
    return list(items.values()), errors

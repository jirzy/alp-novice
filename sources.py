"""Club list. Based on https://ka.pzs.si/kolektivi.php (checked 8 Dec 2026) plus a few extra finds.

Each club: id, name, site, and `feeds`, a list of (kind, options):
  wp      WordPress REST API: base, optional type (default posts), optional categories
  rss     RSS/Atom/RDF feed: url, optional detail (CSS selector of the text on the article page)
  <name>  a custom scraper from fetcher.py
Any of them: archive_only=True reads it only in the one-time archive pass.
"""

def wp(base, **o): return ("wp", {"base": base, **o})
def rss(url, **o): return ("rss", {"url": url, **o})
def scrape(name, url, **o): return (name, {"url": url, **o})

_C = [
 ("aao", "Akademski AO", "https://www.aao.si", [scrape("aao", "https://www.aao.si/novice")]),
 ("pak", "Posavski AK", "https://pak.si", [scrape("pak", "https://pak.si/?Page=Prispevki")]),
 ("crna", "AK Črna na Koroškem", "https://akcrna.si", [wp("https://akcrna.si")]),
 ("bistrica", "AK Impol Slovenska Bistrica", "https://aksb.si", [wp("https://aksb.si")]),
 ("ravne", "AK Ravne", "https://akravne.si", [wp("https://akravne.si")]),
 ("sg", "AK Slovenj Gradec", "http://alpklubsg.si", [wp("http://alpklubsg.si")]),
 ("vertikala", "AK Vertikala", "https://www.vertikala.com", [rss("https://www.vertikala.com/feed.xml")]),
 ("ajdovscina", "AO Ajdovščina", "http://ao-ajdovscina.si", [wp("http://ao-ajdovscina.si")]),
 ("celje", "AO Celje-Matica", "http://www.aocelje.org", [rss("http://www.aocelje.org/rss"), scrape("grmada", "https://www.aocelje.org/novice-vse.php", archive_only=True)]),
 ("cerkno", "AO Cerkno", "http://www.aocerkno.com", [wp("http://www.aocerkno.com")]),
 ("domzale", "AO Domžale", "https://www.aodomzale.si", [wp("https://www.aodomzale.si")]),
 ("grmada", "AO Grmada Celje", "https://ao.pdgrmada.org", [scrape("grmada", "https://ao.pdgrmada.org/novice-vse.php")]),
 ("jesenice", "AO Jesenice", "http://www.alpinizem.net", [wp("http://www.alpinizem.net")]),
 ("kamnik", "AO Kamnik", "https://aokamnik.si", [wp("https://aokamnik.si")]),
 ("kozjak", "AO Kozjak Maribor", "http://www.kozjak.org", [rss("http://www.kozjak.org/rss", detail=".entry_content")]),
 ("kranj", "AO Kranj", "https://www.aokranj.com", [wp("https://www.aokranj.com")]),
 ("litija", "AO Litija", "http://www.ao-litija.si", [scrape("litija", "https://api.ao-litija.si/api/articles")]),
 ("matica", "AO Ljubljana-Matica", "https://www.pd-ljmatica.si/odseki/ao/", [wp("https://www.pd-ljmatica.si", categories="9,22")]),
 ("menges", "AO Mengeš (PD)", "http://pd-menges.si", [wp("http://pd-menges.si")]),
 ("gorica", "AO Nova Gorica", "https://aopdng.si", [wp("https://aopdng.si")]),
 ("pot", "AO Pot", "https://ao-pot.si", [wp("https://ao-pot.si")]),
 ("radovljica", "AO Radovljica", "https://aoradovljica.com", [wp("https://aoradovljica.com")]),
 ("rasica", "AO Rašica", "http://ao.rasica.org", [wp("http://ao.rasica.org", type="novica"), wp("http://ao.rasica.org", type="zapis"), wp("http://ao.rasica.org")]),
 ("tam", "AO TAM Maribor", "https://www.pdtam.org", [scrape("tam", "https://www.pdtam.org/novice")]),
 ("trzic", "AO Tržič", "https://www.ao-trzic.si", [wp("https://www.ao-trzic.si")]),
 ("vipava", "AO Vipava", "https://www.planinsko-drustvo-vipava.si", [wp("https://www.planinsko-drustvo-vipava.si", categories="10")]),
 ("zeleznicar", "AO Železničar", "http://www.aozeleznicar.org", [rss("http://www.aozeleznicar.org/kaj-se-dogaja?format=feed&type=rss", older="limitstart"), rss("http://www.aozeleznicar.org/obvestila?format=feed&type=rss", older="limitstart")]),
 ("ziri", "AO Žiri", "http://www.pdziri.si", [wp("http://www.pdziri.si", categories="9")]),
 ("crnuce", "Črnuški AO", "https://www.aocrnuce.si", [scrape("crnuce", "https://www.aocrnuce.si/novica.php"), scrape("crnuce", "https://www.aocrnuce.si/prispevki.php")]),
 ("velenje", "Šaleški AO Velenje", "http://www.saleskiao.com", [wp("http://www.saleskiao.com")]),
 ("bricalp", "GŠD BricAlp", "http://www.bricalp.si", [wp("http://www.bricalp.si")]),
 ("obalni", "Obalni AK", "https://www.obalniak.si", [scrape("obalni", "https://www.obalniak.si/news"), scrape("obalni", "https://www.obalniak.si/")]),
 ("rifnik", "PK Rifnik Šentjur", "https://www.pkrifnik.si", [scrape("rifnik", "https://www.pkrifnik.si/novice")]),
 ("soski", "Soški AO", "https://www.pdtolmin.si/odseki/soski-ao", [rss("https://www.pdtolmin.si/odseki/soski-ao?format=feed&type=rss", older="limitstart")]),
 ("loka", "PK Škofja Loka", "https://www.pk-skofjaloka.si", [rss("https://www.pk-skofjaloka.si/feed/", older="paged")]),
 ("freeapproved", "Freeapproved", "https://www.freeapproved.com", [rss("https://www.freeapproved.com/rss.xml")]),
]
CLUBS = [dict(zip(("id", "name", "site", "feeds"), c)) for c in _C]

# On the PZS list, but with no club news we can read.
NO_NEWS = [
 ("Spletna stran s seznama PZS ne deluje", ["AO Bohinj", "ZSAK Rinka", "PK Idrija", "AO Trbovlje"]),
 ("Na seznamu PZS ni spletne strani", ["AO Bovec", "AO Gorje", "AO Jezersko", "Alpski gorniški klub", "Koroški AK", "PD Cempin",
   "AO Idrija", "AS Špaltna", "AS Slovenska Bistrica", "OGŠ PD Kobarid"]),
 ("Le splošne novice planinskega društva", ["AO Ptuj", "AO Koper", "AO Mojstrana", "AO Novo mesto"]),
]

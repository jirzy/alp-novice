"use strict";
// Hosted copy only: answers the page's /api requests from news.json and the bodies-<year> files (made by build.py).
(() => {
  const PAGE = 30;
  let base;
  const years = {};
  const json = async (f, opt) => { const r = await fetch(f, opt); if (!r.ok) throw new Error(r.status); return r.json(); };
  const news = () => base ||= json("news.json", { cache: "no-cache" }).then(d => {
    d.names = Object.fromEntries(d.clubs.map(c => [c.id, c.name]));
    d.items = d.items.map(([club, url, title, date, image]) => ({ club, url, title, date, image, ft: fold(title) }));
    d.byYear = Object.groupBy(d.items, n => n.date.slice(0, 4));
    return d;
  }).catch(e => { base = null; throw e; });
  // Article texts of one year. Needed for the excerpts shown and for searching the content.
  const year = (d, y) => years[y] ||= json(d.years[y]).then(b => {
    d.byYear[y].forEach((n, i) => { n.body = b[i]; n.fb = fold(n.body); n.ex = n.body.length > 260 ? n.body.slice(0, 260) + "…" : n.body; });
  }).catch(e => { delete years[y]; throw e; });
  const texts = (d, items) => Promise.all([...new Set(items.map(n => n.date.slice(0, 4)))].map(y => year(d, y)));

  // Lower case without č/š/ž marks. Keeps the length, so positions match the original text.
  const chars = new Map();
  function fold(s) {
    return s.replace(/[^\x00-\x7f]/g, c => {
      let f = chars.get(c);
      if (f === undefined) {
        f = c.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
        if (f.length !== 1) f = c;
        chars.set(c, f);
      }
      return f;
    }).replace(/[A-Z]+/g, x => x.toLowerCase());
  }

  // Same rules as match() in app.py: words match by prefix minus the final vowel, quotes match exactly.
  function terms(q) {
    const out = [], words = s => fold(s.normalize("NFC")).match(/[\p{L}\p{N}]+/gu) || [];
    const add = (s, start, phrase) => out.push(Object.assign(new RegExp("(^|[^\\p{L}\\p{N}])(" + s + ")", "gu"), { start, phrase }));
    for (const [, phrase, word] of q.matchAll(/"([^"]+)"|([^\s"]+)/g)) {
      if (phrase) { const w = words(phrase); if (w.length) add(w.join("[^\\p{L}\\p{N}]+") + "(?![\\p{L}\\p{N}])", w[0], true); }
      else for (let w of words(word)) { if (w.length >= 4 && /[aeiou]$/.test(w)) w = w.slice(0, -1); add(w, w); }
    }
    return out;
  }
  // Finding the text and checking the character before it is much faster than the pattern.
  const inWord = c => c < 128 ? (c >= 48 && c <= 57) || (c >= 97 && c <= 122) || (c >= 65 && c <= 90) : /[\p{L}\p{N}]/u.test(String.fromCharCode(c));
  function hit(re, s) {
    for (let i = s.indexOf(re.start); i >= 0; i = s.indexOf(re.start, i + 1)) {
      if (i && inWord(s.charCodeAt(i - 1))) continue;
      if (!re.phrase) return true;
      re.lastIndex = Math.max(0, i - 1);
      const m = re.exec(s);
      if (m && m.index + m[1].length === i) return true;
    }
    return false;
  }

  function hits(folded, ts, from, to) {
    const spans = [];
    for (const re of ts) {
      re.lastIndex = 0;
      for (let m; (m = re.exec(folded));) {
        const a = m.index + m[1].length;
        // A prefix hit marks the whole word.
        const tail = /^[\p{L}\p{N}]*/u.exec(folded.slice(a + m[2].length, a + m[2].length + 60))[0].length;
        if (a >= to) break;
        if (a >= from) spans.push([a, Math.min(to, a + m[2].length + tail)]);
      }
    }
    return spans.sort((x, y) => x[0] - y[0]);
  }
  function mark(s, folded, ts, from = 0, to = s.length) {
    let out = "", at = from;
    for (const [a, b] of hits(folded, ts, from, to)) {
      if (a < at) continue;
      out += s.slice(at, a) + "\x01" + s.slice(a, b) + "\x02";
      at = b;
    }
    return out + s.slice(at, to);
  }
  function snippet(n, ts) {
    const first = hits(n.fb, ts, 0, n.body.length)[0];
    if (!first) return n.ex;
    let from = Math.max(0, first[0] - 80);
    if (from) from = Math.min(first[0], n.body.indexOf(" ", from) + 1);
    const to = Math.min(n.body.length, from + 260);
    return (from ? "…" : "") + mark(n.body, n.fb, ts, from, to) + (to < n.body.length ? "…" : "");
  }

  async function search(p) {
    const q = (p.get("q") || "").trim().slice(0, 200), scope = p.get("scope") || "all", off = +p.get("offset") || 0;
    const ts = terms(q), wantBody = scope !== "title", wantTitle = scope !== "content";
    if (q && !ts.length) return { items: [], total: 0 };
    const d = await news();
    if (q && wantBody) await texts(d, d.items);
    const clubs = new Set((p.get("clubs") || "").split(",").filter(x => x in d.names));
    const found = d.items.filter(n => (!clubs.size || clubs.has(n.club)) &&
      ts.every(re => (wantTitle && hit(re, n.ft)) || (wantBody && hit(re, n.fb))));
    const shown = found.slice(off, off + PAGE);
    await texts(d, shown);
    return { total: found.length, items: shown.map(n => ({
      club: d.names[n.club] || n.club, url: n.url, date: n.date, image: n.image,
      title: q && wantTitle ? mark(n.title, n.ft, ts) : n.title,
      excerpt: q && wantBody ? snippet(n, ts) : n.ex })) };
  }

  window.hostedGet = async path => {
    const u = new URL(path, "http://x");
    if (u.pathname === "/api/news") return search(u.searchParams);
    const d = await news();
    if (u.pathname === "/api/clubs") return { clubs: [...d.clubs], noNews: d.noNews };
    const b = document.getElementById("refresh");
    if (b && !b.hidden) {
      const t = document.createElement("span");
      t.textContent = "Osveženo " + new Date(d.updated).toLocaleString("sl-SI", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" });
      b.hidden = true; t.className = "updated"; b.after(t);
    }
    return { running: false };
  };
})();

"use strict";
// Hosted copy only: answers the page's /api requests from news.json and bodies.json (made by build.py).
(() => {
  const PAGE = 30;
  let base, texts;
  const json = async (f, opt) => { const r = await fetch(f, opt); if (!r.ok) throw new Error(r.status); return r.json(); };
  const keep = (p, forget) => { p.catch(forget); return p; };
  const news = () => base ||= keep(json("news.json", { cache: "no-cache" }).then(d => {
    d.names = Object.fromEntries(d.clubs.map(c => [c.id, c.name]));
    d.items = d.items.map(([club, url, title, date, image, ex]) => ({ club, url, title, date, image, ex, ft: fold(title) }));
    return d;
  }), () => { base = null; });
  // The article texts are big, so they load on the first search.
  const bodies = () => texts ||= keep((async () => {
    const d = await news(), b = await json("bodies.json?" + encodeURIComponent(d.updated));
    if (b.updated !== d.updated) throw new Error("mismatch");
    d.items.forEach((n, i) => { n.body = b.bodies[i]; n.fb = fold(n.body); });
  })(), () => { texts = base = null; });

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
    const add = (s, start = s) => out.push(Object.assign(new RegExp("(^|[^\\p{L}\\p{N}])(" + s + ")", "gu"), { start }));
    for (const [, phrase, word] of q.matchAll(/"([^"]+)"|([^\s"]+)/g)) {
      if (phrase) { const w = words(phrase); if (w.length) add(w.join("[^\\p{L}\\p{N}]+") + "(?![\\p{L}\\p{N}])", w[0]); }
      else for (const w of words(word)) add(w.length >= 4 && /[aeiou]$/.test(w) ? w.slice(0, -1) : w);
    }
    return out;
  }
  // The plain-text check is much faster than the pattern, and rules out most articles.
  const hit = (re, s) => { if (!s.includes(re.start)) return false; re.lastIndex = 0; return re.test(s); };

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
    if (q && wantBody) await bodies();
    const d = await news();
    const clubs = new Set((p.get("clubs") || "").split(",").filter(x => x in d.names));
    const found = d.items.filter(n => (!clubs.size || clubs.has(n.club)) &&
      ts.every(re => (wantTitle && hit(re, n.ft)) || (wantBody && hit(re, n.fb))));
    return { total: found.length, items: found.slice(off, off + PAGE).map(n => ({
      club: d.names[n.club] || n.club, url: n.url, date: n.date, image: n.image,
      title: q && wantTitle ? mark(n.title, n.ft, ts) : n.title,
      excerpt: q && wantBody ? snippet(n, ts) : n.ex })) };
  }

  window.hostedGet = async path => {
    const u = new URL(path, "http://x");
    if (u.pathname === "/api/news") return search(u.searchParams);
    const d = await news();
    if (u.pathname === "/api/clubs") return { clubs: [...d.clubs], noNews: d.noNews };
    const b = document.getElementById("refresh"), t = document.createElement("span");
    if (b) {
      t.textContent = "Osveženo " + new Date(d.updated).toLocaleString("sl-SI", { day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" });
      b.hidden = true; t.className = "updated"; b.after(t);
    }
    return { running: false };
  };
})();

"use strict";
const $ = id => document.getElementById(id);
const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const url = new URLSearchParams(location.search);
const picked = new Set((url.get("clubs") || "").split(",").filter(Boolean));
let shown = 0, lastDay = "", request = 0;

$("q").value = url.get("q") || "";
if (["title", "content"].includes(url.get("scope"))) $("scope").value = url.get("scope");
$("clubbox").open = innerWidth > 820;

const wide = matchMedia("(min-width:821px)");
wide.addEventListener("change", e => { $("clubbox").open = e.matches; });

async function get(path) {
  if (window.hostedGet) return window.hostedGet(path);      // hosted copy: no server, see hosted.js
  const r = await fetch(path);
  if (!r.ok) throw new Error(r.status);
  return r.json();
}

function params() {
  const p = new URLSearchParams(), q = $("q").value.trim();
  if (q) { p.set("q", q); if ($("scope").value !== "all") p.set("scope", $("scope").value); }
  if (picked.size) p.set("clubs", [...picked].join(","));
  return p;
}

// Server wraps matches in \x01 … \x02; everything else is plain text.
function marked(s) {
  return s.split("\x01").flatMap((part, i) => {
    if (!i) return [part];
    const [hit, ...rest] = part.split("\x02");
    return [el("mark", { textContent: hit }), rest.join("")];
  });
}

function day(iso) {
  const d = new Date(iso), today = new Date(); today.setHours(0, 0, 0, 0);
  const diff = Math.round((today - new Date(d).setHours(0, 0, 0, 0)) / 864e5);
  if (diff === 0) return "Danes";
  if (diff === 1) return "Včeraj";
  const o = diff < 7 ? { weekday: "long" } : {};
  const s = d.toLocaleDateString("sl-SI", { ...o, day: "numeric", month: "long", year: "numeric" });
  return s[0].toUpperCase() + s.slice(1);
}

function row(n) {
  const a = el("a", { target: "_blank", rel: "noopener noreferrer" }, ...marked(n.title));
  if (/^https?:/.test(n.url)) a.href = n.url;
  const art = el("article", {}, el("div", {}, el("span", { className: "club", textContent: n.club }), el("h3", {}, a), el("p", {}, ...marked(n.excerpt || ""))));
  if (n.image && /^https?:/.test(n.image)) {
    const img = el("img", { loading: "lazy", alt: "", referrerPolicy: "no-referrer" });
    img.onerror = () => img.remove();
    img.src = n.image;
    art.append(img);
  }
  return art;
}

const plural = n => { const r = n % 100; return r === 1 ? "novica" : r === 2 ? "novici" : r === 3 || r === 4 ? "novice" : "novic"; };

async function load(more = false) {
  const id = ++request, p = params();
  const s = p.toString();
  history.replaceState(null, "", s ? "?" + s : location.pathname);
  if (more) p.set("offset", shown);
  let r;
  const slow = setTimeout(() => { if (id === request) $("count").textContent = "Iščem …"; }, 300);
  try { r = await get("/api/news?" + p); }
  catch { if (id === request) $("count").textContent = "Novic ni bilo mogoče naložiti. Poskusi znova čez nekaj minut."; return; }
  finally { clearTimeout(slow); }
  if (id !== request) return;
  if (!more) { $("list").replaceChildren(); shown = 0; lastDay = ""; }
  for (const n of r.items) {
    const d = day(n.date);
    if (d !== lastDay) { $("list").append(el("h2", { textContent: d })); lastDay = d; }
    $("list").append(row(n));
  }
  shown += r.items.length;
  $("count").textContent = `${r.total.toLocaleString("sl-SI")} ${plural(r.total)}`;
  $("more").hidden = shown >= r.total;
  if (!r.total) $("list").append(el("p", { className: "empty", textContent: p.get("q") ? "Ni zadetkov. Poskusi s krajšo besedo ali izberi več klubov." : "Novic še ni. Prvo nalaganje traja nekaj minut." }));
}

async function loadClubs() {
  const r = await get("/api/clubs");
  r.clubs.sort((a, b) => (b.latest || "").localeCompare(a.latest || ""));
  $("clubs").replaceChildren(...r.clubs.map(c => {
    const box = el("input", { type: "checkbox", checked: picked.has(c.id) });
    box.onchange = () => { box.checked ? picked.add(c.id) : picked.delete(c.id); showPicked(); load(); };
    const l = el("label", { title: `${c.site}\n${c.count} ${plural(c.count)}` }, box, el("span", { className: "n", textContent: c.name }));
    if (c.error) l.append(el("span", { className: "warn", textContent: "napaka", title: c.error }));
    else if (c.latest) l.append(el("time", { textContent: new Date(c.latest).toLocaleDateString("sl-SI", c.latest.slice(0, 4) === String(new Date().getFullYear()) ? { day: "numeric", month: "numeric" } : { year: "numeric" }) }));
    return el("li", {}, l);
  }));
  $("missing").replaceChildren(...r.noNews.flatMap(m => [el("h3", { textContent: m.reason }), el("p", { textContent: m.names.join(", ") })]));
}

function showPicked() {
  $("picked").textContent = picked.size ? `(${picked.size})` : "";
  $("clear").hidden = !picked.size;
}

let polling = false;
async function poll() {
  if (polling) return;
  polling = true;
  try {
    for (;;) {
      const s = await get("/api/status");
      $("refresh").disabled = s.running;
      $("refresh").textContent = s.running ? `Osvežujem ${s.done}/${s.total}` : "Osveži";
      if (!s.running) break;
      await new Promise(r => setTimeout(r, 1500));
    }
    await loadClubs();
    if (shown <= 30) await load();
  } catch { $("refresh").disabled = false; $("refresh").textContent = "Osveži"; }
  polling = false;
}

let timer;
$("q").oninput = () => { clearTimeout(timer); timer = setTimeout(() => load(), 200); };
$("scope").onchange = () => load();
$("search").onsubmit = e => { e.preventDefault(); clearTimeout(timer); load(); };
$("more").onclick = () => load(true);
$("refresh").onclick = async () => { try { await fetch("/api/refresh", { method: "POST" }); } catch {} poll(); };
$("clear").onclick = () => { picked.clear(); document.querySelectorAll("#clubs input").forEach(i => { i.checked = false; }); showPicked(); load(); };
showPicked(); load(); loadClubs().catch(() => {}); poll();

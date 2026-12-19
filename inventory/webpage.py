"""The web client: a single self-contained page (HTML, CSS and JavaScript).

It lives in a Python module rather than a separate file so that it is always packaged
with the app, whatever PyInstaller options are used to build it."""

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Audio Inventory</title>
<link rel="icon" type="image/png" sizes="32x32" href="/favicon.png">
<link rel="icon" type="image/png" sizes="256x256" href="/icon-256.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="manifest" href="/manifest.webmanifest">
<meta name="theme-color" content="#1f2a3d">
<meta name="apple-mobile-web-app-title" content="Inventory">
<link rel="preload" href="/fonts/Lexend-Regular.ttf" as="font" type="font/ttf" crossorigin>
<style>
@font-face{font-family:Lexend;font-style:normal;font-weight:400;font-display:swap;src:url(/fonts/Lexend-Regular.ttf) format("truetype")}
@font-face{font-family:Lexend;font-style:normal;font-weight:600;font-display:swap;src:url(/fonts/Lexend-SemiBold.ttf) format("truetype")}
@font-face{font-family:Lexend;font-style:normal;font-weight:700;font-display:swap;src:url(/fonts/Lexend-Bold.ttf) format("truetype")}
:root{--bg:#f4f5f7;--panel:#fff;--line:#d9dce1;--text:#1d2129;--muted:#667085;--accent:#2457c5;--accent-soft:#e8effc;
--out:#1a55b0;--over:#c0262d;--ok:#1d7a33;--sel:#cfdcf7;--drop:#cfe3ff;--radius:6px;
font-family:Lexend,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;font-size:14px;color:var(--text)}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);height:100vh;display:flex;flex-direction:column;overflow:hidden}
button,input,select,textarea{font:inherit;color:inherit}
button{background:#fff;border:1px solid #c4c8cf;border-radius:var(--radius);padding:5px 11px;cursor:pointer;white-space:nowrap}
button:hover{background:#f0f2f5}button:disabled{opacity:.5;cursor:default}
button.primary{background:var(--accent);border-color:var(--accent);color:#fff}button.primary:hover{background:#1d4aa8}
button.danger{color:var(--over)}
input,select,textarea{border:1px solid #c4c8cf;border-radius:var(--radius);padding:5px 8px;background:#fff;min-width:0}
input:focus,select:focus,textarea:focus,button:focus-visible{outline:2px solid var(--accent);outline-offset:-1px}
header{display:flex;align-items:center;gap:6px;padding:6px 12px;background:#1f2a3d;color:#fff}
header h1{font-size:16px;margin:0 14px 0 0;font-weight:600}
.menu{position:relative}.menu>button{background:transparent;border:0;color:#fff;padding:6px 10px}
.menu>button:hover,.menu.open>button{background:#33415c}
.menu .items{display:none;position:absolute;top:100%;left:0;background:#fff;color:var(--text);border:1px solid var(--line);
border-radius:var(--radius);box-shadow:0 8px 24px rgba(0,0,0,.18);min-width:280px;z-index:50;padding:4px 0}
.menu.open .items{display:block}
.menu .items button,.menu .items label{display:flex;gap:8px;align-items:center;width:100%;text-align:left;border:0;border-radius:0;
background:none;padding:7px 14px;cursor:pointer}
.menu .items button:hover,.menu .items label:hover{background:var(--accent-soft)}
.menu hr{border:0;border-top:1px solid var(--line);margin:4px 0}
header .spacer{flex:1}header .conn{font-size:12px;color:#b8c2d6}
#light{flex:none;width:13px;height:13px;border-radius:50%;margin:0 2px 0 8px;background:#8a94a6;border:2px solid rgba(255,255,255,.35);transition:background .3s,box-shadow .3s}
#light.ok{background:#2fbf55;box-shadow:0 0 7px 1px rgba(47,191,85,.75)}
#light.bad{background:#e5343d;box-shadow:0 0 7px 1px rgba(229,52,61,.8);animation:blink 1.2s ease-in-out infinite}
@keyframes blink{50%{box-shadow:0 0 1px 0 rgba(229,52,61,.3)}}
@media (prefers-reduced-motion:reduce){#light.bad{animation:none}}
nav.tabs{display:flex;gap:2px;padding:8px 12px 0;background:var(--bg);border-bottom:1px solid var(--line)}
nav.tabs button{border:1px solid transparent;border-bottom:0;border-radius:var(--radius) var(--radius) 0 0;background:transparent;padding:7px 16px}
nav.tabs button.active{background:var(--panel);border-color:var(--line);margin-bottom:-1px;font-weight:600}
main{flex:1;min-height:0;display:flex;background:var(--panel)}
section.view{display:none;flex:1;min-height:0;min-width:0;padding:10px 12px;gap:12px}section.view.active{display:flex}
.col{display:flex;flex-direction:column;min-width:0;min-height:0;flex:1;gap:8px}
.row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.muted{color:var(--muted)}.small{font-size:12px}
footer{text-align:center;font-size:12px;color:var(--muted);padding:5px;border-top:1px solid var(--line);background:var(--bg)}
#status{font-size:12px;color:var(--muted);padding:3px 12px;border-top:1px solid var(--line);background:var(--bg);min-height:22px}
/* folders */
.folders{width:230px;flex:none;display:flex;flex-direction:column;gap:6px;min-height:0}
.folders h3{margin:0;font-size:13px}
.ftree{flex:1;overflow:auto;border:1px solid var(--line);border-radius:var(--radius);padding:4px 0;user-select:none}
.fnode{display:flex;align-items:center;gap:4px;padding:3px 8px;cursor:pointer;white-space:nowrap}
.fnode:hover{background:#f2f4f7}.fnode.sel{background:var(--sel)}.fnode.drop{background:var(--drop);outline:1px dashed var(--accent)}
.fnode .tw{width:14px;text-align:center;color:var(--muted);flex:none}.fnode.special{color:var(--muted)}
.fnode .cnt{color:var(--muted);font-size:12px}
.fbtns{display:grid;grid-template-columns:1fr 1fr;gap:4px}.fbtns button{padding:4px 6px}
/* tables */
.tablewrap{flex:1;overflow:auto;border:1px solid var(--line);border-radius:var(--radius);min-height:80px}
table{border-collapse:collapse;width:100%}
thead th{position:sticky;top:0;background:#eef0f3;border-bottom:1px solid var(--line);text-align:left;padding:6px 8px;font-weight:600;
cursor:pointer;white-space:nowrap;user-select:none;z-index:1}
tbody td{padding:4px 8px;border-bottom:1px solid #eef0f3;white-space:nowrap;max-width:280px;overflow:hidden;text-overflow:ellipsis}
tbody tr{cursor:default}tbody tr:hover{background:#f6f8fb}tbody tr.sel{background:var(--sel)}
tr.out td{color:var(--out)}tr.overdue td{color:var(--over)}
.tablewrap:focus{outline:2px solid var(--accent);outline-offset:-2px}
.actions{display:flex;gap:6px;flex-wrap:wrap;align-items:center}.actions .count{margin-left:auto}
/* station */
.station{display:grid;grid-template-columns:1fr 1fr;gap:12px;flex:1;min-height:0}
fieldset{border:1px solid var(--line);border-radius:var(--radius);padding:10px 12px;margin:0;display:flex;flex-direction:column;gap:8px;min-height:0;min-width:0}
legend{font-weight:600;padding:0 4px}
.person-chip{font-weight:600;font-size:15px;min-height:22px}
.msg{min-height:20px;font-size:13px}.msg.err{color:var(--over)}.msg.ok{color:var(--ok)}
/* modal */
.backdrop{position:fixed;inset:0;background:rgba(20,25,35,.45);display:flex;align-items:flex-start;justify-content:center;z-index:100;padding:40px 12px;overflow:auto}
.modal{background:#fff;border-radius:10px;box-shadow:0 20px 50px rgba(0,0,0,.3);min-width:340px;max-width:min(960px,100%);display:flex;flex-direction:column}
.modal h2{font-size:16px;margin:0;padding:14px 18px;border-bottom:1px solid var(--line)}
.modal .body{padding:14px 18px;display:flex;flex-direction:column;gap:10px}
.modal .foot{display:flex;gap:8px;justify-content:flex-end;padding:12px 18px;border-top:1px solid var(--line);align-items:center}
.modal .foot .left{margin-right:auto}
.form{display:grid;grid-template-columns:190px 1fr;gap:7px 10px;align-items:center}
.form label{color:#344054}.form textarea{min-height:80px;resize:vertical}
.subtabs{display:flex;gap:2px;border-bottom:1px solid var(--line);flex-wrap:wrap}
.subtabs button{border:0;border-bottom:2px solid transparent;border-radius:0;background:none;padding:6px 10px}
.subtabs button.active{border-bottom-color:var(--accent);font-weight:600}
.pick{border:1px solid var(--line);border-radius:var(--radius);max-height:320px;overflow:auto}
.pick div{padding:5px 10px;cursor:pointer}.pick div:hover{background:#f2f4f7}.pick div.sel{background:var(--sel)}
.preview{background:#d9d9d9;border-radius:var(--radius);padding:16px;display:flex;justify-content:center;align-items:center;min-height:150px}
.preview svg{background:#fff;box-shadow:0 0 0 1px #888;max-width:100%;height:auto}
.grid2{display:grid;grid-template-columns:auto 1fr auto 1fr;gap:7px 10px;align-items:center}
.toast{position:fixed;bottom:60px;left:50%;transform:translateX(-50%);background:#1f2a3d;color:#fff;padding:9px 16px;border-radius:8px;
box-shadow:0 8px 24px rgba(0,0,0,.25);z-index:200;max-width:90vw}
pre.report{font-family:inherit;max-height:420px;overflow:auto;background:#f6f7f9;padding:10px;border-radius:var(--radius);font-size:12px;margin:0}
#login{position:fixed;inset:0;background:var(--bg);display:none;align-items:center;justify-content:center;z-index:300}
#login form{background:#fff;padding:24px;border-radius:10px;box-shadow:0 10px 30px rgba(0,0,0,.15);display:flex;flex-direction:column;gap:10px;width:320px}
/* camera scanning */
.scanbtn{padding:5px 9px}
.scanframe{position:relative;border-radius:8px;overflow:hidden;background:#000;box-shadow:0 0 0 3px transparent;transition:box-shadow .2s}
.scanframe .scanline{position:absolute;left:12%;right:12%;top:50%;height:2px;background:rgba(255,60,60,.85);box-shadow:0 0 6px rgba(255,0,0,.8);pointer-events:none}
.scanframe.hit{animation:hit .6s}.scanframe.miss{animation:miss .6s}
@keyframes hit{0%{box-shadow:0 0 0 6px #1d7a33}100%{box-shadow:0 0 0 3px transparent}}
@keyframes miss{0%{box-shadow:0 0 0 6px #c0262d}100%{box-shadow:0 0 0 3px transparent}}
.scanresult{font-size:16px;font-weight:600;min-height:24px}.scanresult.ok{color:var(--ok)}.scanresult.err{color:var(--over)}
.scanlog{max-height:120px;overflow:auto}.scanlog .ok{color:var(--ok)}.scanlog .err{color:var(--over)}
a.button{display:inline-block;text-decoration:none;border:1px solid var(--accent);border-radius:var(--radius);padding:7px 12px;background:var(--accent);color:#fff}
@media (max-width:900px){.folders{width:170px}.station{grid-template-columns:1fr}.form{grid-template-columns:1fr}}
/* phones */
@media (max-width:640px){
  body{height:100dvh}
  input,select,textarea{font-size:16px}  /* stops iPhone zooming in on every field */
  header{padding:4px 6px;gap:2px}header h1{font-size:14px;margin-right:4px}.menu>button{padding:6px 7px}header .conn{display:none}
  .menu .items{min-width:240px}
  nav.tabs{overflow-x:auto;padding:6px 6px 0}nav.tabs button{padding:7px 10px}
  section.view{flex-direction:column;overflow:auto;padding:8px}
  section.view .col{flex:none}
  .folders{width:auto;flex:none;max-height:170px}.ftree{min-height:60px}
  .tablewrap{flex:none;height:45vh}
  .station{display:flex;flex-direction:column;flex:none}.station fieldset{flex:none}.station .tablewrap{height:30vh}
  #a-q,#p-q,#h-q{width:auto!important;flex:1}
  .modal{min-width:0;width:100%!important}.backdrop{padding:8px 4px}
  .grid2{grid-template-columns:auto 1fr}
  footer{font-size:10px;padding:3px}
}
</style>
</head>
<body>
<header>
  <h1>Audio Inventory</h1>
  <div class="menu" id="m-file"><button>File</button><div class="items">
    <button data-act="import-assets">Import assets CSV…</button>
    <button data-act="export-all">Export all assets CSV</button>
    <button data-act="export-filtered">Export shown/filtered assets CSV</button>
    <hr>
    <button data-act="import-people">Import people CSV…</button>
    <button data-act="export-people">Export people CSV</button>
    <button data-act="export-history">Export checkout history CSV</button>
    <label><input type="checkbox" id="opt-folder-col" checked> Include FOLDER column in exports</label>
    <hr>
    <button data-act="backup">Download database backup</button>
  </div></div>
  <div class="menu" id="m-inv"><button>Inventory</button><div class="items">
    <button data-act="new-asset">New asset…</button>
    <button data-act="print-selected">Print labels for selected…</button>
    <button data-act="find">Find…</button>
    <hr>
    <button data-act="new-folder">New folder…</button>
    <button data-act="move-selected">Move selected assets to folder…</button>
    <button data-act="dup-selected">Duplicate selected asset…</button>
    <button data-act="bulk-selected">Bulk edit selected assets…</button>
    <hr>
    <button data-act="lists">Edit lists (types, locations, statuses)…</button>
  </div></div>
  <div class="menu" id="m-help"><button>Help</button><div class="items">
    <button data-act="about">About</button>
  </div></div>
  <div class="spacer"></div>
  <span class="conn" id="conn">Connecting…</span>
  <span id="light" role="status" aria-live="polite" aria-label="Connecting to the database host" title="Connecting…"></span>
</header>
<nav class="tabs">
  <button data-tab="assets" class="active">Assets</button>
  <button data-tab="station">Check out / in</button>
  <button data-tab="people">People</button>
  <button data-tab="history">History</button>
</nav>
<main>
  <section class="view active" id="v-assets">
    <div class="folders" id="af"></div>
    <div class="col">
      <div class="row"><label>Search</label><input id="a-q" style="width:320px" placeholder="name, number, brand, model, serial, notes…">
        <button id="a-clear">Clear filters</button><button class="scanbtn" id="a-scan" title="Find an asset by scanning its label">📷 Scan</button></div>
      <div class="row">
        <label>Type</label><select id="a-type"></select>
        <label>Location</label><select id="a-location"></select>
        <label>Status</label><select id="a-status"></select>
        <label>Custody</label><select id="a-custody"><option>All</option><option>Available</option><option>Checked out</option><option>Overdue</option></select>
      </div>
      <div class="tablewrap" id="a-table" tabindex="0"></div>
      <div class="actions">
        <button data-a="new">New…</button><button data-a="edit">Edit…</button><button data-a="dup">Duplicate…</button>
        <button data-a="delete" class="danger">Delete</button><button data-a="move">Move to folder…</button>
        <button data-a="unfile">Remove from folder</button><button data-a="bulk">Bulk edit…</button>
        <button data-a="labels">Print labels…</button><button data-a="checkout">Check out…</button><button data-a="checkin">Check in</button>
        <span class="count muted" id="a-count"></span>
      </div>
    </div>
  </section>
  <section class="view" id="v-station">
    <div class="station">
      <fieldset>
        <legend>Check out</legend>
        <label>1. Person (scan badge or type name, then Enter)</label>
        <div class="row"><input id="s-pq" style="flex:1"><button id="s-find">Find…</button><button class="scanbtn" id="s-pscan" title="Scan a badge with the camera">📷 Scan</button></div>
        <div class="person-chip" id="s-person">No person selected</div>
        <div class="row"><label>Due date</label><input id="s-due" style="width:140px" placeholder="M/D/YYYY or +7">
          <label>Notes</label><input id="s-notes" style="flex:1"></div>
        <label>2. Scan or type asset numbers (Enter after each)</label>
        <div class="row"><input id="s-aq" style="flex:1"><button class="scanbtn" id="s-ascan" title="Scan items with the camera">📷 Scan items</button></div>
        <div class="tablewrap" id="s-cart"></div>
        <div class="row"><button id="s-remove">Remove</button><button id="s-clear">Clear</button>
          <span style="flex:1"></span><button class="primary" id="s-go">3. Check out</button></div>
        <div class="msg" id="s-msg-out"></div>
      </fieldset>
      <fieldset>
        <legend>Check in</legend>
        <label>Scan or type asset numbers (each is checked in on Enter)</label>
        <div class="row"><input id="s-iq" style="flex:1"><button class="scanbtn" id="s-iscan" title="Scan items with the camera">📷 Scan items</button></div>
        <label>Return notes (optional)</label>
        <input id="s-inotes">
        <div class="tablewrap" id="s-log"></div>
        <div class="msg" id="s-msg-in"></div>
      </fieldset>
    </div>
  </section>
  <section class="view" id="v-people">
    <div class="folders" id="pf"></div>
    <div class="col">
      <div class="row"><label>Search</label><input id="p-q" style="width:320px"></div>
      <div class="tablewrap" id="p-table" tabindex="0" style="flex:3"></div>
      <div class="actions">
        <button data-p="new">New…</button><button data-p="edit">Edit…</button><button data-p="delete" class="danger">Delete</button>
        <button data-p="move">Move to folder…</button><button data-p="unfile">Remove from folder</button>
        <button data-p="labels">Print ID labels…</button><span class="count muted" id="p-count"></span>
      </div>
      <div class="row"><strong id="p-items-title">Items checked out to selected person</strong></div>
      <div class="tablewrap" id="p-items" tabindex="0" style="flex:2"></div>
      <div class="row"><button id="p-checkin">Check in selected items</button></div>
    </div>
  </section>
  <section class="view" id="v-history">
    <div class="col">
      <div class="row"><label>Search</label><input id="h-q" style="width:320px">
        <label><input type="checkbox" id="h-open"> Only items still out</label>
        <span style="flex:1"></span><button data-act="export-history">Export history CSV</button></div>
      <div class="tablewrap" id="h-table"></div>
    </div>
  </section>
</main>
<div id="status"></div>
<footer id="footer">Copyright (c) 2026 Kyle Jensen Sound Design · MIT License</footer>
<div id="login"><form id="login-form">
  <h2 style="margin:0">Audio Inventory</h2><label>Password</label><input type="password" id="login-pw" autocomplete="current-password">
  <button class="primary">Sign in</button><div class="msg err" id="login-msg"></div></form></div>
<input type="file" id="file-input" accept=".csv,text/csv" hidden>
<script>
"use strict";
// ------------------------------------------------------------------ utilities
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const el = (tag, attrs = {}, ...kids) => { const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) { if (k === "class") e.className = v; else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "html") e.innerHTML = v; else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v); }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(k)); return e; };
const isMac = /Mac/.test(navigator.platform);
let META = null, VERSION = null, stale = false, modalDepth = 0;
const state = {tab: "assets", aFolder: null, pFolder: null, aSel: new Set(), pSel: new Set(), aRows: [], pRows: [],
  person: null, cart: [], aSort: null, pSort: null, hSort: null, open: {}};

class HttpError extends Error { constructor(status, msg) { super(msg); this.status = status; } }
async function api(path, opts = {}) {
  const init = {method: opts.method || "GET", headers: {"X-Requested-With": "AudioInventory"}, credentials: "same-origin"};
  if (opts.json !== undefined) { init.body = JSON.stringify(opts.json); init.headers["Content-Type"] = "application/json"; }
  else if (opts.body !== undefined) { init.body = opts.body; init.headers["Content-Type"] = "text/csv"; }
  let timer;
  if (opts.timeout) { const ac = new AbortController(); init.signal = ac.signal; timer = setTimeout(() => ac.abort(), opts.timeout); }
  let r;
  try { r = await fetch(path, init); }
  catch (e) { setConn(false, "Not connected to the server"); throw new HttpError(0, "Can't reach the server. Check the network connection."); }
  finally { clearTimeout(timer); }
  if (r.ok) setConn(true);
  else if (r.status >= 500) setConn(false, "The server can't read the database");
  if (r.status === 401 && path !== "/api/login") { showLogin(); throw new HttpError(401, "Please sign in"); }
  if (opts.blob) { if (!r.ok) throw new HttpError(r.status, (await r.json()).error); return r; }
  const data = await r.json().catch(() => ({error: `HTTP ${r.status}`}));
  if (!r.ok) throw new HttpError(r.status, data.error || `HTTP ${r.status}`);
  return data;
}
const qs = o => Object.entries(o).filter(([, v]) => v != null && v !== "").map(([k, v]) => `${k}=${encodeURIComponent(v)}`).join("&");
function toast(msg, ms = 3500) { const t = el("div", {class: "toast"}, msg); document.body.append(t); setTimeout(() => t.remove(), ms); }
function setStatus(msg) { $("#status").textContent = msg; }
async function guard(fn) { try { return await fn(); } catch (e) { if (e.status !== 401) await alertBox("Error", e.message); } }
function download(url) { const a = el("a", {href: url}); document.body.append(a); a.click(); a.remove(); }
async function downloadPost(path, json, fallbackName) {
  const r = await api(path, {method: "POST", json, blob: true});
  const cd = r.headers.get("Content-Disposition") || ""; const m = cd.match(/filename="([^"]+)"/);
  const url = URL.createObjectURL(await r.blob()); const a = el("a", {href: url, download: m ? m[1] : fallbackName});
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 30000);
}
function sortKey(v) {
  const s = String(v ?? ""); const m = s.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})(?: (\d{1,2}):(\d{2})(?::(\d{2}))? ?(AM|PM)?)?$/i);
  if (m) { let h = +(m[4] || 0); if (m[7]) { h %= 12; if (/pm/i.test(m[7])) h += 12; } return [1, new Date(+m[3], m[1] - 1, +m[2], h, +(m[5] || 0), +(m[6] || 0)).getTime(), ""]; }
  if (s !== "" && !isNaN(+s)) return [0, +s, ""]; return [2, 0, s.toLowerCase()];
}
function cmp(a, b) { const x = sortKey(a), y = sortKey(b); return x[0] - y[0] || x[1] - y[1] || (x[2] < y[2] ? -1 : x[2] > y[2] ? 1 : 0); }

// ------------------------------------------------------------------ modal dialogs
function modal(title, body, buttons, opts = {}) {
  return new Promise(resolve => {
    modalDepth++;
    const close = v => { back.remove(); modalDepth--; document.removeEventListener("keydown", onKey, true); resolve(v); if (!modalDepth && stale) refreshAll(); };
    const foot = el("div", {class: "foot"});
    if (opts.left) foot.append(el("div", {class: "left row"}, opts.left));
    for (const b of buttons) foot.append(el("button", {class: b.primary ? "primary" : (b.danger ? "danger" : ""), onclick: async () => {
      if (b.action) { const r = await b.action(); if (r === false) return; close(r === undefined ? b.value : r); } else close(b.value); }}, b.label));
    const box = el("div", {class: "modal", style: opts.width ? `width:${opts.width}` : ""}, el("h2", {}, title), el("div", {class: "body"}, body), foot);
    const back = el("div", {class: "backdrop", onmousedown: e => { if (e.target === back && !opts.sticky) close(undefined); }}, box);
    const onKey = e => { if (e.key === "Escape") { e.stopPropagation(); close(undefined); }
      if (e.key === "Enter" && opts.enter && e.target.tagName !== "TEXTAREA") { e.preventDefault(); foot.querySelector("button.primary")?.click(); } };
    document.addEventListener("keydown", onKey, true);
    document.body.append(back);
    setTimeout(() => (box.querySelector("[autofocus]") || box.querySelector("input,select,textarea,button.primary"))?.focus(), 30);
  });
}
const alertBox = (title, msg) => modal(title, el("div", {style: "white-space:pre-wrap;max-width:560px"}, msg), [{label: "OK", primary: true, value: true}], {enter: true});
const confirmBox = (title, msg, ok = "OK", danger = false) => modal(title, el("div", {style: "white-space:pre-wrap;max-width:560px"}, msg),
  [{label: "Cancel", value: false}, {label: ok, primary: !danger, danger, value: true}], {enter: !danger});
async function promptBox(title, label, value = "") {
  const inp = el("input", {value, autofocus: true, style: "width:100%"});
  const r = await modal(title, [el("label", {}, label), inp], [{label: "Cancel", value: null}, {label: "OK", primary: true, action: () => inp.value.trim() || false}], {enter: true});
  return r || null;
}

// ------------------------------------------------------------------ generic table
function renderTable(wrap, cols, rows, o) {
  // o: {key, sel:Set, sort:{col,rev}, onSort, onOpen, rowClass, dragKind, onSelChange}
  if (o.sort) rows = [...rows].sort((a, b) => cmp(a[o.sort.col], b[o.sort.col]) * (o.sort.rev ? -1 : 1));
  wrap._rows = rows;
  const head = cols.map(c => `<th data-c="${c[0]}" style="${c[2] ? `min-width:${c[2]}px` : ""}">${esc(c[1])}${o.sort && o.sort.col === c[0] ? (o.sort.rev ? " ▼" : " ▲") : ""}</th>`).join("");
  const body = rows.map((r, i) => `<tr data-i="${i}" class="${o.sel && o.sel.has(r[o.key]) ? "sel " : ""}${o.rowClass ? o.rowClass(r) : ""}"${o.dragKind ? ' draggable="true"' : ""}>` +
    cols.map(c => `<td title="${esc(r[c[0]])}">${esc(r[c[0]])}</td>`).join("") + "</tr>").join("");
  wrap.innerHTML = `<table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table>`;
  wrap.onclick = e => {
    const th = e.target.closest("th"); if (th) { const c = th.dataset.c; o.onSort({col: c, rev: o.sort && o.sort.col === c ? !o.sort.rev : false}); return; }
    const tr = e.target.closest("tbody tr"); if (!tr || !o.sel) return;
    const i = +tr.dataset.i, id = rows[i][o.key];
    if (e.shiftKey && wrap._last != null) { const [a, b] = [Math.min(wrap._last, i), Math.max(wrap._last, i)];
      if (!(e.ctrlKey || e.metaKey)) o.sel.clear(); for (let k = a; k <= b; k++) o.sel.add(rows[k][o.key]); }
    else if (e.ctrlKey || e.metaKey) { o.sel.has(id) ? o.sel.delete(id) : o.sel.add(id); wrap._last = i; }
    else { o.sel.clear(); o.sel.add(id); wrap._last = i; }
    paintSel(wrap, rows, o); o.onSelChange && o.onSelChange();
  };
  wrap.ondblclick = e => { const tr = e.target.closest("tbody tr"); if (tr && o.onOpen) o.onOpen(rows[+tr.dataset.i]); };
  wrap.onkeydown = e => {
    if (!o.sel) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a") { e.preventDefault(); rows.forEach(r => o.sel.add(r[o.key])); paintSel(wrap, rows, o); o.onSelChange && o.onSelChange(); }
    if (e.key === "Enter" && o.onOpen && o.sel.size) { const r = rows.find(r => o.sel.has(r[o.key])); r && o.onOpen(r); }
    if ((e.key === "Delete" || (isMac && e.key === "Backspace")) && o.onDelete) o.onDelete();
  };
  if (o.dragKind) wrap.ondragstart = e => {
    const tr = e.target.closest("tbody tr"); if (!tr) return; const id = rows[+tr.dataset.i][o.key];
    if (!o.sel.has(id)) { o.sel.clear(); o.sel.add(id); paintSel(wrap, rows, o); o.onSelChange && o.onSelChange(); }
    e.dataTransfer.setData("text/x-items", JSON.stringify({kind: o.dragKind, ids: [...o.sel]})); e.dataTransfer.effectAllowed = "move";
  };
}
function paintSel(wrap, rows, o) { $$("tbody tr", wrap).forEach(tr => tr.classList.toggle("sel", o.sel.has(rows[+tr.dataset.i][o.key]))); }

// ------------------------------------------------------------------ folders
// asset folders show only on the Assets tab and people folders only on the People tab
const foldersOf = kind => META.folders.filter(f => f.kind === kind);
function folderChildren(kind) { const ch = {}; for (const f of foldersOf(kind)) (ch[f.parent_id ?? "root"] ||= []).push(f);
  for (const k in ch) ch[k].sort((a, b) => a.name.localeCompare(b.name, undefined, {sensitivity: "base"})); return ch; }
function folderTotal(fid, kind, ch) { return (META.folder_counts[kind][String(fid)] || 0) + (ch[fid] || []).reduce((n, c) => n + folderTotal(c.id, kind, ch), 0); }
const folderPath = id => (META.folders.find(f => f.id === id) || {}).path || "";

function renderFolders(box, kind) {
  const ch = folderChildren(kind), selKey = kind === "asset" ? "aFolder" : "pFolder", noun = kind === "asset" ? "assets" : "people";
  const sel = state[selKey];
  const node = (key, label, depth, opts = {}) => {
    const n = el("div", {class: `fnode${sel === key ? " sel" : ""}${opts.special ? " special" : ""}`, style: `padding-left:${8 + depth * 16}px`, "data-key": key ?? "all"},
      el("span", {class: "tw", onclick: e => { if (opts.kids) { e.stopPropagation(); state.open[key] = !isOpen(key); renderFolders(box, kind); } }}, opts.kids ? (isOpen(key) ? "▾" : "▸") : ""),
      el("span", {}, label), el("span", {class: "cnt"}, `(${opts.count})`));
    n.onclick = () => { state[selKey] = key; kind === "asset" ? (state.aSel.clear(), loadAssets()) : (state.pSel.clear(), loadPeople()); renderFolders(box, kind); };
    // drop target: items onto folders, folders onto folders
    if (opts.drop !== undefined) {
      n.ondragover = e => { e.preventDefault(); n.classList.add("drop"); };
      n.ondragleave = () => n.classList.remove("drop");
      n.ondrop = e => { e.preventDefault(); n.classList.remove("drop");
        const items = e.dataTransfer.getData("text/x-items"), fold = e.dataTransfer.getData("text/x-folder");
        if (items) { const d = JSON.parse(items); if (d.kind === kind) fileItems(kind, d.ids, opts.drop); }
        else if (fold && +fold !== opts.drop) moveFolder(+fold, opts.drop); };
    }
    if (typeof key === "number") { n.draggable = true; n.ondragstart = e => e.dataTransfer.setData("text/x-folder", String(key)); }
    return n;
  };
  const isOpen = k => state.open[k] !== false;
  const tree = el("div", {class: "ftree"});
  tree.append(node(null, `All ${noun}`, 0, {special: true, count: kind === "asset" ? META.asset_count : META.people_count, drop: null && undefined}));
  tree.firstChild.ondragover = null;
  tree.append(node("unfiled", "Not in a folder", 0, {special: true, count: META.folder_counts[kind]["None"] || 0, drop: null}));
  const add = (pid, depth) => { for (const f of ch[pid] || []) { const kids = !!(ch[f.id] || []).length;
    tree.append(node(f.id, f.name, depth, {kids, count: folderTotal(f.id, kind, ch), drop: f.id})); if (kids && isOpen(f.id)) add(f.id, depth + 1); } };
  add("root", 0);
  // dropping a folder on "Not in a folder" moves it to the top level
  const unf = tree.children[1]; const old = unf.ondrop;
  unf.ondrop = e => { const fold = e.dataTransfer.getData("text/x-folder"); if (fold) { e.preventDefault(); unf.classList.remove("drop"); moveFolder(+fold, null); } else old(e); };
  const selF = typeof sel === "number" ? sel : null;
  box.replaceChildren(el("h3", {}, "Folders"), tree,
    el("div", {class: "fbtns"},
      el("button", {onclick: () => newFolder(null, kind)}, "New folder"),
      el("button", {onclick: () => selF ? newFolder(selF, kind) : alertBox("New subfolder", "Select the folder to put the new subfolder in.")}, "Subfolder"),
      el("button", {onclick: () => selF && renameFolder(selF), disabled: !selF}, "Rename"),
      el("button", {onclick: () => selF && deleteFolder(selF), disabled: !selF}, "Delete"),
      el("button", {onclick: () => selF && moveFolder(selF, null), disabled: !selF, style: "grid-column:1/3"}, "Move to top level")),
    el("div", {class: "muted small"}, `Drag ${noun} onto a folder to file them; drag a folder onto another to nest it.`));
}
async function reloadMeta() { META = await api("/api/meta"); VERSION = META.version; $("#footer").textContent = META.footer; fillFilters(); }
async function newFolder(parent, kind, select = true) {
  const name = await promptBox(kind === "person" ? "New people folder" : "New asset folder",
    parent ? `Folder name inside “${folderPath(parent)}”:` : "Folder name:"); if (!name) return null;
  return guard(async () => { const r = await api("/api/folders", {method: "POST", json: {name, parent_id: parent, kind}});
    await reloadMeta(); if (select) { state[kind === "asset" ? "aFolder" : "pFolder"] = r.id; await refreshAll(); } return r.id; });
}
async function renameFolder(id) {
  const f = META.folders.find(f => f.id === id); const name = await promptBox("Rename folder", "New name:", f.name);
  if (name && name !== f.name) guard(async () => { await api(`/api/folders/${id}`, {method: "PUT", json: {name}}); await refreshAll(); });
}
async function moveFolder(id, parent) { guard(async () => { await api(`/api/folders/${id}`, {method: "PUT", json: {parent_id: parent}}); await refreshAll(); }); }
async function deleteFolder(id) {
  await guard(async () => { const s = await api(`/api/folders/${id}`);
    const sub = s.subfolders ? ` and its ${s.subfolders} subfolder(s)` : "";
    const inside = s.kind === "person" ? `${s.people} person/people` : `${s.assets} asset(s)`;
    if (!await confirmBox("Delete folder", `Delete “${s.path}”${sub}?\n\nThe ${inside} inside are NOT deleted; they just won't be in a folder any more.`, "Delete", true)) return;
    await api(`/api/folders/${id}`, {method: "DELETE"}); if (state.aFolder === id) state.aFolder = null; if (state.pFolder === id) state.pFolder = null; await refreshAll(); });
}
async function fileItems(kind, ids, folder) {
  if (!ids.length) return;
  await guard(async () => { await api(`/api/${kind}/folder`, {method: "POST", json: {ids, folder_id: folder}});
    setStatus(`Moved ${ids.length} ${kind === "asset" ? "asset(s)" : "person/people"} to ${folder ? "“" + folderPath(folder) + "”" : "no folder"}`); await refreshAll(); });
}
function folderSelect(kind, current) {
  const s = el("select", {style: "width:100%"}, el("option", {value: ""}, "(no folder)"));
  for (const f of foldersOf(kind).sort((a, b) => a.path.localeCompare(b.path))) s.append(el("option", {value: f.id, selected: f.id === current}, f.path));
  return s;
}
async function pickFolder(kind, count, noun, current) {
  let chosen = current ?? "none";
  const list = el("div", {class: "pick", style: "min-width:360px"});
  const draw = () => { list.replaceChildren(el("div", {class: chosen === "none" ? "sel" : "", onclick: () => { chosen = "none"; draw(); }, ondblclick: () => ok.click()}, "(no folder: remove from folder)"));
    for (const f of foldersOf(kind).sort((a, b) => a.path.localeCompare(b.path)))
      list.append(el("div", {class: chosen === f.id ? "sel" : "", style: `padding-left:${10 + (f.path.split("/").length - 1) * 16}px`, onclick: () => { chosen = f.id; draw(); }, ondblclick: () => ok.click()}, f.name)); };
  draw();
  const ok = el("button", {hidden: true});
  const p = modal(`Move ${count} ${noun} to folder`, list, [{label: "Cancel", value: undefined}, {label: "Move", primary: true, action: () => ({folder: chosen === "none" ? null : chosen})}],
    {left: el("button", {onclick: async () => { const id = await newFolder(typeof chosen === "number" ? chosen : null, kind, false); if (id) { chosen = id; draw(); } }}, "New folder…")});
  ok.onclick = () => list.closest(".modal").querySelector("button.primary").click();
  return p;
}

// ------------------------------------------------------------------ assets tab
const A_COLS = [["ASSETBARCODE", "Asset #", 95], ["ASSETNAME", "Item name", 200], ["BRAND", "Brand"], ["MODEL", "Model"], ["ASSETTYPE", "Type"],
  ["LOCATION", "Location"], ["STATUS", "Status"], ["CONDITION", "Condition"], ["CUSTODIAN", "Checked out to"], ["DUE", "Due"], ["FOLDER", "Folder"], ["SERIALNUMBER", "Serial"]];
function fillFilters() {
  for (const k of ["type", "location", "status"]) { const s = $(`#a-${k}`), v = s.value;
    s.replaceChildren(el("option", {value: ""}, "All"), ...META.lookups[k].map(n => el("option", {}, n))); s.value = META.lookups[k].includes(v) ? v : ""; }
}
function assetQuery() { const c = $("#a-custody").value;
  return {q: $("#a-q").value, type: $("#a-type").value, location: $("#a-location").value, status: $("#a-status").value,
    custody: c === "All" ? "" : c, folder: state.aFolder === null ? "" : state.aFolder}; }
async function loadAssets() {
  const r = await api("/api/assets?" + qs(assetQuery())); state.aRows = r.rows;
  const ids = new Set(r.rows.map(x => x.ASSETID)); for (const i of [...state.aSel]) if (!ids.has(i)) state.aSel.delete(i);
  drawAssets(); $("#a-count")._total = r.total; countAssets();
}
function drawAssets() {
  renderTable($("#a-table"), A_COLS, state.aRows, {key: "ASSETID", sel: state.aSel, sort: state.aSort, dragKind: "asset",
    onSort: s => { state.aSort = s; drawAssets(); }, onOpen: r => editAsset(r.ASSETID), onSelChange: countAssets, onDelete: deleteAssets,
    rowClass: r => r.OVERDUE ? "overdue" : (r.OUT ? "out" : "")});
}
function countAssets() { const n = state.aSel.size; $("#a-count").textContent = `${state.aRows.length} shown of ${$("#a-count")._total ?? ""}` + (n ? ` · ${n} selected` : ""); }
function needSel(set, what = "assets") { if (!set.size) { alertBox("Audio Inventory", `Select one or more ${what} first.`); return false; } return true; }

const ASSET_FORM = [
  ["Details", [["ASSETNAME", "Item name *", "entry"], ["ASSETBARCODE", "Asset number / barcode", "entry"], ["BRAND", "Brand", "entry"],
    ["MANUFACTURER", "Manufacturer", "entry"], ["MODEL", "Model", "entry"], ["SERIALNUMBER", "Serial number", "entry"], ["ASSETTYPE", "Asset type", "lookup:type"],
    ["LOCATION", "Location", "lookup:location"], ["STATUS", "Status", "lookup:status"], ["CONDITION", "Condition", "lookup:condition"], ["NOTES", "Notes", "text"]]],
  ["Purchase & value", [["VENDOR", "Vendor", "lookup:vendor"], ["DATEPURCHASED", "Date purchased", "entry"], ["PURCHASEPRICE", "Purchase price", "entry"],
    ["PURCHASEORDERNUMBER", "PO number", "entry"], ["ACCOUNTCODE", "Account code", "entry"], ["CURRENTVALUE", "Current value", "entry"], ["SCRAPVALUE", "Scrap value", "entry"],
    ["DEPRECIATIONMETHOD", "Depreciation method", "entry"], ["RECOVERYPERIOD", "Recovery period (years)", "entry"], ["DATEINSERVICE", "Date in service", "entry"],
    ["DATEWARRANTYEXPIRES", "Warranty expires", "entry"]]],
  ["Service & audit", [["NEXTSERVICEDUEDATE", "Next service due", "entry"], ["SERVICEAGREEMENT_ID", "Service agreement ID", "entry"],
    ["INCLUDEINAUDIT", "Include in audit", "bool"], ["LASTAUDITDATE", "Last audit date", "entry"], ["DATEAUDITED", "Date audited", "entry"]]],
  ["Other IDs", [["PARENTASSET_ID", "Parent asset ID", "entry"], ["DEPARTMENT_ID", "Department ID", "entry"], ["OWNER_PERSONNELGROUP_ID", "Owner group ID", "entry"],
    ["OWNER_PERSONNEL_ID", "Owner personnel ID", "entry"], ["AUTOBARCODE", "Auto barcode", "readonly"]]],
  ["Custody (read-only)", [["ISCHECKEDOUT", "Checked out", "readonly"], ["CUSTODIAN", "Custodian", "readonly"], ["PERSONNELBARCODE", "Custodian barcode", "readonly"],
    ["CHECKOUTDATE", "Checkout date", "readonly"], ["DUEDATE", "Due date", "readonly"], ["ASSETID", "Asset ID", "readonly"], ["DATECREATED", "Created", "readonly"],
    ["DATEUPDATED", "Updated", "readonly"]]]];
const truthy = v => ["true", "yes", "1", "y", "t"].includes(String(v ?? "").trim().toLowerCase());

async function assetDialog(rec, isNew, folderId) {
  const inputs = {}, pages = [], tabs = el("div", {class: "subtabs"});
  const folder = folderSelect("asset", folderId);
  ASSET_FORM.forEach(([tab, fields], ti) => {
    const page = el("div", {class: "form", style: ti ? "display:none" : ""});
    for (const [col, label, kind] of fields) {
      let w; const v = rec[col] ?? "";
      if (kind === "text") w = el("textarea", {}, v);
      else if (kind === "bool") w = el("input", {type: "checkbox", checked: truthy(v), style: "justify-self:start"});
      else if (kind.startsWith("lookup:")) { const id = "dl-" + col; w = el("input", {value: v, list: id});
        page.append(el("datalist", {id}, ...META.lookups[kind.split(":")[1]].map(n => el("option", {value: n})))); }
      else w = el("input", {value: v, readonly: kind === "readonly", style: kind === "readonly" ? "background:#f3f4f6" : ""});
      if (kind !== "readonly") inputs[col] = w;
      if (col === "ASSETNAME") w.setAttribute("autofocus", "");
      page.append(el("label", {}, label), w);
    }
    pages.push(page);
    tabs.append(el("button", {class: ti ? "" : "active", onclick: e => { $$("button", tabs).forEach(b => b.classList.remove("active")); e.target.classList.add("active");
      pages.forEach((p, i) => p.style.display = i === ti ? "" : "none"); }}, tab));
  });
  const title = isNew ? "New asset" : `Edit ${rec.ASSETBARCODE}`;
  const body = [el("div", {class: "row"}, el("label", {}, "Folder"), el("div", {style: "flex:1"}, folder)), tabs, ...pages,
    el("div", {class: "muted small"}, "Dates: M/D/YYYY. New lookup values (types, locations…) are added automatically.")];
  return modal(title, body, [{label: "Cancel"}, {label: "Save", primary: true, action: async () => {
    const out = {}; for (const [k, w] of Object.entries(inputs)) out[k] = w.type === "checkbox" ? (w.checked ? "true" : "false") : w.value.trim();
    if (!out.ASSETNAME) { await alertBox("Missing name", "Please enter an item name."); return false; }
    try { const r = await api(isNew ? "/api/assets" : `/api/assets/${rec.ASSETID}`, {method: isNew ? "POST" : "PUT", json: {record: out, folder_id: folder.value || null}}); return r.id; }
    catch (e) { await alertBox("Cannot save", e.message); return false; }
  }}], {width: "760px", sticky: true});
}
async function newAsset() {
  const rec = {ASSETBARCODE: META.next_barcode, INCLUDEINAUDIT: "true", DEPRECIATIONMETHOD: "Straight Line", RECOVERYPERIOD: "5"};
  const id = await assetDialog(rec, true, typeof state.aFolder === "number" ? state.aFolder : null);
  if (id) { await refreshAll(); state.aSel = new Set([id]); drawAssets(); countAssets(); }
}
async function editAsset(id) { await guard(async () => { const a = await api(`/api/assets/${id}`); if (await assetDialog(a, false, a.folder_id)) await refreshAll(); }); }
async function duplicateAsset() {
  if (!needSel(state.aSel)) return; const a = await api(`/api/assets/${[...state.aSel][0]}`);
  for (const k of ["ASSETID", "ASSETBARCODE", "SERIALNUMBER", "DATECREATED", "DATEUPDATED", "AUTOBARCODE", "CHECKOUTDATE", "CUSTODIAN_PERSONNEL_ID",
    "FIRSTNAME", "LASTNAME", "PERSONNELBARCODE", "CUSTODIAN", "ISCHECKEDOUT", "DUEDATE"]) delete a[k];
  await reloadMeta(); a.ASSETBARCODE = META.next_barcode;
  const id = await assetDialog(a, true, a.folder_id); if (id) { await refreshAll(); state.aSel = new Set([id]); drawAssets(); countAssets(); }
}
async function deleteAssets() {
  if (!needSel(state.aSel)) return;
  if (!await confirmBox("Delete assets", `Permanently delete ${state.aSel.size} asset(s) and their checkout history?`, "Delete", true)) return;
  await guard(async () => { await api("/api/assets/delete", {method: "POST", json: {ids: [...state.aSel]}}); state.aSel.clear(); await refreshAll(); });
}
async function moveAssets() {
  if (!needSel(state.aSel)) return;
  const first = state.aRows.find(r => state.aSel.has(r.ASSETID)); const cur = foldersOf("asset").find(f => f.path === (first && first.FOLDER));
  const r = await pickFolder("asset", state.aSel.size, "asset(s)", cur ? cur.id : null); if (r) fileItems("asset", [...state.aSel], r.folder);
}
async function bulkEdit() {
  if (!needSel(state.aSel)) return;
  const FIELDS = ["LOCATION", "STATUS", "CONDITION", "ASSETTYPE", "BRAND", "MANUFACTURER", "MODEL", "VENDOR", "NOTES", "INCLUDEINAUDIT", "DATEAUDITED", "LASTAUDITDATE", "NEXTSERVICEDUEDATE"];
  const LK = {LOCATION: "location", STATUS: "status", CONDITION: "condition", ASSETTYPE: "type", VENDOR: "vendor"};
  const field = el("select", {}, ...FIELDS.map(f => el("option", {}, f))), dl = el("datalist", {id: "bulk-dl"}), value = el("input", {list: "bulk-dl"});
  const upd = () => dl.replaceChildren(...(LK[field.value] ? META.lookups[LK[field.value]] : field.value === "INCLUDEINAUDIT" ? ["true", "false"] : []).map(v => el("option", {value: v})));
  field.onchange = upd; upd();
  const n = state.aSel.size;
  const ok = await modal(`Bulk edit ${n} asset(s)`, el("div", {class: "form"}, el("label", {}, "Field"), field, el("label", {}, "New value"), value, dl),
    [{label: "Cancel"}, {label: "Apply", primary: true, action: async () => await confirmBox("Bulk edit", `Set ${field.value} to “${value.value.trim()}” on ${n} asset(s)?`) || false}]);
  if (ok) guard(async () => { await api("/api/assets/bulk", {method: "POST", json: {ids: [...state.aSel], field: field.value, value: value.value.trim()}}); await refreshAll(); });
}
async function checkoutSelected() {
  if (!needSel(state.aSel)) return;
  const busy = state.aRows.filter(r => state.aSel.has(r.ASSETID) && r.OUT);
  if (busy.length) return alertBox("Audio Inventory", "Already checked out:\n" + busy.slice(0, 15).map(a => `${a.ASSETBARCODE}  ${a.ASSETNAME} → ${a.CUSTODIAN}`).join("\n") + "\n\nCheck them in first.");
  const ids = [...state.aSel]; let person = null;
  const chip = el("div", {class: "person-chip"}, "(none)"), due = el("input", {placeholder: "M/D/YYYY, +7 for a week, or blank"}), notes = el("input");
  const pick = async () => { const p = await personPicker(); if (p) { person = p; chip.textContent = `${p.NAME}  [${p.PERSONNELBARCODE}]`; } };
  setTimeout(pick, 50);
  const r = await modal(`Check out ${ids.length} item(s)`, el("div", {class: "form"}, el("label", {}, "Person"), el("div", {class: "row"}, chip, el("button", {onclick: pick}, "Choose…")),
    el("label", {}, "Due date"), due, el("label", {}, "Notes"), notes), [{label: "Cancel"}, {label: "Check out", primary: true, action: async () => {
      if (!person) { await alertBox("Check out", "Choose a person."); return false; }
      try { return await api("/api/checkout", {method: "POST", json: {ids, person_id: person.PERSONNEL_ID, due: due.value.trim(), notes: notes.value.trim()}}); }
      catch (e) { await alertBox("Check out", e.message); return false; } }}]);
  if (r) { setStatus(`Checked out ${r.count} item(s) to ${r.person}`); await refreshAll(); }
}
async function checkinSelected() {
  if (!needSel(state.aSel)) return; const n = state.aSel.size;
  await guard(async () => { const r = await api("/api/checkin", {method: "POST", json: {ids: [...state.aSel]}});
    setStatus(`Checked in ${r.count} item(s)` + (r.skipped ? `; ${r.skipped} were not checked out` : "")); await refreshAll(); });
}

// ------------------------------------------------------------------ people
async function personDialog(p, folderId) {
  const F = [["FIRSTNAME", "First name (or group / show name)"], ["LASTNAME", "Last name"], ["PERSONNELBARCODE", "Personnel barcode"], ["EMAIL", "Email"],
    ["PHONE", "Phone"], ["DEPARTMENT", "Department"], ["NOTES", "Notes"]];
  const inputs = {}, form = el("div", {class: "form"});
  F.forEach(([c, l], i) => { inputs[c] = el("input", {value: p[c] ?? "", autofocus: i === 0}); form.append(el("label", {}, l), inputs[c]); });
  const folder = folderSelect("person", folderId); form.append(el("label", {}, "Folder"), folder);
  return modal(p.PERSONNEL_ID ? "Edit person" : "New person", [form, el("div", {class: "muted small"}, "Leave the barcode blank to assign one automatically (PSN#######).")],
    [{label: "Cancel"}, {label: "Save", primary: true, action: async () => {
      const rec = {}; for (const [k, w] of Object.entries(inputs)) rec[k] = w.value;
      try { const r = await api(p.PERSONNEL_ID ? `/api/people/${p.PERSONNEL_ID}` : "/api/people", {method: p.PERSONNEL_ID ? "PUT" : "POST", json: {record: rec, folder_id: folder.value || null}}); return r.id; }
      catch (e) { await alertBox("Cannot save", e.message); return false; } }}], {enter: true, width: "560px"});
}
async function personPicker(initial = "") {
  const q = el("input", {value: initial, autofocus: true, style: "width:100%", placeholder: "Search or scan personnel barcode"});
  const list = el("div", {class: "pick", style: "min-width:420px;min-height:260px"}); let rows = [], sel = 0;
  const all = (await api("/api/people")).rows;
  const draw = () => { const t = q.value.trim().toLowerCase();
    rows = all.filter(p => !t || `${p.FIRSTNAME} ${p.LASTNAME} ${p.NAME} ${p.PERSONNELBARCODE} ${p.EMAIL}`.toLowerCase().includes(t)); sel = Math.min(sel, Math.max(0, rows.length - 1));
    list.replaceChildren(...rows.map((p, i) => el("div", {class: i === sel ? "sel" : "", onclick: () => { sel = i; draw(); }, ondblclick: () => choose.click()}, `${p.NAME}   [${p.PERSONNELBARCODE}]`))); };
  q.oninput = () => { sel = 0; draw(); };
  q.onkeydown = e => { if (e.key === "ArrowDown") { sel = Math.min(sel + 1, rows.length - 1); draw(); e.preventDefault(); } if (e.key === "ArrowUp") { sel = Math.max(sel - 1, 0); draw(); e.preventDefault(); } };
  draw();
  const choose = el("button", {hidden: true, onclick: () => list.closest(".modal").querySelector("button.primary").click()});
  return modal("Choose person", [q, list, choose], [{label: "Cancel"}, {label: "Choose", primary: true, action: async () => {
    const exact = all.find(p => p.PERSONNELBARCODE && p.PERSONNELBARCODE.toLowerCase() === q.value.trim().toLowerCase());
    return exact || rows[sel] || false; }}],
    {enter: true, left: el("button", {onclick: async () => { const id = await personDialog({FIRSTNAME: q.value}, null);
      if (!id) return; const p = await api(`/api/people/${id}`); all.push(p);
      q.value = p.PERSONNELBARCODE; draw(); list.closest(".modal").querySelector("button.primary").click(); }}, "New person…")});
}
const P_COLS = [["PERSONNEL_ID", "ID", 50], ["NAME", "Name", 200], ["PERSONNELBARCODE", "Barcode"], ["EMAIL", "Email"], ["PHONE", "Phone"], ["DEPARTMENT", "Department"],
  ["FOLDER", "Folder"], ["ITEMS_OUT", "Items out"]];
async function loadPeople() {
  const r = await api("/api/people?" + qs({q: $("#p-q").value, folder: state.pFolder === null ? "" : state.pFolder})); state.pRows = r.rows;
  const ids = new Set(r.rows.map(x => x.PERSONNEL_ID)); for (const i of [...state.pSel]) if (!ids.has(i)) state.pSel.delete(i);
  drawPeople(); await loadItems();
}
function drawPeople() {
  renderTable($("#p-table"), P_COLS, state.pRows, {key: "PERSONNEL_ID", sel: state.pSel, sort: state.pSort, dragKind: "person",
    onSort: s => { state.pSort = s; drawPeople(); }, onOpen: r => editPerson(r.PERSONNEL_ID), onSelChange: () => { countPeople(); loadItems(); }, onDelete: deletePeople});
  countPeople();
}
function countPeople() { $("#p-count").textContent = `${state.pRows.length} shown` + (state.pSel.size ? ` · ${state.pSel.size} selected` : ""); }
const itemsSel = new Set();
async function loadItems() {
  const wrap = $("#p-items"); itemsSel.clear();
  if (state.pSel.size !== 1) { $("#p-items-title").textContent = "Items checked out to selected person"; renderTable(wrap, [["ASSETBARCODE", "Asset #"], ["ASSETNAME", "Item"], ["DUE", "Due"]], [], {key: "ASSETID"}); return; }
  const p = await api(`/api/people/${[...state.pSel][0]}`);
  $("#p-items-title").textContent = `Items checked out to ${p.NAME} (${p.items.length})`;
  renderTable(wrap, [["ASSETBARCODE", "Asset #", 95], ["ASSETNAME", "Item", 220], ["DUE", "Due"], ["FOLDER", "Folder"]], p.items,
    {key: "ASSETID", sel: itemsSel, rowClass: r => r.OVERDUE ? "overdue" : "", onSort: () => {}});
  wrap._items = p.items;
}
async function editPerson(id) { await guard(async () => { const p = await api(`/api/people/${id}`); if (await personDialog(p, p.folder_id)) await refreshAll(); }); }
async function deletePeople() {
  if (!needSel(state.pSel, "people")) return;
  if (!await confirmBox("Delete", `Delete ${state.pSel.size} person(s)?`, "Delete", true)) return;
  await guard(async () => { await api("/api/people/delete", {method: "POST", json: {ids: [...state.pSel]}}); state.pSel.clear(); }); await refreshAll();
}

// ------------------------------------------------------------------ labels
async function labelDialog(kind, ids) {
  const S = {...META.label_settings};
  const f = {}, num = (k, step, min, max) => (f[k] = el("input", {type: "number", step, min, max, value: S[k], style: "width:90px"}));
  f.tape_mm = el("select", {}, ...["6", "9", "12", "18", "24"].map(t => el("option", {selected: +t === +S.tape_mm}, t)));
  f.layout = el("select", {}, el("option", {value: "side", selected: S.layout === "side"}, "Barcode + text beside"), el("option", {value: "stacked", selected: S.layout === "stacked"}, "Text under barcode"));
  f.module_mm = el("input", {list: "dl-mod", value: S.module_mm, style: "width:90px"});
  for (const k of ["show_barcode", "show_name", "show_number"]) f[k] = el("input", {type: "checkbox", checked: !!S[k]});
  const prev = el("div", {class: "preview"}), info = el("span", {class: "muted"}); let labels = [], idx = 0;
  const settings = () => ({tape_mm: +f.tape_mm.value, print_height_mm: +f.print_height_mm.value, layout: f.layout.value, module_mm: +f.module_mm.value,
    margin_mm: +f.margin_mm.value, max_text_mm: +f.max_text_mm.value, name_pt: +f.name_pt.value, number_pt: +f.number_pt.value,
    show_name: f.show_name.checked, show_number: f.show_number.checked, show_barcode: f.show_barcode.checked});
  const draw = () => { const L = labels[idx]; if (!L) return; const k = 10;
    const top = (L.height - draw.ph) / 2;
    let svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${L.width * k} ${L.height * k}" width="${Math.min(L.width * 9, 860)}">`;
    svg += `<rect x="0" y="${top * k}" width="${L.width * k}" height="${draw.ph * k}" fill="none" stroke="#9cf" stroke-dasharray="4 6" stroke-width="1"/>`;
    for (const [x, y, w, h] of L.rects) svg += `<rect x="${x * k}" y="${y * k}" width="${w * k}" height="${h * k}" fill="#000"/>`;
    for (const [x, b, size, bold, t] of L.texts) svg += `<text x="${x * k}" y="${b * k}" font-family="Lexend, Helvetica, Arial, sans-serif" font-weight="${bold ? 700 : 400}" font-size="${size * 25.4 / 72 * k}" fill="#000">${esc(t)}</text>`;
    prev.innerHTML = svg + "</svg>"; info.textContent = `Label ${idx + 1} of ${labels.length} — ${L.width.toFixed(1)} mm long × ${L.height} mm tape`; };
  let timer;
  const refresh = () => { clearTimeout(timer); timer = setTimeout(async () => { try { const r = await api("/api/labels/preview", {method: "POST", json: {kind, ids, settings: settings()}});
    labels = r.labels; draw.ph = r.print_height; idx = Math.min(idx, labels.length - 1); draw(); } catch (e) { info.textContent = "⚠ " + e.message; } }, 150); };
  const grid = el("div", {class: "grid2"},
    el("label", {}, "Tape width (mm)"), f.tape_mm, el("label", {}, "Printable height (mm)"), num("print_height_mm", 0.5, 3, 24),
    el("label", {}, "Layout"), f.layout, el("label", {}, "Bar width (mm)"), f.module_mm,
    el("label", {}, "Name size (pt)"), num("name_pt", 0.5, 5, 24), el("label", {}, "Number size (pt)"), num("number_pt", 0.5, 5, 24),
    el("label", {}, "Max text length (mm)"), num("max_text_mm", 5, 10, 150), el("label", {}, "End margins (mm)"), num("margin_mm", 0.5, 0, 30),
    el("label", {}, "Show"), el("div", {class: "row", style: "grid-column:2/5"}, el("label", {}, f.show_barcode, " Barcode"), el("label", {}, f.show_name, " Item name"), el("label", {}, f.show_number, " Asset number")),
    el("datalist", {id: "dl-mod"}, ...["0.212", "0.254", "0.282", "0.353", "0.423"].map(v => el("option", {value: v}))));
  Object.values(f).forEach(w => { w.addEventListener("input", refresh); w.addEventListener("change", refresh); });
  // printer (on the server computer)
  const P = META.label_printer || {};
  const printer = el("select", {style: "min-width:280px"}), media = el("select", {style: "min-width:280px"}), flip = el("input", {type: "checkbox", checked: !!P.flip});
  const pnote = el("div", {class: "muted small"}); let savedMedia = P.media || null;
  const loadMedia = async () => { media.replaceChildren(el("option", {value: ""}, "Automatic (match tape width)")); if (!printer.value) return;
    const r = await api("/api/printer_media?" + qs({name: printer.value, tape: f.tape_mm.value}));
    for (const m of r.media) media.append(el("option", {value: m.key, selected: m.key === savedMedia}, m.label)); pnote.textContent = r.note; };
  f.tape_mm.addEventListener("change", () => { f.print_height_mm.value = META.tape_heights[f.tape_mm.value] ?? (+f.tape_mm.value * 0.7); savedMedia = null; loadMedia(); refresh(); });
  printer.onchange = loadMedia;
  (async () => { const r = await api("/api/printers"); printer.replaceChildren(...r.printers.map(n => el("option", {}, n)));
    if (!r.printers.length) { pnote.textContent = "No printers found on the server computer. Use Download PDF."; return; }
    printer.value = r.printers.includes(P.printer) ? P.printer : (r.printers.find(n => /brother|p-?touch|\bpt-/i.test(n)) || r.default || r.printers[0]); loadMedia(); })();
  const pbox = el("fieldset", {}, el("legend", {}, "Printer on the server computer"),
    el("div", {class: "grid2"}, el("label", {}, "Printer"), printer, el("label", {}, flip, " Flip 180°"), el("span"),
      el("label", {}, "Tape size (driver)"), media, el("button", {onclick: async () => { const L = labels[idx];
        const r = await api("/api/printer_details?" + qs({name: printer.value, tape: f.tape_mm.value, length: L ? L.width : 60, media: media.value}));
        const pre = el("pre", {class: "report"}, r.text);
        modal("Printer driver details", [pre, el("div", {class: "muted small"}, "Nothing is printed by this window.")],
          [{label: "Copy to clipboard", action: async () => { await navigator.clipboard?.writeText(r.text).catch(() => {}); toast("Copied"); return false; }}, {label: "Close", primary: true}], {width: "820px"}); }}, "Driver details…")),
    pnote);
  refresh();
  await modal(`Print ${ids.length} label(s)`, [prev, el("div", {class: "row"}, el("button", {onclick: () => { idx = (idx - 1 + labels.length) % labels.length; draw(); }}, "◀"),
      el("button", {onclick: () => { idx = (idx + 1) % labels.length; draw(); }}, "▶"), info), grid,
      el("div", {class: "muted small"}, "0.282 mm = 2 dots on 180-dpi P-Touch printers; use 0.212 on 360-dpi models for shorter labels."), pbox],
    [{label: "Close"}, {label: "Print", primary: true, action: async () => {
      try { const r = await api("/api/labels/print", {method: "POST", json: {kind, ids, settings: settings(), printer: printer.value, media: media.value, flip: flip.checked}});
        pnote.textContent = "✓ " + r.message; toast(r.message); } catch (e) { await alertBox("Print", e.message); } return false; }}],
    {width: "900px", left: el("button", {onclick: () => guard(() => downloadPost("/api/labels/pdf", {kind, ids, settings: settings()}, "labels.pdf"))}, "Download PDF")});
  await reloadMeta();
}

// ------------------------------------------------------------------ barcode scanning (camera)
// A Code 128 reader for the labels this app prints. Scan lines are drawn across the camera
// image at several angles; each line is turned into bar/space widths and decoded. The check
// digit, and two matching reads in a row for the live camera, keep misreads out.
const C128 = ["212222","222122","222221","121223","121322","131222","122213","122312","132212","221213","221312","231212","112232","122132",
  "122231","113222","123122","123221","223211","221132","221231","213212","223112","312131","311222","321122","321221","312212","322112",
  "322211","212123","212321","232121","111323","131123","131321","112313","132113","132311","211313","231113","231311","112133","112331",
  "132131","113123","113321","133121","313121","211331","231131","213113","213311","213131","311123","311321","331121","312113","312311",
  "332111","314111","221411","431111","111224","111422","121124","121421","141122","141221","112214","112412","122114","122411","142112",
  "142211","241211","221114","413111","241112","134111","111242","121142","121241","114212","124112","124211","411212","421112","421211",
  "212141","214121","412121","111143","111341","131141","114113","114311","411113","411311","113141","114131","311141","411131","211412",
  "211214","211232","233111"].map(p => [...p].map(Number));
const C128_T = C128.map(p => [p[0] + p[1], p[1] + p[2], p[2] + p[3], p[3] + p[4]]);

// best symbol for 6 run widths: compares edge-to-similar-edge distances, which ink spread doesn't change
function c128Symbol(r, i) {
  const w = r.slice(i, i + 6); if (w.length < 6) return null;
  const sum = w.reduce((a, b) => a + b, 0), u = sum / 11;
  const t = [w[0] + w[1], w[1] + w[2], w[2] + w[3], w[3] + w[4]].map(x => x / u);
  let best = -1, bestErr = 1e9, second = 1e9;
  for (let v = 0; v < C128.length; v++) {
    const T = C128_T[v]; let e = 0;
    for (let k = 0; k < 4; k++) e += Math.abs(t[k] - T[k]);
    for (let k = 0; k < 6; k++) e += 0.1 * Math.abs(w[k] / u - C128[v][k]);
    if (e < bestErr) { second = bestErr; bestErr = e; best = v; } else if (e < second) second = e;
  }
  return bestErr < 2.0 && second - bestErr > 0.08 ? {v: best, u, err: bestErr} : null;
}
function c128Text(vals) {
  let set = {103: "A", 104: "B", 105: "C"}[vals[0]], out = "", shift = false;
  for (const v of vals.slice(1)) {
    const cur = shift ? (set === "A" ? "B" : "A") : set; shift = false;
    if (cur === "C") { if (v < 100) out += String(v).padStart(2, "0"); else if (v === 100) set = "B"; else if (v === 101) set = "A"; continue; }
    if (v < 64) out += String.fromCharCode(v + 32);
    else if (v < 96) out += String.fromCharCode(cur === "A" ? v - 64 : v + 32);
    else if (v === 98) shift = true;
    else if (v === 99) set = "C";
    else if (v === 100 && cur === "A") set = "B";
    else if (v === 101 && cur === "B") set = "A";
  }
  return out;
}
function c128Decode(runs) {              // runs alternate space, bar, space, bar ... (runs[0] is the space before)
  for (let i = 1; i + 6 < runs.length; i += 2) {
    const s = c128Symbol(runs, i); if (!s || s.v < 103 || s.v > 105) continue;
    if (runs[i - 1] < s.u * 5) continue;                                // needs quiet space before it
    const vals = [s.v]; let j = i + 6, ok = false, u = s.u, errSum = s.err;
    while (j + 6 <= runs.length && vals.length < 80) {
      const x = c128Symbol(runs, j); if (!x || Math.abs(x.u / u - 1) > 0.22) break;   // every symbol is 11 modules wide
      if (x.v === 106) { ok = j + 7 < runs.length && Math.abs(runs[j + 6] / x.u - 2) < 1.2 && runs[j + 7] > x.u * 5; break; }
      if (x.v > 102) break;
      vals.push(x.v); errSum += x.err; u = (u * 3 + x.u) / 4; j += 6;
    }
    if (!ok || vals.length < 3 || errSum / vals.length > 1.25) continue;      // the whole code must match well
    const check = vals.pop(); let sum = vals[0];
    for (let k = 1; k < vals.length; k++) sum += k * vals[k];
    if (sum % 103 !== check) continue;
    const text = c128Text(vals); if (text && /^[\x20-\x7e]+$/.test(text) && text.trim()) return text.trim();
  }
  return null;
}
// one scan line of grey values -> bar/space widths -> text. Edges are placed halfway between each
// light peak and dark valley (to a fraction of a pixel), so thin gaps that blur leaves greyish still count.
function lineRuns(L, minSwing) {
  const n = L.length, S = new Float32Array(n);
  for (let i = 0; i < n; i++) S[i] = (L[Math.max(0, i - 1)] + 2 * L[i] + L[Math.min(n - 1, i + 1)]) / 4;
  const ext = [];                                    // alternating [index, value, isMax]
  let dirUp = null, ci = 0, cv = S[0];
  for (let i = 1; i < n; i++) {
    const v = S[i];
    if (dirUp === null) { if (v - cv > minSwing) { ext.push([ci, cv, false]); dirUp = true; ci = i; cv = v; }
                          else if (cv - v > minSwing) { ext.push([ci, cv, true]); dirUp = false; ci = i; cv = v; }
                          else if ((v > cv) === (S[0] > cv)) {} continue; }
    if (dirUp) { if (v > cv) { cv = v; ci = i; } else if (cv - v > minSwing) { ext.push([ci, cv, true]); dirUp = false; ci = i; cv = v; } }
    else { if (v < cv) { cv = v; ci = i; } else if (v - cv > minSwing) { ext.push([ci, cv, false]); dirUp = true; ci = i; cv = v; } }
  }
  if (dirUp !== null) ext.push([ci, cv, dirUp]);
  const edges = [];                                  // [position, goingDark]
  for (let k = 0; k + 1 < ext.length; k++) {
    const [i0, v0, max0] = ext[k], [i1, v1] = ext[k + 1], mid = (v0 + v1) / 2;
    let pos = i0;
    for (let i = i0; i < i1; i++) { const a = S[i], b = S[i + 1];
      if ((a - mid) * (b - mid) <= 0 && a !== b) { pos = i + (mid - a) / (b - a); break; } }
    edges.push([pos, max0]);                         // falling from a max = start of a bar
  }
  const first = edges.findIndex(e => e[1]); if (first < 0) return null;
  const runs = [edges[first][0]];                    // light space before the first bar
  for (let k = first + 1; k < edges.length; k++) runs.push(edges[k][0] - edges[k - 1][0]);
  if (runs.length % 2 === 0) runs.push(n - edges[edges.length - 1][0]);   // trailing light space
  else runs.push(0, 0);
  return runs;
}
function decodeLine(L) {
  const n = L.length; if (n < 40) return null;
  let mn = 255, mx = 0; for (let i = 0; i < n; i++) { if (L[i] < mn) mn = L[i]; if (L[i] > mx) mx = L[i]; }
  if (mx - mn < 30) return null;
  for (const f of [0.12, 0.22, 0.06]) {
    const runs = lineRuns(L, Math.max(6, (mx - mn) * f)); if (!runs) continue;
    let r = c128Decode(runs); if (r) return r;
    const rev = runs.slice().reverse(); if (rev.length % 2 === 0) rev.unshift(0);
    r = c128Decode(rev); if (r) return r;                               // label upside down
  }
  return null;
}
function sampleLine(g, W, H, x0, y0, dx, dy, band = 2) {   // bilinear; averages 2*band+1 pixels across the line
  const out = []; let x = x0, y = y0; const px = -dy, py = dx, m = 2 * band + 1;
  const at = (x, y) => { const xi = x | 0, yi = y | 0, fx = x - xi, fy = y - yi, i = yi * W + xi;
    return (g[i] * (1 - fx) + g[i + 1] * fx) * (1 - fy) + (g[i + W] * (1 - fx) + g[i + W + 1] * fx) * fy; };
  const ok = (x, y) => x >= 0 && y >= 0 && x < W - 1 && y < H - 1;
  while (ok(x, y)) {
    let sum = 0, cnt = 0;
    for (let k = -band; k <= band; k++) { const sx = x + px * k, sy = y + py * k; if (ok(sx, sy)) { sum += at(sx, sy); cnt++; } }
    out.push(cnt ? sum / cnt : at(x, y)); x += dx; y += dy;
  }
  return out;
}
// scan a grey image: parallel lines `gap` pixels apart, from the middle outwards, at each angle.
// A code is accepted once lines at two different angles agree. A line that slips into the middle of a
// barcode through the ends of its bars can produce a plausible fake, but only at one particular angle.
function scanGrey(g, W, H, angles, gap, seen = new Map(), cover = 0.9, band = 2) {
  const cx = W / 2, cy = H / 2, R = Math.hypot(W, H) / 2;
  for (const deg of angles) {
    const a = deg * Math.PI / 180, dx = Math.cos(a), dy = Math.sin(a), px = -dy, py = dx;
    const span = Math.abs(px) * W + Math.abs(py) * H, lines = Math.max(1, Math.floor(span * cover / gap));
    for (let k = 0; k < lines; k++) {
      const off = (k % 2 ? 1 : -1) * Math.ceil(k / 2) * gap;                  // middle outwards
      let x = cx + px * off - dx * R, y = cy + py * off - dy * R;
      let steps = 0; while ((x < 0 || y < 0 || x >= W - 1 || y >= H - 1) && steps++ < 2 * R) { x += dx; y += dy; }
      const r = decodeLine(sampleLine(g, W, H, x, y, dx, dy, band));
      if (r) { const set = seen.get(r) || new Set(); set.add(((deg % 180) + 180) % 180); seen.set(r, set);
        if (set.size >= 2) return r; break; }                                   // one hit per angle is enough
    }
  }
  return null;
}
function greyOf(canvas) {
  const c = canvas.getContext("2d", {willReadFrequently: true}), {width: W, height: H} = canvas;
  const d = c.getImageData(0, 0, W, H).data, g = new Uint8Array(W * H);
  for (let i = 0, j = 0; j < g.length; i += 4, j++) g[j] = (d[i] * 77 + d[i + 1] * 150 + d[i + 2] * 29) >> 8;
  return g;
}
async function decodeImageFile(file) {
  const img = await createImageBitmap(file);
  for (const max of [1600, 2400, 1000]) {
    const k = Math.min(1, max / Math.max(img.width, img.height)), cv = document.createElement("canvas");
    cv.width = Math.round(img.width * k); cv.height = Math.round(img.height * k);
    cv.getContext("2d").drawImage(img, 0, 0, cv.width, cv.height);
    const angles = []; for (let a = 0; a < 180; a += 6) angles.push(a);
    const r = scanGrey(greyOf(cv), cv.width, cv.height, angles, 5); if (r) return r;
  }
  return null;
}
let audioCtx = null;
function beep(ok = true) {
  try { navigator.vibrate?.(ok ? 60 : [40, 60, 40]); audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    const o = audioCtx.createOscillator(), g = audioCtx.createGain(); o.frequency.value = ok ? 1650 : 330; g.gain.value = 0.12;
    o.connect(g).connect(audioCtx.destination); o.start(); o.stop(audioCtx.currentTime + (ok ? 0.09 : 0.25)); } catch (e) {}
}
// Open the scanner. onCode(code) returns {ok, text} (or a promise of it). once: close after the first good scan.
async function scanDialog(title, hint, onCode, once = false) {
  const live = window.isSecureContext && navigator.mediaDevices?.getUserMedia;
  const video = el("video", {playsinline: true, muted: true, autoplay: true, style: "width:100%;max-height:60vh;background:#000;border-radius:8px;display:block"});
  video.setAttribute("playsinline", ""); video.muted = true;
  const frame = el("div", {class: "scanframe"}, video, el("div", {class: "scanline"}));
  const result = el("div", {class: "scanresult muted"}, live ? "Starting camera…" : "");
  const log = el("div", {class: "scanlog small"});
  const file = el("input", {type: "file", accept: "image/*", capture: "environment", style: "display:none"});
  const photoBtn = el("button", {onclick: () => file.click()}, "Take a photo of the label");
  const torchBtn = el("button", {style: "display:none"}, "Light");
  let stream = null, timer = null, closed = false, busy = false, lastCode = "", lastAt = 0, detector = null, doneBtn = null;
  const show = (r, code) => { result.className = "scanresult " + (r.ok ? "ok" : "err"); result.textContent = (r.ok ? "✓ " : "✗ ") + r.text;
    log.prepend(el("div", {class: r.ok ? "ok" : "err"}, `${new Date().toLocaleTimeString()}  ${code}  ${r.ok ? "✓" : "✗ " + r.text}`));
    frame.classList.remove("hit", "miss"); void frame.offsetWidth; frame.classList.add(r.ok ? "hit" : "miss"); beep(r.ok); };
  const handle = async code => {
    if (busy || closed) return; const now = Date.now();
    if (code === lastCode && now - lastAt < 2500) return;               // same label still in view
    busy = true; lastCode = code; lastAt = now;
    let r; try { r = await onCode(code); } catch (e) { r = {ok: false, text: e.message}; }
    show(r || {ok: true, text: code}, code); busy = false; lastAt = Date.now();
    if (once && r?.ok) setTimeout(() => doneBtn?.click(), 500);
  };
  file.onchange = async () => { const f = file.files[0]; file.value = ""; if (!f) return;
    result.className = "scanresult muted"; result.textContent = "Reading the photo…";
    const code = await decodeImageFile(f).catch(() => null);
    if (code) { lastCode = ""; await handle(code); }
    else { result.className = "scanresult err"; result.textContent = "✗ No barcode found. Hold the phone closer, keep the label flat and in focus, and try again."; beep(false); } };
  const TILTS = [6, -6, 96, 84, 12, -12, 102, 78];
  let tiltAt = 0, seen = new Map(), seenSince = 0;
  const tick = async () => {
    if (closed) return;
    try {
      if (busy || video.readyState < 2) return;
      let code = null;
      if (detector) { try { const found = await detector.detect(video); code = found[0]?.rawValue || null; } catch (e) { detector = null; } }
      if (!code) {
        const vw = video.videoWidth, vh = video.videoHeight, k = Math.min(1, 1280 / Math.max(vw, vh));
        const cv = tick.cv || (tick.cv = document.createElement("canvas")); cv.width = Math.round(vw * k); cv.height = Math.round(vh * k);
        cv.getContext("2d", {willReadFrequently: true}).drawImage(video, 0, 0, cv.width, cv.height);
        if (Date.now() - seenSince > 1500) { seen = new Map(); seenSince = Date.now(); }   // agreeing reads must be recent
        const angles = [0, 90, TILTS[tiltAt % 8], TILTS[(tiltAt + 1) % 8]]; tiltAt += 2;
        code = scanGrey(greyOf(cv), cv.width, cv.height, angles, 8, seen, 0.7);
      }
      if (code) { seen = new Map(); handle(code); }
    } finally { if (!closed) timer = setTimeout(tick, 60); }
  };
  const start = async () => {
    try {
      stream = await navigator.mediaDevices.getUserMedia({audio: false, video: {facingMode: {ideal: "environment"}, width: {ideal: 1920}, height: {ideal: 1080}}});
      if (closed) return stop(); video.srcObject = stream; await video.play().catch(() => {});
      try { if ("BarcodeDetector" in window && (await BarcodeDetector.getSupportedFormats()).includes("code_128")) detector = new BarcodeDetector({formats: ["code_128"]}); } catch (e) {}
      const track = stream.getVideoTracks()[0], caps = track.getCapabilities?.() || {};
      if (caps.focusMode?.includes("continuous")) track.applyConstraints({advanced: [{focusMode: "continuous"}]}).catch(() => {});
      if (caps.torch) { let on = false; torchBtn.style.display = ""; torchBtn.onclick = () => { on = !on; track.applyConstraints({advanced: [{torch: on}]}).catch(() => {}); torchBtn.classList.toggle("primary", on); }; }
      result.className = "scanresult muted"; result.textContent = hint;
      timer = setTimeout(tick, 200);
    } catch (e) {
      frame.style.display = "none"; result.className = "scanresult err";
      result.textContent = e.name === "NotAllowedError" ? "The camera was blocked. Allow camera access for this page in the browser's settings, or take a photo instead."
        : "No camera could be opened (" + (e.message || e.name) + "). You can take a photo instead.";
    }
  };
  const stop = () => { closed = true; clearTimeout(timer); stream?.getTracks().forEach(t => t.stop()); };
  const body = [result, frame, el("div", {class: "row"}, photoBtn, torchBtn), file, log];
  if (!live) {
    frame.style.display = "none";
    const parts = [el("div", {}, "Live camera scanning needs the secure version of this page. Until then you can take a photo of each label.")];
    if (META?.https && location.protocol === "http:") {
      const url = "https://" + location.host + location.pathname;
      parts.push(el("div", {class: "row"}, el("a", {href: url, class: "button primary"}, "Open the secure page for live scanning")),
        el("div", {class: "muted small"}, "The browser will warn that the connection is not private, because the certificate was made by this server " +
          "rather than a certificate authority. Choose to continue (Advanced → Proceed, or Show details → visit this website). You only need to do this once on each device."));
    }
    body.unshift(el("div", {class: "col", style: "gap:6px"}, ...parts));
  }
  const p = modal(title, body, [{label: "Done", primary: true}], {width: "640px", sticky: true});
  doneBtn = [...document.querySelectorAll(".modal .foot button")].pop();
  if (live) start();
  await p; stop();
}
async function lookupScan(code) { return api("/api/find_asset?" + qs({code})); }

// ------------------------------------------------------------------ station
const cartSel = new Set();
function drawCart() { renderTable($("#s-cart"), [["ASSETBARCODE", "Asset #", 95], ["ASSETNAME", "Item", 260]], state.cart, {key: "ASSETID", sel: cartSel, onSort: () => {}});
  $("#s-go").textContent = state.cart.length ? `3. Check out ${state.cart.length} item(s)` : "3. Check out"; }
const LOG = [];
function drawLog() { renderTable($("#s-log"), [["t", "Time", 70], ["ASSETBARCODE", "Asset #", 95], ["ASSETNAME", "Item", 200], ["CUSTODIAN", "Was with"]], LOG, {key: "t", onSort: () => {}}); }
function msg(id, text, ok) { const m = $(id); m.textContent = text; m.className = "msg " + (ok ? "ok" : "err"); }
function setPerson(p) { state.person = p; $("#s-person").textContent = `→ ${p.NAME}  [${p.PERSONNELBARCODE}]`; $("#s-pq").value = ""; if (!matchMedia("(pointer:coarse)").matches) $("#s-aq").focus(); }
async function stationPerson() {
  const t = $("#s-pq").value.trim();
  try { if (t) { setPerson(await api("/api/find_person?" + qs({q: t}))); return; } } catch (e) { if (e.status === 401) return; }
  const p = await personPicker(t); if (p) setPerson(p);
}
// each returns {ok, text} so the camera scanner can show the outcome too
async function cartAdd(code) {
  try { const a = await api("/api/find_asset?" + qs({code}));
    if (a.OUT) return {ok: false, text: `${a.ASSETBARCODE} is already out with ${a.CUSTODIAN}`};
    if (state.cart.some(c => c.ASSETID === a.ASSETID)) return {ok: false, text: `${a.ASSETBARCODE} is already in the list`};
    state.cart.push(a); drawCart(); return {ok: true, text: `${a.ASSETBARCODE}  ${a.ASSETNAME} — added (${state.cart.length} in list)`}; }
  catch (e) { return {ok: false, text: e.message}; }
}
async function addToCart() {
  const code = $("#s-aq").value.trim(); $("#s-aq").value = ""; msg("#s-msg-out", ""); if (!code) return;
  const r = await cartAdd(code); if (!r.ok) msg("#s-msg-out", "✗ " + r.text);
}
async function stationCheckout() {
  if (!state.person) return msg("#s-msg-out", "✗ Choose a person first");
  if (!state.cart.length) return msg("#s-msg-out", "✗ Scan at least one asset");
  try { const r = await api("/api/checkout", {method: "POST", json: {ids: state.cart.map(a => a.ASSETID), person_id: state.person.PERSONNEL_ID, due: $("#s-due").value.trim(), notes: $("#s-notes").value.trim()}});
    msg("#s-msg-out", `✓ ${r.count} item(s) checked out to ${r.person}`, true); setStatus(`Checked out ${r.count} item(s) to ${r.person}`);
    state.cart = []; cartSel.clear(); drawCart(); $("#s-notes").value = ""; await refreshAll(); } catch (e) { msg("#s-msg-out", "✗ " + e.message); }
}
async function checkinCode(code) {
  try { const a = await api("/api/find_asset?" + qs({code}));
    if (!a.OUT) return {ok: false, text: `${a.ASSETBARCODE} was not checked out`};
    const r = await api("/api/checkin", {method: "POST", json: {ids: [a.ASSETID], notes: $("#s-inotes").value.trim()}});
    const ret = r.returned[0]; LOG.unshift({t: new Date().toLocaleTimeString(), ...ret}); drawLog(); refreshAll();
    return {ok: true, text: `${ret.ASSETBARCODE}  ${ret.ASSETNAME} — checked in (was with ${ret.CUSTODIAN})`}; }
  catch (e) { return {ok: false, text: e.message}; }
}
async function stationCheckin() {
  const code = $("#s-iq").value.trim(); $("#s-iq").value = ""; if (!code) return;
  const r = await checkinCode(code); msg("#s-msg-in", (r.ok ? "✓ " : "✗ ") + r.text, r.ok);
}

// ------------------------------------------------------------------ history
const H_COLS = [["ASSETBARCODE", "Asset #", 95], ["ASSETNAME", "Item", 200], ["CUSTODIAN", "Person", 150], ["CHECKOUTDATE", "Checked out", 150], ["DUE", "Due"],
  ["CHECKINDATE", "Returned", 150], ["NOTES", "Notes", 200]];
let hRows = [];
async function loadHistory() { hRows = (await api("/api/history?" + qs({q: $("#h-q").value, open: $("#h-open").checked ? 1 : ""}))).rows; drawHistory(); }
function drawHistory() { renderTable($("#h-table"), H_COLS, hRows, {key: "id", sort: state.hSort, onSort: s => { state.hSort = s; drawHistory(); }, rowClass: r => r.CHECKINDATE ? "" : "out"}); }

// ------------------------------------------------------------------ lists, import/export, misc
async function editLists() {
  let kind = "type", sel = null; const list = el("div", {class: "pick", style: "min-width:420px;min-height:300px"});
  const kinds = el("div", {class: "row"}, ...[["type", "Asset types"], ["location", "Locations"], ["status", "Statuses"], ["condition", "Conditions"], ["vendor", "Vendors"]]
    .map(([k, t]) => el("label", {}, el("input", {type: "radio", name: "lk", checked: k === kind, onchange: () => { kind = k; sel = null; draw(); }}), " " + t)));
  const draw = () => list.replaceChildren(...META.lookups[kind].map(n => el("div", {class: n === sel ? "sel" : "", onclick: () => { sel = n; draw(); }}, n)));
  const act = async (fn) => { await guard(fn); await reloadMeta(); draw(); };
  draw();
  await modal("Edit lists", [kinds, list], [{label: "Close", primary: true}], {left: [
    el("button", {onclick: async () => { const n = await promptBox("Add", "New name:"); if (n) act(() => api(`/api/lookups/${kind}`, {method: "POST", json: {name: n}})); }}, "Add…"),
    el("button", {onclick: async () => { if (!sel) return; const n = await promptBox("Rename", `Rename “${sel}” to:`, sel); if (n && n !== sel) act(() => api(`/api/lookups/${kind}`, {method: "PUT", json: {old: sel, new: n}})); }}, "Rename…"),
    el("button", {onclick: () => sel && act(() => api(`/api/lookups/${kind}`, {method: "DELETE", json: {name: sel}}))}, "Delete")]});
  await refreshAll();
}
function pickFile() { return new Promise(res => { const f = $("#file-input"); f.value = ""; f.onchange = () => res(f.files[0] || null); f.click(); }); }
async function importCsv(kind) {
  const file = await pickFile(); if (!file) return;
  let mode = "merge";
  if (kind === "assets" && META.asset_count) {
    const a = await modal("Import assets", el("div", {style: "white-space:pre-wrap;max-width:520px"},
      `How should “${file.name}” be imported?\n\nMERGE: update assets with a matching ID / barcode, add the rest.\nREPLACE: delete all ${META.asset_count} current assets and checkout history first.`),
      [{label: "Cancel"}, {label: "Replace all", danger: true, value: "replace"}, {label: "Merge", primary: true, value: "merge"}]);
    if (!a) return; mode = a;
    if (mode === "replace" && !await confirmBox("Replace all assets", `Delete all ${META.asset_count} current assets first?`, "Replace", true)) return;
  }
  setStatus("Importing…");
  await guard(async () => { const r = await api(`/api/import/${kind}?mode=${mode}`, {method: "POST", body: await file.text()});
    let m = `Added: ${r.added}\nUpdated: ${r.updated}\nSkipped: ${r.skipped}`;
    if (r.unknown && r.unknown.length) m += "\n\nIgnored columns: " + r.unknown.join(", ");
    if (r.errors.length) m += "\n\n" + r.errors.slice(0, 12).join("\n") + (r.errors.length > 12 ? "\n…" : "");
    await alertBox(kind === "assets" ? "Import assets" : "Import people", m); await refreshAll(); });
  setStatus("");
}
const folderCol = () => $("#opt-folder-col").checked ? 1 : 0;
const ACTIONS = {
  "import-assets": () => importCsv("assets"), "import-people": () => importCsv("people"),
  "export-all": () => download("/api/export/assets?" + qs({folder_col: folderCol()})),
  "export-filtered": () => download("/api/export/assets?" + qs({...assetQuery(), filtered: 1, folder_col: folderCol()})),
  "export-people": () => download("/api/export/people?" + qs({folder_col: folderCol()})),
  "export-history": () => download("/api/export/history"), backup: () => download("/api/backup"),
  "new-asset": () => newAsset(), "print-selected": () => assetLabels(), find: () => { showTab("assets"); $("#a-q").focus(); },
  "new-folder": () => { if (state.tab !== "people") showTab("assets"); newFolder(null, state.tab === "people" ? "person" : "asset"); }, "move-selected": () => moveAssets(),
  "dup-selected": () => duplicateAsset(), "bulk-selected": () => bulkEdit(), lists: () => editLists(),
  about: () => alertBox("About", `Audio Inventory\n${META.app_version}\n${META.copyright}\n\nDatabase on the server: ${META.database}\n${META.asset_count} assets, ${META.people_count} people.`),
};
const assetLabels = () => { if (needSel(state.aSel)) labelDialog("asset", [...state.aSel]); };
const A_ACT = {new: newAsset, edit: () => needSel(state.aSel) && editAsset([...state.aSel][0]), dup: duplicateAsset, delete: deleteAssets, move: moveAssets,
  unfile: () => needSel(state.aSel) && fileItems("asset", [...state.aSel], null), bulk: bulkEdit, labels: assetLabels, checkout: checkoutSelected, checkin: checkinSelected};
const P_ACT = {new: async () => { if (await personDialog({}, typeof state.pFolder === "number" ? state.pFolder : null)) refreshAll(); },
  edit: () => needSel(state.pSel, "people") && editPerson([...state.pSel][0]), delete: deletePeople,
  move: async () => { if (!needSel(state.pSel, "people")) return; const r = await pickFolder("person", state.pSel.size, "person/people", null); if (r) fileItems("person", [...state.pSel], r.folder); },
  unfile: () => needSel(state.pSel, "people") && fileItems("person", [...state.pSel], null),
  labels: () => needSel(state.pSel, "people") && labelDialog("person", [...state.pSel])};

// ------------------------------------------------------------------ wiring
function showTab(t) { state.tab = t; $$("nav.tabs button").forEach(b => b.classList.toggle("active", b.dataset.tab === t));
  $$("section.view").forEach(s => s.classList.toggle("active", s.id === "v-" + t)); if (t === "history") loadHistory(); if (t === "station") $("#s-pq").focus(); }
async function refreshAll() {
  if (modalDepth) { stale = true; return; } stale = false;
  await reloadMeta(); renderFolders($("#af"), "asset"); renderFolders($("#pf"), "person");
  await Promise.all([loadAssets(), loadPeople(), state.tab === "history" ? loadHistory() : null]);
}
let loginDone = null;
function showLogin() { $("#login").style.display = "flex"; $("#login-pw").focus(); }
$("#login-form").onsubmit = async e => { e.preventDefault();
  try { await api("/api/login", {method: "POST", json: {password: $("#login-pw").value}}); $("#login").style.display = "none"; $("#login-pw").value = ""; await start(); }
  catch (err) { $("#login-msg").textContent = err.message; } };
document.addEventListener("click", e => {
  const m = e.target.closest(".menu"); $$(".menu").forEach(x => { if (x !== m) x.classList.remove("open"); });
  if (m && e.target.parentElement === m) m.classList.toggle("open");
  const act = e.target.closest("[data-act]"); if (act) { $$(".menu").forEach(x => x.classList.remove("open")); ACTIONS[act.dataset.act](); }
});
$$("nav.tabs button").forEach(b => b.onclick = () => showTab(b.dataset.tab));
$$("[data-a]").forEach(b => b.onclick = () => A_ACT[b.dataset.a]());
$$("[data-p]").forEach(b => b.onclick = () => P_ACT[b.dataset.p]());
let qt; $("#a-q").oninput = () => { clearTimeout(qt); qt = setTimeout(() => { state.aSel.clear(); loadAssets(); }, 200); };
["#a-type", "#a-location", "#a-status", "#a-custody"].forEach(s => $(s).onchange = () => { state.aSel.clear(); loadAssets(); });
$("#a-clear").onclick = () => { $("#a-q").value = ""; ["#a-type", "#a-location", "#a-status"].forEach(s => $(s).value = ""); $("#a-custody").value = "All"; loadAssets(); };
let pt; $("#p-q").oninput = () => { clearTimeout(pt); pt = setTimeout(loadPeople, 200); };
let ht; $("#h-q").oninput = () => { clearTimeout(ht); ht = setTimeout(loadHistory, 200); }; $("#h-open").onchange = loadHistory;
$("#p-checkin").onclick = async () => {
  const items = $("#p-items")._items || []; const ids = itemsSel.size ? [...itemsSel] : items.map(i => i.ASSETID); if (!ids.length) return;
  if (!itemsSel.size && !await confirmBox("Check in", `Check in all ${ids.length} item(s) held by this person?`)) return;
  await guard(async () => { const r = await api("/api/checkin", {method: "POST", json: {ids}}); setStatus(`Checked in ${r.count} item(s)`); await refreshAll(); });
};
$("#s-pq").onkeydown = e => { if (e.key === "Enter") stationPerson(); }; $("#s-find").onclick = async () => { const p = await personPicker($("#s-pq").value); if (p) setPerson(p); };
$("#s-aq").onkeydown = e => { if (e.key === "Enter") addToCart(); };
$("#s-iq").onkeydown = e => { if (e.key === "Enter") stationCheckin(); };
$("#s-remove").onclick = () => { state.cart = state.cart.filter(a => !cartSel.has(a.ASSETID)); cartSel.clear(); drawCart(); };
$("#s-clear").onclick = () => { state.cart = []; cartSel.clear(); drawCart(); };
$("#s-go").onclick = stationCheckout;
$("#s-pscan").onclick = () => scanDialog("Scan a person's badge", "Point the camera at the badge barcode.", async code => {
  try { const p = await api("/api/find_person?" + qs({code, q: code})); setPerson(p); return {ok: true, text: `${p.NAME} selected`}; }
  catch (e) { return {ok: false, text: e.message}; } }, true);
$("#s-ascan").onclick = async () => {
  if (!state.person) { msg("#s-msg-out", "✗ Choose a person first (or scan their badge)"); return; }
  await scanDialog(`Check out to ${state.person.NAME}`, "Scan each item. They are added to the list; press Done, then Check out.", cartAdd);
  msg("#s-msg-out", state.cart.length ? `${state.cart.length} item(s) in the list. Press “Check out” to finish.` : "", true);
};
$("#s-iscan").onclick = () => scanDialog("Check in", "Scan each returned item. Each one is checked in straight away.", checkinCode);
$("#a-scan").onclick = () => scanDialog("Find an asset", "Point the camera at an asset label.", async code => {
  try { const a = await api("/api/find_asset?" + qs({code})); setTimeout(() => editAsset(a.ASSETID), 600); return {ok: true, text: `${a.ASSETBARCODE}  ${a.ASSETNAME}`}; }
  catch (e) { return {ok: false, text: e.message}; } }, true);
document.addEventListener("keydown", e => {
  if (modalDepth) return; const mod = isMac ? e.metaKey : e.ctrlKey;
  if (mod && e.key.toLowerCase() === "f") { e.preventDefault(); ACTIONS.find(); }
  if (mod && e.key.toLowerCase() === "n" && e.altKey) { e.preventDefault(); newAsset(); }
  if (mod && e.key.toLowerCase() === "p" && state.tab === "assets") { e.preventDefault(); assetLabels(); }
});
// connection light, top right: green = connected to the database host, red = not connected
function setConn(ok, why) {
  const text = ok ? `Connected · ${location.host}` : (why || "Not connected to the server");
  const light = $("#light"); if (!light) return;
  light.className = ok ? "ok" : "bad";
  light.title = ok ? `Connected to the database on ${location.host}` : `Disconnected: ${text}`;
  light.setAttribute("aria-label", light.title);
  $("#conn").textContent = ok ? text : `⚠ ${text}`;
}
// keep every browser and the desktop app in step: poll for changes made elsewhere
async function poll() {
  if (poll.busy) return; poll.busy = true;
  try { const r = await api("/api/version", {timeout: 5000});
    if (VERSION && r.version !== VERSION) await refreshAll(); }
  catch (e) { if (e.status === 401) setConn(false, "Signed out"); }
  finally { poll.busy = false; }
}
addEventListener("offline", () => setConn(false, "This device is offline"));
addEventListener("online", poll);
document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
async function start() {
  await refreshAll(); drawCart(); drawLog(); setConn(true);
  if (!start.timer) start.timer = setInterval(poll, 3000);
}
(async () => { try { const s = await api("/api/session"); if (!s.ok) return showLogin(); await start(); } catch (e) { setConn(false, "Cannot reach the server"); } })();
</script>
</body>
</html>
"""

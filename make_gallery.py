#!/usr/bin/env python3
"""Build an interactive HTML gallery for extracted Riven cards.

Usage:
    python make_gallery.py <extract_dir> [gallery.html]

<extract_dir> is a folder produced by extract_riven.py, either single-disc
(cards.json + card_NNN.png) or merged multi-disc (+ <stack>/card_NNN.png).
The generated gallery.html sits beside the PNGs and needs no server or network:
search/filter cards, browse thumbnails, open a card to inspect its layers and
toggle hotspot rectangles, with keyboard navigation. Merged output gets a stack
filter and clickable cross-stack links.
"""
import json
import os
import sys


def build_gallery(extract_dir, out_path=None):
    extract_dir = os.path.abspath(extract_dir)
    manifest_path = os.path.join(extract_dir, "cards.json")
    with open(manifest_path, encoding="utf-8") as f:
        manifest = json.load(f)
    if out_path is None:
        out_path = os.path.join(extract_dir, "gallery.html")
    data_json = json.dumps(manifest, ensure_ascii=False).replace("<", "\\u003c")
    html = GALLERY_HTML.replace("__DATA__", data_json)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path


GALLERY_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Riven card gallery</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; background: #101418; color: #e6edf3; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; font-size: 14px; }
  a { color: #6cb6ff; }
  header { position: sticky; top: 0; z-index: 5; background: #161b22ee; backdrop-filter: blur(6px); border-bottom: 1px solid #30363d; padding: 12px 20px; }
  h1 { margin: 0 0 2px; font-size: 20px; font-weight: 600; }
  .sub { color: #8b949e; font-size: 13px; }
  .bar { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 10px; }
  input[type=search] { background: #0d1117; border: 1px solid #30363d; color: #e6edf3; border-radius: 6px; padding: 7px 10px; width: 280px; font-size: 14px; }
  select, button { background: #21262d; color: #e6edf3; border: 1px solid #30363d; border-radius: 6px; padding: 7px 10px; font-size: 13px; cursor: pointer; }
  button:hover { border-color: #6cb6ff; }
  .count { color: #8b949e; margin-left: auto; }
  .grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 14px; padding: 18px 20px 40px; }
  .tile { background: #161b22; border: 1px solid #30363d; border-radius: 8px; overflow: hidden; cursor: pointer; transition: border-color .12s, transform .12s; }
  .tile:hover { border-color: #6cb6ff; transform: translateY(-1px); }
  .tile img { display: block; width: 100%; aspect-ratio: 608 / 392; object-fit: cover; background: #000; }
  .tile .meta { padding: 7px 9px 8px; }
  .tile .id { font-weight: 600; font-size: 14px; }
  .tile .name { color: #9fb0c0; font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .badges { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 5px; }
  .badge { font-size: 11px; color: #9fb0c0; background: #21262d; border: 1px solid #30363d; border-radius: 10px; padding: 1px 7px; white-space: nowrap; }
  .badge.hot { color: #ffd580; border-color: #5c4a1e; }
  .badge.stack { color: #d2a8ff; border-color: #4c3575; }
  .empty { color: #8b949e; padding: 40px 20px; grid-column: 1 / -1; text-align: center; }
  .modal { position: fixed; inset: 0; z-index: 20; background: #05070ae8; display: none; }
  .modal.open { display: flex; }
  .viewer { display: flex; flex-direction: column; width: 100%; height: 100%; }
  .vtop { display: flex; align-items: center; gap: 10px; padding: 10px 16px; border-bottom: 1px solid #30363d; background: #161b22; }
  .vtitle { font-size: 16px; font-weight: 600; }
  .vsub { color: #8b949e; font-size: 12px; }
  .vtop .spacer { flex: 1; }
  .vbody { flex: 1; display: grid; grid-template-columns: minmax(0, 1fr) 330px; min-height: 0; }
  @media (max-width: 900px) { .vbody { grid-template-columns: 1fr; } .vside { max-height: 40vh; } }
  .stagewrap { display: flex; align-items: center; justify-content: center; padding: 16px; min-height: 0; overflow: hidden; }
  .stage { position: relative; line-height: 0; max-width: 100%; max-height: 100%; box-shadow: 0 8px 40px #000a; }
  .stage img { display: block; max-width: 100%; max-height: calc(100vh - 130px); width: auto; height: auto; background: #000; }
  .hotlayer { position: absolute; inset: 0; display: none; }
  .hotlayer.on { display: block; }
  .hotlayer .hot { position: absolute; border: 1.5px solid #ffd166; background: #ffd16618; cursor: pointer; }
  .hotlayer .hot:hover, .hotlayer .hot.active { border-color: #ff7b72; background: #ff7b7230; }
  .hotlayer .hot.link { border-color: #7ee787; background: #7ee7871c; cursor: pointer; }
  .hotlayer .hot.link:hover { border-color: #ffffff; background: #7ee78738; }
  .hotlayer .hot span { position: absolute; left: 0; top: 0; display: none; background: #000c; color: #fff; font-size: 12px; line-height: 1.3; padding: 2px 5px; white-space: nowrap; pointer-events: none; }
  .hotlayer .hot:hover span, .hotlayer .hot.active span { display: block; }
  .vside { border-left: 1px solid #30363d; background: #0d1117; padding: 14px 16px; overflow: auto; }
  .vside h3 { margin: 14px 0 6px; font-size: 13px; text-transform: uppercase; letter-spacing: .04em; color: #8b949e; }
  .vside h3:first-child { margin-top: 0; }
  .kv { color: #c9d1d9; font-size: 13px; line-height: 1.6; }
  .kv code { background: #161b22; border: 1px solid #30363d; border-radius: 4px; padding: 0 4px; }
  .hotlist { list-style: none; margin: 0; padding: 0; }
  .hotlist li { display: flex; flex-wrap: wrap; gap: 6px 8px; align-items: baseline; padding: 5px 6px; border-radius: 5px; cursor: pointer; font-size: 12px; }
  .hotlist li:hover, .hotlist li.active { background: #21262d; }
  .hotlist .hname { color: #ffd166; min-width: 90px; }
  .hotlist .hrect { color: #8b949e; font-family: ui-monospace, monospace; }
  .hlinks { flex-basis: 100%; display: flex; flex-wrap: wrap; gap: 4px; padding-left: 2px; }
  .hlink { font-size: 11px; padding: 1px 7px; border-radius: 9px; background: #1f6feb33; border: 1px solid #388bfd; color: #9ecbff; cursor: pointer; white-space: nowrap; }
  .hlink:hover { border-color: #9ecbff; color: #fff; }
  .hlink.disabled { background: #21262d; border-color: #30363d; color: #8b949e; cursor: default; }
  .layer { display: flex; gap: 8px; font-size: 12px; padding: 3px 0; color: #c9d1d9; }
  .layer.current { color: #6cb6ff; }
  .layer .lidx { color: #8b949e; min-width: 46px; }
  .layer .lrect { color: #8b949e; font-family: ui-monospace, monospace; margin-left: auto; }
  .states { display: flex; flex-wrap: wrap; gap: 6px; margin: 4px 0 8px; }
  .statebtn { padding: 3px 9px; font-size: 12px; }
  .statebtn.active { border-color: #6cb6ff; background: #1f6feb44; color: #fff; }
  .statebtn:disabled { opacity: .45; cursor: not-allowed; }
  .statevars { color: #8b949e; font-size: 12px; min-height: 1.4em; margin-bottom: 6px; }
  .navbtn { font-size: 16px; padding: 5px 11px; }
  .note { color: #8b949e; font-size: 12px; line-height: 1.5; margin-top: 8px; }
  footer { color: #8b949e; padding: 0 20px 30px; font-size: 12px; }
</style>
</head>
<body>
<header>
  <h1 id="title">Riven card gallery</h1>
  <div class="sub" id="subtitle"></div>
  <div class="bar">
    <input id="search" type="search" placeholder="Search card id, name or hotspot (e.g. 35, lab, boiler)..." autocomplete="off">
    <select id="stackfilter" hidden title="Stack filter"></select>
    <select id="filter">
      <option value="all">All cards</option>
      <option value="named">Named cards</option>
      <option value="layers">Multi-picture cards</option>
      <option value="states">Multi-state cards</option>
      <option value="hotspots">Cards with named hotspots</option>
    </select>
    <span class="count" id="count"></span>
  </div>
</header>
<main class="grid" id="grid"></main>
<footer id="footer"></footer>
<div class="modal" id="modal">
  <div class="viewer">
    <div class="vtop">
      <button class="navbtn" id="back" title="Back to the card you came from">Back</button>
      <button class="navbtn" id="prev" title="Previous card (Left)">&#8592;</button>
      <button class="navbtn" id="next" title="Next card (Right)">&#8594;</button>
      <div>
        <div class="vtitle" id="vtitle"></div>
        <div class="vsub" id="vsub"></div>
      </div>
      <div class="spacer"></div>
      <button id="togglehot" title="Toggle hotspot rectangles (H)">Hotspots: on</button>
      <button id="close" title="Close (Esc)">Close</button>
    </div>
    <div class="vbody">
      <div class="stagewrap" id="stagewrap">
        <div class="stage" id="stage">
          <img id="vimg" alt="">
          <div class="hotlayer on" id="hotlayer"></div>
        </div>
      </div>
      <aside class="vside">
        <div class="kv" id="vinfo"></div>
        <h3>Script states</h3>
        <div class="states" id="states"></div>
        <div class="statevars" id="statevars"></div>
        <h3>Pictures (PLST)</h3>
        <div id="layers"></div>
        <h3>Hotspots</h3>
        <ul class="hotlist" id="hotlist"></ul>
        <div class="note">Hotspot boxes are Riven's clickable regions, drawn at the same 608×392 coordinates as the card. Solid yellow = named hotspot; darker = unnamed.</div>
      </aside>
    </div>
  </div>
</div>
<script id="data" type="application/json">__DATA__</script>
<script>
(function () {
  const DATA = JSON.parse(document.getElementById('data').textContent);
  const cards = DATA.cards || [];
  const stackDefs = DATA.stacks || null;
  const multiStack = !!stackDefs;
  const stackIds = Object.keys(stackDefs || {});
  const keyOf = c => c.stack ? c.stack + ':' + c.card : String(c.card);
  const byKey = new Map(cards.map(c => [keyOf(c), c]));
  const W = 608, H = 392;
  const $ = id => document.getElementById(id);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const pad = n => String(n).padStart(3, '0');

  const stackOf = c => c.stack || DATA.stack || '';
  const stackMeta = s => (stackDefs && stackDefs[s]) || {name: DATA.stack_name || '', names: DATA.names || {}};
  const stackName = s => stackMeta(s).name || '';
  const namesFor = c => stackMeta(stackOf(c)).names || DATA.names || {};

  $('title').textContent = 'Riven card gallery' + (stackIds.length
    ? ' — ' + stackIds.length + ' stack' + (stackIds.length > 1 ? 's' : '')
    : (DATA.stack_name ? ' — ' + DATA.stack_name : ''));
  const sub = [];
  if (stackIds.length) sub.push(stackIds.map(s => s + (stackName(s) ? ' (' + stackName(s) + ')' : '')).join(', '));
  else if (DATA.stack) sub.push('stack ' + DATA.stack + (DATA.stack_name ? ' (' + DATA.stack_name + ')' : ''));
  sub.push(cards.length + ' cards');
  sub.push(DATA.card_size[0] + '×' + DATA.card_size[1]);
  $('subtitle').textContent = sub.join(' · ');
  $('footer').textContent = 'Generated locally from your own Riven data by riven_extractor. Each thumbnail is the default script state (variables 0); alternate states, layers and hotspot links come from cards.json.';

  const nameOf = c => c.card_name || '';
  const hotNames = c => (c.hotspots || []).map(h => h.name || '').filter(Boolean);
  const searchText = c => ('card ' + pad(c.card) + ' ' + c.card + ' ' + stackOf(c) + ' ' + stackName(stackOf(c)) + ' ' + nameOf(c) + ' ' + hotNames(c).join(' ')).toLowerCase();
  let visible = [];
  let current = null;
  let currentState = 0;
  let hotOn = true;
  let linkStack = [];

  function defaultImage(c) {
    const st = (c.states && c.states[0]) || null;
    if (st && st.file) return st.file;
    return (c.stack ? c.stack + '/' : '') + 'card_' + pad(c.card) + '.png';
  }
  function cardStates(c) {
    if (c.states && c.states.length) return c.states;
    return [{name: 'default', kind: 'default', variables: {}, pictures: c.default_pictures || [], file: defaultImage(c)}];
  }
  function varText(c, vars) {
    const names = namesFor(c).variable || [];
    return Object.keys(vars || {}).sort((a, b) => Number(a) - Number(b))
      .map(k => (names[k] || ('var' + k)) + '=' + vars[k]);
  }
  function condText(c, conds) {
    const names = namesFor(c).variable || [];
    return (conds || []).map(cd => (names[cd.var] || ('var' + cd.var)) +
      (cd.value === 0xFFFF ? '=other' : '=' + cd.value)).join(' & ');
  }
  function targetKey(c, lk) {
    if (lk.kind === 'card') {
      if (lk.missing) return null;
      const k = c.stack ? c.stack + ':' + lk.target : String(lk.target);
      return byKey.has(k) ? k : null;
    }
    if (lk.kind === 'stack') {
      if (!lk.resolved) return null;
      const k = lk.stack + ':' + lk.target_card;
      return byKey.has(k) ? k : null;
    }
    return null;
  }
  function primaryLink(c, h) {
    for (const lk of (h.links || [])) {
      const k = targetKey(c, lk);
      if (k) return {lk: lk, key: k};
    }
    return null;
  }
  function linkShort(c, lk) {
    if (lk.kind === 'card') return (lk.missing ? 'missing card ' : '\u2192 Card ') + pad(lk.target);
    if (lk.kind === 'stack') return lk.resolved ? '\u2192 ' + (stackName(lk.stack) || lk.stack) + ' ' + pad(lk.target_card) : 'stack ' + (lk.stack || lk.stack_id) + ' (not loaded)';
    return lk.kind;
  }
  function linkLabel(c, lk) {
    if (lk.kind === 'card') return (lk.missing ? 'missing card ' : '\u2192 Card ') + pad(lk.target);
    if (lk.kind === 'stack') {
      if (lk.resolved) return '\u2192 ' + (stackName(lk.stack) || lk.stack) + ' ' + pad(lk.target_card);
      return 'stack ' + (lk.stack || lk.stack_id) + ' (global 0x' + (lk.global_card >>> 0).toString(16) + ')';
    }
    return lk.kind;
  }
  function linkTitle(c, lk) {
    const ct = condText(c, lk.conditions);
    return (lk.script || 'script') + (ct ? ' - if ' + ct : '');
  }
  if (stackIds.length > 1) {
    const counts = {};
    cards.forEach(c => { const s = stackOf(c); counts[s] = (counts[s] || 0) + 1; });
    const sf = $('stackfilter');
    sf.innerHTML = '<option value="all">All stacks (' + cards.length + ')</option>' +
      stackIds.map(s => '<option value="' + esc(s) + '">' + esc((stackName(s) || s) + ' (' + (counts[s] || 0) + ')') + '</option>').join('');
    sf.hidden = false;
  }

  function passes(c) {
    const q = $('search').value.trim().toLowerCase();
    if (q) {
      const terms = q.split(/\s+/);
      const hay = searchText(c);
      if (!terms.every(t => hay.includes(t))) return false;
    }
    const sf = $('stackfilter');
    if (sf.value && sf.value !== 'all' && stackOf(c) !== sf.value) return false;
    const f = $('filter').value;
    if (f === 'named' && !nameOf(c)) return false;
    if (f === 'layers' && (c.pictures || []).length <= 1) return false;
    if (f === 'states' && cardStates(c).length <= 1) return false;
    if (f === 'hotspots' && !hotNames(c).length) return false;
    return true;
  }

  let thumbObserver = null;
  function loadThumb(img) {
    if (img.dataset.loading) return;
    img.dataset.loading = '1';
    img.addEventListener('error', () => {
      const tries = Number(img.dataset.tries || 0) + 1;
      img.dataset.tries = tries;
      if (tries <= 4) setTimeout(() => { img.src = img.dataset.src + '?retry=' + tries; }, 120 * tries);
    });
    img.src = img.dataset.src;
  }
  function observeThumbs(root) {
    const imgs = root.querySelectorAll('img[data-src]');
    if (!('IntersectionObserver' in window)) { imgs.forEach(loadThumb); return; }
    if (!thumbObserver) {
      thumbObserver = new IntersectionObserver(entries => {
        for (const e of entries) {
          if (e.isIntersecting) {
            thumbObserver.unobserve(e.target);
            loadThumb(e.target);
          }
        }
      }, { rootMargin: '500px' });
    }
    imgs.forEach(img => thumbObserver.observe(img));
  }

  function renderGrid() {
    visible = cards.filter(passes);
    const grid = $('grid');
    $('count').textContent = visible.length + ' / ' + cards.length + ' shown';
    if (!visible.length) {
      grid.innerHTML = '<div class="empty">No cards match the search/filter.</div>';
      return;
    }
    const frag = document.createDocumentFragment();
    for (const c of visible) {
      const t = document.createElement('div');
      t.className = 'tile';
      t.tabIndex = 0;
      t.setAttribute('role', 'button');
      const badges = [];
      if (multiStack) badges.push('<span class="badge stack">' + esc(stackName(stackOf(c)) || stackOf(c)) + '</span>');
      if ((c.pictures || []).length > 1) badges.push('<span class="badge">' + (c.pictures.length) + ' pictures</span>');
      if ((c.default_pictures || []).length > 1) badges.push('<span class="badge hot">' + c.default_pictures.length + ' layers</span>');
      if (cardStates(c).length > 1) badges.push('<span class="badge hot">' + cardStates(c).length + ' states</span>');
      if ((c.hotspots || []).length) badges.push('<span class="badge">' + c.hotspots.length + ' hot</span>');
      if (c.zip_mode) badges.push('<span class="badge">zip</span>');
      t.innerHTML = '<img data-src="' + esc(defaultImage(c)) + '" alt="Card ' + pad(c.card) + '">' +
        '<div class="meta"><div class="id">Card ' + pad(c.card) + (nameOf(c) ? ' <span style="color:#9fb0c0;font-weight:400">· ' + esc(nameOf(c)) + '</span>' : '') + '</div>' +
        '<div class="badges">' + (badges.join('') || '<span class="badge">single picture</span>') + '</div></div>';
      const open = () => openCard(keyOf(c));
      t.addEventListener('click', open);
      t.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open(); } });
      frag.appendChild(t);
    }
    grid.innerHTML = '';
    grid.appendChild(frag);
    observeThumbs(grid);
  }

  function openCard(key, fromHash, mode) {
    key = String(key);
    const c = byKey.get(key);
    if (!c) return;
    if (mode === 'link') {
      if (current != null && current !== key) linkStack.push(current);
    } else if (mode !== 'back' && mode !== 'hash') {
      linkStack = [];
    }
    current = key;
    if (!fromHash) history.replaceState(null, '', '#card=' + encodeURIComponent(key));
    $('modal').classList.add('open');
    document.body.style.overflow = 'hidden';
    const sname = stackName(stackOf(c));
    $('vimg').alt = 'Card ' + pad(c.card);
    $('vtitle').textContent = (multiStack && sname ? sname + ' — ' : '') + 'Card ' + pad(c.card) + (nameOf(c) ? ' — ' + nameOf(c) : '');
    const def = (c.default_pictures || []).join(', ');
    $('vsub').textContent = 'PLST default: ' + def + ' · ' + (c.pictures || []).length + ' picture(s) · ' + (c.hotspots || []).length + ' hotspot(s)' + (c.zip_mode ? ' · zip mode' : '');
    $('vinfo').innerHTML = 'Stack: <code>' + esc(stackOf(c) || '?') + '</code>' + (sname ? ' (' + esc(sname) + ')' : '') +
      '<br>Card id: <code>' + pad(c.card) + '</code> · name id: <code>' + (c.name_id < 0 ? 'none' : c.name_id) + '</code>' +
      '<br>Default layers: <code>' + esc(def) + '</code>';

    const layers = $('layers');
    layers.innerHTML = '';
    for (const p of (c.pictures || [])) {
      const div = document.createElement('div');
      div.className = 'layer';
      div.dataset.index = String(p.index);
      const r = p.rect;
      div.innerHTML = '<span class="lidx">PLST ' + p.index + '</span><span>tBMP ' + p.tbmp + '</span><span class="lrect">' + r.join(', ') + '</span>';
      layers.appendChild(div);
    }
    if (!(c.pictures || []).length) layers.innerHTML = '<div class="note">No pictures listed.</div>';

    const hl = $('hotlayer'), list = $('hotlist');
    hl.innerHTML = ''; list.innerHTML = '';
    const hots = c.hotspots || [];
    hots.forEach((h, i) => {
      const r = h.rect;
      if (!r) return;
      const box = document.createElement('div');
      box.className = 'hot';
      box.dataset.i = i;
      box.style.left = (r[0] / W * 100) + '%';
      box.style.top = (r[1] / H * 100) + '%';
      box.style.width = ((r[2] - r[0]) / W * 100) + '%';
      box.style.height = ((r[3] - r[1]) / H * 100) + '%';
      if (!h.name) box.style.borderColor = '#8b949e88';
      const prim = primaryLink(c, h);
      if (prim) box.classList.add('link');
      box.innerHTML = '<span>' + esc(h.name || ('hotspot ' + i)) + (prim ? ' ' + esc(linkShort(c, prim.lk)) : '') + '</span>';
      box.addEventListener('mouseenter', () => activateHot(i));
      box.addEventListener('click', e => {
        e.stopPropagation();
        activateHot(i, true);
        if (prim) openCard(prim.key, false, 'link');
      });
      hl.appendChild(box);

      const li = document.createElement('li');
      li.dataset.i = i;
      li.innerHTML = '<span class="hname">' + esc(h.name || '(unnamed)') + '</span><span class="hrect">' + r.join(', ') + '</span>';
      li.addEventListener('mouseenter', () => activateHot(i));
      li.addEventListener('click', () => activateHot(i, true));
      const lks = h.links || [];
      if (lks.length) {
        const wrap = document.createElement('div');
        wrap.className = 'hlinks';
        for (const lk of lks) {
          const chip = document.createElement('span');
          const tkey = targetKey(c, lk);
          chip.className = 'hlink' + (tkey ? '' : ' disabled');
          chip.textContent = linkLabel(c, lk);
          chip.title = linkTitle(c, lk);
          if (tkey) {
            chip.addEventListener('click', ev => {
              ev.stopPropagation();
              openCard(tkey, false, 'link');
            });
          }
          wrap.appendChild(chip);
        }
        li.appendChild(wrap);
      }
      list.appendChild(li);
    });
    if (!hots.length) list.innerHTML = '<li style="cursor:default;color:#8b949e">No hotspots</li>';
    const statesEl = $('states');
    statesEl.innerHTML = '';
    const states = cardStates(c);
    states.forEach((st, i) => {
      const b = document.createElement('button');
      b.className = 'statebtn';
      b.textContent = (st.kind === 'default' || i === 0) ? 'Default' : 'Alt ' + (i + 1);
      const vt = varText(c, st.variables || {});
      let tip = vt.length ? vt : 'all variables 0';
      if (!st.file) tip += ' (not extracted; run extract_riven.py --states)';
      b.title = tip;
      if (!st.file) b.disabled = true;
      b.addEventListener('click', () => selectState(c, i));
      statesEl.appendChild(b);
    });
    selectState(c, 0);
    setHot(hotOn);
    updateNav();
  }

  function setViewerImage(src) {
    const img = $('vimg');
    img.dataset.src = src;
    img.dataset.tries = '0';
    img.onerror = () => {
      const tries = Number(img.dataset.tries || 0) + 1;
      img.dataset.tries = String(tries);
      if (tries <= 4) setTimeout(() => { img.src = img.dataset.src + '?view=' + tries; }, 120 * tries);
    };
    img.src = src;
  }

  function selectState(c, si) {
    const states = cardStates(c);
    const st = states[si] || states[0];
    currentState = si;
    document.querySelectorAll('#states .statebtn').forEach((b, i) => b.classList.toggle('active', i === si));
    const vt = varText(c, st.variables || {});
    $('statevars').textContent = vt.length ? 'variables: ' + vt.join(', ') : 'variables: all 0 (default)';
    const pics = st.pictures || [];
    $('vsub').textContent = 'State: ' + ((st.kind === 'default' || si === 0) ? 'Default' : 'Alt ' + (si + 1)) + ' - PLST ' + pics.join(', ') +
      ' - ' + (c.pictures || []).length + ' picture(s) - ' + (c.hotspots || []).length + ' hotspot(s)' + (c.zip_mode ? ' - zip mode' : '');
    document.querySelectorAll('#layers .layer').forEach(el => el.classList.toggle('current', pics.includes(Number(el.dataset.index))));
    if (st.file) setViewerImage(st.file);
  }

  function activateHot(i, scrollBox) {
    document.querySelectorAll('#hotlayer .hot, #hotlist li').forEach(el => el.classList.toggle('active', Number(el.dataset.i) === i));
    if (scrollBox) {
      const el = document.querySelector('#hotlist li[data-i="' + i + '"]');
      if (el) el.scrollIntoView({block: 'nearest'});
    }
  }

  function setHot(on) {
    hotOn = on;
    $('hotlayer').classList.toggle('on', on);
    $('togglehot').textContent = 'Hotspots: ' + (on ? 'on' : 'off');
  }

  function updateNav() {
    const i = visible.findIndex(c => keyOf(c) === current);
    $('prev').disabled = !(visible.length && i > 0);
    $('next').disabled = !(visible.length && i >= 0 && i < visible.length - 1);
    $('back').disabled = linkStack.length === 0;
  }

  function step(d) {
    if (current == null) return;
    let i = visible.findIndex(c => keyOf(c) === current);
    if (i < 0) return;
    i += d;
    if (i < 0 || i >= visible.length) return;
    openCard(keyOf(visible[i]));
  }

  function closeCard() {
    $('modal').classList.remove('open');
    document.body.style.overflow = '';
    current = null;
    linkStack = [];
    history.replaceState(null, '', location.pathname + location.search);
  }

  $('search').addEventListener('input', renderGrid);
  $('filter').addEventListener('change', renderGrid);
  $('stackfilter').addEventListener('change', renderGrid);
  $('close').addEventListener('click', closeCard);
  $('back').addEventListener('click', () => {
    if (!linkStack.length) return;
    openCard(linkStack.pop(), false, 'back');
  });
  $('prev').addEventListener('click', () => step(-1));
  $('next').addEventListener('click', () => step(1));
  $('togglehot').addEventListener('click', () => setHot(!hotOn));
  $('modal').addEventListener('click', e => { if (e.target === $('modal') || e.target === $('stagewrap')) closeCard(); });
  document.addEventListener('keydown', e => {
    if (e.key === 'Escape') { if ($('modal').classList.contains('open')) closeCard(); return; }
    if (!$('modal').classList.contains('open')) return;
    if (e.key === 'ArrowLeft') step(-1);
    else if (e.key === 'ArrowRight') step(1);
    else if (e.key === 'h' || e.key === 'H') setHot(!hotOn);
  });
  function keyFromHash() {
    const m = /^#card=(.+)$/.exec(location.hash);
    if (!m) return null;
    let v = m[1];
    try { v = decodeURIComponent(v); } catch (e) {}
    if (byKey.has(v)) return v;
    if (!v.includes(':')) {
      const hit = cards.find(c => String(c.card) === v);
      if (hit) return keyOf(hit);
    }
    return null;
  }
  window.addEventListener('hashchange', () => {
    const k = keyFromHash();
    if (k) openCard(k, true, 'hash');
  });

  renderGrid();
  const initKey = keyFromHash();
  if (initKey) openCard(initKey, true, 'hash');
})();
</script>
</body>
</html>
"""


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0 if len(argv) >= 2 else 1
    src = argv[1]
    out = argv[2] if len(argv) >= 3 else None
    path = build_gallery(src, out)
    print("wrote", path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

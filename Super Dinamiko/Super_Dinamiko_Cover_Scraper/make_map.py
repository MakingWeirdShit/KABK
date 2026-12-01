import csv
import json
import sys
from pathlib import Path
from urllib.parse import quote

import numpy as np
from PIL import Image, ImageOps
from umap import UMAP

from outfits import OutfitRanker


PAGE = r'''<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Album cover map · Super Dinamiko</title>
<style>
  :root {
    color-scheme: light;
    --paper: #f5efe2;
    --field: #ebe2cf;
    --ink: #28251f;
    --muted: #62594b;
    --line: #bdb09a;
    --accent: #8b3d2f;
    --serif: Georgia, "Times New Roman", serif;
    --mono: "Courier New", monospace;
  }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  body { margin: 0; background: var(--paper); color: var(--ink); font: 15px system-ui, sans-serif; }
  button { color: inherit; font: inherit; }
  button:focus-visible, a:focus-visible { outline: 2px solid var(--accent); outline-offset: 3px; }
  .page { max-width: 1600px; margin: auto; padding: 26px clamp(16px, 3.2vw, 52px) 22px; }
  header {
    display: flex; align-items: end; justify-content: space-between; gap: 14px;
    border-top: 3px solid var(--ink); padding: 22px 0 24px;
  }
  .project { color: var(--accent); font: bold .76rem var(--mono); letter-spacing: .16em; text-transform: uppercase; }
  h1 { margin: 4px 0 0; font: normal clamp(2.25rem, 5.2vw, 4.5rem)/1 var(--serif); letter-spacing: -.035em; }
  #count { flex: none; margin: 0 0 3px; color: var(--muted); font: .8rem var(--mono); }
  .toolbar {
    display: flex; justify-content: space-between; align-items: center; gap: 10px 20px;
    flex-wrap: wrap; border-block: 1px solid var(--line); padding: 9px 0;
  }
  .filters, .zoom, #decades { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
  .filter-label { margin-right: 5px; color: var(--muted); font: .76rem var(--mono); }
  .control {
    border: 1px solid var(--line); background: transparent; min-height: 32px;
    padding: 5px 9px; cursor: pointer; font: .78rem var(--mono);
  }
  .control:hover { border-color: var(--accent); color: var(--accent); }
  .control[aria-pressed="true"] { background: #e6dcc7; border-color: #9e8d73; }
  .control.all[aria-pressed="true"] { background: var(--accent); border-color: var(--accent); color: var(--paper); }
  .zoom .control { min-width: 32px; }
  .zoom-symbol { font-size: 1rem; padding-block: 2px; }
  .workspace {
    display: grid; grid-template-columns: minmax(0, 1fr) clamp(190px, 20vw, 275px);
    gap: 18px 24px; align-items: start; margin-top: 16px;
  }
  #map {
    position: relative; height: clamp(370px, calc(100svh - 284px), 860px);
    overflow: hidden; border: 1px solid var(--line); background-color: var(--field);
    background-image: linear-gradient(#7b695415 1px, transparent 1px), linear-gradient(90deg, #7b695415 1px, transparent 1px);
    background-size: 42px 42px; background-position: center;
    touch-action: none; user-select: none; cursor: grab;
  }
  #map.dragging, #map.dragging .cover-tile { cursor: grabbing; }
  #layer { position: absolute; inset: 0; will-change: transform; }
  .cover-tile {
    position: absolute; left: calc(var(--x) * var(--map-scale)); top: calc(var(--y) * var(--map-scale));
    transform: translate(-50%, -50%); width: var(--tile-size); height: var(--tile-size);
    display: block; padding: 0; border: 1px solid #574a384d; background: var(--paper);
    box-shadow: 0 2px 5px #30291e30; cursor: pointer;
  }
  .cover-tile img { display: block; width: 100%; height: 100%; object-fit: contain; pointer-events: none; }
  .cover-tile[aria-pressed="true"] { z-index: 1; outline: 2px solid var(--accent); outline-offset: 2px; }
  .cover-tile:hover, .cover-tile:focus-visible { z-index: 2; outline: 2px solid var(--ink); outline-offset: 2px; }
  #empty-map { position: absolute; inset: 0; display: grid; place-items: center; margin: 0; color: var(--muted); }
  .instructions { margin: 9px 0 0; color: var(--muted); font: .76rem var(--mono); line-height: 1.5; }
  aside { min-width: 0; border-top: 2px solid var(--accent); padding-top: 12px; }
  #preview-link { display: block; background: var(--field); border: 1px solid var(--line); }
  #preview { width: 100%; display: block; aspect-ratio: 1; object-fit: contain; }
  #year { margin: 13px 0 6px; color: var(--accent); font: bold .83rem var(--mono); }
  #release { margin: 0; font: normal clamp(1.35rem, 2.4vw, 2.1rem)/1.08 var(--serif); overflow-wrap: anywhere; }
  #artist { margin: 7px 0 0; color: var(--muted); overflow-wrap: anywhere; }
  #source { display: inline-block; margin-top: 15px; color: var(--ink); font: .78rem var(--mono); text-underline-offset: 3px; }
  #source:hover { color: var(--accent); }
  @media (max-width: 720px) {
    header { align-items: start; flex-direction: column; gap: 7px; padding-block: 16px; }
    .workspace { grid-template-columns: minmax(0, 1fr); }
    #map { height: clamp(340px, 57svh, 620px); }
    aside { display: grid; grid-template-columns: minmax(96px, 35%) 1fr; gap: 14px; align-items: start; }
    #year { margin-top: 0; }
  }
</style>
<main class="page">
  <header>
    <div>
      <div class="project">Super Dinamiko</div>
      <h1>Album cover map</h1>
    </div>
    <p id="count" role="status"></p>
  </header>
  <div class="toolbar">
    <div class="filters" role="group" aria-label="Filter by release decade">
      <span class="filter-label">Release decade</span>
      <button type="button" id="show-all" class="control all" aria-pressed="true">All</button>
      <div id="decades"></div>
    </div>
    <div class="zoom" role="group" aria-label="Map zoom">
      <button type="button" id="zoom-out" class="control zoom-symbol" aria-label="Zoom out">−</button>
      <button type="button" id="zoom-in" class="control zoom-symbol" aria-label="Zoom in">+</button>
      <button type="button" id="fit" class="control" aria-label="Fit visible covers">Fit</button>
    </div>
  </div>
  <div class="workspace">
    <section aria-label="Map of similar album covers">
      <div id="map">
        <div id="layer"></div>
        <p id="empty-map" hidden>Select a decade to show covers.</p>
      </div>
      <p class="instructions">Drag to pan · Scroll to zoom · Select a cover for details</p>
    </section>
    <aside id="details" aria-label="Selected cover" hidden>
      <a id="preview-link" target="_blank" rel="noopener" aria-label="Open the full cover in a new tab">
        <img id="preview" alt="">
      </a>
      <div aria-live="polite">
        <p id="year"></p>
        <h2 id="release"></h2>
        <p id="artist"></p>
        <a id="source" target="_blank" rel="noopener" hidden>View source</a>
      </div>
    </aside>
  </div>
</main>
<script id="cover-data" type="application/json">__COVER_DATA__</script>
<script>
  const $ = id => document.getElementById(id);
  const covers = JSON.parse($('cover-data').textContent);
  const map = $('map');
  const layer = $('layer');
  const decades = [...new Set(covers.map(cover => cover.decade))].sort();
  const active = new Set(decades);
  const filters = new Map();
  const view = { x: 0, y: 0, scale: 1, fitScale: 1, tileSize: 64 };
  let selected = null;
  let drag = null;
  let suppressClick = false;

  for (const [index, cover] of covers.entries()) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'cover-tile';
    button.dataset.index = index;
    button.style.setProperty('--x', `${cover.x}px`);
    button.style.setProperty('--y', `${cover.y}px`);
    button.title = `${cover.title} · ${cover.artist} · ${cover.year}`;
    button.setAttribute('aria-label', button.title);
    button.setAttribute('aria-pressed', 'false');
    const image = document.createElement('img');
    image.alt = '';
    image.loading = 'lazy';
    image.draggable = false;
    image.src = cover.image;
    button.append(image);
    layer.append(button);
    cover.button = button;
  }

  for (const decade of decades) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'control';
    button.textContent = decade;
    button.addEventListener('click', () => {
      if (active.has(decade)) active.delete(decade);
      else active.add(decade);
      applyFilters();
    });
    filters.set(decade, button);
    $('decades').append(button);
  }

  function selectCover(cover) {
    if (selected) selected.button.setAttribute('aria-pressed', 'false');
    selected = cover;
    $('details').hidden = !cover;
    if (!cover) return;
    cover.button.setAttribute('aria-pressed', 'true');
    $('preview-link').href = cover.image;
    $('preview').src = cover.image;
    $('preview').alt = `Cover of ${cover.title}`;
    $('year').textContent = cover.year;
    $('release').textContent = cover.title;
    $('artist').textContent = cover.artist;
    $('source').hidden = !cover.source;
    if (cover.source) $('source').href = cover.source;
  }

  function applyFilters() {
    for (const [decade, button] of filters) {
      button.setAttribute('aria-pressed', String(active.has(decade)));
    }
    $('show-all').setAttribute('aria-pressed', String(active.size === decades.length));
    const visible = [];
    for (const cover of covers) {
      cover.button.hidden = !active.has(cover.decade);
      if (!cover.button.hidden) visible.push(cover);
    }
    const count = visible.length;
    $('count').textContent = count === covers.length ? `${count} covers` : `${count} of ${covers.length} covers`;
    $('empty-map').hidden = count > 0;
    if (!selected || selected.button.hidden) selectCover(visible[0] || null);
  }

  function drawView() {
    // Let the covers grow slower than the distance between them as you zoom.
    const size = Math.max(16, Math.min(126, view.tileSize * Math.sqrt(view.scale / view.fitScale)));
    layer.style.setProperty('--tile-size', `${size}px`);
    layer.style.setProperty('--map-scale', view.scale);
    layer.style.transform = `translate(${view.x}px, ${view.y}px)`;
  }

  function fitMap() {
    const visible = covers.filter(cover => active.has(cover.decade));
    if (!visible.length) return;
    const xs = visible.map(cover => cover.x);
    const ys = visible.map(cover => cover.y);
    const left = Math.min(...xs), right = Math.max(...xs);
    const top = Math.min(...ys), bottom = Math.max(...ys);
    const width = map.clientWidth, height = map.clientHeight;
    const displaySize = .62 * Math.min(width, height) / Math.sqrt(covers.length);
    view.tileSize = Math.max(22, Math.min(68, displaySize));
    const margin = view.tileSize + 42;
    const scale = Math.min(Math.max(1, width - margin) / Math.max(1, right - left),
                           Math.max(1, height - margin) / Math.max(1, bottom - top));
    view.fitScale = view.scale = scale;
    view.x = width / 2 - (left + right) / 2 * scale;
    view.y = height / 2 - (top + bottom) / 2 * scale;
    drawView();
  }

  function zoomAt(x, y, factor) {
    const scale = Math.max(view.fitScale * .48, Math.min(view.fitScale * 28, view.scale * factor));
    const ratio = scale / view.scale;
    view.x = x - (x - view.x) * ratio;
    view.y = y - (y - view.y) * ratio;
    view.scale = scale;
    drawView();
  }

  $('show-all').addEventListener('click', () => {
    decades.forEach(decade => active.add(decade));
    applyFilters();
  });
  $('fit').addEventListener('click', fitMap);
  $('zoom-in').addEventListener('click', () => zoomAt(map.clientWidth / 2, map.clientHeight / 2, 1.35));
  $('zoom-out').addEventListener('click', () => zoomAt(map.clientWidth / 2, map.clientHeight / 2, 1 / 1.35));
  map.addEventListener('wheel', event => {
    event.preventDefault();
    const box = map.getBoundingClientRect();
    const delta = event.deltaY * (event.deltaMode === 1 ? 18 : 1);
    zoomAt(event.clientX - box.left, event.clientY - box.top,
           Math.exp(-.0024 * Math.max(-200, Math.min(200, delta))));
  }, {passive: false});

  map.addEventListener('pointerdown', event => {
    if (!event.isPrimary || event.button !== 0) return;
    suppressClick = false;
    drag = { id: event.pointerId, x: event.clientX, y: event.clientY, left: view.x, top: view.y };
  });
  map.addEventListener('pointermove', event => {
    if (!drag || drag.id !== event.pointerId) return;
    const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
    if (!suppressClick && Math.hypot(dx, dy) < 4) return;
    if (!suppressClick) map.setPointerCapture(event.pointerId);
    suppressClick = true;
    map.classList.add('dragging');
    view.x = drag.left + dx;
    view.y = drag.top + dy;
    drawView();
  });
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    map.addEventListener(type, event => {
      if (drag && drag.id === event.pointerId) drag = null;
      map.classList.remove('dragging');
    });
  }
  map.addEventListener('click', event => {
    if (suppressClick && event.detail > 0) return;
    const tile = event.target.closest('.cover-tile');
    if (tile) selectCover(covers[Number(tile.dataset.index)]);
  });

  applyFilters();
  fitMap();
  new ResizeObserver(fitMap).observe(map);
</script>
</html>
'''


def read_metadata(covers):
    csv_path = max(covers.glob("album_covers*.csv"), key=lambda path: path.stat().st_mtime, default=None)
    metadata = {}
    if csv_path:
        with csv_path.open(encoding="utf-8-sig", newline="") as file:
            for row in csv.DictReader(file):
                metadata.setdefault(row["image_file"], row)
    return metadata


def embed_images(covers, images):
    metadata = read_metadata(covers)
    model = OutfitRanker(covers / ".work").session
    mean = np.array([0.48145466, 0.4578275, 0.40821073], dtype=np.float32)
    std = np.array([0.26862954, 0.26130258, 0.27577711], dtype=np.float32)
    vectors, records = [], []
    for index, path in enumerate(images, 1):
        if index == 1 or index % 25 == 0:
            print(f"Embedding cover {index}/{len(images)}", flush=True)
        try:
            with Image.open(path) as photo:
                canvas = ImageOps.pad(
                    photo.convert("RGB"), (224, 224), Image.Resampling.BICUBIC, (123, 117, 104)
                )
        except OSError:
            print(f"Could not open {path.name}")
            continue
        pixels = (np.asarray(canvas, dtype=np.float32) / 255 - mean) / std
        batch = np.ascontiguousarray(pixels.transpose(2, 0, 1)[None])
        vectors.append(model.run(["image_embeds"], {"pixel_values": batch})[0][0])

        relative = path.relative_to(covers).as_posix()
        row = metadata.get(relative, {})
        year = row.get("release_year") or "Undated"
        source = (row.get("source_url") or "").strip()
        records.append({
            "image": quote(relative),
            "title": row.get("release") or path.stem,
            "artist": row.get("artist") or "Unknown artist",
            "year": year,
            "decade": f"{int(year) // 10 * 10}s" if year.isdecimal() else "Undated",
            "source": source if source.startswith(("https://", "http://")) else "",
        })
    return vectors, records


def main():
    covers = Path(__file__).resolve().parent / "Covers"
    folders = ["Likely outfits"]
    if "--review" in sys.argv:
        folders.append("Review")
    images = [path for folder in folders for path in sorted((covers / folder).glob("*.jpg"))]
    if len(images) < 3:
        raise SystemExit("Use at least three JPGs in Covers. Add --review to include the Review folder.")

    vectors, records = embed_images(covers, images)
    if len(vectors) < 3:
        raise SystemExit("Use at least three readable JPGs.")
    print("Calculating the UMAP layout.", flush=True)
    coordinates = UMAP(
        metric="cosine", n_neighbors=min(15, len(vectors) - 1),
        min_dist=0.15, init="random", random_state=42, n_jobs=1
    ).fit_transform(np.stack(vectors))

    for record, (x, y) in zip(records, coordinates):
        record.update(x=float(x), y=-float(y))
    data = json.dumps(records, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    output = covers / "cover_map.html"
    output.write_text(PAGE.replace("__COVER_DATA__", data, 1), encoding="utf-8")
    print(f"Saved {len(records)} covers to {output}")


if __name__ == "__main__":
    main()

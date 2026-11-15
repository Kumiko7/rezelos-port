import * as PIXI from 'pixi.js';
import { loadUI } from './unityui.js';
import { Stage, W, H } from './stage.js';
import { Player } from './player.js';
import { Compare } from './compare.js';

window.PIXI = PIXI;   // pixi-live2d-display expects it

const $ = s => document.querySelector(s);

async function main() {
  const app = new PIXI.Application({ width: W, height: H, backgroundColor: 0x000000, preserveDrawingBuffer: true,
                                     antialias: true, autoDensity: false });
  $('#stage').appendChild(app.view);
  // A hidden page gets no animation frames, which would freeze the UI clips and
  // the ticker-driven playback (unattended comparison runs, a covered pane).
  // Keep the ticker going from a MessageChannel loop, which isn't throttled.
  // A covered pane isn't "hidden" but gets about one frame a second, so the pump steps in
  // whenever the ticker has fallen behind, hidden or not.
  const pump = new MessageChannel();
  pump.port1.onmessage = () => {
    const now = performance.now();
    if (now - PIXI.Ticker.shared.lastTime >= 16) { PIXI.Ticker.shared.update(now); app.render(); }
    pump.port2.postMessage(0);
  };
  pump.port2.postMessage(0);
  await loadUI();
  const stage = new Stage(app);
  const ui = new PIXI.Container();
  app.stage.addChild(stage.root, ui);
  const player = new Player(app, stage, ui);
  await player.init();
  window.viewer = { app, stage, player };   // for debugging from the console
  player.addEventListener('status', e => { $('#status').textContent = e.detail; });
  player.addEventListener('line', e => {
    const l = e.detail.line;
    $('#status').textContent = `${current?.id ?? ''} · line ${l.scenario_id}` + (l._src?.video ? ` · ref ${l._src.video} @ ${l._src.t?.toFixed?.(1)}s` : '');
  });

  const index = await (await fetch('/data/index.json')).json();
  const movies = await (await fetch('/data/movies.json')).json();
  const compare = new Compare(app, player, index);
  let current = null;

  async function load(section) {
    current = section;
    document.querySelectorAll('.section').forEach(el => el.classList.toggle('current', +el.dataset.id === section.id));
    const lines = await (await fetch(`/data/scenario/${section.file}`)).json();
    const videos = section.videos ? await (await fetch(`/data/scenario/${section.file.replace('.json', '.videos.json')}`)).json() : [];
    return { lines, videos };
  }

  async function play(section, startId = null, endId = null) {
    const { lines, videos } = await load(section);
    location.hash = `s=${section.id}` + (startId ? `&l=${startId}` : '');
    if (mode === 'compare') return compare.run(section, lines, videos, movies, startId, endId);
    player.chooser = null;
    player.afterLine = null;
    player.play(section, lines, videos, movies, startId);
  }

  // ---- section browser ----
  const list = $('#chapters');
  for (const ch of index) {
    const det = document.createElement('details');
    det.className = 'chapter';
    det.open = ch.id <= 1;
    det.innerHTML = `<summary>${ch.title} ${ch.name}</summary>`;
    for (const s of ch.sections) {
      const el = document.createElement('div');
      el.className = 'section';
      el.dataset.id = s.id;
      el.dataset.search = `${s.id} ${s.name} ${s.route} ${ch.name}`.toLowerCase();
      el.innerHTML = `<span class="id">${s.id}</span><span>${s.name || '—'}`
        + `<span class="badge ${s.rebuilt ? 'rebuilt' : 'server'}">${s.rebuilt ? 'rebuilt' : 'server'}</span></span>`
        + `<span class="route">${s.route}</span>`;
      el.onclick = () => play(s);
      det.appendChild(el);
    }
    list.appendChild(det);
  }
  $('#filter').oninput = e => {
    const q = e.target.value.toLowerCase();
    document.querySelectorAll('.section').forEach(el => { el.hidden = !!q && !el.dataset.search.includes(q); });
    document.querySelectorAll('details.chapter').forEach(d => {
      const any = [...d.querySelectorAll('.section')].some(el => !el.hidden);
      d.hidden = !any;
      if (q && any) d.open = true;
    });
  };

  // ---- modes ----
  let mode = 'manual';
  document.querySelectorAll('.modes button').forEach(b => b.onclick = () => {
    mode = b.dataset.mode;
    document.querySelectorAll('.modes button').forEach(x => x.classList.toggle('active', x === b));
    $('#compare').hidden = mode !== 'compare';
    document.body.style.gridTemplateColumns = mode === 'compare' ? '300px 1fr 480px' : '300px 1fr';
    player.stop();
  });
  $('#run-compare').onclick = () => current && play(current);
  // 1002~all: every route of a branching section, as legs: the first from line 1, each next from the
  // target of a choice option no leg has taken yet; a leg stops where it meets a line already compared,
  // so shared lines are rendered once. Returns one report holding the rows of all legs.
  async function coverRoutes(section) {
    const { lines } = await load(section);
    const byId = new Map(lines.map(x => [x.scenario_id, x]));
    const visited = new Set(), queued = new Set(), rows = [], legs = [];
    const target = b => b?.transition_list?.[0]?.next_scenario_id;
    compare.cover = (line, branches) => {
      // an untaken option's target joins the queue; this leg takes the first one nobody has reached
      const fresh = branches.map((b, i) => i).filter(i => target(branches[i]) != null && !visited.has(target(branches[i])) && !queued.has(target(branches[i])));
      const take = fresh.length ? fresh[0] : 0;
      branches.forEach((b, i) => { const t = target(b); if (i !== take && t != null && !visited.has(t)) queued.add(t); });
      queued.delete(target(branches[take]));
      return take;
    };
    player.until = line => visited.has(line.scenario_id);
    compare.onRow = row => visited.add(row.id);
    const queue = [lines[0].scenario_id];
    try {
      while (queue.length) {
        const start = queue.shift();
        if (visited.has(start)) continue;
        const before = rows.length;
        const done = new Promise(r => player.addEventListener('finished', r, { once: true }));
        await play(section, start, null);
        await done;
        await new Promise(r => setTimeout(r, 100));
        rows.push(...compare.report.rows);
        legs.push({ start, lines: compare.report.rows.length });
        $('#status').textContent = `${section.id}: ${visited.size}/${lines.length} lines, ${legs.length} legs`;
        queue.push(...[...queued].filter(x => !visited.has(x)));
        queued.clear();
      }
    } finally { compare.cover = null; player.until = null; compare.onRow = null; }
    return { section: section.id, recording: 'all routes', legs, unreached: lines.filter(x => !visited.has(x.scenario_id)).map(x => x.scenario_id), rows };
  }
  // ?compare=1014,1009:170-185,1028@3,...: run the comparison for each section, a range
  // of its lines, or one of its scenes, unattended, and save each report to
  // archive/detect/compare_<item>.json. window.__done is set at the end (tools/run.mjs).
  const batch = new URLSearchParams(location.search).get('compare');
  if (batch) {
    document.querySelector('.modes button[data-mode="compare"]').click();
    (async () => {
      const saved = [];
      const tag = new URLSearchParams(location.search).get('tag');
      const merge = new URLSearchParams(location.search).get('merge');   // one report (compare_<merge>.json) for all items
      const merged = [];
      for (const item of batch.split(',')) {
        const [, sid, sep, a, b] = item.match(/^(\d+)(?:([:@])(\d+)(?:-(\d+))?|(~all))?$/) || [];
        const section = index.flatMap(c => c.sections).find(s => s.id === +sid);
        if (!section) continue;
        let from = sep === ':' ? +a : null, to = sep === ':' ? +b || null : null;
        if (sep === '@') {
          // a scene: its first and last line (file order) bound the run
          const { lines } = await load(section);
          const inScene = lines.filter(x => x._src?.scene === +a);
          if (!inScene.length) continue;
          [from, to] = [inScene[0].scenario_id, inScene.at(-1).scenario_id];
        }
        let report;
        if (item.endsWith('~all')) {
          report = await coverRoutes(section);
        } else {
          const done = new Promise(r => player.addEventListener('finished', r, { once: true }));
          await play(section, from, to);
          await done;
          await new Promise(r => setTimeout(r, 100));      // let Compare.finish build the report
          report = compare.report;
        }
        if (merge) { merged.push(...report.rows.map(r => ({ ...r, section: section.id }))); continue; }
        const name = `compare_${item.replace(/[:@]/, '_').replace('~', '_')}${tag ? '_' + tag : ''}.json`;
        await fetch(`/__save?name=${name}`, { method: 'POST', body: JSON.stringify(report, null, 1) });
        saved.push(name);
      }
      if (merge) {
        const name = `compare_${merge}.json`;
        await fetch(`/__save?name=${name}`, { method: 'POST', body: JSON.stringify({ section: merge, rows: merged }) });
        saved.push(name);
      }
      $('#status').textContent = 'comparison batch done';
      window.__done = { saved };
    })().catch(e => { window.__done = { error: String(e) }; });
    return;
  }
  // ?detect[&files=a.json,b.json]: render-and-match cards/motions against the recordings
  if (new URLSearchParams(location.search).has('detect')) {
    const { run } = await import('./detect.js');
    window.detection = run(app, s => { $('#status').textContent = s; });
    window.detection.then(() => { window.__done = { detect: true }; }, e => { window.__done = { error: String(e) }; });
    return;
  }
  // ?framing: how large each recording shows the scene (archive/detect/framing.json)
  if (new URLSearchParams(location.search).has('framing')) {
    const { run } = await import('./framing_fit.js');
    run(app, s => { $('#status').textContent = s; }).then(() => { window.__done = { framing: true }; }, e => { window.__done = { error: String(e) }; });
    return;
  }
  // deep link: #s=<section>&l=<line>
  const h = new URLSearchParams(location.hash.slice(1));
  const linked = h.get('s') && index.flatMap(c => c.sections).find(s => s.id === +h.get('s'));
  if (linked) play(linked, h.get('l') ? +h.get('l') : null);

  window.addEventListener('keydown', e => {
    if (e.key === ' ' || e.key === 'Enter') player.wake?.('tap');
    if (e.key === 'a') player.setAuto(!player.auto);
    if (e.key === 's') player.setSpeed(!player.speed);
  });
}

main().catch(e => { console.error(e); document.body.insertAdjacentHTML('beforeend', `<pre style="color:#f88">${e.stack}</pre>`); });

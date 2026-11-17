// D6 (2026-11-17): the motion run (`run.mjs detect "motions=traj&placement=keep&out=motions_d6.json"`).
// A sighting (a line in one recording, with the card on screen) is scored against these hypotheses:
//   act <a>  rendered at the line's moments + the source's offset (motion_traj.js: game time = speed x recording time)
//   idle     the idle loop, rendered on a LOOP_STEP phase grid, at its best phase
//   carry    the previous line's decision continuing (same card, the line before in the same recording: elapsed game
//            time); after an idle line, the idle score
//   loop     every act's loop at its best phase, only where the previous line is unknown
// Scoring variants, all from the same renders (each kept, so the choice is made offline in motion_traj.py):
//   v0  mean correlation of the face and the card region (the first production design)
//   w   card region at half resolution, each pixel weighted by how much the candidates' renders differ there at that
//       moment (their standard deviation): the static body, which every candidate shares, stops dominating
//   d   correlation of the deviations from the candidates' mean render at that moment (frame - mean, render - mean)
//   dw  d with the weights of w
// Modes:
//   files (default)  rebuilt sections in scenario order: the line's reference sighting, or every sighting of the line
//                    (&sightings=all; the previous line per recording comes from that recording's timeline)
//   &set=<json>      the entries of /data/<json> (motion_traj.py set ...), in sequences (entry.run, else the video)
// Output archive/detect/<out>: files: {file: [{scenario_id, card, sightings: [{video, t, v: {variant: {best, lead,
// hyps}}}]}]}; set: {entries: [{...entry, v: {...}}]}.
import { vec, dot, CARD_REGION, FACE_REGION, SW, SH } from './detect.js';
import { speedOf, offsetOf, LOOP_STEP, chain, poseAt, moments } from './motion_traj.js';
import { frameStats } from './frames.js';
import { CLIENT_FRAME, KR_FRAME } from './stage.js';

const NONE = ['carry', 'idle', 'loop'];
export const VARIANTS = ['v0', 'w', 'd', 'dw'];
const cls = k => (NONE.includes(k) ? 'none' : k);

// the best hypothesis and its lead over the best one of another class ('none': carry, idle and loop are one class)
export function decide(hyps) {
  const order = Object.entries(hyps).sort((p, q) => q[1] - p[1]);
  const [best, top] = order[0];
  const other = order.find(([k]) => cls(k) !== cls(best));
  return { best, lead: top - (other ? other[1] : -2), order };
}

// the card region at half resolution, raw RGB (for the weighted and deviation scores). Computed on first use: this
// module and detect.js import each other, so detect.js's constants are not set yet while this one loads.
let X0, Y0, HW, HH, L;
function geom() {
  if (L) return;
  const [x0, y0, x1, y1] = CARD_REGION.map((f, i) => Math.round(f * (i % 2 ? SH : SW)));
  X0 = x0; Y0 = y0; HW = (x1 - x0) >> 1; HH = (y1 - y0) >> 1; L = HW * HH * 3;
}
function half(px) {
  geom();
  const v = new Float32Array(L);
  let k = 0;
  for (let y = 0; y < HH; y++) {
    for (let x = 0; x < HW; x++) {
      const i0 = ((Y0 + 2 * y) * SW + X0 + 2 * x) * 4, i1 = i0 + SW * 4;
      for (let c = 0; c < 3; c++) v[k++] = (px[i0 + c] + px[i0 + 4 + c] + px[i1 + c] + px[i1 + 4 + c]) / 4;
    }
  }
  return v;
}
function centred(v) {
  const m = [0, 0, 0], o = new Float32Array(v.length);
  for (let i = 0; i < v.length; i++) m[i % 3] += v[i];
  for (let c = 0; c < 3; c++) m[c] /= v.length / 3;
  for (let i = 0; i < v.length; i++) o[i] = v[i] - m[i % 3];
  return o;
}
function wcorr(a, b, w) {
  let ab = 0, aa = 0, bb = 0;
  for (let i = 0; i < a.length; i++) { const wi = w ? w[i] : 1; ab += wi * a[i] * b[i]; aa += wi * a[i] * a[i]; bb += wi * b[i] * b[i]; }
  return aa > 0 && bb > 0 ? ab / Math.sqrt(aa * bb) : 0;
}

export async function motionTraj({ app, stage, rt, rec, models, status, runT0 }) {
  const params = new URLSearchParams(location.search);
  const refs = new Map();
  const timeline = video => {
    if (!refs.has(video)) {
      refs.set(video, fetch(`/data/reference/${video}.json`).then(r => r.json())
        .then(j => new Map(j.lines.map((l, i) => [l.t.toFixed(2), { end: l.end, i }]))).catch(() => new Map()));
    }
    return refs.get(video);
  };
  let renders = 0;
  const render = (a, segs, g) => {
    poseAt(a, segs, g);
    stage.current.model.update(1);
    app.renderer.render(stage.root, { renderTexture: rt });
    renders++;
    const px = app.renderer.extract.pixels(rt);
    return { f: vec(px, FACE_REGION), c: vec(px, CARD_REGION), h: half(px) };
  };

  // one sighting: {video, t, end, card, bg}; prev[variant] = {t, t0, card, state} of the line before in this recording
  // (undefined: unknown; {card: null}: no card, so this one comes on)
  async function score(s, prev) {
    const id = s.card;
    const speed = speedOf(s.video);
    const ms = moments(s.t, s.end, speed);
    if (!ms.length) return null;
    const g = ms.map(m => m.g + offsetOf(s.video));
    const K = g.length;
    const targets = [];
    for (const m of ms) {
      const px = await rec.frame(s.video, m.r);
      targets.push({ f: vec(px, FACE_REGION), c: vec(px, CARD_REGION), h: half(px) });
    }
    // the scene's framing: straightbet's client and the real client zoom the background 1/0.9 (CLIENT_FRAME), the
    // くりあ recordings' older client does not (KR_FRAME); cards keep their size in both (stage.js, S4 9901 fit).
    // &framing=kr renders every sighting in KR_FRAME, as detection did before.
    const frame = params.get('framing') !== 'kr' && (speed === 5 || /^cl_/.test(s.video)) ? CLIENT_FRAME : KR_FRAME;
    if (stage.frame !== frame) stage.setFraming(frame);
    if (s.bg) await stage.setBackground(s.bg);
    await stage.reloadCharacter(id);              // a fresh instance per sighting (Stage.reloadCharacter)
    stage.place();
    const a = stage.animator;
    a.timeScale = 0; a.instant = true; a.seq++; a.talk = null; a.blink.phase = -1; a.blink.wait = 1e9;
    // renders: every act at every moment, the idle loop on its phase grid
    const chains = {}, actR = {};
    for (const m of models[id].filter(m => m.includes('_act_') && !m.endsWith('_w'))) {
      const st = m.replace(new RegExp(`^ac_${id}_`), '');
      const segs = await chain(id, st);
      if (segs) { chains[st] = segs; actR[st] = g.map(gg => render(a, segs, gg)); }
    }
    if (!Object.keys(chains).length) return null;
    const grid = async st => {
      const segs = await chain(id, st);
      if (segs?.length !== 1) return null;
      const dur = segs[0].m.duration, n = Math.max(1, Math.round(dur / LOOP_STEP)), d = dur / n;
      return { d, R: Array.from({ length: n }, (_, j) => render(a, segs, j * d)) };
    };
    const idle = await grid('act_normal_w');
    // per moment: the candidates' mean render and spread (acts at that moment, the idle grid)
    const stats = [];
    for (let k = 0; k < K; k++) {
      const set = [...Object.values(actR).map(r => r[k].h), ...(idle ? idle.R.map(r => r.h) : [])];
      const mean = new Float32Array(L), sd = new Float32Array(L);
      for (const v of set) for (let i = 0; i < L; i++) mean[i] += v[i] / set.length;
      for (const v of set) for (let i = 0; i < L; i++) sd[i] += (v[i] - mean[i]) ** 2 / set.length;
      let tot = 0;
      for (let i = 0; i < L; i++) { sd[i] = Math.sqrt(sd[i]); tot += sd[i]; }
      for (let i = 0; i < L; i++) sd[i] /= tot / L || 1;
      const tc = centred(targets[k].h);
      const dev = centred(targets[k].h.map((v, i) => v - mean[i]));
      stats.push({ mean, w: sd, tc, dev });
    }
    // all variants' scores of one render at moment k
    const sims = (r, k) => {
      const st = stats[k];
      const rd = centred(r.h.map((v, i) => v - st.mean[i]));
      return {
        v0: (dot(targets[k].f, r.f) + dot(targets[k].c, r.c)) / 2,
        w: wcorr(st.tc, centred(r.h), st.w),
        d: wcorr(st.dev, rd, null),
        dw: wcorr(st.dev, rd, st.w),
      };
    };
    const mean = list => Object.fromEntries(VARIANTS.map(v => [v, list.reduce((s, x) => s + x[v], 0) / list.length]));
    const loopScore = lp => {
      const S = lp.R.map(r => g.map((_, k) => sims(r, k)));
      const n = lp.R.length, best = Object.fromEntries(VARIANTS.map(v => [v, -2]));
      for (let p = 0; p < n; p++) {
        const m = mean(g.map((gg, k) => S[(p + Math.round(gg / lp.d)) % n][k]));
        for (const v of VARIANTS) best[v] = Math.max(best[v], m[v]);
      }
      return best;
    };
    const base = {};                                    // hypothesis -> {variant: score}
    for (const [st, R] of Object.entries(actR)) base[st] = mean(R.map((r, k) => sims(r, k)));
    if (idle) base.idle = loopScore(idle);
    let loopAll = null;
    const out = {};
    for (const v of VARIANTS) {
      const hyps = Object.fromEntries(Object.entries(base).map(([h, sc]) => [h, sc[v]]));
      const p = prev?.[v];
      if (p && p.card === id && p.state === 'idle') hyps.carry = hyps.idle;
      else if (p && p.card === id && p.state && chains[p.state]) {
        const el = (s.t - p.t0) * speed;
        hyps.carry = mean(g.map((gg, k) => sims(render(a, chains[p.state], el + gg), k)))[v];
      } else if (!p || (p.card === id && !p.state)) {
        // the previous line is unknown (or a loop of unknown phase): any act's loop at its best phase
        if (!loopAll) {
          loopAll = Object.fromEntries(VARIANTS.map(x => [x, -2]));
          for (const st of new Set(Object.values(chains).map(c => c[c.length - 1].state))) {
            const lp = st === 'act_normal_w' ? idle : await grid(st);
            if (lp) { const b = loopScore(lp); for (const x of VARIANTS) loopAll[x] = Math.max(loopAll[x], b[x]); }
          }
        }
        if (loopAll[v] > -2) hyps.loop = loopAll[v];
      }
      // (a different card on the line before: this one has just come on, so only its idle loop stands for "no new act")
      const { best, lead, order } = decide(hyps);
      out[v] = { best, lead: +lead.toFixed(4), hyps: Object.fromEntries(order.map(([k, x]) => [k, +x.toFixed(4)])) };
    }
    return out;
  }
  // what plays on the next line, per variant
  const next = (res, s, prev) => Object.fromEntries(VARIANTS.map(v => {
    const { best } = res[v];
    const p = prev?.[v];
    if (best === 'idle') return [v, { t: s.t, t0: s.t, card: s.card, state: 'idle' }];
    if (best === 'carry') return [v, { ...p, t: s.t }];
    if (best === 'loop') return [v, { t: s.t, card: s.card, state: null }];
    return [v, { t: s.t, t0: s.t, card: s.card, state: best }];
  }));
  const noCard = Object.fromEntries(VARIANTS.map(v => [v, { card: null }]));

  const name = params.get('out') || 'motions_d6.json';
  const save = body => fetch(`/__save?name=${name}`, { method: 'POST', body: JSON.stringify(body) });
  if (params.get('set')) {
    // evaluation sets: sequences of consecutive sightings (a run of a cross set, a calibration capture)
    const [k0, kn] = (params.get('shard') || '0/1').split('/').map(Number);
    const all = await (await fetch(`/data/${params.get('set')}`)).json();
    const seqs = new Map();
    for (const e of all) { const k = e.run || e.video; if (!seqs.has(k)) seqs.set(k, []); seqs.get(k).push(e); }
    const mine = [...seqs.values()].filter((_, i) => i % kn === k0);
    const entries = [];
    for (const [n, seq] of mine.entries()) {
      seq.sort((p, q) => p.t - q.t);
      let prev;
      for (const e of seq) {
        status(`motions set ${n + 1}/${mine.length}`);
        const res = models[e.card] ? await score(e, prev) : null;
        entries.push({ ...e, v: res });
        prev = res ? next(res, e, prev) : undefined;
      }
    }
    await save({ entries });
  } else {
    const index = await (await fetch('/data/index.json')).json();
    const only = params.get('files')?.split(',');
    const files = index.flatMap(ch => ch.sections).filter(s => s.rebuilt).map(s => s.file)
      .filter(f => (only ? only.includes(f) : !f.startsWith('cal_')));
    const allSightings = params.get('sightings') === 'all';
    const out = {};
    for (const file of files) {
      const lines = await (await fetch(`/data/scenario/${file}`)).json();
      const res = out[file] = [];
      const last = new Map();          // video -> {i: timeline index, prev}: the latest sighting in that recording
      for (const [n, x] of lines.entries()) {
        const src = x._src || {};
        if (!src.video || src.t == null) continue;
        const sights = allSightings && src.copies?.length ? src.copies : [{ video: src.video, t: src.t }];
        const usable = !x.video && x.scenario_type !== 4 && src.card && models[src.card];
        const row = { scenario_id: x.scenario_id, card: src.card || null, sightings: [] };
        for (const c of sights) {
          const tl = (await timeline(c.video)).get(c.t.toFixed(2));
          const l = last.get(c.video);
          // the line before in this recording: its timeline entry at most 3 back (straightbet's hold extra entries)
          const prev = l && tl && tl.i - l.i > 0 && tl.i - l.i <= 3 ? l.prev : undefined;
          if (!usable) { last.set(c.video, { i: tl?.i ?? -9, prev: x.video ? undefined : noCard }); continue; }
          status(`motions ${file} ${n + 1}/${lines.length}`);
          const r = await score({ video: c.video, t: c.t, end: tl?.end, card: src.card, bg: x.bg_picture }, prev);
          if (!r) { last.set(c.video, { i: tl?.i ?? -9, prev: undefined }); continue; }
          row.sightings.push({ video: c.video, t: c.t, v: r });
          last.set(c.video, { i: tl?.i ?? -9, prev: next(r, { t: c.t, card: src.card }, prev) });
        }
        if (usable) res.push(row.sightings.length ? row : { ...row, skipped: 'no motions' });
      }
      console.log('motions', file, res.length);
      await save(out);                 // after every section: a page that fails later keeps what it had done
    }
  }
  await fetch(`/__save?name=${name.replace(/\.json$/, '')}.timing.json`, {
    method: 'POST',
    body: JSON.stringify({ runMs: Math.round(performance.now() - runT0), renders, frameMs: Math.round(rec.ms || 0), frames: rec.n || 0, store: frameStats }),
  });
  status(`motions done: ${renders} renders`);
  return {};
}

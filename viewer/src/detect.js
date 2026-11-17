// Render-and-match detection against the recordings (open the viewer with ?detect).
//
// For every rebuilt line the recording frame 1 s after the line appeared is
// compared with renders of the candidate cards on the line's background:
//   card   - nobody, or any model of the cast's families (outfit variants included,
//            e.g. emilia01 / emilia_hood01 / emilia02), in its default pose
//   motion - for the chosen model: each act motion started at the line, the idle
//            loop, or the previous line's motion carrying on (&cards=keep: motion only)
// Scores are colour correlations over the card area (side strips and UI excluded).
// Before that, each character family's card placement (size, top, centre) is
// fitted on lines it speaks: the game places characters individually.
// Results go to archive/detect/{placement,cards}.json (POST /__save, vite dev server).
import * as PIXI from 'pixi.js';
import { Stage, W, H, family, KR_FRAME } from './stage.js';
import { loadMotion, nextState } from './live2d_motion.js';
import { storedFrame, frameStats } from './frames.js';
import { speedOf, STEP, ACT_SPAN, chain, poseAt, moments } from './motion_traj.js';
import { motionTraj } from './motion_run.js';

export const PANEL = { x: 552, w: 814, h: 1080 };
export const SW = 204, SH = 272;                       // compare size: the panel at 1/4
export const CARD_REGION = [0.14, 0.24, 0.86, 0.9];    // fractions of the panel: below the bubble, above the buttons
export const FACE_REGION = [0.25, 0.2, 0.75, 0.62];
export const AT = 1.0;                                 // seconds after the line appeared
export const GENERIC = /^(citizen|villager|soldier|knight|nobility|poorman)/;
// the open set (every family) is tried when the best candidate scores under WEAK; its top
// OPEN_TOP families, if within OPEN_SLACK of the best, get all their outfits
export const WEAK = 0.6, OPEN_TOP = 3, OPEN_SLACK = 0.05;
export const POSE_TOP = 2;                             // characters re-scored in their act motions on a weak line
export const POSE_SLACK = 0.05;                        // ... with their outfits scoring this close in the default pose

export const motionUrl = (id, name) => `/live2d/${id}/motions/AC_${name.slice(3)}.motion3.json`;

// region of an RGBA buffer as a mean-free (per channel) unit vector. Plain colour
// works once the renders carry the game's card shading (see render()).
export function vec(px, [x0, y0, x1, y1]) {
  const xa = Math.round(x0 * SW), xb = Math.round(x1 * SW), ya = Math.round(y0 * SH), yb = Math.round(y1 * SH);
  const n = (xb - xa) * (yb - ya);
  const v = new Float32Array(n * 3);
  const mean = [0, 0, 0];
  let k = 0;
  for (let y = ya; y < yb; y++) {
    for (let x = xa; x < xb; x++) {
      const i = (y * SW + x) * 4;
      for (let c = 0; c < 3; c++) { v[k * 3 + c] = px[i + c]; mean[c] += px[i + c]; }
      k++;
    }
  }
  let norm = 0;
  for (let i = 0; i < v.length; i++) { v[i] -= mean[i % 3] / n; norm += v[i] * v[i]; }
  norm = Math.sqrt(norm) || 1;
  for (let i = 0; i < v.length; i++) v[i] /= norm;
  return v;
}

export const dot = (a, b) => { let s = 0; for (let i = 0; i < a.length; i++) s += a[i] * b[i]; return s; };

export class Recording {
  constructor() {
    this.video = document.createElement('video');
    this.video.muted = true;
    this.canvas = document.createElement('canvas');
    this.canvas.width = SW; this.canvas.height = SH;
    this.ctx = this.canvas.getContext('2d', { willReadFrequently: true });
    // ?smooth=high: scale the recording down as the full-size renders are (motion_run.js &ss=1), not with the default
    // low-quality filter, which aliases the 4x reduction
    if (new URLSearchParams(location.search).get('smooth') === 'high') this.ctx.imageSmoothingQuality = 'high';
  }

  // z: the recording shows its scene z times larger about the panel centre than the viewer does (framing.js);
  // the frame is sampled from the correspondingly larger window, so the viewer's coordinates apply to it
  async frame(name, t, z = 1) {
    const t0 = performance.now();
    const stored = await storedFrame(name, t);      // the frame store (F4), else a seek
    let px;
    if (stored) {
      px = this.grab(z, stored.img, stored.dx, stored.dy);
      stored.img.close();
    } else {
      await this.seek(name, t);
      px = this.grab(z);
    }
    this.ms = (this.ms || 0) + performance.now() - t0;   // time spent getting recording frames (F4)
    this.n = (this.n || 0) + 1;
    return px;
  }

  // the stored frame itself, to crop again with a shift / zoom (D6 alignment); the caller closes it. Null when not stored.
  async stored(name, t) {
    const s = await storedFrame(name, t);
    if (s) this.n = (this.n || 0) + 1;
    return s;
  }

  // the panel crop of a stored frame, shifted by (sx, sy) panel pixels and zoomed by z about the panel centre
  crop(s, z = 1, sx = 0, sy = 0) { return this.grab(z, s.img, s.dx + sx, s.dy + sy); }

  async seek(name, t) {
    const v = this.video;
    if (this.name !== name) {
      this.name = name;
      v.src = `/recordings/${name}.mp4`;
      await new Promise(r => { v.onloadeddata = r; });
    }
    // 'seeked' can fire before the new frame is presented: headless runs then drew the
    // previous line's frame now and then (1021 at 341.3 s scored Felt from the line before,
    // where the recording shows Subaru; ~20 lines of 6400). Wait for the frame itself.
    const presented = v.requestVideoFrameCallback
      ? new Promise(r => { v.requestVideoFrameCallback(r); setTimeout(r, 300); }) : null;
    v.currentTime = t;
    await new Promise(r => { v.onseeked = r; });
    await presented;
  }

  grab(z = 1, src = this.video, dx = 0, dy = 0) {
    this.ctx.clearRect(0, 0, SW, SH);
    this.ctx.drawImage(src, PANEL.x + PANEL.w * (0.5 - 0.5 * z) - dx, PANEL.h * (0.5 - 0.5 * z) - dy, PANEL.w * z, PANEL.h * z, 0, 0, SW, SH);
    return this.ctx.getImageData(0, 0, SW, SH).data;
  }
}

// what a file's results look like: one motion picked for most lines, or many lines whose
// motions all rendered alike, means the renders broke (not that the game did that)
export function sanity(res) {
  const motions = {};
  let n = 0, suspect = 0;
  for (const r of res) {
    if (!r.motion) continue;
    n++;
    if (r.motion_suspect) suspect++;
    const k = r.idle ? 'idle' : r.motion.replace(/^ac_.*?_(act|face)_/, '');
    motions[k] = (motions[k] || 0) + 1;
  }
  const [top, count] = Object.entries(motions).sort((a, b) => b[1] - a[1])[0] || ['-', 0];
  return { lines: n, suspect, top, topShare: n ? +(count / n).toFixed(2) : 0, ok: !suspect && (!n || count / n < 0.4) };
}

export async function run(app, status) {
  const runT0 = performance.now();
  const models = await (await fetch('/live2d/index.json')).json();
  const speakers = await (await fetch('/data/speakers.json')).json().catch(() => ({}));   // learned: build_data.py
  const families = {};
  for (const id of Object.keys(models)) (families[family(id)] ||= []).push(id);
  // the default pose; a model without one (subaru_butler01) is compared at the start of its
  // first act motion, which begins from the standing pose (its rest pose looks like nothing
  // in the game, and it lost every line to subaru_tshirt01 in 1020 and 1017)
  const idle = id => (models[id]?.includes(`ac_${id}__default`) ? `ac_${id}__default`
    : (models[id] || []).find(m => m.includes('_act_') && !m.endsWith('_w')) || null);

  // an offscreen copy of the scene layers, rendered at compare size
  const stage = new Stage(app);
  stage.setFraming(KR_FRAME);                     // fitted on, and matched against, the recordings: their framing
  await new Promise(r => setTimeout(r, 500));      // let it load any saved placement before we fit over it
  stage.root.scale.set(SW / W, SH / H);
  const rt = PIXI.RenderTexture.create({ width: SW, height: SH });
  // strict: a motion that fails to load gives null instead of the unposed model (scored as
  // the default pose, it would tie with every other failed load and win by list order)
  async function render(id, motion = null, mt = 0, strict = false) {
    await stage.setCharacter(id);
    const a = stage.animator;
    if (a) {
      a.timeScale = 0;                 // dt = 0: the pose is the motion sampled at actT
      a.instant = true; a.fade = null; a.seq++;      // no transitions; a pending play / idle does not land
      a.talk = null;
      a.blink.phase = -1; a.blink.wait = 1e9;
      // a motion started on the line plays once, then the state the controller names (usually its _w loop; Animator.play)
      a.act = motion ? await loadMotion(motionUrl(id, motion)) : null;
      const next = motion ? await nextState(id, motion) : null;
      a.actNext = next ? await loadMotion(`/live2d/${id}/motions/AC_${id}_${next[0]}.motion3.json`) : null;
      if (strict && motion && !a.act) { console.warn('motion failed to load', motion); return null; }
      a.actT = mt;
      // the model only re-evaluates its pose on render when the ticker has given it time
      stage.current.model.update(1);
    }
    // the stage's card filter applies the game's lighting (CLUT) for the background
    app.renderer.render(stage.root, { renderTexture: rt });
    return app.renderer.extract.pixels(rt);
  }
  stage.cardFilter.uniforms.screenH = SH;


  const rec = new Recording();
  window.__detect = { render, rec, stage, vec, CARD_REGION, SW, SH };     // for checking renders from the console
  if (new URLSearchParams(location.search).get('motions') === 'cache') return motionCache({ app, stage, rt, rec, models, status, runT0 });
  if (new URLSearchParams(location.search).get('motions') === 'traj') return motionTraj({ app, stage, rt, rec, models, status, runT0 });
  if (new URLSearchParams(location.search).has('fidelity')) return (await import('./fidelity.js')).fidelity({ app, stage, rec, status });
  if (new URLSearchParams(location.search).has('bgcheck')) return (await import('./bg_check.js')).bgCheck({ app, stage, rt, rec, status, SW, SH });
  const index = await (await fetch('/data/index.json')).json();
  // (calibration sections, cal_*, are real-client captures with their own known data: not detected unless named in files=)
  const files = index.flatMap(ch => ch.sections).filter(s => s.rebuilt && (!s.file.startsWith('cal_') || new URLSearchParams(location.search).get('files')?.split(',').includes(s.file))).map(s => s.file);
  const data = {};
  for (const f of files) data[f] = await (await fetch(`/data/scenario/${f}`)).json();
  const usable = x => x._src?.video && x._src.t != null && !x.video && x.scenario_type !== 4;
  const params = new URLSearchParams(location.search);

  // 0. placement per family, from up to 6 lines each family's model speaks
  // (&placement=keep: none; &placement=pack,ricardo: refit those, from up to 12 lines, keeping the rest)
  const refit = params.get('placement') && params.get('placement') !== 'keep' ? params.get('placement').split(',') : null;
  if (params.get('placement') !== 'keep') {
    const byFam = {};
    for (const lines of Object.values(data)) {
      for (const x of lines) {
        const id = speakers[x.msg_character];
        if (id && models[id] && usable(x)) (byFam[family(id)] ||= []).push([id, x]);
      }
    }
    const placement = refit ? await (await fetch('/live2d/placement.json')).json() : {};
    for (const [fam, all] of Object.entries(byFam)) {
      if (refit && !refit.includes(fam)) continue;
      const n = Math.min(refit ? 12 : 6, all.length);
      const picks = Array.from({ length: n }, (_, i) => all[Math.floor(i * all.length / n)]);
      const samples = [];
      // each sample uses the family's outfit it shows (the speaker map names the base model:
      // ferris01, a knight's uniform, where 1015 shows ferris_dress01), judged at a mid placement
      for (const [, x] of picks) {
        const target = vec(await rec.frame(x._src.video, x._src.t + AT), CARD_REGION);
        if (x.bg_picture) await stage.setBackground(x.bg_picture);
        stage.placement[fam] = { centerX: W / 2, top: 400, height: 2600 };
        let best = null;
        for (const oid of families[fam]) {
          await stage.setCharacter(oid); stage.place();
          const px = await render(oid, idle(oid), 0);
          const s = px ? dot(target, vec(px, CARD_REGION)) : -1;
          if (!best || s > best.s) best = { id: oid, s };
        }
        samples.push({ id: best.id, x, target });
      }
      // robust: mean of the best 2/3 of the samples (the speaker is not always on screen)
      const score = async c => {
        stage.placement[fam] = c;
        const sc = [];
        for (const { id, x, target } of samples) {
          if (x.bg_picture) await stage.setBackground(x.bg_picture);
          await stage.setCharacter(id);
          stage.place();
          sc.push(dot(target, vec(await render(id, `ac_${id}__default`, 0), CARD_REGION)));
        }
        sc.sort((a, b) => b - a);
        const k = Math.max(1, Math.ceil(sc.length * 2 / 3));
        return sc.slice(0, k).reduce((a, b) => a + b, 0) / k;
      };
      let best = { s: -2 };
      for (let height = 1400; height <= 4600; height += 200) {      // (anastasia fitted at 3950 when this stopped at 3800)
        for (let top = -100; top <= 700; top += 50) {
          status(`placement ${fam} ${height} ${top}`);
          const c = { centerX: W / 2, top, height };
          const sc = await score(c);
          if (sc > best.s) best = { s: sc, c };
        }
      }
      for (let step = 0; step < 2; step++) {               // refine, including the horizontal centre
        const b = best.c, d = step ? 0.5 : 1;
        for (const dh of [-100, 0, 100]) for (const dt of [-25, 0, 25]) for (const dx of [-30, 0, 30]) {
          const c = { centerX: b.centerX + dx * d, top: b.top + dt * d, height: b.height + dh * d };
          const sc = await score(c);
          if (sc > best.s) best = { s: sc, c };
        }
      }
      placement[fam] = { ...best.c, score: +best.s.toFixed(3), samples: samples.length };
      stage.placement[fam] = best.c;
      console.log('placement', fam, placement[fam]);
    }
    await fetch('/__save?name=placement.json', { method: 'POST', body: JSON.stringify(placement, null, 1) });
  }

  // &cards=keep: who is on screen comes from the data (_src.card); only the motion is detected
  const keepCards = params.get('cards') === 'keep';
  const only = params.get('files');
  // &redo=1: re-detect only the lines in /data/redo.json ({file: [scenario_id]}) and keep the
  // rest from the previous run (/data/cards_prev.json, matched by recording time: a rebuild
  // renumbers lines). Each line depends only on its candidates and the previous line's motion,
  // which the kept results restore.
  const redo = params.get('redo') ? await (await fetch('/data/redo.json')).json() : null;
  const kept = redo ? await (await fetch('/data/cards_prev.json')).json() : null;
  const out = {};
  for (const file of files.filter(f => (!only || only.split(',').includes(f)) && (!redo || kept[f]))) {
    const lines = data[file];
    const res = out[file] = [];
    // candidate families: every cast list and mapped speaker in the section (casts are often incomplete)
    const sectionFams = new Set(lines.flatMap(x => [...x.character.split('\n'), speakers[x.msg_character]])
      .map(s => s?.trim()).filter(id => id && models[id]).map(family));
    let prev = null;                    // { id, motion, start } of the previous line
    const before = redo && new Map(kept[file].filter(r => r.t != null).map(r => [r.t.toFixed(2), r]));
    for (const [n, x] of lines.entries()) {
      const src = x._src || {};
      const old = redo && usable(x) && !redo[file]?.includes(x.scenario_id) && before.get(src.t.toFixed(2));
      if (old) {
        res.push({ ...old, scenario_id: x.scenario_id });
        prev = old.card && old.motion ? { id: old.card, motion: old.motion, start: old.carry && prev ? prev.start : src.t } : null;
        continue;
      }
      if (!usable(x) || (keepCards && !src.card)) { res.push({ scenario_id: x.scenario_id, skipped: true }); continue; }
      status(`${file} ${n + 1}/${lines.length}`);
      const frame = await rec.frame(src.video, src.t + AT);
      const target = vec(frame, CARD_REGION);
      if (x.bg_picture) await stage.setBackground(x.bg_picture);
      if (keepCards) {
        await stage.setCharacter(src.card);
        stage.place();
      }

      // 1. who is on screen (default pose)
      const cast = x.character.split('\n').map(s => s.trim()).filter(Boolean);
      const spk = speakers[x.msg_character];
      const fams = new Set([...sectionFams, ...[...cast, spk, prev?.id].filter(id => id && models[id]).map(family)]);
      // a speaker we can't name (passers-by, guards, a fruit seller's customer) may be any generic NPC
      if (x.msg_character && !spk) for (const id of Object.keys(models)) if (GENERIC.test(id)) fams.add(family(id));
      const cands = keepCards ? [] : [null, ...[...fams].flatMap(f => families[f] || [])];
      const scores = [];
      for (const id of cands) {
        if (id) { await stage.setCharacter(id); stage.place(); }
        const px = await render(id, id ? idle(id) : null, 0);
        scores.push([id, dot(target, vec(px, CARD_REGION))]);
      }
      scores.sort((a, b) => b[1] - a[1]);
      // open set: when no candidate matches well, the one on screen may be in no cast list and
      // no mapped speaker's (Ferris in 1015 lost to Subaru and a villager). Every other family
      // is rendered once (its first model, default pose); the best few get all their outfits.
      let openSet = false;
      if (!keepCards && scores[0][1] < WEAK) {
        const base = [];
        for (const f of Object.keys(families).filter(f => !fams.has(f))) {
          const id0 = families[f][0];
          await stage.setCharacter(id0); stage.place();
          const px = await render(id0, idle(id0), 0);
          if (px) base.push([f, dot(target, vec(px, CARD_REGION))]);
        }
        base.sort((a, b) => b[1] - a[1]);
        for (const [f, s0] of base.slice(0, OPEN_TOP)) {
          if (s0 <= scores[0][1] - OPEN_SLACK) break;
          for (const oid of families[f]) {
            if (oid !== families[f][0]) { await stage.setCharacter(oid); stage.place(); }
            const px = oid === families[f][0] ? null : await render(oid, idle(oid), 0);
            scores.push([oid, oid === families[f][0] ? s0 : (px ? dot(target, vec(px, CARD_REGION)) : -1)]);
          }
        }
        scores.sort((a, b) => b[1] - a[1]);
        openSet = !!scores[0][0] && !fams.has(family(scores[0][0]));
      }
      // pose: the comparison above is in the default pose, so a character mid-gesture can lose
      // to a stranger standing still (Felt with her hands on her hips, 1042, against an old man).
      // On a weak line the best POSE_TOP characters are scored again in each act motion.
      let posed = false;
      if (!keepCards && scores[0][1] < WEAK) {
        // ... and the speaker, who is often the one on screen (its best-scoring outfit)
        const pose = scores.filter(s => s[0]).slice(0, POSE_TOP).map(s => s[0]);
        const own = spk && scores.find(s => s[0] && family(s[0]) === family(spk));
        if (own && !pose.includes(own[0])) pose.push(own[0]);
        // ... with their look-alike outfits, or an outfit wins by its pose alone (felt_beast01,
        // with ears, over plain felt01 in 1042: only the former was tried with hands on hips)
        for (const cid of [...pose]) {
          const s0 = scores.find(s => s[0] === cid)[1];
          for (const [o, s] of scores) if (o && o !== cid && family(o) === family(cid) && s >= s0 - POSE_SLACK && !pose.includes(o)) pose.push(o);
        }
        for (const cid of pose) {
          await stage.reloadCharacter(cid);
          stage.place();
          let best = -1;
          for (const m of models[cid].filter(m => m.includes('_act_') && !m.endsWith('_w'))) {
            const px = await render(cid, m, AT, true);
            if (px) best = Math.max(best, dot(target, vec(px, CARD_REGION)));
          }
          const k = scores.findIndex(s => s[0] === cid);
          if (best > scores[k][1]) { scores[k][1] = best; posed = true; }
        }
        scores.sort((a, b) => b[1] - a[1]);
      }
      const [id, cardScore] = keepCards ? [src.card, src.card_score] : scores[0];
      const r = { scenario_id: x.scenario_id, t: src.t, card: id, card_score: +(cardScore ?? 0).toFixed(3),
                  runner_up: scores[1] && [scores[1][0], +scores[1][1].toFixed(3)] };
      if (openSet) r.open_set = true;
      if (posed) r.posed = true;

      // 2. which act motion: started at this line, the previous one carrying on, or none
      //    (the idle loop, as when a character comes on without one)
      if (id) {
        await stage.reloadCharacter(id);              // a fresh instance per line (see Stage.reloadCharacter)
        stage.place();
        const face = vec(frame, FACE_REGION);
        const tries = models[id].filter(m => m.includes('_act_') && !m.endsWith('_w')).map(m => [m, AT]);
        tries.push([`ac_${id}__default`, AT, 'idle']);
        if (prev?.id === id && prev.motion) tries.push([prev.motion, src.t + AT - prev.start, 'carry']);
        let best = null;
        const dataMotion = (x.motion || '').split('\n').map(s => s.trim().toLowerCase()).find(m => m.startsWith(`ac_${id}_`));
        const seen = new Set();
        for (const [m, mt, how] of tries) {
          const px = await render(id, m, mt, how !== 'idle');
          if (!px) continue;
          const s = dot(face, vec(px, FACE_REGION));
          seen.add(s.toFixed(4));
          if (!best || s > best.score) best = { motion: m, score: s, how };
          if (m === dataMotion && !how) r.data_motion_score = +s.toFixed(3);
        }
        // canary: different motions must render differently, or the scores mean nothing
        if (tries.length > 3 && seen.size <= 2) { r.motion_suspect = true; console.warn('motions render alike', file, x.scenario_id, id); }
        r.motion = best.motion;
        r.motion_score = +best.score.toFixed(3);
        r.carry = best.how === 'carry';
        r.idle = best.how === 'idle' || (r.carry && prev.motion.endsWith('__default'));
        if (dataMotion) r.data_motion = dataMotion;
        prev = { id, motion: best.motion, start: r.carry ? prev.start : src.t };
      } else prev = null;
      res.push(r);
    }
    // &out=<name>.json for partial runs (merge them afterwards)
    await fetch(`/__save?name=${params.get('out') || 'cards.json'}`, { method: 'POST', body: JSON.stringify(out, null, 1) });
    // where the time went (F4): frames from the recording vs everything else (renders, scoring)
    await fetch(`/__save?name=${(params.get('out') || 'cards.json').replace(/\.json$/, '')}.timing.json`, { method: 'POST',
      body: JSON.stringify({ runMs: Math.round(performance.now() - runT0), frameMs: Math.round(rec.ms || 0), frames: rec.n || 0, store: frameStats }) });
    console.log('detect', file, res.filter(r => !r.skipped).length, 'lines', JSON.stringify(sanity(res)));
  }
  status('detection done: archive/detect/cards.json');
  return out;
}

// D6 (2026-11-17): the motion score cache. For each sighting in /data/<set> ([{key, video, t, end, card, bg}], written by
// motion_traj.py), the card is rendered along every act's controller chain (act, blend, loop) at game times 0..ACT_SPAN
// in STEP steps, and every loop the acts end in (the idle loop included) at each phase in STEP steps; each render is
// correlated with the recording at the sighting's moments (motion_traj.js moments: game time = speed x recording time),
// on the face and the card region. Scored offline (motion_traj.py), so the moment offset, the region, the hypotheses
// and the margins are tuned in seconds without rendering again ("decode once, score many").
// Output archive/detect/<out>: uint32 header length, header JSON, then int16 scores x 10000, per entry and row
// [grid point][region face, card][moment].
async function motionCache({ app, stage, rt, rec, models, status, runT0 }) {
  const params = new URLSearchParams(location.search);
  const [k0, kn] = (params.get('shard') || '0/1').split('/').map(Number);      // run.mjs --workers: every kn-th entry
  const set = (await (await fetch(`/data/${params.get('set')}`)).json()).filter((_, i) => i % kn === k0);
  const header = { step: STEP, act_span: ACT_SPAN, regions: ['face', 'card'], entries: [] };
  const parts = [];
  let offset = 0, renders = 0;
  for (const [n, e] of set.entries()) {
    status(`motion cache ${n + 1}/${set.length}`);
    const id = e.card;
    if (!id || !models[id]) { header.entries.push({ ...e, skipped: 'no model' }); continue; }
    const ms = moments(e.t, e.end, speedOf(e.video));
    if (!ms.length) { header.entries.push({ ...e, skipped: 'no moments' }); continue; }
    const targets = [];
    for (const m of ms) {
      const f = await rec.frame(e.video, m.r);
      targets.push([vec(f, FACE_REGION), vec(f, CARD_REGION)]);
    }
    if (e.bg) await stage.setBackground(e.bg);
    await stage.reloadCharacter(id);             // a fresh instance per sighting (Stage.reloadCharacter)
    stage.place();
    const a = stage.animator;
    a.timeScale = 0; a.instant = true; a.seq++; a.talk = null; a.blink.phase = -1; a.blink.wait = 1e9;
    const acts = models[id].filter(m => m.includes('_act_') && !m.endsWith('_w')).map(m => m.replace(new RegExp(`^ac_${id}_`), ''));
    const rows = [];
    const loops = new Set(['act_normal_w']);
    for (const st of acts) {
      const segs = await chain(id, st);
      if (!segs) continue;
      const last = segs[segs.length - 1];
      if (last.end === Infinity && last.m.loop !== false) loops.add(last.state);
      rows.push({ label: st, kind: 'act', segs: segs.map(s => [s.state, +s.start.toFixed(4), s.end === Infinity ? null : +s.end.toFixed(4)]), n: Math.round(ACT_SPAN / STEP) + 1, chain: segs });
    }
    for (const st of loops) {
      const segs = await chain(id, st);
      if (!segs || segs.length !== 1) continue;
      rows.push({ label: st, kind: 'loop', dur: +segs[0].m.duration.toFixed(4), n: Math.max(1, Math.round(segs[0].m.duration / STEP)), chain: segs });
    }
    const K = ms.length;
    const seen = new Set();
    for (const r of rows) {
      const buf = new Int16Array(r.n * 2 * K);
      for (let j = 0; j < r.n; j++) {
        poseAt(a, r.chain, j * STEP);
        stage.current.model.update(1);
        app.renderer.render(stage.root, { renderTexture: rt });
        const px = app.renderer.extract.pixels(rt);
        renders++;
        const fv = vec(px, FACE_REGION), cv = vec(px, CARD_REGION);
        if (j === 5) seen.add(fv[1000].toFixed(5) + fv[5000].toFixed(5));
        for (let k = 0; k < K; k++) {
          buf[(j * 2) * K + k] = Math.round(dot(targets[k][0], fv) * 10000);
          buf[(j * 2 + 1) * K + k] = Math.round(dot(targets[k][1], cv) * 10000);
        }
      }
      r.offset = offset; offset += buf.length; parts.push(buf);
      delete r.chain;
    }
    // canary: different acts must render differently
    header.entries.push({ ...e, moments: ms, rows, suspect: rows.length > 4 && seen.size <= 2 });
  }
  header.renders = renders;
  header.run_ms = Math.round(performance.now() - runT0);
  const head = new TextEncoder().encode(JSON.stringify(header));
  const len = new Uint32Array([head.length]);
  await fetch(`/__save?name=${params.get('out') || 'motion_cache.bin'}`, { method: 'POST', body: new Blob([len, head, ...parts]) });
  status(`motion cache done: ${renders} renders`);
  return {};
}

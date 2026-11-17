// D6 (2026-11-17): the production motion run (`run.mjs detect "motions=traj&placement=keep&out=motions_d6.json"`).
// Each rebuilt line with a card (_src.card) is decided in scenario order, as motion_traj.py scores the cache, with the
// fitted offsets (offsetOf), each moment's score the mean correlation of the face and the card region:
//   act <a>  rendered at the line's moments + offset (motion_traj.js moments: game time = speed x recording time)
//   idle     the idle loop, rendered on a LOOP_STEP phase grid, at its best phase
//   carry    the previous line's decision continuing (same card, same recording: elapsed game time); after an idle
//            line, the idle score
//   loop     every act's loop at its best phase, only where the previous line is unknown (another recording, skipped)
// Every hypothesis's score is kept (`hyps`), so margins are chosen afterwards (motion_traj.py).
// Output archive/detect/<out>: {file: [{scenario_id, video, t, card, best, lead, hyps}]}.
import { vec, dot, CARD_REGION, FACE_REGION } from './detect.js';
import { speedOf, offsetOf, LOOP_STEP, chain, poseAt, moments } from './motion_traj.js';
import { frameStats } from './frames.js';

const NONE = ['carry', 'idle', 'loop'];

// the best hypothesis and its lead over the best one of another class ('none': carry, idle and loop are one class)
export function decide(hyps) {
  const cls = k => (NONE.includes(k) ? 'none' : k);
  const order = Object.entries(hyps).sort((p, q) => q[1] - p[1]);
  const [best, top] = order[0];
  const other = order.find(([k]) => cls(k) !== cls(best));
  return { best, lead: top - (other ? other[1] : -2), order };
}

export async function motionTraj({ app, stage, rt, rec, models, status, runT0 }) {
  const params = new URLSearchParams(location.search);
  const index = await (await fetch('/data/index.json')).json();
  const only = params.get('files')?.split(',');
  const files = index.flatMap(ch => ch.sections).filter(s => s.rebuilt).map(s => s.file)
    .filter(f => (only ? only.includes(f) : !f.startsWith('cal_')));
  const refs = new Map();
  const endOf = async (video, t) => {
    if (!refs.has(video)) {
      refs.set(video, fetch(`/data/reference/${video}.json`).then(r => r.json())
        .then(j => new Map(j.lines.map(l => [l.t.toFixed(2), l.end]))).catch(() => new Map()));
    }
    return (await refs.get(video)).get(t.toFixed(2));
  };
  let renders = 0;
  const render = (a, segs, g) => {
    poseAt(a, segs, g);
    stage.current.model.update(1);
    app.renderer.render(stage.root, { renderTexture: rt });
    renders++;
    const px = app.renderer.extract.pixels(rt);
    return [vec(px, FACE_REGION), vec(px, CARD_REGION)];
  };
  // both regions (motion_traj.py: on the cross-source tuning set, the face + card mean agreed best at a given coverage)
  const sim = (t, v) => (dot(t[0], v[0]) + dot(t[1], v[1])) / 2;
  const out = {};
  const name = params.get('out') || 'motions_d6.json';
  for (const file of files) {
    const lines = await (await fetch(`/data/scenario/${file}`)).json();
    const res = out[file] = [];
    let prev = null;                   // {video, t, t0, card, state}: state 'idle', an act started at t0, or null (a loop)
    for (const [n, x] of lines.entries()) {
      const src = x._src || {};
      const id = src.card;
      if (!src.video || src.t == null || x.video || x.scenario_type === 4 || !id || !models[id]) {
        // nothing known on screen (no sighting, a clip), or no card: the next card comes on in its idle loop
        prev = src.video && !x.video ? { video: src.video, t: src.t, card: null } : null;
        continue;
      }
      status(`motions ${file} ${n + 1}/${lines.length}`);
      const speed = speedOf(src.video);
      const ms = moments(src.t, await endOf(src.video, src.t), speed);
      if (!ms.length) { prev = null; continue; }
      const g = ms.map(m => m.g + offsetOf(src.video));
      const targets = [];
      for (const m of ms) { const f = await rec.frame(src.video, m.r); targets.push([vec(f, FACE_REGION), vec(f, CARD_REGION)]); }
      if (x.bg_picture) await stage.setBackground(x.bg_picture);
      await stage.reloadCharacter(id);           // a fresh instance per line (Stage.reloadCharacter)
      stage.place();
      const a = stage.animator;
      a.timeScale = 0; a.instant = true; a.seq++; a.talk = null; a.blink.phase = -1; a.blink.wait = 1e9;
      const along = (segs, from = 0) => g.reduce((s, gg, k) => s + sim(targets[k], render(a, segs, from + gg)), 0) / g.length;
      // a loop at its best phase: renders on the phase grid, each scored against every moment
      const loopScore = segs => {
        const dur = segs[0].m.duration, n = Math.max(1, Math.round(dur / LOOP_STEP)), d = dur / n;
        const S = [];
        for (let j = 0; j < n; j++) { const v = render(a, segs, j * d); S.push(targets.map(t => sim(t, v))); }
        let best = -2;
        for (let p = 0; p < n; p++) {
          let s = 0;
          for (let k = 0; k < g.length; k++) s += S[(p + Math.round(g[k] / d)) % n][k];
          best = Math.max(best, s / g.length);
        }
        return best;
      };
      const hyps = {}, chains = {};
      for (const m of models[id].filter(m => m.includes('_act_') && !m.endsWith('_w'))) {
        const st = m.replace(new RegExp(`^ac_${id}_`), '');
        const segs = await chain(id, st);
        if (segs) { chains[st] = segs; hyps[st] = along(segs); }
      }
      const idleSegs = await chain(id, 'act_normal_w');
      if (idleSegs) hyps.idle = loopScore(idleSegs);
      const sameRec = prev && prev.video === src.video;
      if (sameRec && prev.card === id && prev.state === 'idle') hyps.carry = hyps.idle;
      else if (sameRec && prev.card === id && prev.state && chains[prev.state]) hyps.carry = along(chains[prev.state], (src.t - prev.t0) * speed);
      else if (!sameRec || (prev.card === id && !prev.state)) {
        // the previous line is unknown (another recording, or a loop of unknown phase): any act's loop at its best phase
        let best = -2;
        for (const st of new Set(Object.values(chains).map(c => c[c.length - 1].state))) {
          const segs = await chain(id, st);
          if (segs?.length === 1) best = Math.max(best, loopScore(segs));
        }
        if (best > -2) hyps.loop = best;
      }
      // (a different card on the line before: this one has just come on, so only its idle loop stands for "no new act")
      if (!Object.keys(hyps).length) {                    // no motion of this model loads: nothing to decide
        res.push({ scenario_id: x.scenario_id, video: src.video, t: src.t, card: id, skipped: 'no motions' });
        prev = null;
        continue;
      }
      const { best, lead, order } = decide(hyps);
      res.push({ scenario_id: x.scenario_id, video: src.video, t: src.t, card: id, best, lead: +lead.toFixed(4),
                 hyps: Object.fromEntries(order.map(([k, v]) => [k, +v.toFixed(4)])) });
      if (best === 'idle') prev = { video: src.video, t: src.t, t0: src.t, card: id, state: 'idle' };
      else if (best === 'carry') prev = { ...prev, t: src.t };
      else if (best === 'loop') prev = { video: src.video, t: src.t, card: id, state: null };
      else prev = { video: src.video, t: src.t, t0: src.t, card: id, state: best };
    }
    console.log('motions', file, res.length);
    // saved after every section: a page that fails later keeps what it had done
    await fetch(`/__save?name=${name}`, { method: 'POST', body: JSON.stringify(out) });
  }
  await fetch(`/__save?name=${name}`, { method: 'POST', body: JSON.stringify(out) });
  await fetch(`/__save?name=${name.replace(/\.json$/, '')}.timing.json`, {
    method: 'POST',
    body: JSON.stringify({ runMs: Math.round(performance.now() - runT0), renders, frameMs: Math.round(rec.ms || 0), frames: rec.n || 0, store: frameStats }),
  });
  status(`motions done: ${renders} renders`);
  return out;
}

// Render dump for matcher experiments (run.mjs detect "matchdump=<job>.json"; docs/notes/match-algorithms.md).
// /data/<job>.json: [{name, id, bgs: [bg, ...], poses: [[state | null, g, {eye, mouth}?, face?], ...], option?: motion}] (state null: the default
// pose; id null: the background alone). Each item is rendered as the detectors do at full size (1080 x 1440, client
// framing), scaled down smoothly to half the panel and cropped; cards alone on transparent, lit for the background, so
// a matcher has the character's own mask. Output archive/detect/md_<name>_<bg>_<part>.bin: uint8 RGBA [pose][CH][CW] (@ is saved as _).
import * as PIXI from 'pixi.js';
import { W, H, CLIENT_FRAME } from './stage.js';
import { chain, poseAt } from './motion_traj.js';
import { loadMotion } from './live2d_motion.js';

const PW = 407, PH = 540, CX = 40, CY = 80, CW = 328, CH = 416;

export async function matchDump({ app, stage, models, status }) {
  const params = new URLSearchParams(location.search);
  const [k0, kn] = (params.get('shard') || '0/1').split('/').map(Number);
  const jobs = (await (await fetch(`/data/${params.get('matchdump')}`)).json()).filter((_, i) => i % kn === k0);
  stage.setFraming(CLIENT_FRAME);
  stage.root.scale.set(1, 1);
  stage.cardFilter.uniforms.screenH = H;
  const rt = PIXI.RenderTexture.create({ width: W, height: H });
  const cv = document.createElement('canvas');
  cv.width = PW; cv.height = PH;
  const cx = cv.getContext('2d', { willReadFrequently: true });
  cx.imageSmoothingEnabled = true; cx.imageSmoothingQuality = 'high';
  const shot = () => {
    app.renderer.render(stage.root, { renderTexture: rt });
    cx.clearRect(0, 0, PW, PH);
    cx.drawImage(app.renderer.extract.canvas(rt), 0, 0, W, H, 0, 0, PW, PH);
    return cx.getImageData(CX, CY, CW, CH).data;
  };
  let renders = 0;
  for (const [n, job] of jobs.entries()) {
    status(`dump ${n + 1}/${jobs.length} ${job.name}`);
    const FR = CW * CH * 4;      // posted in parts of 60 poses: one large body breaks playwright's pipe
    if (job.id && !models[job.id]) { console.warn('no model', job.id); continue; }
    if (job.id) { await stage.reloadCharacter(job.id); stage.place(); } else await stage.setCharacter(null);
    const a = stage.animator;
    if (job.id && a) { a.timeScale = 0; a.instant = true; a.fade = null; a.seq++; a.talk = null; a.blink.phase = -1; a.blink.wait = 1e9; if (job.option) await a.playOption(job.option, 0); }
    for (const bg of job.bgs) {
      await stage.setBackground(bg);
      stage.bgLayer.visible = !job.id; stage.effectLayer.visible = false;
      shot();                                          // a new background's first render can come out unsettled
      if (!job.id) await new Promise(r => setTimeout(r, 400));
      let out = null, o = 0, part = 0;
      const flush = async () => { await fetch(`/__save?name=md_${job.name}@${bg}@${part++}.bin`, { method: 'POST', body: new Blob([out.subarray(0, o)]) }); o = 0; };
      out = new Uint8Array(60 * FR);
      for (const [state, g, over, face] of job.poses) {
        if (job.id) {
          const def = models[job.id].includes(`ac_${job.id}__default`) ? await loadMotion(`/live2d/${job.id}/motions/AC_${job.id}__default.motion3.json`) : null;
          const segs = state ? await chain(job.id, state) : def ? [{ state: '_default', m: def, start: 0, end: Infinity }] : await chain(job.id, (models[job.id].find(m => m.includes('_act_') && !m.endsWith('_w')) || '').replace(`ac_${job.id}_`, ''));
          if (segs) { poseAt(a, segs, g); a.face = null; }
          if (face) { const m = await a.motion(`AC_${job.id}_${face}`); a.face = m ? { m, next: null, t: Math.min(g, m.duration * 0.9), el: g, fade: 0.25 } : null; }
          a.override = over && Object.keys(over).length ? over : null;
          stage.current.model.update(1);
        }
        out.set(shot(), o); o += FR; renders++;
        if (o === out.length) await flush();
      }
      if (o) await flush();
    }
    if (a) { a.override = null; a.face = null; }
    stage.bgLayer.visible = true;
    if (job.id) { const m = stage.models.get(job.id); stage.models.delete(job.id); await stage.setCharacter(null); (await m)?.destroy({ children: true }); }
  }
  status(`dump done: ${renders} renders`);
  return {};
}

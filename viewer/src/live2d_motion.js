// Layered Live2D animation matching the game's Unity setup:
//   act layer   - the scenario's motion (AC_<id>_act_*) played once, then its _w loop
//                 (the game appends "_w"; the recordings show the _w pose a second in)
//   talk layer  - face_talk_* while the character speaks (LipMotion)
//   lip sync    - voice RMS, multiplied onto ParamMouthOpenY (CubismMouthController, Multiply)
//   eye blink   - CubismAutoEyeBlinkInput (mean 2.5s, deviation 2.0s, timescale 10), Multiply
// pixi-live2d-display is used only to render; its own motion/breath are bypassed.

const motionCache = new Map();

// null: no such motion (a 404, or the dev server's index.html for a missing file);
// undefined: the request failed (a busy server during a long detection run)
async function fetchMotion(url) {
  for (let i = 0; i < 3; i++) {
    try {
      const r = await fetch(url);
      if (r.status === 404) return null;
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const text = await r.text();
      try { return new Motion(JSON.parse(text)); } catch { return null; }
    } catch {
      await new Promise(res => setTimeout(res, 250 * (i + 1)));
    }
  }
  return undefined;
}

// Cached per URL, except a failed request: caching that would make the motion look absent
// for the rest of the session (it made detection score most motions as the unposed model).
export async function loadMotion(url) {
  if (!motionCache.has(url)) {
    motionCache.set(url, fetchMotion(url).then(m => {
      if (m === undefined) { motionCache.delete(url); console.warn('motion request failed', url); }
      return m ?? null;
    }));
  }
  return motionCache.get(url);
}

// motion3.json evaluation. Segments: 0 linear, 1 bezier, 2 stepped, 3 inverse stepped.
class Motion {
  constructor(j) {
    this.duration = j.Meta.Duration;
    this.loop = j.Meta.Loop;
    this.curves = j.Curves.map(c => ({ target: c.Target, id: c.Id, segs: parse(c.Segments) }));
  }

  // returns [{target, id, value}] at time t (seconds)
  sample(t) {
    if (this.loop && this.duration > 0) t %= this.duration;
    else t = Math.min(t, this.duration);
    return this.curves.map(c => ({ target: c.target, id: c.id, value: evalSegs(c.segs, t) }));
  }
}

function parse(s) {
  const segs = [];
  let t = s[0], v = s[1], i = 2;
  while (i < s.length) {
    const type = s[i];
    if (type === 1) {
      segs.push({ type, p0: [t, v], p1: [s[i + 1], s[i + 2]], p2: [s[i + 3], s[i + 4]], p3: [s[i + 5], s[i + 6]] });
      t = s[i + 5]; v = s[i + 6]; i += 7;
    } else {
      segs.push({ type, p0: [t, v], p3: [s[i + 1], s[i + 2]] });
      t = s[i + 1]; v = s[i + 2]; i += 3;
    }
  }
  if (!segs.length) segs.push({ type: 2, p0: [t, v], p3: [t, v] });
  return segs;
}

function evalSegs(segs, t) {
  let seg = segs[segs.length - 1];
  for (const s of segs) if (t <= s.p3[0]) { seg = s; break; }
  const [t0, v0] = seg.p0, [t1, v1] = seg.p3;
  if (t <= t0) return v0;
  if (t >= t1) return v1;
  const r = (t - t0) / (t1 - t0);
  if (seg.type === 0) return v0 + (v1 - v0) * r;
  if (seg.type === 2) return v0;
  if (seg.type === 3) return v1;
  // bezier; AreBeziersRestricted motions use the time ratio as the curve parameter
  const a = seg.p0[1], b = seg.p1[1], c = seg.p2[1], d = seg.p3[1];
  const u = 1 - r;
  return u * u * u * a + 3 * u * u * r * b + 3 * u * r * r * c + r * r * r * d;
}

// SGNFW.CRI.Sound.Voice.LipSync.Calc, with its serialized defaults
export class LipSync {
  constructor() {
    Object.assign(this, {
      rmsOffset: 0, rmsAmp: 3.0, bias: 1.0, open0: 0.5, close1: 0.02, close2: 0.07, close3: 1.0,
      close3Center: 25.0, close3Range: 5.0, sinSpeed: 90.0, f: [1.2, 0.6, 0.2, 0.2, 0.1],
    });
    this.reset();
  }

  reset() { this.rms = this.rms1 = this.rms2 = this.out = this.out1 = this.out2 = this.open = this.value = this.sin = 0; }

  // rms: current voice RMS (0..1), dt: seconds
  update(rms, dt) {
    const k = dt > 0.1 ? 0.1 / dt : 1;
    const r = Math.min(1, Math.max(0, (rms - this.rmsOffset) * this.rmsAmp));
    const [f0, f1, f2, f3, f4] = this.f;
    const out = r * f0 + k * this.rms1 * f1 + k * this.rms2 * f2 - k * this.out1 * f3 - k * this.out2 * f4;
    this.rms2 = this.rms1; this.rms1 = r;
    this.out2 = this.out1; this.out1 = this.out; this.out = out;
    const target = Math.min(1, Math.max(0, out * this.bias));
    let speed;
    if (target >= this.value) {
      this.open = this.open0;
      speed = 100;
    } else {
      this.open = Math.max(0, this.open - dt * this.close3);
      speed = 1 / (this.close1 + this.close2 * this.open);
    }
    this.value += (target - this.value) * Math.min(1, dt * speed);   // Mathf.Lerp(value, target, dt*speed)
    // close3 wobbles around its centre on a sine (degrees/s)
    this.sin = (this.sin + dt * this.sinSpeed) % 360;
    this.close3 = this.close3Center + Math.sin(this.sin * Math.PI / 180) * this.close3Range;
    return this.value;
  }
}

// CubismAutoEyeBlinkInput: wait mean±deviation, then close/open over pi/timescale seconds
export class EyeBlink {
  constructor(mean = 2.5, deviation = 2.0, timescale = 10) {
    Object.assign(this, { mean, deviation, timescale });
    this.wait = this.next();
    this.phase = -1;
  }

  next() { return Math.max(0.2, this.mean + (Math.random() * 2 - 1) * this.deviation); }

  update(dt) {
    if (this.phase < 0) {
      this.wait -= dt;
      if (this.wait <= 0) this.phase = 0;
      return 1;
    }
    this.phase += dt * this.timescale;
    if (this.phase >= Math.PI) { this.phase = -1; this.wait = this.next(); return 1; }
    return Math.abs(Math.cos(this.phase));
  }
}

// Drives one Live2DModel with the layers above.
export class Animator {
  constructor(model, id) {
    this.model = model;
    this.id = id;
    this.core = model.internalModel.coreModel;
    this.act = null; this.actT = 0;
    this.talk = null; this.talkT = 0; this.talkUntil = 0;
    this.lip = new LipSync();
    this.blink = new EyeBlink();
    this.voiceLevel = null;          // () => rms, while a voice plays
    this.lipValue = 1;
    const im = model.internalModel;
    im.breath = null;                 // the game's models have no CubismBreath
    im.eyeBlink = null;
    // raw Cubism Core arrays: ids / values / defaultValues
    this.P = this.core._model.parameters;
    this.parts = this.core._model.parts;
    this.pIndex = new Map(Array.from(this.P.ids, (id, i) => [id, i]));
    this.partIndex = new Map(Array.from(this.parts.ids, (id, i) => [id, i]));
    im.on('afterMotionUpdate', () => this.applyLayers());
    im.on('beforeModelUpdate', () => this.applyEffects());
    this.last = performance.now();
  }

  async play(name) {
    const [m, w] = await Promise.all([this.motion(name), name.endsWith('_w') ? null : this.motion(name + '_w')]);
    if (m) { this.act = m; this.actNext = w; this.actT = 0; }
  }

  motion(name) { return loadMotion(`/live2d/${this.id}/motions/${name}.motion3.json`); }

  // talk for `seconds` of game time (text), or while a voice plays (seconds = null)
  async startTalk(seconds, voiceLevel = null) {
    const m = await loadMotion(`/live2d/${this.id}/motions/AC_${this.id}_face_talk_normal.motion3.json`)
      || await loadMotion(`/live2d/${this.id}/motions/AC_${this.id}_face_talk_large.motion3.json`);
    this.talk = m; this.talkT = 0;
    this.talkUntil = seconds == null ? Infinity : seconds;
    this.voiceLevel = voiceLevel;
    this.lip.reset();
  }

  stopTalk() { this.talk = null; this.voiceLevel = null; this.lipValue = 1; }

  applyLayers() {
    const now = performance.now();
    const dt = Math.min(0.1, (now - this.last) / 1000) * (this.timeScale ?? 1);   // 0 freezes (detection renders)
    this.last = now;
    this.dt = dt;
    this.P.values.set(this.P.defaultValues);          // un-animated parameters fall back to defaults
    const apply = vals => {
      for (const c of vals) {
        if (c.target === 'Parameter') {
          const i = this.pIndex.get(c.id);
          if (i != null) this.P.values[i] = c.value;
        } else if (c.target === 'PartOpacity') {
          const i = this.partIndex.get(c.id);
          if (i != null) this.parts.opacities[i] = c.value;
        }
      }
    };
    if (this.act) {
      this.actT += dt;
      if (this.actNext && this.actT >= this.act.duration) {      // gesture done: on to its loop
        this.actT -= this.act.duration;
        this.act = this.actNext;
        this.actNext = null;
      }
      apply(this.act.sample(this.actT));
    }
    if (this.talk) {
      this.talkT += dt;
      if (this.talkT > this.talkUntil) this.stopTalk();
      else apply(this.talk.sample(this.talkT).filter(c => /Mouth/i.test(c.id)));
    }
  }

  applyEffects() {
    const dt = this.dt || 0;
    const V = this.P.values;
    if (this.voiceLevel) this.lipValue = this.lip.update(this.voiceLevel(), dt);
    const mi = this.pIndex.get('ParamMouthOpenY');
    if (mi != null && this.talk && this.voiceLevel) V[mi] *= this.lipValue;
    const b = this.blink.update(dt);
    for (const id of ['ParamEyeLOpen', 'ParamEyeROpen']) {
      const i = this.pIndex.get(id);
      if (i != null) V[i] *= b;
    }
  }
}

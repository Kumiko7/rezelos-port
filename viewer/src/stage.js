// Scene layers below the UI: background, Live2D character card, anime movie.
// Plus audio: looping BGM (loop points from the .awb) and voice with lip sync.
import * as PIXI from 'pixi.js';
import { Live2DModel } from 'pixi-live2d-display/cubism4';
import { Animator } from './live2d_motion.js';
import { BackgroundFx } from './bgfx.js';

Live2DModel.registerTicker(PIXI.Ticker);

// The canvas scaler matches width (1080); the recordings show a 3:4 screen, so
// the panel is 1080x1440 (814x1080 in the recordings, scale 1080/814).
export const W = 1080, H = 1440;
const EFFECT_UNITS = 5.4;       // screen effects: world units to the screen's height (fitted: black fog vs the recordings)
export const REC = W / 814;
export const BG_SCALE = 920 / 814;

// character family of a model id: outfits share one (emilia_hood01 -> emilia); generic
// NPCs are their own (citizen_girl01 -> citizen_girl)
const NPC = /^(citizen|villager|yubisaki)_/;
export const family = id => (NPC.test(id) ? id.replace(/\d+$/, '') : id.match(/^[a-z]+/)[0]);

// Card placement on the 1080x1440 panel, calibrated against the recordings
// (Shion, prologue 4:24: eyes at 38% of the height). Model is drawn `height`
// px tall with its top edge at `top`.
const CARD = { centerX: W / 2, top: 155, height: 3276 };

// Scene lighting, as the game's Live2D shader (Stella/Live2D Cubism/Rigel-Unlit) does it
// with the background's ADVLightingScriptableObject (clut/index.json); the background
// gets it too, blended (see bgFilter):
//   colour  = LUT(texture colour)                     1024x32 strip, 32 blue slices
//   light   = mix(fadeColor, color, clamp(y * fade + offset) * colorScale) * scale
//   output  = sRGB(linear(colour) * light)            y: 0 at the bottom of the screen
// The game evaluates the light per vertex; here per pixel of the card layer.
// _ViewportScaleY / _ViewportOffsetY are set at runtime (ColorShiftSetter); fitted on 24
// confident card lines: score is flat near (1.1-1.2, -0.2..-0.25), (1, 0) is clearly worse
export const VIEWPORT = [1.15, -0.22];
const CARD_FRAG = `
varying vec2 vTextureCoord;
uniform sampler2D uSampler;
uniform sampler2D lut;
uniform highp vec4 inputSize;     // highp: shared with the vertex shader, or the program fails to link
uniform highp vec4 outputFrame;
uniform float screenH;
uniform vec3 color;
uniform vec3 fadeColor;
uniform float fade;
uniform float offset;
uniform float colorScale;
uniform float scale;
uniform vec2 viewport;             // _ViewportScaleY, _ViewportOffsetY
uniform vec4 blend;                // lit share: 1 for cards, the lighting's blendColor for the background
vec3 toLinear(vec3 c) { return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c)); }
vec3 toSRGB(vec3 c) { return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
void main() {
  vec4 c = texture2D(uSampler, vTextureCoord);
  if (c.a <= 0.0) { gl_FragColor = c; return; }
  vec3 s = clamp(c.rgb / c.a, 0.0, 1.0);
  float b = s.b * 31.0, slice = floor(b);
  vec2 uv = vec2((s.r * 31.0 + 0.5) / 1024.0 + slice / 32.0, 1.0 - (s.g * 31.0 + 0.5) / 32.0);   // image rows run top-down
  vec3 graded = mix(texture2D(lut, uv).rgb, texture2D(lut, uv + vec2(1.0 / 32.0, 0.0)).rgb, b - slice);
  float y = (1.0 - (vTextureCoord.y * inputSize.y + outputFrame.y) / screenH) * viewport.x + viewport.y;
  vec3 light = mix(fadeColor, color, clamp(y * fade + offset, 0.0, 1.0) * colorScale) * scale;
  vec3 lit = toSRGB(toLinear(graded) * light);
  gl_FragColor = vec4(mix(s, lit * blend.rgb, blend.a) * c.a, c.a);
}`;

export class Stage {
  constructor(app) {
    this.app = app;
    this.root = new PIXI.Container();
    this.bgLayer = new PIXI.Container();
    this.cardLayer = new PIXI.Container();
    this.movieLayer = new PIXI.Container();
    this.effectLayer = new PIXI.Container();      // screen effects over the scene, under the UI
    this.effectUnits = EFFECT_UNITS;
    this.root.addChild(this.bgLayer, this.cardLayer, this.effectLayer, this.movieLayer);
    // every uniform must exist before the first render: Pixi binds the sampler set it sees then
    // (neutral until the lighting table loads: identity LUT, white light)
    const neutral = () => ({
      screenH: H, viewport: VIEWPORT, lut: this.lut('clut_nop'), blend: [1, 1, 1, 1],
      color: [1, 1, 1], fadeColor: [1, 1, 1], fade: 1, offset: 0, colorScale: 1, scale: 1,
    });
    this.cardFilter = new PIXI.Filter(undefined, CARD_FRAG, neutral());
    this.cardLayer.filters = [this.cardFilter];
    // The background gets the same light, blended in by the lighting's blendColor (alpha 0.7
    // in every table): against the recordings' side strips, mean error 17.7 plain, 18.0
    // fully lit, 14.6 blended (6 backgrounds, 031a/b, 027a, 010a, 011a, 008a)
    this.bgFilter = new PIXI.Filter(undefined, CARD_FRAG, neutral());
    this.bgLayer.filters = this.bgLit();
    this.bgName = null;
    this.models = new Map();      // character id -> Live2DModel (cached)
    this.current = null;          // { id, model }
    this.loops = {};
    fetch('/bgm/loops.json').then(r => r.json()).then(l => { this.loops = l; });
    this.timeScale = 1;
    this.card = { ...CARD };      // default placement
    // per-character placement fitted against the recordings (detect.js); outfits share their family's
    this.placement = {};
    this.lighting = {};
    const json = url => fetch(url).then(r => r.json()).catch(() => ({}));
    this.ready = Promise.all([json('/live2d/placement.json'), json('/clut/index.json'), json('/bgfx/index.json')])
      .then(([p, l, fx]) => { this.placement = p; this.lighting = l; this.fxNames = new Set(fx); this.setLighting(null); });
    // background effects run on game time (the shared ticker carries the speed mode)
    PIXI.Ticker.shared.add(() => {
      this.fx?.update(PIXI.Ticker.shared.deltaMS / 1000);
      this.effect?.update(PIXI.Ticker.shared.deltaMS / 1000);
    });
  }

  // ---- screen effects ---------------------------------------------------------
  // adv_ef_* prefabs (extract_bg_fx.py), e.g. the black fog closing in on a dying Subaru.
  // They are laid out in world units, EFFECT_UNITS to the screen's height, centred.
  // One keeps running while consecutive lines use it.
  // name: 'adv_ef_black_fog' or with an Animator state, 'adv_ef_black_fog:b'.
  async setEffect(name) {
    if ((name || null) === (this.effectName || null)) return;
    this.effectName = name;
    this.effect?.destroy();
    this.effect = null;
    if (!name) return;
    const [prefab, state] = name.split(':');
    const def = await fetch(`/bgfx/${prefab}.json`).then(r => r.json()).catch(() => null);
    if (!def || name !== this.effectName) return;
    this.effect = new BackgroundFx(def, H / this.effectUnits, [0, 0, W, H], state);
    this.effectLayer.addChild(this.effect.view);
  }

  // ---- background ----------------------------------------------------------
  async setBackground(name) {
    if (!name || name === this.bgName) return;
    this.bgName = name;
    await this.ready;
    this.setLighting(name);
    const pic = name.startsWith('adv_pic_');
    const [tex, fx] = await Promise.all([
      PIXI.Texture.fromURL(pic ? `/pic/${name}.png` : `/bg/${name}.png`).catch(() => null),
      this.fxNames.has(name) ? fetch(`/bgfx/${name}.json`).then(r => r.json()) : null,
    ]);
    if (name !== this.bgName) return;                  // superseded while loading
    this.fx?.destroy();
    this.fx = null;
    this.bgLayer.removeChildren();
    if (this.bgLayer.filters?.length <= 1) this.bgLayer.filters = this.bgLit();   // (a switch's blur stays)
    if (!tex) return;
    if (pic) {
      // anime pictures (adv_pic_*) are framed like the anime clips: a square on black, tagged
      this.bgLayer.addChild(new PIXI.Graphics().beginFill(0).drawRect(0, 0, W, H).endFill(), ...this.clipFrame(tex));
      return;
    }
    // the square texture is stretched to the screen's aspect with 13% overscan,
    // centred: fitted against the recordings (920x1220 in the 814x1080 panel,
    // backstreet and forest frames both, corr 0.92 / 0.83)
    const s = new PIXI.Sprite(tex);
    s.width = W * BG_SCALE;
    s.height = H * BG_SCALE;
    s.position.set((W - s.width) / 2, (H - s.height) / 2);
    this.bgLayer.addChild(s);
    // the prefab's particle systems / shader quads, laid over the quad (1 unit = its width)
    if (fx) {
      this.fx = new BackgroundFx(fx, s.width, [s.x, s.y, s.width, s.height]);
      this.bgLayer.addChild(this.fx.view);
    }
  }

  // the background's filters: lit like the cards, except anime pictures (framed like the clips)
  bgLit() {
    return this.bgName?.startsWith('adv_pic_') ? [] : [this.bgFilter];
  }

  // neighbouring pixels jump between LUT slices, so mipmaps would blur the lookup
  lut(name) {
    return PIXI.Texture.from(`/clut/${name}.png`, { mipmap: PIXI.MIPMAP_MODES.OFF, scaleMode: PIXI.SCALE_MODES.LINEAR, wrapMode: PIXI.WRAP_MODES.CLAMP });
  }

  // ColorShiftSetter: CLUT_<background>, else CLUT_nop
  setLighting(bg) {
    const l = this.lighting[bg?.toLowerCase()] || this.lighting.nop;
    if (!l) return;
    const u = {
      lut: this.lut(l.lut || 'clut_nop'), color: l.color.slice(0, 3), fadeColor: l.fadeColor.slice(0, 3),
      fade: l.fade, offset: l.offset, colorScale: l.colorScale, scale: l.scale,
    };
    Object.assign(this.cardFilter.uniforms, u);
    Object.assign(this.bgFilter.uniforms, u, { blend: l.blendColor || [1, 1, 1, 0.7] });
  }

  // ---- characters ----------------------------------------------------------
  async model(id) {
    if (!this.models.has(id)) {
      this.models.set(id, Live2DModel.from(`/live2d/${id}/${id}.model3.json`, { autoInteract: false, autoUpdate: true })
        .then(m => { m.animator = new Animator(m, id); return m; })
        .catch(e => { console.warn('live2d', id, e); return null; }));
    }
    return this.models.get(id);
  }

  get animator() { return this.current?.model?.animator; }

  async setCharacter(id) {
    if (!id) {
      this.cardLayer.removeChildren();
      this.current = null;
      return;
    }
    if (this.current?.id === id) return;
    await this.ready;
    const m = await this.model(id);
    this.cardLayer.removeChildren();
    this.current = m ? { id, model: m } : null;
    if (!m) return;
    this.place(m, id);
    this.cardLayer.addChild(m);
  }

  // A fresh instance of a model. After many renders an instance can silently stop updating
  // its drawn pose (seen in long detection runs: every motion rendered identically).
  async reloadCharacter(id) {
    const old = this.models.get(id);
    this.models.delete(id);
    if (this.current?.id === id) { this.cardLayer.removeChildren(); this.current = null; }
    (await old)?.destroy({ children: true });      // textures stay cached for the new instance
    await this.setCharacter(id);
  }

  // Switching characters, as in the recordings (02 11:51.7, ton01 -> emilia01): the old card
  // and the screen dissolve into the blurred background (2 frames), that holds for
  // ~0.3 s, then the new card fades in as the blur clears (~0.13 s). Game time.
  async swapCharacter(id) {
    if ((this.current?.id ?? null) === (id ?? null)) return;
    const blur = new PIXI.filters.BlurFilter(0, 4);
    this.bgLayer.filters = [...this.bgLit(), blur];
    const tween = (ms, f) => new Promise(resolve => {
      let t = 0;
      const step = () => {
        t += PIXI.Ticker.shared.deltaMS;
        f(Math.min(1, t / ms));
        if (t >= ms) { PIXI.Ticker.shared.remove(step); resolve(); }
      };
      PIXI.Ticker.shared.add(step);
    });
    const BLUR = 24;
    await tween(67, k => { blur.blur = BLUR * k; this.cardLayer.alpha = 1 - k; });
    await Promise.all([tween(300, () => {}), id ? this.model(id) : null]);
    await this.setCharacter(id);
    await tween(133, k => { blur.blur = BLUR * (1 - k); this.cardLayer.alpha = k; });
    this.bgLayer.filters = this.bgLit();
    this.cardLayer.alpha = 1;
  }

  // Dialogue choice (CardBehaviour, driven by the slider): on press the scene shrinks into a
  // white-framed card over the blurred, darkened background; on selection the card drops
  // away and the screen stays blurred and empty until the next line brings the card back.
  // Geometry from the recordings (02 10:00.2): the card shows panel rows 188-1005 at 0.661,
  // framed at x 140, y 360 (814x1080 panel px).
  async cardPress() {
    const shot = PIXI.RenderTexture.create({ width: W, height: H });
    this.app.renderer.render(this.root, { renderTexture: shot });
    const k = 0.661, top = 188 * REC, rows = 817 * REC;
    const card = new PIXI.Container();
    const frame = new PIXI.Graphics().beginFill(0xffffff, 0.9).drawRect(-6, -6, W * k + 12, rows * k + 12).endFill();
    const pic = new PIXI.Sprite(new PIXI.Texture(shot.baseTexture, new PIXI.Rectangle(0, top, W, rows)));
    pic.scale.set(k);
    card.addChild(frame, pic);
    card.pivot.set(W * k / 2, rows * k / 2);
    card.position.set(W / 2, 360 * REC + rows * k / 2);
    this.pressCard = { card, shot };
    const blur = new PIXI.filters.BlurFilter(0, 4), dim = new PIXI.filters.ColorMatrixFilter();
    this.bgLayer.filters = [...this.bgLit(), blur, dim];
    this.cardLayer.alpha = 0;
    this.effectLayer.alpha = 0;
    this.root.addChild(card);
    await this.tween(100, t => {
      blur.blur = 24 * t;
      dim.brightness(1 - 0.4 * t, false);
      card.scale.set(1 / k + (1 - 1 / k) * t);
    });
  }

  // the card falls toward the chosen side and fades (02 10:00.5-10:00.6)
  async cardDrop(side) {
    const p = this.pressCard;
    if (!p) return;
    const x0 = p.card.x, y0 = p.card.y, dir = side ? 1 : -1;
    await this.tween(200, t => {
      p.card.position.set(x0 + dir * 60 * t, y0 + 40 * t);
      p.card.rotation = dir * 0.06 * t;
      p.card.alpha = 1 - t;
    });
    p.card.destroy({ children: true });
    p.shot.destroy(true);
    this.pressCard = null;
  }

  // the next line brings the card back as the blur clears (02 10:04.0), with its own
  // character if it changes
  async cardReturn(id) {
    if (this.pressCard) await this.cardDrop(0);
    if (id !== undefined && (this.current?.id ?? null) !== (id ?? null)) await this.setCharacter(id);
    const [blur, dim] = (this.bgLayer.filters || []).slice(-2);
    await this.tween(133, t => {
      if (blur) blur.blur = 24 * (1 - t);
      dim?.brightness?.(0.6 + 0.4 * t, false);
      this.cardLayer.alpha = this.effectLayer.alpha = t;
    });
    this.bgLayer.filters = this.bgLit();
  }

  tween(ms, f) {
    return new Promise(resolve => {
      let t = 0;
      const step = () => {
        t += PIXI.Ticker.shared.deltaMS;
        f(Math.min(1, t / ms));
        if (t >= ms) { PIXI.Ticker.shared.remove(step); resolve(); }
      };
      PIXI.Ticker.shared.add(step);
    });
  }

  place(m = this.current?.model, id = this.current?.id) {
    if (!m) return;
    const c = this.placement[family(id)] || this.card;
    const k = c.height / m.internalModel.originalHeight;
    m.scale.set(k);
    m.anchor.set(0.5, 0);
    m.position.set(c.centerX, c.top);
  }

  playMotion(name) {
    if (name) this.animator?.play(name.trim());
  }

  // unvoiced speech: LipMotion.PlayForText talks for max(chars*0.1, 0.5)s of game time
  talkText(chars) {
    this.animator?.startTalk(Math.max(chars * 0.1, 0.5));
  }

  // ---- anime clips -----------------------------------------------------------
  // geometry [size, top]: the clip square's displayed size and top edge in the
  // 814x1080 recording panel (match_movies.py), scaled by REC.
  playMovie(name, geometry, onEnd) {
    this.stopMovie();
    const video = document.createElement('video');
    video.src = `/movie/${name}.webm`;
    video.playbackRate = this.timeScale;
    video.playsInline = true;
    const black = new PIXI.Graphics().beginFill(0).drawRect(0, 0, W, H).endFill();
    const frame = this.clipFrame(PIXI.Texture.from(video), geometry);
    this.movieSprite = frame[0];
    this.movieLayer.addChild(black, ...frame);
    video.onended = () => { this.stopMovie(); onEnd?.(); };
    video.play().catch(() => onEnd?.());
    this.movie = video;
    return video;
  }

  // a square clip or picture at its recording geometry, with the "ANIME" tag
  // (Card/.../img_anime: ic_anim_tag at 1.5x) in its top-left corner
  clipFrame(tex, geometry) {
    const s = new PIXI.Sprite(tex);
    const [size, top] = geometry || [814, 133];
    s.width = s.height = size * REC;
    s.position.set((W - size * REC) / 2, top * REC);
    const tag = PIXI.Sprite.from('/ui/ic_anim_tag.png');
    tag.scale.set(0.75 * REC);
    tag.position.set(s.x + 10, s.y + 10);
    return [s, tag];
  }

  // comparison: hold the playing clip on its frame at t seconds (drawn), returning a
  // function that lets it play on; timers are too coarse in a hidden page to catch it
  async holdMovie(t) {
    const v = this.movie;
    if (!v) return null;
    v.pause();
    v.currentTime = t;
    await new Promise(r => v.addEventListener('seeked', r, { once: true }));
    this.movieSprite.texture.baseTexture.resource.update();
    this.app.render();
    return () => v.play().catch(() => {});
  }

  stopMovie() {
    if (this.movie) { this.movie.pause(); this.movie.src = ''; this.movie = null; }
    this.movieLayer.removeChildren();
  }

  // ---- audio -------------------------------------------------------------------
  playBgm(name) {
    if (!name || name === this.bgmName) return;
    this.bgmName = name;
    this.bgm?.pause();
    const a = new Audio(`/bgm/${name}.ogg`);
    const loop = this.loops[name];
    a.volume = 0.5;
    a.addEventListener('timeupdate', () => {
      if (loop && a.currentTime >= loop.end - 0.05) a.currentTime = loop.start;
    });
    a.addEventListener('ended', () => { a.currentTime = loop ? loop.start : 0; a.play(); });
    a.playbackRate = this.timeScale;
    a.play().catch(() => {});
    this.bgm = a;
  }

  // ADV sound effects (se on a line, detect_sfx.py): one-shots play over each other; a
  // *_loop effect (ambience, a carriage) loops until the stopse command
  playSe(name) {
    const a = new Audio(`/se/${name}.ogg`);
    a.volume = 0.6;
    a.playbackRate = this.timeScale;
    a.loop = name.endsWith('_loop');
    if (a.loop) (this.seLoops ||= []).push(a);
    a.play().catch(() => {});
  }

  stopSe() {
    for (const a of this.seLoops || []) a.pause();
    this.seLoops = [];
  }

  // stopbgm fades the music out (AudioManager.StopBGM(fade = 1))
  stopBgm(fade = 1) {
    const a = this.bgm;
    this.bgm = null; this.bgmName = null;
    if (!a) return;
    const v0 = a.volume;
    this.tween(fade * 1000, t => { a.volume = v0 * (1 - t); }).then(() => a.pause());
  }

  // returns a promise that resolves when the voice ends (or immediately if missing)
  playVoice(clip) {
    this.voice?.pause();
    if (!clip) return Promise.resolve(0);
    const a = new Audio(`/voice/${clip}.ogg`);
    a.playbackRate = this.timeScale;
    this.voice = a;
    const ctx = this.audioCtx ||= new AudioContext();
    const src = ctx.createMediaElementSource(a);
    const an = ctx.createAnalyser();
    an.fftSize = 512;
    src.connect(an); an.connect(ctx.destination);
    const buf = new Float32Array(an.fftSize);
    // voice RMS feeds the game's LipSync filter (live2d_motion.js) via the talk layer
    const level = () => {
      if (this.voice !== a || a.paused) return 0;
      an.getFloatTimeDomainData(buf);
      let rms = 0;
      for (const v of buf) rms += v * v;
      return Math.sqrt(rms / buf.length);
    };
    const anim = this.animator;
    return new Promise(resolve => {
      const done = d => { if (anim?.voiceLevel === level) anim.stopTalk(); resolve(d); };
      a.onended = () => done(a.duration);
      a.onerror = () => done(0);
      a.play().then(() => anim?.startTalk(null, level)).catch(() => done(0));
    });
  }

  setTimeScale(s) {
    this.timeScale = s;
    PIXI.Ticker.shared.speed = s;
    for (const p of this.models.values()) p.then(m => { if (m) m.animator.timeScale = s; });
    for (const a of [this.bgm, this.voice, this.movie]) if (a) a.playbackRate = s;
  }
}

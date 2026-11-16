// ADV commands: the per-line command[0..2] strings, run as the client does (docs/client-spec.md sections 1 and 2).
//
// Tokenising (CommandUtil.ExecCommand): the string is lower-cased, "<br>" becomes a newline, every double quote is deleted,
// it is split on newlines into commands and each command on commas; args[0] is the name (not trimmed, so " wait" does not
// match), the arguments are trimmed where they are parsed. Commands of one slot run one after the other, a blocking one
// (wipeout, wipein, wait, tap, cardout) holds the rest and the phase. A name without a handler is ignored and the next
// command runs (the client's behaviour for an unknown name is not established; ignoring it is the safe reading).
//
// Slots (Director): 0 after the line's background / music / sound / characters are set and before the card comes in,
// 1 after the card is in and before the text, 2 when the text has finished typing and before the wait for the player.
// Nothing runs when a line is left. The player calls run(line, slot) at those moments. Slot 2 starts when the typing
// ends: the client's slot-2 cut-in in cl_lib_b00 (cutin|2) shows at 1.37 s on a 13-character line, and a slot-2
// `wait,N` makes the auto interval 0.101 x chars + N + 0.05 s on 178 library lines (docs/notes/v1-effects.md).
import * as PIXI from 'pixi.js';
import { everyTick, sleep } from './clock.js';
import { W, H, REC } from './stage.js';

export function parseCommand(cell) {
  if (!cell) return [];
  return cell.toLowerCase().replaceAll('<br>', '\n').replaceAll('"', '').split('\n').filter(l => l !== '').map(l => l.split(','));
}

// does any slot (or only `slot`) of the line hold command `name`
export function hasCommand(line, name, slot = null) {
  return (line.command || []).some((cell, i) => (slot == null || i === slot) && parseCommand(cell).some(a => a[0] === name));
}

// CommandUtil.WIPE_OUT_DEFAULT is fade_color_black; the textures (fade_color_*.png in the bundle) are 32x32 swatches of
// one colour (red, blue and yellow carry partial alpha; the colour is what the wipe uses)
const FADE_COLORS = { fade_color_black: 0x000000, fade_color_white: 0xffffff, fade_color_red: 0xea1919,
                      fade_color_blue: 0x1c86f3, fade_color_yellow: 0xf7d415 };

// Fitted, not read from the client (the unit of args[3] is unknown): the wipe-out takes 0.51 s (x1 recordings 02 and 01:
// 0.57, 0.53, 0.53, 0.57 s of ramp, mean of the first three on 02 = 0.54) and the wipe-in 0.51 s; straightbet's x5
// recordings show 0.57 s for both, so the clock is not scaled by the speed mode. See docs/notes/d4-junction-wipes.md.
export const WIPE_SECONDS = 0.55;
// the edge of the wipe is soft: the streaks of the recordings spread over about this share of the width
const EDGE = 0.18;

// Item cut-in: playfx,adv_cutin_item<NNN> (docs/notes/d4-effects.md). The picture is the item's own PNG on the prefab's Quad; the prefab's
// ADV_cutin_in clip slides it in from x = -4 units to 0 in 0.5 s (cubic coefficients extracted by tools/extract_cutin.py, public/cutin/).
// Size and unit are fitted on 43 recordings of 7 items (the picture is centred, 0.40-0.44 of its 1024 px at 1/4 of the 814 px panel): the picture is
// 450 recording px wide and one world unit is 225 recording px. It stays until the next line starts (the recordings show it to the window's end);
// the out clip is not played because no playfxstate was found. It is drawn when the command runs: the recordings show the picture about 1.5 s
// after the typing ends, which the client does only with a `wait` before the command (the published data has none yet).
const CUTIN_PX = 450 * REC, CUTIN_UNIT = 225 * REC;

// playfxstate,<fx>,<n>: CommandUtil.PlayAnimFXState fires the Animator trigger named "<n>" (Int32.Parse, numeric only). The black fog's
// controller has the states ADV_ef_black_fog_a, _b, _c; trigger n is taken to lead to the n-th (a for 0: the recordings' fog matches the a
// clip). Inferred, not read from the controller's transitions.
const fxState = n => String.fromCharCode(97 + Math.max(0, Math.min(25, n | 0)));

function cubicAt(keys, t) {
  let k = keys[0];
  for (const key of keys) if (key[0] <= t) k = key;
  const dt = t - k[0];
  return ((k[1] * dt + k[2]) * dt + k[3]) * dt + k[4];
}

export class CommandRunner {
  constructor(player) {
    this.player = player;
    this.wipe = { prefab: '', texture: '' };          // what the previous wipe set (wipein reuses it, CommandUtil.Wipe)
    this.layer = null;
    this.epoch = 0;                                   // counts lines: a delayed effect checks it
    this.junction = false;                            // View.mIsShowJunction: the choice UI shows the 分岐発生 telop
  }

  // the overlay lives between the card view and the UI: the recordings' wipe covers the background and character (and the
  // points bar) while the text bubble and the buttons stay drawn
  ensureLayer() {
    if (this.layer) return this.layer;
    const p = this.player;
    this.layer = new PIXI.Container();
    this.layer.visible = false;
    this.cover = new PIXI.Graphics();
    this.layer.addChild(this.cover);
    p.app.stage.addChildAt(this.layer, Math.max(0, p.app.stage.getChildIndex(p.uiLayer)));
    return this.layer;
  }

  // Run command[slot] of a line: resolves when every command has finished.
  async run(line, slot, token) {
    const cmds = parseCommand(line.command?.[slot]);
    for (const args of cmds) {
      if (token !== this.player.token) return;
      const h = this.handlers[args[0]];
      if (h) await h.call(this, args, line);
      // unknown name: ignored (the line goes on)
    }
  }

  // state that belongs to one line (the junction flag is set again by each line's own command; a cut-in goes with the line)
  reset() {
    this.junction = false;
    this.epoch = (this.epoch || 0) + 1;
    this.cutin?.destroy({ children: true });
    this.cutin = null;
  }

  // playfx,<name>[,x,y,z]: item cut-ins (adv_cutin_item<NNN>), the black fog (stage.setEffect: it lasts this line, as playfxstate
  // keeps it) and the one-shot prefabs extracted to bgfx/ (stage.playFx). Other names are ignored. The command does not block.
  // The x, y, z offsets are not applied (no line uses them).
  async playfx(args) {
    const name = (args[1] || '').trim();
    if (/^adv_ef_black_fog$/.test(name)) { this.player.stage.setEffect(name); return; }
    if (!/^adv_cutin_item\d+$/.test(name)) { this.player.stage.playFx(name); return; }
    const epoch = this.epoch;
    const [anim, tex] = await Promise.all([
      fetch('/cutin/adv_cutin_item.json').then(r => r.json()),
      PIXI.Texture.fromURL(`/cutin/${name}.png`).catch(() => null),
    ]);
    if (!tex || epoch !== this.epoch) return;                                  // the line was left while loading
    this.cutin?.destroy({ children: true });
    const sp = new PIXI.Sprite(tex);
    sp.anchor.set(0.5);
    sp.width = sp.height = CUTIN_PX;
    const holder = new PIXI.Container();
    holder.addChild(sp);
    holder.position.set(W / 2 - CUTIN_UNIT * 4, H / 2);
    this.player.stage.effectLayer.addChild(holder);
    this.cutin = holder;
    const keys = anim.clips.ADV_cutin_in.x, t0 = performance.now();
    everyTick(() => {
      if (this.cutin !== holder || holder.destroyed) return false;
      const t = (performance.now() - t0) / 1000;
      holder.x = W / 2 + cubicAt(keys, Math.min(t, anim.clips.ADV_cutin_in.length)) * CUTIN_UNIT;
      return t < anim.clips.ADV_cutin_in.length;
    });
  }

  get handlers() {
    return {
      stopbgm: () => { this.player.stage.stopBgm(); },
      stopse: () => { this.player.stage.stopSe(); },
      setjunction: () => { this.junction = true; },
      playfx: args => this.playfx(args),
      // the fog: a line that repeats playfxstate keeps it; the player clears it on the first line without (probe_fog, probe_keep)
      playfxstate: args => {
        const name = (args[1] || '').trim(), n = parseInt(args[2], 10);
        if (/^adv_ef_black_fog$/.test(name) && Number.isFinite(n)) this.player.stage.setEffect(`${name}:${fxState(n)}`);
      },
      quake: args => { this.player.stage.quake(args[1], args[2], args[3]); },
      // wait,<ms> (library lines: wait,1500 is 1.5 s); the client skips it in speed mode (docs/findings.md, client behaviour)
      wait: async args => {
        const ms = parseInt(args[1], 10);
        if (!(ms > 0) || this.player.speed) return;
        await sleep(ms);
      },
      wipeout: args => this.doWipe(true, args),
      wipein: args => this.doWipe(false, args),
    };
  }

  // wipeout,<prefab>,<texture>,<n> / wipein: empty arguments fall back to what the previous wipe set; "off" clears.
  // The prefab (wipe_adv_effect, adv_ef_flower_wipe, adv_ef_black_fade...) is not drawn: the recordings' wipes are not matched to
  // a prefab, so every wipe is the fitted sweep in the texture's colour; n is parsed and ignored.
  async doWipe(out, args) {
    const a = args.map(x => x.trim());
    if (a[1] === 'off') { this.setCover(0); this.ensureLayer().visible = false; return; }
    if (a[1]) this.wipe.prefab = a[1];
    if (a[2]) this.wipe.texture = a[2];
    const color = FADE_COLORS[(this.wipe.texture || 'fade_color_black').replace(/\.png$/, '')] ?? 0x000000;
    this.color = color;
    const layer = this.ensureLayer();
    layer.visible = true;
    const ms = WIPE_SECONDS * 1000;
    await new Promise(resolve => {
      const t0 = performance.now();
      everyTick(() => {
        const k = Math.min(1, (performance.now() - t0) / ms);
        this.setCover(out ? k : 1 - k);
        if (k >= 1) { resolve(); return false; }
      });
    });
    if (!out) layer.visible = false;
  }

  // cover: 0..1. The colour holds [e + soft, W] and a soft ramp [e, e + soft], with e = W - cover * (W + soft): as the cover grows the
  // edge sweeps from the right edge to the left (wipe-out), as it falls it sweeps back from the left (wipe-in), as in the recordings.
  setCover(cover) {
    const g = this.cover;
    g.clear();
    if (cover <= 0) return;
    const color = this.color ?? 0;
    if (cover >= 1) { g.beginFill(color).drawRect(0, 0, W, H).endFill(); return; }
    const soft = EDGE * W, e = W - cover * (W + soft), steps = 12;
    if (e + soft < W) g.beginFill(color).drawRect(Math.max(0, e + soft), 0, W - Math.max(0, e + soft), H).endFill();
    for (let i = 0; i < steps; i++) {
      const x0 = e + soft * (i / steps), w = soft / steps + 1;
      if (x0 + w <= 0 || x0 >= W) continue;
      g.beginFill(color, (i + 1) / (steps + 1)).drawRect(x0, 0, w, H).endFill();
    }
  }

  // black out immediately, no animation (line start of a wipe-out that is already running)
  coverAll(on) {
    const layer = this.ensureLayer();
    layer.visible = on;
    if (on) this.setCover(1);
  }
}

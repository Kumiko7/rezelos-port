// Scenario playback engine: walks a scenario_list (ScenarioData[]) the way
// Stella.Scenes.ADV2.ADVPlayer does, with timings from ui/behaviour.json.
import * as PIXI from 'pixi.js';
import { after, sleep, everyTick } from './clock.js';
import { instantiate, TMPText, animate } from './unityui.js';
import { W, H, REC, family } from './stage.js';

// a dialogue choice: from the confirm to the line going out (06 7:55.6 -> 7:56.3)
const CHOICE_CONFIRM = 0.75;
// the reply bubble: the speaker's bubble 186 px lower in the recordings (= 329 GUI
// units through the 0.75 SafeFrame), its base tinted lavender (207,193,222 vs 222,220,218)
const REPLY_OFFSET = 329, REPLY_TINT = 0xeee0ff;
// the slider handle rests over the current option (06 7:50.5: 240 px left of centre on screen)
const HANDLE_CENTRE = 540, HANDLE_TRAVEL = 320, RIGHT_PORTRAIT_SHIFT = 347;

// Speakers present in nearly every scene, which co-occurrence can't pin down.
export const SPEAKER_IDS = {
  'スバル': 'subaru01', 'シオン': 'shion01', '緑髪の少女': 'shion01', 'エミリア': 'emilia01', 'サテラ': 'emilia01',
  '銀髪の少女': 'emilia01', 'パック': 'pack01', '喋る小猫': 'pack01',
  // the three thugs of episode 1 (Ton, Chin, Kan), told apart by render-and-match
  '大柄なチンピラ': 'ton01', '痩せぎすなチンピラ': 'chin01', '小柄なチンピラ': 'kan01',
  '派手な格好の男': 'al01',             // Al, helmeted, before he is named
};

export class Player extends EventTarget {
  constructor(app, stage, uiLayer) {
    super();
    this.app = app;
    this.stage = stage;
    this.uiLayer = uiLayer;
    this.auto = false;
    this.speed = false;          // ×5 speed mode (SpeedModeTimeScale)
    this.textOption = 0;         // 0 middle, 1 high, 2 instant (AdvOptionManager.TextSpeed)
    this.chooser = null;         // auto mode: (line, branches) -> branch index
    this.token = 0;
  }

  async init() {
    this.B = await (await fetch('/ui/behaviour.json')).json();
    this.speakers = await (await fetch('/data/speakers.json')).json();
    // SafeFrame (SetCanvasBounds) keeps the GUI in a 1080x1920 design frame,
    // fitted inside the screen: on a 3:4 screen it is scaled 0.75 and centred.
    this.gui = await instantiate('adv_in_game_ui', 1080, 1920, 'Canvas(GUI)', true);
    const k = Math.min(W / 1080, H / 1920);
    this.gui.view.scale.set(k);
    this.gui.view.position.set((W - 1080 * k) / 2, (H - 1920 * k) / 2);
    this.uiLayer.addChild(this.gui.view);
    const hideAll = n => { if (/^root_tutorial|^ADV_|particle/.test(n.name)) n.show(false); n.kids.forEach(hideAll); };
    hideAll(this.gui);
    this.panels = {
      chara: this.gui.find('adv_tell_chara'),
      system: this.gui.find('adv_tell_system'),
    };
    // story scenes show only LOG / AUTO / SPEED (as in the recordings)
    for (const name of ['adv_tell_illiustration', 'adv_tell_monster', 'adv_tell_monster_illiustration',
                        'adv_tell_large_r', 'adv_tell_large_l', 'root_choose', 'root_title',
                        'root_appearance_branch', 'root_reward', 'btn_skip', 'btn_common_sub_04']) {
      this.gui.find(name)?.show(false);
    }
    for (const p of Object.values(this.panels)) {
      p.show(false);
      p.find('root_full_voice')?.show(false);
      p.find('root_page_arrow')?.show(false);
    }
    this.menu = this.gui.find('root_menu');
    this.btnLog = this.gui.find('btn_log');
    this.btnAuto = this.gui.find('btn_auto');
    this.btnSpeed = this.gui.find('btn_adv_speed');
    // SKIP is hidden in story scenes; AUTO and SPEED close the gap (170px slots)
    this.btnAuto.view.x -= 170;
    this.btnSpeed.view.x -= 170;
    this.refreshButtons();
    this.setupPoints();
    this.choose = this.gui.find('root_choose');
    // a second copy of the dialogue panel for dialogue-choice replies, below the first
    const tell = this.gui.find('root_tell');
    const reply = await instantiate('adv_in_game_ui', 1080, 1920, 'root_tell');
    reply.view.position.set(tell.view.x, tell.view.y + REPLY_OFFSET);
    tell.view.parent.addChildAt(reply.view, tell.view.parent.getChildIndex(tell.view) + 1);
    for (const k of reply.kids) k.show(k.name === 'adv_tell_chara');
    this.replyPanel = reply.find('adv_tell_chara');
    for (const n of ['img_name_base', 'txt_name', 'root_page_arrow', 'root_full_voice']) this.replyPanel.find(n)?.show(false);
    const base = this.replyPanel.find('img_base');
    if (base?.image) base.image.tint = REPLY_TINT;
    this.replyPanel.show(false);
    this.app.stage.interactive = true;
    this.app.stage.hitArea = { contains: () => true };
    this.app.stage.on('pointertap', e => this.onTap(e));
  }

  // Memory points bar (知識 / 勇気 / ノリ / 魅力): four adv_point_ui, each a MemoryPoint
  // whose SpriteSelect picks the icon by index; shown in chapter scenes.
  setupPoints() {
    const icons = ['knowledge', 'courage', 'vibes', 'charm'], titles = ['知識', '勇気', 'ノリ', '魅力'];
    this.pointRoot = this.gui.find('root_point');
    this.pointNodes = [1, 2, 3, 4].map(i => this.pointRoot.find(`root_0${i}`));
    this.pointNodes.forEach((n, i) => {
      const icon = n.find('ic_point');
      if (icon?.image) icon.image.texture = PIXI.Texture.from(`/ui/ic_memory_point_${icons[i]}.png`);
      n.find('txt_title')?.text?.set(titles[i]);
    });
    this.setPoints([0, 0, 0, 0]);
  }

  setPoints(values) {
    this.points = [...values];
    this.pointNodes.forEach((n, i) => n.find('txt_value')?.text?.set(String(this.points[i])));
  }

  refreshButtons() {
    this.btnAuto?.find('img_base_on')?.show(this.auto);
    this.btnAuto?.find('img_base_off')?.show(!this.auto);
    this.btnSpeed?.find('img_base_on')?.show(this.speed);
    this.btnSpeed?.find('img_base_off')?.show(!this.speed);
  }

  setAuto(on) { this.auto = on; this.refreshButtons(); this.wake?.(); }
  setSpeed(on) {
    this.speed = on;
    this.stage.setTimeScale(on ? this.B.speed_mode.time_scale : 1);
    this.refreshButtons();
  }
  get timeScale() { return this.speed ? this.B.speed_mode.time_scale : 1; }

  onTap(e) {
    const p = e.data.getLocalPosition(this.gui.view);
    // menu buttons sit on the bottom row (root_menu at y=130 from the bottom)
    if (p.y > 1920 - 260) {
      const hit = n => n && Math.abs(p.x - (n.view.x + this.menu.view.x)) < 85;
      if (hit(this.btnAuto)) return this.setAuto(!this.auto);
      if (hit(this.btnSpeed)) return this.setSpeed(!this.speed);
    }
    if (this.pendingChoice) {
      const side = p.x < 540 ? 0 : 1;
      return this.pendingChoice(side);
    }
    this.wake?.('tap');
  }

  // wait until a tap (manual) or `ms` elapse (auto); resolves with the reason
  waitAdvance(ms) {
    return new Promise(resolve => {
      let timer = null;
      const done = why => { timer?.(); this.wake = null; resolve(why); };
      this.wake = why => { if (why === 'tap' || this.auto) done(why || 'auto'); };
      if (this.auto && ms != null) timer = after(ms, () => done('auto'));
    });
  }

  stop() {
    this.token++;
    this.wake?.('stop');
    this.stage.playVoice(null);
    this.stage.stopMovie();
    this.stage.setEffect(null);
  }

  async play(section, lines, videos, movies, startId = null, endId = null) {
    this.stop();
    const token = this.token;
    this.section = section;
    this.byId = new Map(lines.map(x => [x.scenario_id, x]));
    this.videos = new Map((videos || []).map(v => [v.name, v]));
    this.movies = new Map((movies || []).map(m => [m.clip, m]));
    let line = (startId && this.byId.get(startId)) || lines[0];
    // starting mid-section: restore the latest background / music / character before it
    if (line !== lines[0]) {
      const before = lines.slice(0, lines.indexOf(line));
      const last = f => [...before].reverse().find(x => x[f])?.[f];
      if (last('bg_picture')) await this.stage.setBackground(last('bg_picture'));
      if (last('bg_music')) this.stage.playBgm(last('bg_music'));
    }
    let n = 0;
    // starting mid-scene: its title card was shown before
    this.scene = line !== lines[0] ? lines.slice(0, lines.indexOf(line)).reverse().find(x => x._src?.scene != null)?._src.scene ?? null : null;
    this.gui.find('btn_common_sub_04')?.show(section.id >= 1000);   // MENU: chapters, not the prologue
    this.pointRoot.show(section.id >= 1000);                         // points: chapters only
    // the values carried into the section, as read from the recording when known
    this.setPoints(lines.find(x => x._src?.points)?._src.points || [0, 0, 0, 0]);
    while (line && token === this.token) {
      // a new scene opens with its title card (adv_scene_start_ui)
      const scene = line._src?.scene;
      if (scene != null && scene !== this.scene) {
        this.scene = scene;
        await this.titleCard(section, scene);
        if (token !== this.token) return;
      }
      const t0 = performance.now();
      this.dispatchEvent(new CustomEvent('line', { detail: { line, n, t: t0 } }));
      const next = await this.show(line, token);
      if (token !== this.token) return;
      const detail = { line, n, t: performance.now(), elapsed: performance.now() - t0 };
      // the line is still on screen here; comparison mode captures it before we move on
      if (this.afterLine) await this.afterLine(detail);
      this.dispatchEvent(new CustomEvent('lineDone', { detail }));
      n++;
      if (next == null || line.scenario_id === endId) break;
      line = this.byId.get(next);
    }
    if (token === this.token) this.dispatchEvent(new CustomEvent('finished', { detail: { section } }));
  }

  async show(line, token) {
    const st = this.stage;
    if (line.scenario_type === 4 || line.battle_stage_id) {
      // battles aren't simulated; note it and move on
      this.status(`battle stage ${line.battle_stage_id} (skipped)`);
      await sleep(600 / this.timeScale);
      return this.nextOf(line, 0);
    }
    if (line.bg_picture) await st.setBackground(line.bg_picture);
    if (line.bg_music) st.playBgm(line.bg_music);
    st.setEffect(line._src?.effect || null);         // a screen effect seen in the recording (detect_bg.py)
    if (line.video) return this.showMovie(line, token);

    const chars = line.character.split('\n').map(s => s.trim()).filter(Boolean);
    const motions = (line.motion || '').split('\n');
    const speaker = SPEAKER_IDS[line.msg_character] || this.speakers?.[line.msg_character];
    // the points bar as the recording shows it at this line (detect_points.py)
    if (line._src?.points) this.setPoints(line._src.points);
    const seen = line._src && 'card' in line._src;
    if (st.bgName?.startsWith('adv_pic_')) {
      // an anime picture fills the scene: no character card over it
      await this.swapping;
      this.swapping = null;
      await st.swapCharacter(null);
    } else if (seen) {
      // detected from the recording (detect.js): who is on screen, and the motion it starts
      const before = this.swapping ? this.cardBefore : st.current?.id;
      await this.swapping;
      this.swapping = null;
      await st.swapCharacter(line._src.card);
      if (line._src.card_motion) st.playMotion('AC_' + line._src.card_motion.slice(3));
      // card_idle: the idle motion starts on this line (detection's idle candidate is exactly that)
      else if (line._src.card && (line._src.card_idle || line._src.card !== before)) st.playMotion(`AC_${line._src.card}__default`);
    } else {
      // the card shows the speaking character; narration and unknown speakers keep the current one
      if (speaker) await st.swapCharacter(speaker);
      else if (!st.current && chars.length && line.msg_character && line.msg_character !== '???') await st.swapCharacter(chars[0]);
      const shown = st.current?.id;
      const motion = motions.find(m => shown && m.toLowerCase().includes(`_${shown}_`));
      if (motion) st.playMotion(motion);
    }

    const panel = line.msg_character ? this.panels.chara : this.panels.system;
    const other = panel === this.panels.chara ? this.panels.system : this.panels.chara;
    other.show(false);
    panel.show(true);
    const kind = panel === this.panels.chara ? 'adv_tell_chara' : 'adv_tell_system';
    animate(panel.find('anim_root'), `${kind}_entry`);           // fade in, sliding down 20px
    const name = panel.find('txt_name');
    if (name) name.text.set(line.msg_character === '???' ? '？？？' : line.msg_character);
    const body = panel.find('txt_tell');
    body.text.set(line.msg_text);
    const arrow = panel.find('root_page_arrow');
    arrow?.show(false);

    const voices = line.voice.split('\n').filter(Boolean);
    // A line's voice plays alongside its text and is cut when the line advances: the
    // recordings time voiced lines like any other (typing at 10 chars/s, auto wait from
    // the text length). Waiting for the voice at 7 chars/s is the separate full-voice
    // mode (ADVPlayer.PlayFullvoice), which no recorded scene uses.
    const fullVoice = false;
    const voiceDone = voices.length ? st.playVoice(voices[0]) : Promise.resolve(0);
    // the shown character mouths unvoiced lines it speaks (LipMotion.PlayForText)
    if (!voices.length && speaker && st.current && family(speaker) === family(st.current.id)) st.talkText(body.text.length);

    // typewriter: TextSpeed*10 chars/s (full voice: middle*7), scaled by the speed mode
    const T = this.B.text;
    const cps = fullVoice ? T.text_speed_middle * 7
      : this.textOption === 1 ? T.text_speed_high * 10 : T.text_speed_middle * 10;
    const len = body.text.length;
    const lineStart = performance.now();
    // the moment the recordings date a line by (its bubble appears and typing starts)
    this.dispatchEvent(new CustomEvent('textStart', { detail: { line, t: lineStart } }));
    if (this.textOption === 2 && !fullVoice) body.text.reveal(Infinity);
    else {
      body.text.reveal(0);
      const start = lineStart;
      let skipped = false;
      this.wake = () => { skipped = true; };
      while (token === this.token && !skipped) {
        const n = Math.floor((performance.now() - start) / 1000 * cps * this.timeScale);
        body.text.reveal(n);
        if (n >= len) break;
        await sleep(16);
      }
      this.wake = null;
      body.text.reveal(Infinity);
    }
    if (token !== this.token) return null;
    arrow?.show(true);

    // a dialogue choice (Subaru's reply, minor_choices.py) takes the place of the auto wait
    let pick = 0;
    if (line._src?.choice) {
      pick = await this.dialogueChoice(line, token, lineStart);
      if (token !== this.token) return null;
    } else if (line.branch_list.length > 1) {
      const pick = await this.askChoice(line, token);
      const gain = line.branch_list[pick]?.gain_points;
      if (gain?.some(Boolean)) this.setPoints(this.points.map((v, i) => v + (gain[i] || 0)));
      return this.nextOf(line, pick);
    }
    // auto wait (ADVPlayer.GetWaitTimeAutoMode), in game time, counted from the
    // moment the line appears (typing runs inside it). Recordings fit this:
    // unvoiced lines last 0.11*chars + ~1.5 s at x1.
    if (!line._src?.choice) {
      let waitMs;
      if (fullVoice) {
        if (this.auto) await voiceDone;
        waitMs = this.auto ? this.B.auto.wait_talking_margin * 1000 / this.timeScale : null;
      } else {
        const base = len * 0.1 / (this.textOption === 0 ? T.text_speed_middle : 1);
        const total = (base > 0 ? base + this.B.auto.wait_talking_margin : 2 * this.B.auto.wait_talking_margin) * 1000;
        waitMs = Math.max(0, total / this.timeScale - (performance.now() - lineStart));
      }
      if (token !== this.token) return null;
      await this.waitAdvance(waitMs);
    }
    st.playVoice(null);
    arrow?.show(false);
    // a character switch dissolves together with the bubble (detected cards only)
    const following = this.byId.get(this.nextOf(line, pick));
    if (following?._src && 'card' in following._src) {
      this.cardBefore = st.current?.id;
      this.swapping = st.swapCharacter(following._src.card);
    }
    const replyShown = this.replyPanel?.view.visible;
    await Promise.all([
      animate(panel.find('anim_root'), `${kind}_out`),             // the gap between lines in the recordings
      replyShown ? animate(this.replyPanel.find('anim_root'), 'adv_tell_chara_out') : null,
    ]);
    panel.show(false);
    this.replyPanel?.show(false);
    return this.nextOf(line, pick);
  }

  // A dialogue choice as the recordings show it: the slider panel with Subaru's two
  // portraits opens once the line is typed; the option under the slider hides its label
  // and shows its reply in a second, lavender bubble below the speaker's; on confirm the
  // panel closes and the reply stays up for a moment. Auto playback takes the recorded
  // option after the recorded time (the player's pace); manually, tap a side.
  async dialogueChoice(line, token, lineStart) {
    const c = line._src.choice;
    const options = line.branch_list.map(b => b.msg_quote_subject);
    const replies = line.branch_list.map(b => b.msg_quote);
    const sides = [this.choose.find('root_subaru_l'), this.choose.find('root_subaru_r')];
    const lr = ['l', 'r'];
    const anim = (i, state) => animate(sides[i]?.find('anim_root'), `adv_subaru_tell_${lr[i]}_${state}`);
    const handle = this.choose.find('handle');
    const slider = this.choose.find('slider_base');
    // Unity places these at run time (Slider value, ADVSliderManager); from the recording:
    // the handle's prefab spot is the slider's left end (value 0), its centre is 540 GUI units
    // right; the right portrait sits 347 GUI units further right than its prefab spot
    if (handle.baseX == null) {
      handle.baseX = handle.view.x + HANDLE_CENTRE;
      sides[1].view.x += RIGHT_PORTRAIT_SHIFT;
      // the handle's Subaru shows through a diamond (PolygonalImage2D mask)
      const m = handle.find('img_subaru_mask');
      if (m) {
        const { w, h } = m.rect;
        const diamond = new PIXI.Graphics().beginFill(0xffffff).drawPolygon([w / 2, 0, w, h / 2, w / 2, h, 0, h / 2]).endFill();
        m.view.addChild(diamond);
        m.view.mask = diamond;
      }
    }
    sides.forEach((side, i) => side?.find('txt_tell')?.text?.set(options[i] || ''));
    let current = null;
    const select = i => {
      if (current === i) return;
      if (current != null) anim(current, 'stay');
      current = i;
      anim(i, 'selected_entry');                                  // the current option's label hides
      handle.view.x = handle.baseX + (i ? 1 : -1) * HANDLE_TRAVEL;
      const t = this.replyPanel.find('txt_tell').text;
      t.set(replies[i] || '');
      this.replyPanel.show(!!replies[i]);
      if (replies[i]) animate(this.replyPanel.find('anim_root'), 'adv_tell_chara_entry');
    };
    this.choose.show(true);
    animate(slider, 'adv_slider_base_entry');
    animate(handle.find('anim_root'), 'adv_choose_handle_entry');
    await Promise.all([anim(0, 'entry'), anim(1, 'entry')]);
    let pick;
    if (this.auto || this.chooser) {
      pick = this.chooser ? this.chooser(line, line.branch_list) : c.taken;
      select(pick);
      const until = (c.shown - CHOICE_CONFIRM) * 1000 / this.timeScale - (performance.now() - lineStart);
      await sleep(Math.max(0, until));
    } else {
      select(c.taken);
      pick = await new Promise(resolve => { this.pendingChoice = resolve; });
      this.pendingChoice = null;
      select(pick);
    }
    // confirm: the taken side and the reply flash, the rest of the panel leaves
    await Promise.all([
      anim(pick, 'decide'), anim(1 - pick, 'out'),
      animate(slider, 'adv_slider_base_out'), animate(handle.find('anim_root'), 'adv_choose_handle_out'),
      replies[pick] ? animate(this.replyPanel.find('anim_root'), 'adv_tell_chara_decide') : null,
    ]);
    this.choose.show(false);
    handle.view.x = handle.baseX;
    const gain = line.branch_list[pick]?.gain_points;
    if (gain?.some(Boolean)) this.setPoints(this.points.map((v, i) => v + (gain[i] || 0)));
    this.dispatchEvent(new CustomEvent('choice', { detail: { line, options, pick } }));
    return pick;
  }

  async titleCard(section, sceneNum) {
    const meta = section.scenes?.find(s => s.num === sceneNum);
    if (!meta) return;
    // 1080x1920 like the GUI and scaled with it: img_bg (1440x1920) then exactly fills the 3:4 screen
    const card = await instantiate('adv_scene_start_ui', 1080, 1920, null, true);
    card.find('root_txt_scene')?.show(false);
    // first character in pink (sampled from the recordings, 05 16:35)
    const title = meta.name.replace(/\[♪\]/g, '');
    card.find('txt_title')?.text?.set(`<color=#F098F8>${title[0]}</color>${title.slice(1)}`);
    card.find('txt_sub')?.text?.set(section.route || '本編');
    // the prefab's texture is the IF one; the main route uses adv_start_bg_normal_01
    const bg = card.find('img_bg');
    if (bg?.image) bg.image.texture = PIXI.Texture.from(`/ui/adv_start_bg_${/IF/.test(section.route) ? 'if' : 'normal'}_01.png`);
    for (const p of Object.values(this.panels)) p.show(false);
    this.gui.view.addChild(card.view);
    await animate(card.find('anim_root'), 'adv_scene_start_ui_entry_01');
    this.gui.view.removeChild(card.view);
  }

  nextOf(line, branchIndex) {
    const b = line.branch_list[branchIndex] || line.branch_list[0];
    const t = b?.transition_list?.[0];
    if (!t || t.next_scenario_label === 'FINISH') return null;
    return t.next_scenario_id;
  }

  async showMovie(line, token) {
    const st = this.stage;
    for (const p of Object.values(this.panels)) p.show(false);
    const meta = this.movies.get(line.video);
    const subs = this.videos.get(line.video)?.command_list || [];
    const subText = this.subtitle ||= this.makeSubtitle();
    subText.view.visible = true;
    this.menu.show(false);                       // the game hides LOG/AUTO/SPEED during clips
    const video = st.playMovie(line.video, meta?.geometry);
    this.dispatchEvent(new CustomEvent('textStart', { detail: { line, t: performance.now() } }));   // the clip starts
    let i = 0;
    await new Promise(resolve => {
      let over = false;
      video.addEventListener('ended', () => { over = true; resolve(); }, { once: true });
      everyTick(() => {
        if (over) return false;
        if (token !== this.token || !st.movie) { resolve(); return false; }
        const ms = video.currentTime * 1000;
        while (i < subs.length && subs[i].timeline_ms <= ms) {
          const c = subs[i++];
          subText.set((c.speaker ? `（${c.speaker}）\n` : '') + c.serif);
        }
      });
    });
    subText.set('');
    subText.view.visible = false;
    this.menu.show(true);
    return this.nextOf(line, 0);
  }

  // subtitles during clips: ~30px, centred, lines at y≈952-975 of the 1080-high recording
  makeSubtitle() {
    const t = new TMPText({ m_fontAsset: { ref: 'FOT-NewRodinProN-DB SDF' }, m_fontSize: 30, m_textAlignment: 258,
                            m_fontColor: { r: 1, g: 1, b: 1 }, m_enableWordWrapping: 1 }, W - 120, 120);
    t.view.position.set(60, 940 * REC);
    this.uiLayer.addChild(t.view);
    return t;
  }

  async askChoice(line, token) {
    const opts = line.branch_list.map(b => b.msg_quote || '…');
    if (this.chooser) {
      const pick = this.chooser(line, line.branch_list);
      this.dispatchEvent(new CustomEvent('choice', { detail: { line, options: opts, pick } }));
      return pick;
    }
    this.choose.show(true);
    const labels = [];
    for (const [i, side] of [[0, 'root_subaru_l'], [1, 'root_subaru_r']]) {
      const holder = this.choose.find(side)?.find('root_tell');
      if (!holder) continue;
      const t = new TMPText({ m_fontAsset: { ref: 'FOT-NewRodinProN-DB SDF' }, m_fontSize: 30, m_textAlignment: 514,
                              m_fontColor: { r: 0.23, g: 0.23, b: 0.25 } }, holder.rect.w, holder.rect.h);
      t.set(opts[i] || '');
      holder.view.addChild(t.view);
      labels.push([holder, t]);
    }
    const pick = await new Promise(resolve => { this.pendingChoice = resolve; });
    this.pendingChoice = null;
    for (const [h, t] of labels) h.view.removeChild(t.view);
    this.choose.show(false);
    this.dispatchEvent(new CustomEvent('choice', { detail: { line, options: opts, pick } }));
    return token === this.token ? pick : 0;
  }

  status(s) { this.dispatchEvent(new CustomEvent('status', { detail: s })); }
}

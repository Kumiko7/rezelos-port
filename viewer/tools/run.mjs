// Headless runs of the viewer's comparison and detection, independent of the dev
// server and of any browser window (a covered or hidden window throttles timers;
// a dev-server reload restarts a run).
//
//   node viewer/tools/run.mjs compare 1028@3,1029@2,1010:83-110
//   node viewer/tools/run.mjs framing "n=40&videos=sb_"   (writes archive/detect/framing.json)
//   node viewer/tools/run.mjs detect "cards=keep&placement=keep&files=ch001_s1019.json&out=cards_x.json"
//
// It builds the viewer into viewer/dist-run (--no-build reuses it), serves the build
// with the viewer's own middleware (recordings, /__save into archive/detect), opens it
// in headless Chrome and waits for the page to set window.__done. Then:
//   compare - prints compare_summary.py for the saved reports
//   detect  - runs check_detect.py on the results; its failure fails the run
// Options: --port N (5182), --timeout MIN (240), --headed, --query "ref=sb&tag=sb" (compare options).
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { build, preview } from 'vite';
import { chromium } from 'playwright-core';

const VIEWER = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const ROOT = path.resolve(VIEWER, '..');
const OUT_DIR = 'dist-run';

const args = process.argv.slice(2);
const flag = name => args.includes(name);
const opt = (name, d) => (args.includes(name) ? args[args.indexOf(name) + 1] : d);
const [mode, what] = args.filter((a, i) => !a.startsWith('--') && !args[i - 1]?.match(/^--(port|timeout|query)$/));
if (!['compare', 'detect', 'framing'].includes(mode) || (mode === 'compare' && !what)) {
  console.error('usage: run.mjs compare <items> | run.mjs detect [query] | run.mjs framing [query]  [--no-build] [--port N] [--timeout MIN] [--headed]');
  process.exit(2);
}
const port = +opt('--port', 5182);
const timeoutMs = +opt('--timeout', 240) * 60_000;
const config = { configFile: path.join(VIEWER, 'vite.config.js'), root: VIEWER, logLevel: 'warn' };

const python = script => (...a) => spawnSync('python', ['-I', path.join(ROOT, 'analysis', 'scripts', script), ...a],
  { cwd: ROOT, stdio: 'inherit', env: { ...process.env, PYTHONIOENCODING: 'utf-8' } }).status;

async function main() {
  // a placement refit saves into archive/detect but starts from the viewer's copy: keep them
  // in step, or a second refit drops the first one's families (2026-11-04: crusch, otto, ...)
  const fitted = path.join(ROOT, 'archive', 'detect', 'placement.json');
  // the framing table (framing.js) is read from public/data/
  const framing = path.join(ROOT, 'archive', 'detect', 'framing.json');
  if (fs.existsSync(framing)) fs.copyFileSync(framing, path.join(VIEWER, 'public', 'data', 'framing.json'));
  if (mode === 'detect' && fs.existsSync(fitted)) fs.copyFileSync(fitted, path.join(VIEWER, 'public', 'live2d', 'placement.json'));
  if (!flag('--no-build')) await build({ ...config, build: { outDir: OUT_DIR, emptyOutDir: true } });
  const server = await preview({ ...config, build: { outDir: OUT_DIR }, preview: { port, strictPort: true } });
  const browser = await chromium.launch({
    channel: 'chrome', headless: !flag('--headed'),
    args: ['--autoplay-policy=no-user-gesture-required', '--use-angle=d3d11', '--enable-gpu', '--mute-audio'],
  });
  let status = 1;
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
    page.on('console', m => { if (['warning', 'error'].includes(m.type())) console.log(`[page ${m.type()}] ${m.text()}`); });
    page.on('pageerror', e => console.log(`[page error] ${e.message}`));
    const extra = opt('--query', '');       // e.g. --query "ref=sb&tag=sb": the viewer's compare options
    const query = mode === 'compare' ? `compare=${what}${extra ? '&' + extra : ''}` : `${mode}&${what || ''}`;
    await page.goto(`http://localhost:${port}/?${query}`);
    const start = Date.now();
    let last = '', lastChange = Date.now(), stalled = false;
    let done = null;
    while (!done) {
      if (Date.now() - start > timeoutMs) throw new Error('timed out');
      await page.waitForTimeout(2000);
      done = await page.evaluate(() => window.__done || null);
      const s = await page.evaluate(() => document.querySelector('#status')?.textContent || '');
      if (s && s !== last) { last = s; lastChange = Date.now(); stalled = false; process.stdout.write(`\r${s.slice(0, 100).padEnd(100)}`); }
      // a status line that stays put for 2 minutes: say where the page is stuck (once per stall)
      if (!stalled && Date.now() - lastChange > 120_000) {
        stalled = true;
        const d = await page.evaluate(() => {
          const v = document.querySelector('#ref-video'), p = window.viewer?.player;
          return { status: document.querySelector('#status')?.textContent, token: p?.token, auto: p?.auto, scale: p?.timeScale,
            video: v && { src: v.src, readyState: v.readyState, networkState: v.networkState, seeking: v.seeking, t: v.currentTime, error: v.error?.message },
            glLost: window.viewer?.app?.renderer?.gl?.isContextLost?.() };
        }).catch(e => String(e));
        console.log(`\n[stalled 2 min] ${JSON.stringify(d)}`);
      }
    }
    process.stdout.write('\n');
    if (done.error) throw new Error(done.error);
    const minutes = ((Date.now() - start) / 60_000).toFixed(1);
    if (mode === 'compare') {
      console.log(`compared in ${minutes} min: ${done.saved.join(', ')}`);
      python('compare_summary.py')(path.join(ROOT, 'archive', 'detect'), ...done.saved.map(n => n.replace(/^compare_|\.json$/g, '')));
      status = 0;
    } else if (mode === 'framing') {
      console.log(`framing fitted in ${minutes} min: archive/detect/framing.json`);
      status = 0;
    } else {
      const out = (what || '').match(/(?:^|&)out=([^&]+)/)?.[1] || 'cards.json';
      console.log(`detected in ${minutes} min: archive/detect/${out}`);
      status = python('check_detect.py')(path.join(ROOT, 'archive', 'detect', out));
      if (status) console.log('sanity checks FAILED: do not apply these results');
    }
  } finally {
    await browser.close();
    await new Promise(r => server.httpServer.close(r));
  }
  process.exit(status);
}

main().catch(e => { console.error(e); process.exit(1); });

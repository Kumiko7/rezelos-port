// Timers on the shared ticker, in real milliseconds like setTimeout. A hidden page
// throttles setTimeout to about once a second and stops animation frames, but
// main.js keeps the ticker pumped (unattended comparison runs), so playback and
// the comparison's captures keep their timing.
import * as PIXI from 'pixi.js';

// call fn once ms have passed; returns a function that cancels it
export function after(ms, fn) {
  const end = performance.now() + ms;
  const tick = () => {
    if (performance.now() < end) return;
    PIXI.Ticker.shared.remove(tick);
    fn();
  };
  PIXI.Ticker.shared.add(tick);
  return () => PIXI.Ticker.shared.remove(tick);
}

export const sleep = ms => new Promise(r => after(ms, r));

// call fn on every tick until it returns false
export function everyTick(fn) {
  const tick = () => { if (fn() === false) PIXI.Ticker.shared.remove(tick); };
  PIXI.Ticker.shared.add(tick);
}

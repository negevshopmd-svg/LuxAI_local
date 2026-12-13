// Exercise real content.js in a deterministic player, including timers and browser replies.
const fs = require("fs");
const path = require("path");
const assert = require("node:assert/strict");
const events = {}, timers = new Map();
let time = 0, id = 0, answer = {}, last;
function add(name, callback) { events[name] = callback; }
global.performance = { now: () => time };
global.setTimeout = (fn, delay) => { timers.set(++id, { fn, delay }); return id; };
global.clearTimeout = (n) => timers.delete(n);
global.setInterval = () => 0;
global.clearInterval = () => {};
global.location = new URL("https://example.org/watch");
global.self = { origin: location.origin };
global.window = { addEventListener: add, postMessage: () => {} };
global.document = { addEventListener: add, hasFocus: () => true, hidden: false, visibilityState: "visible" };
global.HTMLVideoElement = class {};
global.PerformanceObserver = class { observe() {} disconnect() {} };
global.chrome = { runtime: { sendMessage: (msg, done) => {
  if (msg.type === "jarvis-video") last = msg;
  done({ want: true, active: true, preroll: true, holdMs: 10000, ...answer });
} } };
const player = Object.assign(new HTMLVideoElement(), {
  paused: false, isConnected: true, currentTime: 0, duration: 300, playbackRate: 1,
  currentSrc: "https://example.org/example.webm", readyState: 4,
  pause() { this.paused = true; }, play() { this.paused = false; return Promise.resolve(); },
  textTracks: [{ kind: "subtitles", mode: "hidden", language: "en",
                 cues: [{ startTime: 0, endTime: 4, text: "<i>A real line.</i>" }] }],
});
function event(type) { events[type]({ target: player, type }); }
function report() {
  const entry = [...timers].find(([, v]) => v.delay === 150);
  assert.ok(entry);
  timers.delete(entry[0]);
  entry[1].fn();
}
eval(fs.readFileSync(path.join(__dirname, "..", "..", "browser_extension", "content.js"), "utf8"));
event("play");
report();
assert.equal(player.paused, true);
assert.deepEqual(last.track.cues, [[0, 4, "A real line."]]);
time = 10000;  // even when the entire startup allowance is spent, a later recovery remains possible
answer = { holdId: last.holdId, openingReady: true };
event("pause"); report();
assert.equal(player.paused, false);
time = 15500;
player.currentTime = 5;
answer = { underrun: true };
event("playing"); report();
assert.equal(player.paused, true);
event("pause"); report();
assert.equal(last.prerollKind, "underrun");
answer = { preroll: false };
event("pause"); report();
assert.equal(player.paused, false);
time = 50000;
player.currentTime = 6; answer = { underrun: true };
event("playing"); report();
assert.equal(player.paused, false); // cannot loop at the same place
player.currentTime = 100;
event("encrypted"); report();
assert.equal(player.paused, false);
assert.equal(last.track, undefined);

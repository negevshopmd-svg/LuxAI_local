// Runs browser_extension/youtube_audio.js twice in the same page (the manifest copy plus the dynamic copy an
// older worker registered) and prints whether the player's methods were wrapped only once. Used by
// tests/test_film_any_site_045i.py.
const fs = require("fs");
const path = require("path");

class MediaSource {}
class SourceBuffer { appendBuffer() {} }
MediaSource.prototype.addSourceBuffer = function () { return new SourceBuffer(); };
const listeners = [];
global.window = { MediaSource, SourceBuffer, addEventListener: (type, fn) => listeners.push(fn), postMessage: () => {} };
global.MediaSource = MediaSource;
global.SourceBuffer = SourceBuffer;
global.self = { origin: "https://cinemar.cc" };
global.performance = { now: () => Date.now() };
global.setTimeout = () => 0;
global.clearTimeout = () => {};
global.URL = { createObjectURL: () => "blob:https://cinemar.cc/abc" };

const code = fs.readFileSync(path.join(__dirname, "..", "..", "browser_extension", "youtube_audio.js"), "utf8");
const original = SourceBuffer.prototype.appendBuffer;
eval(code);
const first = SourceBuffer.prototype.appendBuffer;
const firstAdd = MediaSource.prototype.addSourceBuffer;
eval(code);
console.log(JSON.stringify({
  wrapped: first !== original,
  once: SourceBuffer.prototype.appendBuffer === first && MediaSource.prototype.addSourceBuffer === firstAdd,
  listeners: listeners.length,
  visible: Object.keys(window).includes("__jarvisBufferHook"),
}));

// Runs in the media page so we can read unencrypted audio chunks already appended by its player.
// Nothing leaves the page until the extension confirms that Jarvis wants captions; until then only the newest
// audio (at most ``limit``) is kept here, so captions turned on mid-video start with what is already loaded.
// Only NEW audio is sent (numbered pieces); Jarvis rebuilds the window and asks for the whole window again
// only when a piece is missing. Before, the whole window (up to 2 MB) was resent every time: a real YouTube
// test moved 34 MB to Jarvis in two minutes for about 2.4 MB of audio.
// Extension 1.13: present on EVERY http(s) page and frame from its start (film sites play inside an iframe, e.g.
// kinogo -> cinemar.cc). Before, it was registered outside YouTube only once Jarvis said «captions on», so a
// page opened before that never had it and its film could not be prepared ahead. It still sends nothing
// until Jarvis asks; with captions off the newest audio only stays in this page's memory.
(() => {
  if (!window.MediaSource || !window.SourceBuffer) return;
  // Once per page: the dynamic copy registered by an older worker may still be present until the browser restarts.
  if (window.__jarvisBufferHook) return;
  try {
    Object.defineProperty(window, "__jarvisBufferHook", { value: true });
  } catch (error) {
    return;
  }
  const add = MediaSource.prototype.addSourceBuffer;
  const append = SourceBuffer.prototype.appendBuffer;
  const createURL = URL.createObjectURL;
  const sources = new WeakMap();
  const buffers = new WeakMap();
  const captured = new Set();
  // Room for a minute of ordinary WebM/MP4 audio, including tracks above 192 kbps.
  const limit = 2 * 1024 * 1024;
  const minimumInterval = 1000;
  let active = false;
  let selected = "";
  let timer = null;
  let pending = null;
  let serial = 0;
  let generation = 0;
  let lastPublished = -Infinity;
  let lastStored = null; // the track that received audio last (sent first when captions are turned on)

  URL.createObjectURL = function (object) {
    const url = createURL.call(this, object);
    if (object instanceof MediaSource) sources.set(object, url);
    return url;
  };

  function reset(state) {
    state.chunks = [];
    state.size = 0;
    state.epoch = (state.epoch || 0) + 1; // Jarvis drops what it had for this track
    state.full = true;
    captured.delete(state);
  }

  MediaSource.prototype.addSourceBuffer = function (type) {
    const buffer = add.call(this, type);
    const kind = /^audio\/(webm|mp4)(?:;|$)/i.exec(type)?.[1].toLowerCase();
    if (kind) buffers.set(buffer, { source: this, buffer, kind, id: ++serial, header: null, chunks: [], size: 0,
                                    counter: 0, epoch: 0, full: true });
    return buffer;
  };

  // Audit 7 #32: a SourceBuffer the player removed (a new audio track, quality switch) is no longer
  // captured; a resync never sends the old track again.
  const remove = MediaSource.prototype.removeSourceBuffer;
  if (remove) {
    MediaSource.prototype.removeSourceBuffer = function (buffer) {
      const state = buffers.get(buffer);
      if (state) {
        captured.delete(state);
        state.detached = true;
        if (pending?.state === state) pending = null;
        if (lastStored === state) lastStored = null;
      }
      return remove.call(this, buffer);
    };
  }

  function attached(state) {
    if (state.detached) return false;
    try {
      const list = state.source.sourceBuffers;
      if (state.source.readyState === "closed") return false;
      return !list || Array.prototype.includes.call(list, state.buffer);
    } catch (error) {
      return false;
    }
  }

  function join(parts, size) {
    const result = new Uint8Array(size);
    let offset = 0;
    for (const part of parts) {
      result.set(part, offset);
      offset += part.length;
    }
    return result;
  }

  function publish() {
    timer = null;
    const item = pending;
    pending = null;
    if (!active || !item || !item.state.header || item.state.size === 0) return;
    const { state, offset } = item;
    if (!attached(state)) {
      captured.delete(state);
      return;
    }
    const src = sources.get(state.source);
    if (!src || (selected && src !== selected)) return;
    const full = state.full;
    const pieces = [];
    for (const chunk of state.chunks) {
      const from = full ? 0 : chunk.sent;
      if (chunk.size <= from) continue;
      // Only the parts not sent yet are copied (a chunk is sent at part boundaries), not the whole chunk.
      const first = full ? 0 : chunk.sentParts || 0;
      const parts = chunk.parts.slice(first);
      const bytes = join(parts, chunk.size - from);
      pieces.push({ n: chunk.n, from, bytes: bytes.buffer });
      chunk.sent = chunk.size;
      chunk.sentParts = chunk.parts.length;
    }
    if (!pieces.length) return;
    state.full = false;
    const header = state.header.slice();
    lastPublished = performance.now();
    if (self.origin === "null") return; // a sandboxed frame: no extension listens there
    window.postMessage({ type: "jarvis-buffer-audio", src, kind: state.kind, track: state.id, offset,
                         epoch: state.epoch, full, header: header.buffer, pieces },
                       self.origin, [header.buffer, ...pieces.map((piece) => piece.bytes)]);
  }

  // Top-level MP4 boxes [type, start, size] (stops at the first incomplete or invalid box).
  function mp4Boxes(bytes) {
    const boxes = [];
    let at = 0;
    while (at + 8 <= bytes.length && boxes.length < 64) {
      let size = bytes[at] * 16777216 + (bytes[at + 1] << 16) + (bytes[at + 2] << 8) + bytes[at + 3];
      if (size === 0) size = bytes.length - at;
      if (size === 1 || size < 8) break; // 64-bit sizes do not occur in audio fragments of this size
      boxes.push([String.fromCharCode(bytes[at + 4], bytes[at + 5], bytes[at + 6], bytes[at + 7]), at, size]);
      at += size;
    }
    return boxes;
  }
  const BEFORE_MOOF = ["styp", "sidx", "emsg", "prft", "free", "skip"];

  // The start of a media fragment in an MP4 append: the offset of its «moof» when only index/segment boxes
  // come before it (DASH puts «sidx» first, audit 6 #3), or -1 for the continuation of a fragment.
  function mp4FragmentStart(bytes) {
    const boxes = mp4Boxes(bytes);
    const moof = boxes.findIndex((box) => box[0] === "moof");
    if (moof < 0 || !boxes.slice(0, moof).every((box) => BEFORE_MOOF.includes(box[0]))) return -1;
    return boxes[moof][1];
  }

  function collect(state, bytes, offset) {
    const webm = state.kind === "webm";
    if (!webm) return collectMp4(state, bytes, offset);
    const element = webm ? [31, 67, 182, 117] : [109, 111, 111, 102]; // Cluster / moof
    const initial = webm ? [26, 69, 223, 163] : [102, 116, 121, 112]; // EBML / ftyp
    const typeAt = webm ? 0 : 4;
    const matches = (at, signature) => signature.every((byte, i) => bytes[at + i] === byte);
    let begins = matches(typeAt, element);
    if (matches(typeAt, initial)) {
      let boundary = typeAt + 4;
      while (boundary < bytes.length && !matches(boundary, element)) boundary += 1;
      const end = Math.min(bytes.length, boundary - typeAt);
      state.header = end && end <= 32 * 1024 ? bytes.slice(0, end) : null;
      reset(state);
      if (boundary === bytes.length) return;
      bytes = bytes.subarray(end);
      begins = true;
    }
    store(state, bytes, offset, begins);
  }

  function store(state, bytes, offset, begins) {
    // Audit 7 #31: the newest audio (at most ``limit``) is also kept while captions are off, in this page
    // only — nothing is posted until Jarvis asks. Turning captions on mid-video then sends what the player
    // already loaded, instead of waiting for its next append (YouTube may wait a minute for that).
    if (!state.header || bytes.length > limit || state.detached) return;
    const src = sources.get(state.source);
    if (!src) return;
    if (state.offset !== offset || state.generation !== generation) reset(state);
    state.offset = offset;
    state.generation = generation;
    if (begins) state.chunks.push({ parts: [], size: 0, sent: 0, n: ++state.counter });
    const chunk = state.chunks.at(-1);
    if (!chunk) return;
    chunk.parts.push(bytes.slice());
    captured.add(state);
    if (captured.size > 4) {
      for (const old of captured) {
        if (old !== state && sources.get(old.source) !== selected) reset(old);
        if (captured.size <= 4) break;
      }
    }
    chunk.size += bytes.length;
    state.size += bytes.length;
    while (state.size > limit && state.chunks.length) state.size -= state.chunks.shift().size;
    lastStored = state;
    if (!active) return; // kept, not sent
    if (selected && src !== selected) return;
    pending = { state, offset };
    if (timer === null) {
      const delay = Math.max(240, minimumInterval - (performance.now() - lastPublished));
      timer = setTimeout(publish, delay);
    }
  }

  function collectMp4(state, bytes, offset) {
    const boxes = mp4Boxes(bytes);
    if (boxes[0]?.[0] === "ftyp") {
      // Initialization: everything before the first media box is the header.
      const media = boxes.find((box) => box[0] === "moof" || BEFORE_MOOF.includes(box[0]) || box[0] === "mdat");
      const end = media ? media[1] : bytes.length;
      state.header = end && end <= 32 * 1024 ? bytes.slice(0, end) : null;
      reset(state);
      if (!media) return;
      bytes = bytes.subarray(end);
    }
    const start = mp4FragmentStart(bytes);
    if (start > 0) bytes = bytes.subarray(start);
    store(state, bytes, offset, start >= 0);
  }

  SourceBuffer.prototype.appendBuffer = function (data) {
    const result = append.call(this, data);
    const state = buffers.get(this);
    if (state) {
      try {
        const bytes = ArrayBuffer.isView(data)
          ? new Uint8Array(data.buffer, data.byteOffset, data.byteLength) : new Uint8Array(data);
        collect(state, bytes, this.timestampOffset);
      } catch (error) { /* a failed observation cannot break the player */ }
    }
    return result;
  };

  window.addEventListener("message", (event) => {
    const message = event.data;
    if (event.source !== window || event.origin !== self.origin) return;
    if (message?.type === "jarvis-buffer-resync") {
      // Jarvis missed a piece: the next packet carries the whole window again.
      for (const state of [...captured]) {
        if (!attached(state)) {
          captured.delete(state); // audit 7 #32: never the removed track
          continue;
        }
        if (selected && sources.get(state.source) !== selected) continue;
        state.full = true;
        pending = { state, offset: state.offset };
      }
      if (pending && timer === null) timer = setTimeout(publish, 240);
      return;
    }
    if (message?.type !== "jarvis-buffer-control") return;
    const next = message.active === true;
    const src = typeof message.src === "string" ? message.src : "";
    const changed = selected !== src;
    if ((!next && active) || message.reset) {
      generation += 1;
      for (const state of captured) reset(state);
      pending = null;
      clearTimeout(timer);
      timer = null;
      lastPublished = -Infinity;
    }
    const turnedOn = next && !active;
    active = next;
    selected = src;
    if (next && (turnedOn || changed)) {
      lastStored = [...captured].reverse().find((state) =>
        attached(state) && (!selected || sources.get(state.source) === selected));
    }
    if (next && (turnedOn || changed) && lastStored && captured.has(lastStored) && attached(lastStored)) {
      // audit 7 #31: send the audio the player loaded before captions were turned on
      lastStored.full = true;
      pending = { state: lastStored, offset: lastStored.offset };
      if (timer === null) timer = setTimeout(publish, 240);
    }
  });
})();

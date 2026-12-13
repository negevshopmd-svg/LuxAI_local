// Jarvis film captions - runs in every page and frame (players are often inside an iframe).
// Follows ONE player (the one that last played) through its own events instead of scanning the page.
// While Jarvis shows captions: a report at once on play/pause/seek/buffering/end (grouped within 150 ms) and
// a heartbeat every second while it plays, every 3 s while it is paused. While captions are off, Jarvis is
// only asked (through the extension) every 2 s while a video plays — nothing about the page is sent.
(function () {
  if (window.__jarvisFilmCaptions) return;
  window.__jarvisFilmCaptions = true;

  const MEDIA = /\.(m3u8|mp4|webm|m4v|mov|mkv)$/i;
  const MEDIA_TYPES = /mpegurl|video\/(mp4|webm|x-matroska|quicktime)|audio\/(mp4|mpeg|aac|webm)/i;
  const liveOnly = /(^|\.)(youtube\.com|youtube-nocookie\.com|youtu\.be)$/i.test(location.hostname);
  const discoveryLimit = 7000;
  let preparationLimit = 10000;  // Jarvis says how long the video may wait (setting «Wait for captions»)
  let underrunLimit = 8000;
  let seekLimit = 8000;          // after a jump: until the first phrase there is ready (Jarvis says when)
  const SEEK_JUMP = 10;          // seconds; smaller skips (arrow keys) are never held
  let seekAllowedAt = 0;         // rapid scrubbing holds once, not at every step
  let seekPending = false;
  let lastTime = 0;              // where the followed video was before a jump
  const resources = new Map();
  let observer = null;
  let resourceSnapshot = [];
  let publishedResources = null;

  // Read buffered resource timings on activation, then only inspect new entries.
  function rememberResources(entries) {
    let changed = false;
    for (const entry of entries) {
      const url = entry.name;
      const type = entry.contentType || "";
      if (!/^https?:/i.test(url) || !(MEDIA_TYPES.test(type) || MEDIA.test(new URL(url).pathname))) continue;
      resources.delete(url);
      resources.set(url, { url: url, type: type });
      if (resources.size > 10) resources.delete(resources.keys().next().value);
      changed = true;
    }
    if (changed) resourceSnapshot = [...resources.values()];
  }

  function trackResources(active) {
    if (liveOnly) return; // Jarvis can caption the audio YouTube is already playing.
    if (active && !observer) {
      observer = new PerformanceObserver((list) => {
        if (want) rememberResources(list.getEntries());
      });
      observer.observe({ type: "resource", buffered: true });
    } else if (!active && observer) {
      observer.disconnect();
      observer = null;
      resources.clear();
      resourceSnapshot = [];
      publishedResources = null;
    }
  }

  function newId() {
    return crypto.randomUUID ? crypto.randomUUID() : String(Math.random()).slice(2) + String(Date.now());
  }

  let current = null;     // the followed <video>
  let stalled = false;    // buffering: the time does not move although it is «playing»
  let soon = null;
  let last = 0;
  let want = false;       // Jarvis wants reports now (answered by the extension)
  let doc = newId();      // this document (a new address in the page = a new one)
  let href = location.href;
  let seq = 0;            // reports are numbered: Jarvis ignores a late one
  let session = 0;        // a new source in the player = a new media session
  let audioPacket = null;
  let canPreroll = false;
  let activeTab = false;
  let checkedSession = -1;
  let triedOpening = false;
  let opening = null;
  let retryAfter = 0;
  // Holding the video is limited per page: at most «preparationLimit» in total, however often the player
  // changes its source (a YouTube page plays one ad after another), and never for short videos (ads,
  // previews). A real test held a page for 70 s before this budget.
  const MIN_HELD_DURATION = 60;
  let heldMs = 0;
  let protectedSource = false;
  let gestureUntil = 0;
  let requestedPlayUntil = 0;
  let lastUnderrunPosition = -Infinity;

  function notePlaybackGesture(event) {
    if (event.isTrusted) resumeWhenReady = null; // the user acts: the extension does not press Play for them
    if (!event.isTrusted) return;
    if (opening) gestureUntil = performance.now() + 750;
    else requestedPlayUntil = performance.now() + 2000;
  }
  document.addEventListener("pointerdown", notePlaybackGesture, true);
  document.addEventListener("keydown", (event) => {
    if (["Space", "KeyK", "Enter"].includes(event.code)) notePlaybackGesture(event);
  }, true);

  let holdSerial = 0;
  let resumeWhenReady = null; // a hold ended while the player was loading a new source (audit 6 #5)

  function resumeLater(video) {
    resumeWhenReady = { video, until: performance.now() + 8000 };
  }

  function releaseOpening(resume) {
    if (!opening) return;
    const held = opening;
    opening = null;
    if (held.kind === "start") heldMs += performance.now() - held.started;
    // An underrun is a separate, bounded recovery. Never loop on an unavailable piece.
    retryAfter = performance.now() + (held.kind === "underrun" ? 30000 : 4000);
    if (held.kind === "underrun") lastUnderrunPosition = held.position;
    clearTimeout(held.timeout);
    clearInterval(held.poll);
    // Resumed also when the source changed during the hold: the user pressed Play, the video must go on.
    if (resume && held.video.isConnected && held.video.paused && held.page === location.href) {
      if (held.video.readyState < 2) {
        resumeLater(held.video); // a new source is loading: play() now would be interrupted by the load
      } else {
        // the native player still controls autoplay restrictions; an interrupted play is retried once loaded
        held.video.play().catch(() => resumeLater(held.video));
      }
    }
    soonReport();
  }

  function tryOpening(video, kind = "start") {
    const underrun = kind === "underrun";
    const seek = kind === "seek";
    if (!video || video !== current || opening) return;
    if (underrun && (performance.now() < retryAfter
        || Math.abs(video.currentTime - lastUnderrunPosition) < 15)) return;
    const intentionalClip = performance.now() < requestedPlayUntil && video.duration >= 12 && !video.loop;
    if (seek ? performance.now() < seekAllowedAt : (triedOpening && !underrun)) return;
    if (!canPreroll || !want || !activeTab || document.hidden || video.mediaKeys
        || protectedSource || video.paused || video.seeking || video.ended
        || !(video.duration >= MIN_HELD_DURATION || intentionalClip) || video.duration === Infinity
        || (!video.currentSrc && !video.src) || (video.muted && video.loop)) return;
    if (liveOnly && video.closest?.(".ad-showing")) return; // a YouTube ad: never held
    const budget = seek ? seekLimit
      : underrun ? underrunLimit : preparationLimit - heldMs;
    if (budget < 500) return; // this page has waited enough
    if (seek) seekAllowedAt = performance.now() + 4000;
    else triedOpening = true;
    gestureUntil = 0;
    opening = { video, session, page: location.href, position: video.currentTime, kind, id: ++holdSerial,
                started: performance.now(), limit: budget, preparing: false,
                timeout: setTimeout(() => releaseOpening(true), seek ? budget : Math.min(discoveryLimit, budget)),
                poll: setInterval(() => {
                  if (opening && !opening.video.paused) opening.video.pause();
                  soonReport();
                }, 280) };
    video.pause();
    soonReport();
  }

  function checkPlayer() {
    if (checkedSession === session) return;
    const requested = session;
    checkedSession = requested;
    try {
      chrome.runtime.sendMessage({ type: "jarvis-buffer-check" }, (answer) => {
        if (chrome.runtime.lastError || requested !== session) return;
        want = !!answer?.want;
        activeTab = want;
        if (Number.isFinite(answer?.holdMs)) preparationLimit = Math.max(0, Math.min(30000, answer.holdMs));
        canPreroll = !!answer?.preroll;
        trackResources(want);
        armBufferedAudio();
        tryOpening(current);
      });
    } catch (e) { /* extension was reloaded */ }
  }

  function encode(buffer) {
    const bytes = new Uint8Array(buffer);
    let encoded = "";
    for (let i = 0; i < bytes.length; i += 8192) encoded += String.fromCharCode(...bytes.subarray(i, i + 8192));
    return btoa(encoded);
  }

  // Messages to the page hook go to THIS window's real origin. A sandboxed frame (chatgpt.com embeds one from
  // cdn.platform.openai.com) has the origin "null": posting to its address threw an error in the browser's
  // extension page. The hook cannot run there anyway, so nothing is sent.
  const PAGE_ORIGIN = self.origin;
  function toPage(message) {
    if (!PAGE_ORIGIN || PAGE_ORIGIN === "null") return;
    try {
      window.postMessage(message, PAGE_ORIGIN);
    } catch (e) { /* the page changed its document meanwhile */ }
  }

  function resync() {
    toPage({ type: "jarvis-buffer-resync" });
  }

  function armBufferedAudio(reset = false) {
    const src = current?.currentSrc || current?.src || "";
    if (!/^blob:/i.test(src) && !liveOnly && !reset) return;
    toPage({ type: "jarvis-buffer-control", active: want && activeTab && !document.hidden && !protectedSource,
             src, reset });
  }

  if (liveOnly) checkPlayer();
  if (/^https?:$/.test(location.protocol)) {
    window.addEventListener("message", (event) => {
      const packet = event.data;
      if (!want || document.hidden || protectedSource || event.source !== window || event.origin !== PAGE_ORIGIN
          || packet?.type !== "jarvis-buffer-audio" || !(packet.header instanceof ArrayBuffer)
          || packet.header.byteLength > 32 * 1024 || !Array.isArray(packet.pieces) || packet.pieces.length > 512
          || !["webm", "mp4"].includes(packet.kind) || !Number.isInteger(packet.track)
          || !Number.isInteger(packet.epoch) || !Number.isFinite(packet.offset)) return;
      let total = 0;
      for (const piece of packet.pieces) {
        if (!(piece?.bytes instanceof ArrayBuffer) || !Number.isInteger(piece.n) || !Number.isInteger(piece.from)) return;
        total += piece.bytes.byteLength;
      }
      if (total > 2080 * 1024) return;
      const video = current || document.querySelector("video, audio");
      // Only the followed player, playing from a MediaSource (blob:) whose buffer the hook really read.
      if (!video || video.currentSrc !== packet.src || !/^blob:/i.test(packet.src)) return;
      adopt(video);
      const next = { src: packet.src, kind: packet.kind, track: packet.track, offset: packet.offset,
                     epoch: packet.epoch, full: packet.full === true, header: encode(packet.header),
                     pieces: packet.pieces.map((piece) => [piece.n, piece.from, encode(piece.bytes)]), size: total };
      // A packet not sent yet is merged, never dropped: every piece must reach Jarvis once.
      const old = audioPacket;
      if (old && !next.full && old.src === next.src && old.kind === next.kind && old.track === next.track
          && old.epoch === next.epoch && old.offset === next.offset && old.size + next.size <= 2080 * 1024) {
        next.full = old.full;
        next.pieces = old.pieces.concat(next.pieces);
        next.size += old.size;
      } else if (old && !next.full) {
        resync(); // cannot be merged: Jarvis will ask for (and get) the whole window
      }
      audioPacket = next;
      soonReport();
    });
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) releaseOpening(true);
      armBufferedAudio(document.hidden);
    });
  }

  // Prefer the player's own timed dialogue when it is already available. Never enable
  // a track, request a subtitle URL or change what the player displays.
  function loadedTrack(video) {
    if (!want || !activeTab || document.hidden || protectedSource || video.mediaKeys
        || !Number.isFinite(video.duration) || !video.duration || video.ended) return;
    const now = video.currentTime;
    try {
      const tracks = Array.from(video.textTracks || []).filter((t) =>
        (t.kind === "subtitles" || t.kind === "captions") && t.mode !== "disabled" && t.cues?.length);
      tracks.sort((a, b) => Number(b.mode === "showing") - Number(a.mode === "showing"));
      for (const track of tracks) {
        const list = track.cues;
        let lo = 0, hi = list.length;
        while (lo < hi) {
          const mid = Math.floor((lo + hi) / 2);
          if (list[mid].startTime < now - 30) lo = mid + 1;
          else hi = mid;
        }
        const cues = [];
        let size = 0;
        const limit = Math.min(list.length, lo + 200);
        for (let i = lo; i < limit && cues.length < 40; i++) {
          const cue = list[i];
          if (cue.startTime > now + 60) break;
          if (cue.endTime <= now || cue.endTime - cue.startTime > 30 || typeof cue.text !== "string") continue;
          const text = cue.text.slice(0, 600).replace(/<[^>]*>/g, "").replace(/\s+/g, " ").trim();
          if (!text || text.length > 400) continue;
          size += text.length;
          if (size > 3600) break;
          cues.push([cue.startTime, cue.endTime, text]);
        }
        if (cues.length && cues[0][0] <= now + 12) return { language: track.language || "", cues };
      }
    } catch (error) { /* dynamic track removed, use audio */ }
  }

  function report() {
    soon = null;
    const video = current;
    if (!video || !video.isConnected) return;
    if (location.href !== href) {
      if (opening && opening.page !== location.href) releaseOpening(false);
      href = location.href;
      doc = newId();
      seq = 0;
      heldMs = 0; // a new page (another film) gets its own short wait
    }
    last = Date.now();
    seq += 1;
    const src = video.currentSrc || "";
    const reportDoc = doc;
    const reportSeq = seq;
    const seen = want && resourceSnapshot !== publishedResources ? resourceSnapshot : undefined;
    const track = loadedTrack(video);
    const audio = want && !document.hidden && !protectedSource && audioPacket?.src === src ? audioPacket : undefined;
    audioPacket = null;
    try {
      chrome.runtime.sendMessage({
        type: "jarvis-video",
        doc: doc,
        seq: seq,
        session: session,
        page: location.href,
        visible: document.visibilityState === "visible",
        focused: document.hasFocus(),
        time: video.currentTime,
        paused: video.paused,
        preroll: opening?.video === video,
        holdId: opening?.video === video ? opening.id : 0,
        prerollKind: opening?.video === video ? opening.kind : undefined,
        stalled: stalled,
        ended: video.ended,
        rate: video.playbackRate,
        duration: isFinite(video.duration) ? video.duration : 0,
        src: !liveOnly && /^https?:/i.test(src) ? src : "",
        seen: seen,
        track,
        protected: protectedSource || !!video.mediaKeys,
        live: video.duration === Infinity,
        buffer: audio && { kind: audio.kind, track: audio.track, offset: audio.offset, epoch: audio.epoch,
                           full: audio.full, header: audio.header, pieces: audio.pieces },
      }, (answer) => {
        void chrome.runtime.lastError; // no answer (the extension restarted): nothing to do
        if (doc !== reportDoc || seq !== reportSeq) return;
        want = !!(answer && answer.want);
        canPreroll = !!answer?.preroll;
        activeTab = !!answer?.active;
        if (Number.isFinite(answer?.holdMs)) preparationLimit = Math.max(0, Math.min(30000, answer.holdMs));
        if (Number.isFinite(answer?.underrunMs)) underrunLimit = Math.max(0, Math.min(15000, answer.underrunMs));
        if (Number.isFinite(answer?.seekMs)) seekLimit = Math.max(0, Math.min(15000, answer.seekMs));
        // An answer about another hold (the position before a jump) never ends or extends this one.
        const forThisHold = opening && answer?.holdId === opening.id;
        if (forThisHold && answer?.openingPreparing && !opening.preparing) {
          opening.preparing = true;
          if (opening.kind === "start") opening.limit = Math.max(0, preparationLimit - heldMs);
          clearTimeout(opening.timeout);
          opening.timeout = setTimeout(() => releaseOpening(true),
                                       Math.max(0, opening.limit - (performance.now() - opening.started)));
        }
        // «Never pause the video» (no preroll any more) releases a running hold at once (audit 6 #6).
        if (opening && ((forThisHold && answer?.openingReady) || !want || !activeTab || !canPreroll
                        || video.duration === Infinity)) {
          releaseOpening(true);
        } else if (!opening) {
          tryOpening(video, answer?.underrun === true ? "underrun" : "start");
        }
        if (answer?.needFull) resync();
        if (answer?.needSeen) publishedResources = null;
        else if (want && seen) publishedResources = seen;
        trackResources(want);
        armBufferedAudio();
      });
    } catch (e) { /* the extension was reloaded: this page needs a refresh */ }
  }

  function soonReport() {
    if (!soon) soon = setTimeout(report, 150);
  }

  function adopt(video) {
    if (video !== current) {
      releaseOpening(true);
      current = video;
      session += 1; // another player element
      triedOpening = false;
      lastUnderrunPosition = -Infinity;
      protectedSource = false;
      stalled = false;
      checkPlayer();
      armBufferedAudio();
    }
  }

  function isPlayer(element) {
    return element instanceof HTMLVideoElement || (liveOnly && element instanceof HTMLAudioElement);
  }

  function follow(event) {
    const video = event.target;
    if (!isPlayer(video)) return;
    if (event.type === "playing" || event.type === "play") adopt(video);
    else if (!current && (event.type === "loadstart" || video.readyState > 0)) adopt(video);
    if (video !== current) return;
    if (event.type === "loadstart" || event.type === "emptied") {
      const starting = opening && event.type === "loadstart" && opening.page === location.href
          && Math.abs(video.currentTime - opening.position) < 0.8;
      if (!starting) releaseOpening(true);
      session += 1; // a new source (blob players too)
      if (starting) opening.session = session; // play can arrive before the first loadstart
      triedOpening = !!starting;
      lastUnderrunPosition = -Infinity;
      protectedSource = false;
      if (event.type === "loadstart") checkPlayer();
    }
    if ((event.type === "canplay" || event.type === "loadeddata") && resumeWhenReady?.video === video) {
      const pending = resumeWhenReady;
      resumeWhenReady = null;
      if (performance.now() < pending.until && video.paused && !opening) video.play().catch(() => {});
    }
    if (event.type === "encrypted") {
      protectedSource = true;
      audioPacket = null;
      releaseOpening(true);
      armBufferedAudio(true);
    }
    if (event.type === "play" || event.type === "playing") {
      if (opening) {
        if (performance.now() < gestureUntil) releaseOpening(false);
        else video.pause(); // a player's automatic retry must not cancel preparation
      } else if (event.type === "play") {
        tryOpening(video);
      }
    }
    if (event.type === "seeking") {
      if (!opening || performance.now() < gestureUntil || Math.abs(video.currentTime - opening.position) > 0.8) {
        releaseOpening(true);
        audioPacket = null;
        // A seek inside the existing buffer may never cause another append.
        // Resend it with its timestamps so Jarvis can prepare the destination.
        armBufferedAudio();
        if (want && activeTab && !protectedSource && /^blob:/i.test(video.currentSrc)) resync();
      }
      stalled = true;
      // A real jump (the user or YouTube moved to another minute): once the player plays there, it waits a
      // moment until Jarvis has the first phrase of the new place ready.
      if (Math.abs(video.currentTime - lastTime) >= SEEK_JUMP) seekPending = true;
    }
    if (seekPending && (event.type === "seeked" || event.type === "playing") && !video.paused && !video.seeking) {
      seekPending = false;
      tryOpening(video, "seek");
    }
    if (event.type === "pause" && !opening) seekPending = false; // paused by the user: nothing to wait for
    if (event.type === "waiting" || event.type === "stalled") stalled = true;
    if (event.type === "playing" || event.type === "seeked" || event.type === "pause") stalled = false;
    if (want || event.type === "playing") soonReport();
  }

  // A video that started before this script loaded: adopted at its next time update (cheap: only while
  // nothing is followed yet).
  document.addEventListener("timeupdate", (event) => {
    if (event.target === current && !current.seeking) {
      if (stalled && !current.paused && current.currentTime > lastTime) {
        stalled = false; // "stalled" can mean slow network while buffered video still plays
        if (want) soonReport();
      }
      lastTime = current.currentTime;
    }
    if (!current && isPlayer(event.target) && !event.target.paused) {
      adopt(event.target);
      soonReport();
    }
  }, true);

  // Media events do not bubble, but the capture phase on the document sees them.
  for (const name of ["play", "playing", "pause", "seeking", "seeked", "ratechange", "loadedmetadata", "loadstart",
                      "waiting", "stalled", "ended", "emptied", "encrypted", "canplay", "loadeddata"]) {
    document.addEventListener(name, follow, true);
  }
  // Back/forward restored this page from the browser's memory: it is a NEW document for Jarvis (the old one
  // was closed when the page was hidden), and the player's state is sent again at once (audit 5 #2).
  window.addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    doc = newId();
    seq = 0;
    href = location.href;
    soonReport();
  });
  // The page goes away (navigation, closed tab): its document is closed at once.
  window.addEventListener("pagehide", () => {
    releaseOpening(false);
    trackResources(false);
    want = false;
    armBufferedAudio(true);
    try {
      chrome.runtime.sendMessage({ type: "jarvis-bye", doc: doc }, () => void chrome.runtime.lastError);
    } catch (e) { /* extension reloaded */ }
  });
  setInterval(() => {
    const video = current;
    if (!video || !video.isConnected) return;
    let every = video.paused ? 3000 : 1000;
    if (!want) {
      if (video.paused) return; // captions off and nothing plays: silence
      every = 2000;
    }
    if (Date.now() - last >= every) report();
  }, 1000);
})();

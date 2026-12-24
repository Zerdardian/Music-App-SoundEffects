// Sound effects – Stream Deck plugin.
// Runs inside the Stream Deck app. It talks to the Music Player app through the app's local control server
// (the plugin Sound effects answers there, see deck.py in Sound effects), and draws every key and touch strip itself.

const API = "http://127.0.0.1:8765/api/";
const PREFIX = "com.musicplayer.soundeffects.";
const POLL_MS = 500;

const ACCENT = "#1db954", ORANGE = "#e8813a", BG = "#181a20", PANEL = "#22252d", FG = "#ffffff",
      MUTED = "#8a8f9c", DIM = "#555a66", RED = "#ff6b6b";
const ICON_FONT = '"Segoe Fluent Icons", "Segoe MDL2 Assets"';
const TEXT_FONT = '"Segoe UI", system-ui, sans-serif';
const G = {
  bell: "\uEA8F", stop: "\uE71A", volUp: "\uE995", volDown: "\uE993", mute: "\uE74F", viewers: "\uE716", again: "\uE72C",
  note: "\uEC4F", random: "\uF158", board: "\uE8D6",
};
const MUSIC = { same: "As it is", "70": "Music 70%", "40": "Music 40%", "15": "Music 15%", pause: "Music paused" };

let ws = null;
const actions = new Map();  // context -> { kind, settings, controller, image, feedback, ... }
let state = null;           // the whole state of the app; null while it can't be reached
let pollTimer = null, polling = false;
const sounds = { list: null, wanted: null, items: {}, all: [], groups: [] };   // of the plugin: "sound:id" / "group:name" -> { name, color }

const fx = () => (state && state.plugins && state.plugins.soundeffects) || null;
const stills = {};          // the first picture of a sound's video: id -> Image (see still())

// The picture of a sound with a video, once it's loaded; null until then, or without one.
function still(item) {
  if (!item || !item.still) return null;
  let image = stills[item.id];
  if (!image || image.src !== item.still) {
    image = stills[item.id] = new Image();
    image.onload = () => { for (const context of actions.keys()) render(context); };
    image.src = item.still;
  }
  return image.complete && image.naturalWidth ? image : null;
}

// A key with the picture of its video: the picture fills it, the name is over the bottom, a green frame while it plays.
function drawStill(image, item, playing) {
  const [c, g] = canvas(144);
  const scale = Math.max(144 / image.naturalWidth, 144 / image.naturalHeight), w = image.naturalWidth * scale, h = image.naturalHeight * scale;
  g.drawImage(image, (144 - w) / 2, (144 - h) / 2, w, h);
  const shade = g.createLinearGradient(0, 64, 0, 144);
  shade.addColorStop(0, "rgba(0,0,0,0)");
  shade.addColorStop(1, "rgba(0,0,0,.85)");
  g.fillStyle = shade;
  g.fillRect(0, 64, 144, 80);
  g.fillStyle = item.color || DIM;
  g.fillRect(0, 0, 8, 144);
  let lines = [], size = 21;
  for (; size >= 15; size -= 2) {
    g.font = `600 ${size}px ${TEXT_FONT}`;
    lines = wrap(g, item.name, 124, 2);
    if (!lines.some((l) => l.endsWith("…"))) break;
  }
  g.fillStyle = FG;
  g.shadowColor = "rgba(0,0,0,.9)";
  g.shadowBlur = 4;
  lines.forEach((line, i) => g.fillText(line, 76, 144 - 16 - (lines.length - 1 - i) * (size + 3)));
  g.shadowBlur = 0;
  if (playing) {
    g.strokeStyle = ACCENT;
    g.lineWidth = 8;
    g.strokeRect(4, 4, 136, 136);
    g.fillStyle = ACCENT;
    g.font = `26px ${ICON_FONT}`;
    g.fillText(G.volUp, 118, 26);
  }
  return c.toDataURL("image/png");
}

// ------------------------------------------------------------ Stream Deck
function send(event, context, payload) {
  if (!ws || ws.readyState !== WebSocket.OPEN) return;
  const msg = { event };
  if (context) msg.context = context;
  if (payload !== undefined) msg.payload = payload;
  ws.send(JSON.stringify(msg));
}

function log(message) { send("logMessage", null, { message: "[Sound effects] " + message }); }

// Called by the Stream Deck app when it loads the plugin.
function connectElgatoStreamDeckSocket(port, pluginUUID, registerEvent) {
  ws = new WebSocket("ws://127.0.0.1:" + port);
  ws.onopen = () => ws.send(JSON.stringify({ event: registerEvent, uuid: pluginUUID }));
  ws.onmessage = (e) => {
    try { onMessage(JSON.parse(e.data)); } catch (err) { log("error: " + err); }
  };
}

function onMessage({ event, action, context, payload }) {
  const a = actions.get(context);
  switch (event) {
    case "willAppear":
      actions.set(context, {
        kind: action.slice(PREFIX.length), settings: (payload && payload.settings) || {},
        controller: payload && payload.controller, image: null, feedback: null,
        index: 0, queued: 0, inflight: 0, busy: false, hold: null,
      });
      render(context);
      updatePolling();
      break;
    case "willDisappear":
      if (a) stopHold(a);
      actions.delete(context);
      updatePolling();
      break;
    case "didReceiveSettings":
      if (a) {
        a.settings = payload.settings || {};
        a.image = a.feedback = null;
        a.index = 0;
        render(context);
      }
      break;
    case "keyDown": if (a) keyDown(context, a); break;
    case "keyUp": if (a) stopHold(a); break;
    case "dialRotate": if (a) dialRotate(context, a, payload.ticks); break;
    case "dialDown": if (a) dialPress(context, a); break;
    case "touchTap": if (a) touchTap(context, a, payload.hold); break;
  }
}

// ------------------------------------------------------------ the app
async function api(command, params, method = "POST") {
  const query = params ? "?" + new URLSearchParams(params) : "";
  const abort = new AbortController();
  const timer = setTimeout(() => abort.abort(), 2500);
  try {
    const r = await fetch(API + command + query, { method, signal: abort.signal, cache: "no-store" });
    const data = await r.json();
    return { ok: r.ok && data.ok !== false, data };
  } catch (err) {
    return { ok: false, offline: true };
  } finally {
    clearTimeout(timer);
  }
}

async function fxDo(context, params) {
  const r = await api("plugin/soundeffects", params);
  if (r.ok) {
    applyState(r.data.state);
  } else {
    send("showAlert", context);
    if (r.offline) applyState(null);
    else if (r.data && r.data.error) log(params.do + ": " + r.data.error);
  }
  return r;
}

async function poll() {
  if (polling) return;
  polling = true;
  try {
    const r = await api("state", null, "GET");
    applyState(r.ok ? r.data.state : null);
  } finally {
    polling = false;
  }
}

function updatePolling() {
  if (actions.size && !pollTimer) {
    pollTimer = setInterval(poll, POLL_MS);
    poll();
  } else if (!actions.size && pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

function applyState(s) {
  state = s || null;
  loadSounds();
  for (const context of actions.keys()) render(context);
}

// The names and colours of the sounds, again when that list changes in the app.
async function loadSounds() {
  const now = fx();
  if (!now || now.list === sounds.wanted) return;
  const list = sounds.wanted = now.list;
  const r = await api("read/soundeffects", null, "GET");
  if (!r.ok) { if (sounds.wanted === list) sounds.wanted = null; return; }
  sounds.items = {};
  for (const s of r.data.sounds) sounds.items["sound:" + s.id] = s;
  for (const g of r.data.groups) sounds.items["group:" + g.name] = g;
  sounds.all = r.data.sounds;
  sounds.groups = r.data.groups;
  sounds.list = list;
  for (const context of actions.keys()) render(context);
}

// ------------------------------------------------------------ keys
function keyDown(context, a) {
  const s = a.settings, now = fx();
  switch (a.kind) {
    case "sound": {
      if (!s.what) return send("showAlert", context);
      const volume = s.volume || "100";
      const id = s.what.startsWith("sound:") ? s.what.slice(6) : "";
      if (id && now && now.playing.includes(id)) {           // pressed again while it plays
        const again = s.again || "stop";
        if (again === "stop") return fxDo(context, { do: "stopone", id });
        return fxDo(context, { do: "play", what: s.what, volume, again: again === "again" ? "1" : "0" });
      }
      return fxDo(context, { do: "play", what: s.what, volume });
    }
    case "stop": return fxDo(context, { do: "stop" });
    case "volume": {
      const mode = s.mode || "up";
      if (mode === "mute") return fxDo(context, { do: "mute" });
      const change = (mode === "down" ? -1 : 1) * step(s.step, 5);
      fxDo(context, { do: "volume", change });
      a.hold = setTimeout(() => {
        a.hold = setInterval(() => fxDo(context, { do: "volume", change }), 150);
      }, 400);
      return;
    }
    case "viewers": return fxDo(context, { do: "viewers" });
    case "again": return fxDo(context, { do: "again" });
    case "music": return fxDo(context, s.to && s.to !== "next" ? { do: "music", to: s.to } : { do: "music" });
  }
}

function stopHold(a) {
  if (a.hold) { clearTimeout(a.hold); clearInterval(a.hold); a.hold = null; }
}

function step(value, fallback) {
  const n = Number(value);
  return n > 0 ? n : fallback;
}

// ------------------------------------------------------------ dials
function boardItems(a) {
  const group = a.settings.group || "";
  const list = sounds.all.filter((s) => !group || (s.groups || [s.group]).includes(group));     // (a sound can be in more than one group)
  return a.settings.order === "az" ? [...list].sort((x, y) => x.name.localeCompare(y.name)) : list;
}

function dialRotate(context, a, ticks) {
  if (a.kind === "volumedial") {
    a.queued += ticks * step(a.settings.step, 2);
    render(context);
    sendVolume(context, a);
    return;
  }
  const items = boardItems(a);
  if (!items.length) return;
  a.index = ((a.index + ticks) % items.length + items.length) % items.length;
  a.turned = Date.now();
  render(context);
}

async function sendVolume(context, a) {
  if (a.busy) return;
  a.busy = true;
  try {
    while (a.queued) {
      const change = a.queued;
      a.queued = 0;
      a.inflight = change;
      const r = await api("plugin/soundeffects", { do: "volume", change });
      a.inflight = 0;
      if (r.ok) applyState(r.data.state);
    }
  } finally {
    a.busy = false;
    a.queued = a.inflight = 0;
    render(context);
  }
}

function dialPress(context, a) {
  if (a.kind === "volumedial") return fxDo(context, { do: "stop" });
  const it = boardItems(a)[a.index];
  if (!it) return send("showAlert", context);
  a.turned = 0;
  fxDo(context, { do: "play", what: "sound:" + it.id });
}

function touchTap(context, a, hold) {
  if (a.kind === "volumedial" || hold) return fxDo(context, { do: "stop" });
  dialPress(context, a);
}

// ------------------------------------------------------------ drawing
function render(context) {
  const a = actions.get(context);
  if (!a) return;
  const draw = DRAW[a.kind];
  if (draw) draw(context, a);
}

function setImage(context, a, url) {
  if (a.image === url) return;
  a.image = url;
  send("setImage", context, { image: url, target: 0 });
}

function setFeedback(context, a, payload) {
  const key = JSON.stringify(payload);
  if (a.feedback === key) return;
  a.feedback = key;
  send("setFeedback", context, payload);
}

function canvas(w, h = w) {
  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const g = c.getContext("2d");
  g.textAlign = "center";
  g.textBaseline = "middle";
  return [c, g];
}

function ellipsize(g, text, maxWidth) {
  text = String(text);
  if (g.measureText(text).width <= maxWidth) return text;
  while (text.length > 1 && g.measureText(text + "…").width > maxWidth) text = text.slice(0, -1);
  return text.trimEnd() + "…";
}

function wrap(g, text, maxWidth, maxLines) {
  const lines = [];
  let line = "";
  for (const word of String(text).split(/\s+/).filter(Boolean)) {
    const tryLine = line ? line + " " + word : word;
    if (!line || g.measureText(tryLine).width <= maxWidth) line = tryLine;
    else { lines.push(line); line = word; }
  }
  if (line) lines.push(line);
  if (lines.length > maxLines) lines.splice(maxLines - 1, lines.length, lines.slice(maxLines - 1).join(" "));
  return lines.map((l) => ellipsize(g, l, maxWidth));
}

function drawKey({ glyph, color = FG, label, labelColor = MUTED }) {
  const [c, g] = canvas(144);
  g.fillStyle = BG;
  g.fillRect(0, 0, 144, 144);
  if (!state) { color = DIM; label = "Player closed"; labelColor = MUTED; }
  else if (!fx()) { color = DIM; label = "Plugin is off"; labelColor = MUTED; }
  g.fillStyle = color;
  g.font = `${label ? 60 : 70}px ${ICON_FONT}`;
  const y = label ? 56 : 72;
  g.fillText(glyph, 72, y);
  if (label) {
    for (const size of [21, 19, 17]) {
      g.font = `600 ${size}px ${TEXT_FONT}`;
      if (g.measureText(label).width <= 132) break;
    }
    g.fillStyle = labelColor;
    g.fillText(ellipsize(g, label, 132), 72, 118);
  }
  return c.toDataURL("image/png");
}

const key = (ctx, a, look) => setImage(ctx, a, drawKey(look));

const DRAW = {
  sound: (ctx, a) => {
    const what = a.settings.what, now = fx();
    if (!state || !now) return key(ctx, a, { glyph: G.bell });
    if (!what) return key(ctx, a, { glyph: G.bell, label: "Pick one", labelColor: RED });
    const random = !what.startsWith("sound:"), item = sounds.items[what];
    const label = what === "all" ? "Random sound" : item ? (random ? "Random · " + item.name : item.name) : sounds.list === null ? "…" : "It's gone";
    const playing = !random && now.playing.includes(what.slice(6));
    const picture = !random && still(item);
    if (picture) return setImage(ctx, a, drawStill(picture, item, playing));
    // The name is what tells sounds apart: large, with the colour of its group at the side.
    const [c, g] = canvas(144);
    g.fillStyle = playing ? PANEL : BG;
    g.fillRect(0, 0, 144, 144);
    g.fillStyle = (item && item.color) || DIM;
    g.fillRect(0, 0, 8, 144);
    g.fillStyle = playing ? ACCENT : item || what === "all" ? MUTED : RED;
    g.font = `30px ${ICON_FONT}`;
    g.fillText(playing ? G.volUp : random ? G.random : G.bell, 76, 30);
    let lines = [], size = 25;
    for (; size >= 17; size -= 2) {
      g.font = `600 ${size}px ${TEXT_FONT}`;
      lines = wrap(g, label, 122, 3);
      if (!lines.some((l) => l.endsWith("…"))) break;
    }
    g.fillStyle = playing ? ACCENT : item || what === "all" ? FG : RED;
    lines.forEach((line, i) => g.fillText(line, 76, 92 + (i - (lines.length - 1) / 2) * (size + 4)));
    setImage(ctx, a, c.toDataURL("image/png"));
  },

  stop: (ctx, a) => {
    const now = fx(), on = now && now.busy;
    key(ctx, a, { glyph: G.stop, color: on ? RED : FG, labelColor: on ? FG : MUTED,
                  label: on && now.waiting ? `${now.waiting} waiting` : "Stop sounds" });
  },

  volume: (ctx, a) => {
    const now = fx(), mode = a.settings.mode || "up", muted = now && now.muted;
    const glyph = mode === "mute" ? (muted ? G.mute : G.volUp) : mode === "down" ? G.volDown : G.volUp;
    key(ctx, a, { glyph, color: muted ? RED : FG, label: now ? (muted ? "Sounds muted" : `Sounds · ${now.volume}%`) : "Sounds",
                  labelColor: muted ? RED : MUTED });
  },

  viewers: (ctx, a) => {
    const on = fx() && fx().viewers;
    key(ctx, a, { glyph: G.viewers, color: on ? ACCENT : RED, label: on ? "Viewers: on" : "Viewers: off", labelColor: on ? ACCENT : RED });
  },

  again: (ctx, a) => {
    const last = fx() && fx().last;
    key(ctx, a, { glyph: G.again, color: last ? FG : DIM, label: last ? last[1] : "Nothing yet" });
  },

  music: (ctx, a) => {
    const now = fx();
    key(ctx, a, { glyph: G.note, color: now && now.music === "pause" ? RED : FG, label: now ? MUSIC[now.music] || now.music : "Music" });
  },

  volumedial: (ctx, a) => {
    const [c, g] = canvas(72);
    const now = fx();
    g.fillStyle = now ? (now.muted ? RED : FG) : DIM;
    g.font = `44px ${ICON_FONT}`;
    g.fillText(now && now.muted ? G.mute : G.bell, 36, 37);
    const volume = now ? Math.max(0, Math.min(100, now.volume + a.queued + a.inflight)) : 0;
    setFeedback(ctx, a, { title: "Sound effects", icon: c.toDataURL("image/png"), indicator: { value: volume },
                          value: !state ? "Player closed" : !now ? "Plugin is off" : now.muted ? "Muted" : `${volume}%` });
  },

  boarddial: (ctx, a) => {
    const [c, g] = canvas(200, 100);
    g.fillStyle = BG;
    g.fillRect(0, 0, 200, 100);
    const now = fx(), items = boardItems(a);
    g.textAlign = "left";
    if (!state || !now) {
      g.fillStyle = FG;
      g.font = `600 16px ${TEXT_FONT}`;
      g.fillText("Soundboard", 14, 40);
      g.fillStyle = MUTED;
      g.font = `14px ${TEXT_FONT}`;
      g.fillText(!state ? "Player closed" : "Plugin is off", 14, 62);
    } else if (now.now && Date.now() - (a.turned || 0) > 3000) {
      // What plays, while the dial isn't turned.
      const p = now.now;
      g.fillStyle = p.color || DIM;
      g.fillRect(0, 0, 6, 100);
      g.fillStyle = ACCENT;
      g.font = `700 11px ${TEXT_FONT}`;
      g.fillText("PLAYING", 14, 14);
      g.font = `700 18px ${TEXT_FONT}`;
      g.fillText(ellipsize(g, p.name, 178), 14, 38);
      g.fillStyle = "rgba(255,255,255,0.18)";
      g.fillRect(14, 58, 176, 4);
      g.fillStyle = ACCENT;
      g.fillRect(14, 58, Math.round(176 * Math.min(1, p.length ? p.at / p.length : 0)), 4);
      g.fillStyle = MUTED;
      g.font = `11px ${TEXT_FONT}`;
      g.fillText((now.waiting ? `+ ${now.waiting} waiting · ` : "") + "hold: stop all", 14, 88);
    } else if (!items.length) {
      g.fillStyle = MUTED;
      g.font = `14px ${TEXT_FONT}`;
      g.fillText(sounds.list === null ? "…" : "No sounds here yet", 14, 50);
    } else {
      const i = Math.min(a.index, items.length - 1), it = items[i];
      const prev = items[(i - 1 + items.length) % items.length], next = items[(i + 1) % items.length];
      g.fillStyle = it.color || DIM;
      g.fillRect(0, 0, 6, 100);
      g.fillStyle = it.color || MUTED;
      g.font = `700 11px ${TEXT_FONT}`;
      g.fillText(ellipsize(g, (it.group || "No group").toUpperCase(), 178), 14, 14);
      g.fillStyle = FG;
      g.font = `700 18px ${TEXT_FONT}`;
      g.fillText(ellipsize(g, it.name, 178), 14, 36);
      g.fillStyle = MUTED;
      g.font = `11px ${TEXT_FONT}`;
      if (items.length > 1) g.fillText(ellipsize(g, `${it.length ? Math.round(it.length) + " s · " : ""}‹ ${prev.name} · ${next.name} ›`, 178), 14, 58);
      g.fillText(`${i + 1} of ${items.length}`, 14, 88);
      g.textAlign = "right";
      g.fillText("press: play", 192, 88);
    }
    setFeedback(ctx, a, { canvas: c.toDataURL("image/png") });
  },
};

// The soundboard shows what plays, and its progress.
setInterval(() => { for (const [context, a] of actions) if (a.kind === "boarddial") render(context); }, 500);

if (document.fonts && document.fonts.load) {
  document.fonts.load(`40px ${ICON_FONT}`, G.bell).then(() => {
    for (const a of actions.values()) a.image = a.feedback = null;
    for (const context of actions.keys()) render(context);
  }).catch(() => {});
}

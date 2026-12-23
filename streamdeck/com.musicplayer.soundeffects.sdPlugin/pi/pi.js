// Settings panel shown in the Stream Deck app when one of the plugin's keys or dials is selected.

const API = "http://127.0.0.1:8765/api/";
let ws = null, uuid = null, kind = "", settings = {};
let data = null;  // the sounds and groups (read/soundeffects); null until loaded

const HELP = {
  sound: "Plays one of your sounds, or a random one. Add sounds in the app: the Tools panel › Sound effects.",
  stop: "Stops the sound effects that play or wait. Viewers whose sound was still waiting get their channel points back; Bits stay.",
  volume: "Volume up, down or mute, for the sounds only. Hold the key to keep changing it.",
  viewers: "Pauses the sound rewards, Power-ups and commands of your viewers (on Twitch too), and opens them again. Your own keys keep working.",
  again: "Plays the last sound once more, whoever played it.",
  music: "What the music does while a sound plays. Press: the next choice, or always the one chosen here.",
  volumedial: "Turn for the volume of the sounds. Press the dial or tap the screen: stop them.",
  boarddial: "Turn through your sounds. Press or tap: play it. Hold the screen: stop everything. While a sound plays, the screen shows it.",
};

const FIELDS = {
  sound: [
    { key: "what", label: "Sound", lists: "sounds", pick: "Choose a sound…" },
    { key: "again", label: "Press again", def: "stop", only: (s) => String(s.what || "").startsWith("sound:"),
      options: [["stop", "Stop it"], ["again", "Play it again"], ["more", "One more"]] },
    { key: "volume", label: "Volume", def: "100", options: [["100", "As the sound is"], ["75", "75%"], ["50", "50%"], ["25", "25%"]] },
  ],
  volume: [
    { key: "mode", label: "Button", def: "up", options: [["up", "Volume up"], ["down", "Volume down"], ["mute", "Mute / unmute"]] },
    { key: "step", label: "Step (%)", def: 5, number: [1, 25] },
  ],
  music: [
    { key: "to", label: "Press", def: "next",
      options: [["next", "The next choice"], ["same", "Stays as it is"], ["70", "A little softer, 70%"], ["40", "Softer, 40%"],
                ["15", "Very soft, 15%"], ["pause", "Paused"]] },
  ],
  volumedial: [{ key: "step", label: "Step per click", def: 2, number: [1, 10] }],
  boarddial: [
    { key: "group", label: "Sounds", def: "", lists: "groups", options: [["", "All sounds"]] },
    { key: "order", label: "Order", def: "player", options: [["player", "As in the player"], ["az", "A to Z"]] },
  ],
};

// Called by the Stream Deck app when it opens this panel.
function connectElgatoStreamDeckSocket(port, inUUID, registerEvent, info, actionInfo) {
  uuid = inUUID;
  const action = JSON.parse(actionInfo);
  kind = action.action.split(".").pop();
  settings = (action.payload && action.payload.settings) || {};
  ws = new WebSocket("ws://127.0.0.1:" + port);
  ws.onopen = () => ws.send(JSON.stringify({ event: registerEvent, uuid }));
  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.event === "didReceiveSettings") {
      settings = msg.payload.settings || {};
      build();
    }
  };
  document.getElementById("help").textContent = HELP[kind] || "";
  build();
  refresh();
}

function save() {
  if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ event: "setSettings", context: uuid, payload: settings }));
}

function groupsOf(name) {
  if (!data) return [];
  if (name === "sounds") {
    return [["Random", [["all", "Any sound"], ...data.groups.map((g) => ["group:" + g.name, "One of " + g.name])]],
            ["Sounds", data.sounds.map((s) => ["sound:" + s.id, s.name])]];
  }
  if (name === "groups") return [["Groups", data.groups.map((g) => [g.name, g.name])]];
  return [];
}

function build() {
  const box = document.getElementById("fields");
  box.textContent = "";
  for (const f of FIELDS[kind] || []) {
    if (f.only && !f.only(settings)) continue;
    const row = document.createElement("div");
    row.className = "item";
    const label = document.createElement("div");
    label.className = "label";
    label.textContent = f.label;
    const field = document.createElement("div");
    field.className = "field";
    row.append(label, field);
    const value = String(settings[f.key] ?? f.def ?? "");

    if (f.number) {
      const input = document.createElement("input");
      input.type = "number";
      [input.min, input.max] = f.number;
      input.value = value;
      input.onchange = () => {
        const n = Math.max(f.number[0], Math.min(f.number[1], Math.round(Number(input.value) || f.def)));
        input.value = n;
        settings[f.key] = n;
        save();
      };
      field.append(input);
    } else {
      const select = document.createElement("select");
      const add = (parent, val, text) => {
        const o = document.createElement("option");
        o.value = val;
        o.textContent = text;
        parent.append(o);
      };
      if (f.pick) add(select, "", f.pick);
      for (const [val, text] of f.options || []) add(select, val, text);
      for (const [title, items] of groupsOf(f.lists)) {
        const group = document.createElement("optgroup");
        group.label = title;
        for (const [val, text] of items) add(group, val, text);
        select.append(group);
      }
      // Keep a saved choice while the app is closed (or after it was removed).
      if (value && ![...select.options].some((o) => o.value === value)) {
        add(select, value, data ? "One that's gone" : settings.name || "Your sound");
      }
      select.value = value;
      select.onchange = () => {
        settings[f.key] = select.value;
        if (f.lists === "sounds") settings.name = select.value ? select.selectedOptions[0].textContent : "";
        save();
        build();
      };
      field.append(select);
      if (f.lists) {
        const btn = document.createElement("button");
        btn.textContent = "↻";
        btn.title = "Reload the list from the app";
        btn.onclick = refresh;
        field.append(btn);
      }
    }
    box.append(row);
  }
}

async function refresh() {
  const status = document.getElementById("status");
  try {
    const r = await fetch(API + "read/soundeffects", { cache: "no-store" });
    const answer = await r.json();
    if (!r.ok || answer.ok === false) {
      data = null;
      status.className = "err";
      status.textContent = "Turn on the plugin Sound effects in the app: Settings › Plugins › Downloaded.";
    } else {
      data = answer;
      status.className = "ok";
      status.textContent = "✓ Connected to Music Player · Sound effects is on";
    }
  } catch (err) {
    data = null;
    status.className = "err";
    status.textContent = "Can't reach Music Player. Start the app and make sure Settings › Allow Stream Deck control is on.";
  }
  build();
}

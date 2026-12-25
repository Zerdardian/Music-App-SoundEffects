"""The Stream Deck: what the keys and dials of the plugin “Sound effects” for the Stream Deck do and show.

The Stream Deck plugin talks to the player (its local server, see the player's control/remote.py), and the player
hands these over:
  state()          in every state the Stream Deck asks for: small, the keys draw from it
  read(params)     the sounds and groups, for the settings of a key and for the soundboard dial
  act(params)      a key or dial was used: params["do"] says what (see ACTS)

The plugin for the Stream Deck comes with Sound effects (streamdeck/), and Settings › Sound installs it. The keys of the
music plugin 1.8 (play, stop and volume) keep working.
"""

import base64
import io
import os

from . import video
from .settings import MUSIC
from .sounds import groups_of
from .video import on_black

ACTS = ("play", "stop", "stopone", "volume", "mute", "again", "viewers", "music")


class Deck:
    def __init__(self, plugin):
        self.plugin = plugin
        self._number, self._known = 0, None     # goes up when the list of sounds is different
        self._stills = {}                       # the first picture of a video: its file -> a small JPEG as a data: link, or ""

    # ------------------------------------------------------------ what the keys show
    def state(self):
        plugin, line, settings = self.plugin, self.plugin.line, self.plugin.settings
        sounds = plugin.sounds
        known = [(s["id"], s["name"], s["group"], s.get("also", []), video.still_of(s)) for s in sounds.all] + [(g["name"], g["color"]) for g in sounds.groups]
        if known != self._known:
            self._known = known
            self._number += 1
        last = sounds.get(plugin.last_played) if plugin.last_played else None
        playing = next((n for n in line.now if n.sound["id"]), None)      # (not a part that's listened to in the Cutter)
        return {
            "list": self._number, "playing": [n.sound["id"] for n in line.now], "waiting": len(line.waiting), "busy": line.busy,
            "volume": round(settings["volume"] * 100), "muted": settings.get("unmute") is not None and settings["volume"] == 0,
            "viewers": not settings["viewers_off"], "music": settings["music"], "music_name": MUSIC.get(settings["music"], ""),
            "last": [last["id"], last["name"]] if last else None,
            "now": {"id": playing.sound["id"], "name": playing.sound["name"], "color": sounds.color(playing.sound) or "",
                    "group": playing.sound["group"], "at": round(playing.voice.position, 1), "length": round(playing.voice.length, 1)}
            if playing is not None else None,
        }

    # ------------------------------------------------------------ the lists
    def read(self, params):
        sounds = self.plugin.sounds
        return {"sounds": [{"id": s["id"], "name": s["name"], "group": s["group"], "groups": groups_of(s), "color": sounds.color(s) or "",
                            "length": s.get("length", 0), "still": self._still(s)} for s in sounds.all],
                "groups": [{"name": g["name"], "color": g["color"]} for g in sounds.groups]}

    def _still(self, sound):
        """The first picture of its video for its key (a JPEG, 144 high), or ""."""
        file = video.still_of(sound)
        if not file:
            return ""
        if file not in self._stills:
            self._stills[file] = ""
            try:
                from PIL import Image
                with Image.open(os.path.join(self.plugin.api.data_dir, file)) as image:
                    image = on_black(image)
                    image.thumbnail((256, 144))
                    out = io.BytesIO()
                    image.save(out, "JPEG", quality=82)
                self._stills[file] = "data:image/jpeg;base64," + base64.b64encode(out.getvalue()).decode()
            except Exception:
                pass
        return self._stills[file]

    # ------------------------------------------------------------ doing it
    def act(self, params):
        do = params.get("do", "")
        if do not in ACTS:
            return {"ok": False, "error": "do: " + ", ".join(ACTS)}
        return getattr(self, "_" + do)(params)

    def _play(self, params):
        plugin = self.plugin
        kind, _, what = params.get("what", "all").partition(":")
        try:
            gain = max(0.05, min(1.0, float(params.get("volume") or 100) / 100))
        except ValueError:
            gain = 1.0
        if kind == "sound":
            sound = plugin.sounds.get(what)
            if sound is None:
                return {"ok": False, "error": "that sound is gone"}
            if sound.get("off"):
                return {"ok": False, "error": "that sound is turned off"}
        else:
            sound = plugin.sounds.pick(what if kind == "group" else None)
            if sound is None:
                return {"ok": False, "error": "there's no sound to pick"}
        if params.get("again") == "1":          # (“Press again: play it again”: from the start)
            self._stopone({"id": sound["id"]})
        if not plugin.line.play(sound, rolled=kind != "sound", gain=gain):
            return {"ok": False, "error": "it can't be played"}
        return {}

    def _stop(self, params):
        """Everything; what was paid for with Bits and still waits, stays."""
        line = self.plugin.line
        if any(item.bits for item in line.waiting):
            line.stop_unpaid()
            for playing in line.now:
                playing.voice.stop()
        else:
            line.stop()
        return {}

    def _stopone(self, params):
        """One sound: where it plays, and where it waits (not what was paid for)."""
        self.plugin.line.stop_sound(str(params.get("id") or ""))
        return {}

    def _volume(self, params):
        plugin = self.plugin
        try:
            volume = float(params["set"]) if "set" in params else plugin.settings["volume"] * 100 + float(params["change"])
        except (KeyError, ValueError):
            return {"ok": False, "error": "volume: set or change"}
        plugin.change(volume=max(0, min(100, round(volume))) / 100, unmute=None)
        self._volume_shown()
        return {}

    def _mute(self, params):
        plugin, settings = self.plugin, self.plugin.settings
        if settings["volume"] == 0 and settings.get("unmute") is not None:
            plugin.change(volume=settings["unmute"], unmute=None)
        else:
            plugin.change(unmute=settings["volume"] or 0.8, volume=0.0)
        self._volume_shown()
        return {}

    def _volume_shown(self):
        if self.plugin.page is not None:
            self.plugin.page.show_volume()

    def _again(self, params):
        plugin = self.plugin
        sound = plugin.sounds.get(plugin.last_played) if plugin.last_played else None
        if sound is None:
            return {"ok": False, "error": "nothing played yet"}
        if sound.get("off"):
            return {"ok": False, "error": "that sound is turned off"}
        return {} if plugin.line.play(sound) else {"ok": False, "error": "it can't be played"}

    def _viewers(self, params):
        """Rewards, Power-ups and commands of the viewers: paused (also on Twitch), or open again."""
        plugin = self.plugin
        plugin.change(viewers_off=not plugin.settings["viewers_off"])
        if plugin.page is not None:
            plugin.page.refresh()
        return {}

    def _music(self, params):
        plugin, order = self.plugin, list(MUSIC)
        now = plugin.settings["music"]
        wanted = params.get("to")
        plugin.change(music=wanted if wanted in MUSIC else order[(order.index(now) + 1) % len(order)] if now in order else order[0])
        if plugin.page is not None:
            plugin.page.refresh()
        return {}

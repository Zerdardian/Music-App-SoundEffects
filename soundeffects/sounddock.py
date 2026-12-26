"""The Sound effects dock inside OBS (the OBS overlay's /dock/sounds, in OBS's Docks › Custom Browser Docks).

The page asks the player's remote control (as the Stream Deck does), with dock=sounds (see plugin.remote_read and remote_act):
  read(params)     the groups and the sounds that can be played (not those that are turned off): {id, name, group, groups, color,
                   pic: a version of its picture when it has one (ask picture=its id for it)}. v: the version the dock has; the
                   same: only {"same": True}. Always: now (what plays: name, color, at, length), waiting, viewers (can viewers
                   play sounds: their rewards, Power-ups and commands) and told.
                   picture=id: {"picture": a small picture of that sound, as a data: link}.
  act(params)      do=play (id), stop (all), viewers (on: 1 or 0); as the keys of the Stream Deck do them (deck.py).
"""

import base64
import io
import json
import time
import zlib

from .shared import Player
from .sounds import groups_of

PICTURE = 160                   # pixels, the most of a picture on a pad
TOLD_FOR = 6                    # seconds that a problem stays in the dock


class SoundDock:
    def __init__(self, plugin):
        self.plugin, self.player = plugin, Player(plugin)
        self._pictures = {}             # version -> a data: link
        self._told = ("", 0.0)

    def _tell(self, text):
        self._told = (text or "", time.time())

    def _token(self, sound):
        sid = sound["id"]
        token = self.player.picture_token(sid)
        return f"{zlib.crc32(f'{sid}|{token}'.encode()):08x}" if token else ""

    def _pad(self, sound):
        found = {"id": sound["id"], "name": sound["name"], "group": sound["group"], "groups": groups_of(sound),
                 "color": self.plugin.sounds.color(sound) or "#5b8dd6"}
        token = self._token(sound)
        if token:
            found["pic"] = token
        return found

    def read(self, params):
        if params.get("picture"):
            return self.picture(str(params["picture"]))
        plugin = self.plugin
        sounds = plugin.sounds
        state = plugin.deck.state()
        told, at = self._told
        found = {"groups": [{"name": g["name"], "color": g["color"]} for g in sounds.groups],
                 "sounds": [self._pad(sound) for sound in sounds.all if not sound.get("off")]}
        version = f"{zlib.crc32(json.dumps(found, sort_keys=True).encode()):08x}"
        always = {"now": state["now"], "waiting": state["waiting"], "viewers": state["viewers"],
                  "told": told if time.time() - at < TOLD_FOR else "", "v": version}
        if params.get("v") == version:
            return {"same": True, **always}
        return {**found, **always}

    def picture(self, sid):
        sound = self.plugin.sounds.get(sid)
        token = self._token(sound) if sound else ""
        if not token:
            return {"ok": False, "error": "it has no picture"}
        if token not in self._pictures:
            found = self.player.picture(sid)
            if not found:
                return {"ok": False, "error": "it has no picture"}
            data, kind = found
            try:
                from PIL import Image
                image = Image.open(io.BytesIO(data))
                image.seek(0)
                image = image.convert("RGBA")
                image.thumbnail((PICTURE, PICTURE))
                out = io.BytesIO()
                image.save(out, "PNG")
                data, kind = out.getvalue(), "image/png"
            except Exception:           # (not a picture that can be made smaller: as it is)
                pass
            if len(self._pictures) > 200:
                self._pictures.clear()
            mime = kind if str(kind).startswith("image/") else "image/png"
            self._pictures[token] = f"data:{mime};base64," + base64.b64encode(data).decode()
        return {"picture": self._pictures[token]}

    def act(self, params):
        deck, do = self.plugin.deck, params.get("do") or ""
        if do == "play":
            answer = deck.act({"do": "play", "what": "sound:" + str(params.get("id") or "")})
        elif do == "stop":
            answer = deck.act({"do": "stop"})
        elif do == "viewers":
            if (str(params.get("on")) in ("1", "true")) != (not self.plugin.settings["viewers_off"]):
                deck.act({"do": "viewers"})
            on = not self.plugin.settings["viewers_off"]
            self._tell("Viewers can play sounds again." if on else "Viewers can't play sounds now (also paused on Twitch).")
            answer = {}
        else:
            return {"ok": False, "error": "do: play, stop, viewers"}
        if answer.get("ok") is False:
            self._tell(answer.get("error", ""))
        return {"ok": True, **answer}

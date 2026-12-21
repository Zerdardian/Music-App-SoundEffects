"""Sound effects plugin: the user's own short sounds, played next to the music, also on an output of their own.

    sounds.py     the sounds and their groups, and picking a random one
    output.py     the second output, and mixing sounds
    line.py       what plays and what's waiting, and the music meanwhile
    channel.py    on Twitch: rewards for channel points, and commands in chat
    bits.py       and Power-ups, for Bits. shelf.py is what rewards and Power-ups have in common
    rising.py     rewards that cost more each time
    alert.py      the alert on stream, with the OBS overlay plugin
    texts.py      what is said in chat and in the alert
    window.py     the tool in the Tools panel: a tile for each sound
    editor.py     the window to change one sound
    settings.py   the pages in Settings: Sound, Channel points, Power-ups, Chat commands, Texts and Alert in OBS
    shared.py     the sounds for other plugins, such as Stream helper
    slider.py     the volume sliders
"""

from .alert import Alert
from .cutter import Cutter
from .channel import Channel
from .line import Line
from .output import RATE, Output
from .settings import BITS, CHAT, PAGES, POINTS, TEXTS, SettingsPages
from .shared import Player
from .sounds import Sounds
from .texts import Texts, carry_over
from .window import SoundsWindow

DEFAULTS = {
    "sounds": [],           # see sounds.py
    "groups": [],
    "output": "",           # the name of the output; "": the same as the music
    "volume": 0.8,          # of all sounds
    "music": "40",          # while a sound plays: its volume in %, "same" or "pause"
    "more": "turn",         # a new one while one plays: "turn" (it waits), "together" or "replace"
    "gap_you": 0,           # with "turn": seconds of silence before a sound that the user plays,
    "gap_viewers": 0,       # and before one from Twitch: rewards, Bits, commands, and what Stream helper plays
    "most": 10,             # that can wait
    "longest": 15,          # seconds, 0: no limit
    "break": True,          # stop the sounds when a break begins
    # On Twitch, see channel.py
    "rewards": [],
    "points_live": True,    # pause the rewards while not streaming
    "points_break": True,   # and during “Starting soon…” and a break
    "points_blocked": True, # not for viewers that are blocked in the Twitch plugin
    "say_chosen": False,    # say something in chat when one plays that a viewer chose,
    "say_rolled": True,     # a random one,
    "say_rare": True,       # or a rare one. "texts" has what's said, see texts.py
    "rising": None,         # those that get more expensive, see rising.py. None: never looked at yet
    "live_at": 0,           # when we last saw that the stream was on
    "powerups": [],         # for Bits, see bits.py
    "linked": {},           # those made on Twitch itself: {Twitch's id: what it plays}
    "bits_first": True,     # they go first in the line
    "bits_live": True,      # pause them while not streaming
    "bits_break": True,     # during “Starting soon…” and a break
    "bits_broken": True,    # and while the sounds can't play
    "chat_random": False,   # a command for a random sound
    "chat_word": "!sound",
    "chat_pick": True,      # with a name after it: that sound
    "chat_who": "all",      # who can use commands: all, subs_vips or mods
    "chat_wait": 60,        # seconds until a viewer can use one again
    # The alert in OBS, see alert.py
    "alert_for": "chat",    # points, chat (that, and points) or all (also when the user plays one)
    "alert_size": "large",  # large or small
    "alert_from": "left",   # left, right, top or bottom
    "look_chosen": "card",  # the variation for a sound they choose, or "any": a different one each time
    "look_rolled": "card",  # for a random one
    "look_rare": "card",
    "look_bits": "",        # for one paid with Bits; "": as the others
    "look_any": ["card", "unlocked", "bubble", "letters"],      # what "any" picks from
    "alert_least": 3,       # seconds it stays, also with a shorter sound
    "alert_roll": True,     # let names roll by before a random one
    "alert_gold": True,     # rare ones are gold
    "alert_bits": True,     # say how many Bits it was
    "alert_who": True,      # say who it was
}


class SoundEffects:
    """What stays while the plugin is on, also when its tool isn't made yet."""
    rate = RATE

    def __init__(self, api):
        self.api = api
        self.window = self.page = self.channel = None
        self._number, self._known = 0, None     # goes up when the list of sounds is different, for the Stream Deck
        self.settings = {**DEFAULTS, "sounds": [], "groups": [], "rewards": [], "powerups": [], "linked": {}, **api.load_settings({})}
        carry_over(self.settings)
        self.texts = Texts(self)
        self.sounds = Sounds(self)
        self.output = Output(api.log)
        self.output.volume = self.settings["volume"]
        self.alert = Alert(self)
        self.line = Line(self)
        self.channel = Channel(self)

    def save(self):
        self.api.save_settings(self.settings)

    def change(self, **values):
        self.settings.update(values)
        self.output.volume = self.settings["volume"]
        self.save()
        self.alert.changed()
        self.channel.look_again()
        if self.window is not None:
            self.window.settings_changed()

    # ------------------------------------------------------------ playing
    def play_random(self, group=None, who=""):
        """Play a random sound of a group (None: of all of them). Returns it, or None."""
        sound = self.sounds.pick(group)
        return sound if sound is not None and self.line.play(sound, who, rolled=True) else None

    def line_changed(self):
        if self.window is not None:
            self.window.line_changed()

    def moved(self):
        """The sounds are a bit further."""
        if self.window is not None:
            self.window.moved()

    def rewards_changed(self):
        if self.window is not None:
            self.window.redraw()
        self.status_changed()

    def open_texts(self):
        self.api.open_settings(TEXTS)

    def status_changed(self):
        self.api.hide_pages([POINTS, BITS, CHAT] if self.channel is not None and self.channel.managed else [])
        if self.page is not None:
            self.page.refresh()

    # ------------------------------------------------------------ the Stream Deck
    def remote_read(self, params):
        """What a key can play."""
        return {"sounds": [{"id": s["id"], "name": s["name"], "color": self.sounds.color(s) or ""} for s in self.sounds.all],
                "groups": [{"name": g["name"], "color": g["color"]} for g in self.sounds.groups]}

    def remote_state(self):
        known = [(s["id"], s["name"], s["group"]) for s in self.sounds.all] + [(g["name"], g["color"]) for g in self.sounds.groups]
        if known != self._known:
            self._known = known
            self._number += 1
        return {"list": self._number, "playing": [n.sound["id"] for n in self.line.now], "waiting": len(self.line.waiting),
                "busy": self.line.busy, "volume": round(self.settings["volume"] * 100)}

    def remote_act(self, params):
        do = params.get("do", "")
        if do == "stop":            # (what was paid for and still waits, stays)
            if any(item.bits for item in self.line.waiting):
                self.line.stop_unpaid()
                for playing in self.line.now:
                    playing.voice.stop()
            else:
                self.line.stop()
        elif do == "volume":
            try:
                volume = float(params["set"]) if "set" in params else self.settings["volume"] * 100 + float(params["change"])
            except (KeyError, ValueError):
                return {"ok": False, "error": "volume: set or change"}
            self.change(volume=max(0, min(100, round(volume))) / 100)
            if self.page is not None:
                self.page.show_volume()
        elif do == "play":
            kind, _, what = params.get("what", "all").partition(":")
            if kind == "sound":
                sound = self.sounds.get(what)
                if sound is None:
                    return {"ok": False, "error": "that sound is gone"}
                played = self.line.play(sound)
            else:
                played = self.play_random(what if kind == "group" else None)
            if not played:
                return {"ok": False, "error": "it can't be played"}
        else:
            return {"ok": False, "error": "do: play, stop or volume"}
        return {}

    # ------------------------------------------------------------ windows
    def cut_song(self, paths):
        """“Make a sound effect…” in the menu of a song."""
        song = self.api.song(paths[0])
        if song is not None:
            Cutter(self, path=song["path"], song=song)

    def make_tool(self, host):
        self.window = SoundsWindow(self, host)
        return self.window

    def make_pages(self, host):
        self.page = SettingsPages(self, host)
        return self.page

    def close(self):
        self.line.close()
        self.channel.close()
        self.alert.close()
        self.output.close()


_plugin = None


def activate(api):
    global _plugin
    _plugin = SoundEffects(api)
    api.add_tool("Sound effects", _plugin.make_tool)
    api.add_settings(PAGES, _plugin.make_pages)
    api.add_remote(_plugin.remote_read, _plugin.remote_act, _plugin.remote_state)
    api.add_song_menu_item("Make a sound effect…", _plugin.cut_song, when=lambda paths: len(paths) == 1)
    api.on("output_changing", _plugin.output.let_go)
    api.share("player", Player(_plugin))


def deactivate(api):
    if _plugin is not None:
        _plugin.close()

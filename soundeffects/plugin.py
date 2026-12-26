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
from .clearing import Clearing
from .cutter import Cutter
from .deck import Deck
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
    "viewers_off": False,   # the viewers' rewards, Power-ups and commands are paused (a key of the Stream Deck)
    "unmute": None,         # the volume from before it was muted on the Stream Deck
    # On Twitch, see channel.py
    "rewards": [],
    "points_live": True,    # pause the rewards while not streaming
    "points_break": True,   # and during “Starting soon…” and a break
    "points_blocked": True, # not for viewers that are blocked in the Twitch plugin
    # What's said in chat ("chat_texts" and "said") and in the alert ("texts"): see texts.py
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
    "boxes": [],            # the sources in OBS for the alerts: [{"number", "name", "look"}], see video.py ([]: only the first one)
    "box_video": 1,         # the box of sounds with a video,
    "box_other": 1,         # and of the others (a sound can choose its own)
    # The alert of a sound with a video (a sound can have its own, see video.py); it goes when the video ends
    "video_in": "none",     # how it comes in, see video.MOVES
    "video_out": "none",    # how it goes
    "video_speed": "normal",
    "video_fit": "whole",   # all of the video, or "fill": filling the box
    # The window, see window.py
    "sort": "mine",         # of window.SORTS
    "show_as": "pads",      # of window.SHOWS
}


class SoundEffects:
    """What stays while the plugin is on, also when its tool isn't made yet."""
    rate = RATE

    def __init__(self, api):
        self.api = api
        self.window = self.page = self.channel = None
        self.last_played = ""          # the id of the last sound that started (the key “Again”)
        self.settings = {**DEFAULTS, "sounds": [], "groups": [], "rewards": [], "powerups": [], "linked": {}, **api.load_settings({})}
        carry_over(self.settings)
        fade = self.settings.pop("video_fade", 0)       # (a test version had only a fade: its time)
        if fade:
            self.settings.update(video_in="fade", video_out="fade", video_speed="short" if fade < .5 else "normal" if fade < 1.5 else "slow")
        self.texts = Texts(self)
        self.sounds = Sounds(self)
        self.output = Output(api.log)
        self.output.volume = self.settings["volume"]
        self.alert = Alert(self)
        self.line = Line(self)
        self.channel = Channel(self)
        self.deck = Deck(self)
        self.clearing = Clearing(self)
        api.after(3000, self.clearing.check)        # (green screens that weren't made yet)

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

    def turn_sound(self, sound, on):
        """Turn a sound off or on. Off: its reward and Power-up are turned off on Twitch too, and on again with it (only those
        that were on when it went off)."""
        if on:
            sound.pop("off", None)
        else:
            sound["off"] = True
        for shelf in (self.channel, self.channel.bits):
            reward = shelf.of(sound)
            if reward is None:
                continue
            if not on and reward["on"]:
                shelf.change(reward, on=False)
                reward["with_sound"] = True             # (so it comes back with it)
            elif on and reward.pop("with_sound", False):
                shelf.change(reward, on=True)
        self.save()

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
        try:                            # (Stream helper 1.15.0 shows them in its list too)
            shown = self.api.shared("streamhelper", "rewards_changed")
        except Exception:
            shown = None
        if callable(shown):
            shown()

    def open_texts(self):
        self.api.open_settings(TEXTS)

    def status_changed(self):
        self.api.hide_pages([POINTS, BITS, CHAT] if self.channel is not None and self.channel.managed else [])
        if self.page is not None:
            self.page.refresh()

    # ------------------------------------------------------------ the Stream Deck
    def remote_read(self, params):
        return self.sound_dock.read(params) if params.get("dock") == "sounds" else self.deck.read(params)

    def remote_state(self):
        return self.deck.state()

    def remote_act(self, params):
        return self.sound_dock.act(params) if params.get("dock") == "sounds" else self.deck.act(params)

    @property
    def sound_dock(self):
        """The Sound effects dock in OBS (see sounddock.py): made when it first asks."""
        if getattr(self, "_sound_dock", None) is None:
            from .sounddock import SoundDock
            self._sound_dock = SoundDock(self)
        return self._sound_dock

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

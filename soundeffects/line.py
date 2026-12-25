"""What plays now and what's waiting, and what the music does meanwhile."""

import time
from typing import Any, Callable, NamedTuple, Optional

from .sounds import SoundError

STEP = 60                       # ms between looking how far the sounds are
TOGETHER = 8                    # most sounds at the same time
MUSIC_BACK = 3                  # seconds of silence between two sounds from which the music comes back meanwhile


class Item(NamedTuple):
    """A sound that was asked for."""
    sound: dict
    who: str = ""               # the viewer, "": the user
    source: str = "you"         # you, points, chat or bits; plugin: another plugin; alert: the same, together with its alert; listen: in the window where it's changed;
                                # try: “Try it in OBS” in that window, always with its alert
    rolled: bool = False        # was it picked at random?
    answer: Optional[Callable] = None       # answer(""): it plays; answer(why): it doesn't: full, broken or stopped
    bits: int = 0               # what the viewer paid: there's always a place for it
    gain: float = 1.0           # softer than the sound is (a key of the Stream Deck)


class Playing(NamedTuple):
    sound: dict
    voice: Any
    who: str
    alert: int                  # its number in OBS, 0: none
    item: Any = None


class Line:
    def __init__(self, plugin):
        self._plugin, self._api = plugin, plugin.api
        self.now = []           # [Playing]
        self.waiting = []       # [Item]
        self._rolling = None    # (Item, the number of its alert): names roll by in OBS, then it plays
        self._unsure = []       # [(voice, Item)] of those that just started: can it be heard?
        self._music = None      # what was done with the music: "softer", "paused" or None
        self._ticking = False
        self._break = False     # was there a break the last time we looked?
        self._owed = []         # [Item] that were paid for, for when the sounds have an output again
        self._ended = 0.0       # when the last one was over
        self._shown = 0         # seconds until the next one, as shown
        self.silent = False     # the last one couldn't be heard: there's no output

    @property
    def busy(self):
        return bool(self.now or self.waiting or self._rolling)

    def play(self, sound, who="", source="you", rolled=False, answer=None, bits=0, gain=1.0):
        """Returns "playing", "waiting" or "" (the line is full, or it can't be played)."""
        item, choice = Item(sound, who, source, rolled, answer, bits, gain), self._plugin.settings["more"]
        if sound.get("off") and source not in ("you", "try"):     # (turned off: only the user still plays it, in the window)
            self._answer(item, "off")
            return ""
        if choice == "replace" and not self.paid:
            self.stop()
        elif self._rolling or self.now and (choice != "together" or len(self.now) >= TOGETHER) or not self.now and (
                self._left(item) or any(not self._left(other) for other in self.waiting)):
            if not bits and len([i for i in self.waiting if not i.bits]) >= self._plugin.settings["most"]:
                if source == "you":
                    self._api.flash("The line of sounds is full")
                self._answer(item, "full")
                return ""
            at = len(self.waiting)
            if bits and self._plugin.settings["bits_first"]:        # (after the others that were paid for)
                at = next((i for i, other in enumerate(self.waiting) if not other.bits), at)
            self.waiting.insert(at, item)
            self._tick()
            self._changed()
            return "waiting"
        return "playing" if self._begin(item) else ""

    def _left(self, item):
        """Seconds until it can play, for the silence the user wants after the last sound."""
        settings = self._plugin.settings
        if settings["more"] != "turn" or item.source in ("alert", "listen", "try"):
            return 0
        return max(0, self._ended + settings["gap_you" if item.source == "you" else "gap_viewers"] - time.monotonic())

    @property
    def next(self):
        """(What plays after this, seconds until then), or None."""
        if not self.waiting:
            return None
        item = min(self.waiting, key=self._left)        # (the first of those that can play already)
        return item, 0 if self.now or self._rolling else self._left(item)

    def listen(self, sound):
        """Only this one, right now: for the window where it's changed. Returns its Voice, or None."""
        self.stop_unpaid()
        return self._start(Item(sound, source="listen"), 0)

    def listen_to(self, data):
        """The same, for a part of a file that isn't a sound yet (see cutter.py)."""
        self.stop_unpaid()
        self._quieter()
        voice = self._plugin.output.play(data, 1.0, 0, self._plugin.settings["output"] or self._api.output, self._api.output)
        sound = {"id": "", "name": "", "group": ""}
        self.now.append(Playing(sound, voice, "", 0, Item(sound, source="listen")))
        self._tick()
        self._changed()
        return voice

    @property
    def paid(self):
        """How many that a viewer paid for with Bits still have to be heard."""
        return len([item for item in self.waiting if item.bits]) + bool(self._rolling and self._rolling[0].bits) + \
            len([playing for playing in self.now if playing.item is not None and playing.item.bits])

    def stop_unpaid(self):
        """Everything but what was paid for."""
        gone = [item for item in self.waiting if not item.bits]
        self.waiting = [item for item in self.waiting if item.bits]
        if self._rolling and not self._rolling[0].bits:
            gone.insert(0, self._rolling[0])
            self._plugin.alert.end(self._rolling[1])
            self._rolling = None
        for playing in self.now:
            if not (playing.item is not None and playing.item.bits):
                self._plugin.alert.end(playing.alert)
                playing.voice.stop()
        for item in gone:
            self._answer(item, "stopped")
        self._changed()

    def stop(self):
        """Everything, also what's waiting."""
        waiting, self.waiting = self.waiting, []
        if self._rolling:
            waiting.insert(0, self._rolling[0])
            self._plugin.alert.end(self._rolling[1])
            self._rolling = None
        for playing in self.now:
            self._plugin.alert.end(playing.alert)
        self._plugin.output.stop()
        for item in waiting:
            self._answer(item, "stopped")
        self._changed()

    def stop_sound(self, sid):
        """One sound, where it plays and where it waits; not what was paid for."""
        gone = [item for item in self.waiting if item.sound["id"] == sid and not item.bits]
        self.waiting = [item for item in self.waiting if item not in gone]
        if self._rolling and self._rolling[0].sound["id"] == sid and not self._rolling[0].bits:
            gone.append(self._rolling[0])
            self._plugin.alert.end(self._rolling[1])
            self._rolling = None
        for playing in self.now:
            if playing.sound["id"] == sid and not (playing.item is not None and playing.item.bits):
                self._plugin.alert.end(playing.alert)
                playing.voice.stop()
        for item in gone:
            self._answer(item, "stopped")
        self._changed()

    def forget(self, sound):
        """It's taken away: don't play it any more."""
        gone = [item for item in self.waiting if item.sound is sound]
        self.waiting = [item for item in self.waiting if item.sound is not sound]
        if self._rolling and self._rolling[0].sound is sound:
            gone.append(self._rolling[0])
            self._plugin.alert.end(self._rolling[1])
            self._rolling = None
        for playing in self.now:
            if playing.sound is sound:
                playing.voice.stop()
        for item in gone:
            self._answer(item, "stopped")

    @staticmethod
    def _answer(item, why):
        if item.answer is not None:
            item.answer(why)

    # ------------------------------------------------------------ starting one
    def _broken(self, item, exc):
        self._api.flash(f"“{item.sound['name']}” doesn't play: {exc}")
        self._answer(item, "broken")

    def _begin(self, item):
        """Play it, after names have rolled by in OBS if it was picked at random. Returns False if it can't be played."""
        try:
            data, _gain = self._plugin.sounds.to_play(item.sound)
        except SoundError as exc:
            self._broken(item, exc)
            return False
        if item.source != "try":
            self._plugin.texts.count(item.sound)
        seconds, longest = len(data) / self._plugin.rate, self._plugin.settings["longest"]
        alert, wait = self._plugin.alert.show(item, min(seconds, longest) if longest else seconds)
        if not wait and not self._plugin.alert.waits(alert):
            return self._start(item, alert) is not None
        rolling = self._rolling = (item, alert)

        def rolled():
            # (A video in OBS: the sound waits until OBS has it, so they begin together.)
            if self._rolling is rolling and self._plugin.alert.waits(alert):
                self._api.after(STEP // 2, rolled)
            elif self._rolling is rolling:      # (not stopped meanwhile)
                self._rolling = None
                self._start(item, alert)
        self._api.after(int(wait * 1000) or STEP // 2, rolled)
        self._tick()
        self._changed()
        return True

    def _start(self, item, alert):
        plugin, settings, sound = self._plugin, self._plugin.settings, item.sound
        try:
            data, gain = plugin.sounds.to_play(sound)
        except SoundError as exc:
            plugin.alert.end(alert)
            self._broken(item, exc)
            return None
        device = settings["output"] or self._api.output
        self._quieter()
        voice = plugin.output.play(data, gain * item.gain, settings["longest"], device, self._api.output)
        if item.source not in ("listen", "try"):
            plugin.last_played = sound["id"]
            sound["plays"] = sound.get("plays", 0) + 1     # (for “Most played”)
            plugin.save()
        self.now.append(Playing(sound, voice, item.who, alert, item))
        if item.answer is not None or item.source != "listen":
            self._unsure.append((voice, item))
        self._tick()
        self._changed()
        return voice

    def _tick(self):
        if not self._ticking:
            self._ticking = True
            self._break = bool(self._api.on_break)
            self._api.after(STEP, self._step)

    def _step(self):
        on_break = bool(self._api.on_break)
        if on_break and not self._break and self._plugin.settings["break"]:
            self.stop_unpaid()
        self._break = on_break
        unsure, self._unsure = self._unsure, []
        for voice, item in unsure:
            if voice.failed and not voice.started:
                self._set_silent(True)
                if item.bits:
                    self._owed.append(item)
                else:
                    self._answer(item, "broken")
            elif voice.started or voice.over:
                if voice.started:
                    self._set_silent(False)
                self._answer(item, "")
            else:
                self._unsure.append((voice, item))
        over = [n for n in self.now if n.voice.over]
        self.now = [n for n in self.now if not n.voice.over]
        if any(not n.voice.failed and n.item.source != "listen" for n in over):
            self._ended = time.monotonic()
        if any(n.voice.failed for n in over):
            waiting, self.waiting = self.waiting, []
            for item in waiting:
                if item.bits:
                    self._owed.append(item)
                else:
                    self._answer(item, "broken")
            for playing in over:
                self._plugin.alert.end(playing.alert)
            self._api.flash("The sounds have no output: choose one in Settings › Sound effects")
        left = 0
        while self.waiting and not self.now and not self._rolling:
            item, left = self.next
            if left:
                break
            self.waiting.remove(item)
            self._begin(item)
        if self.now or self._rolling or self._unsure or self.waiting:
            self._api.after(STEP, self._step)
            if left > MUSIC_BACK and not self._unsure:
                self._back()
        else:
            self._ticking = False
            self._back()
        if over or round(left) != self._shown:
            self._shown = round(left)
            self._changed()
        self._plugin.moved()

    def heard(self):
        """There's an output (again)."""
        self._set_silent(False)
        if self.waiting:
            self._tick()

    def _set_silent(self, silent):
        """silent: there's no output. What was paid for waits until there is one again."""
        self.silent = silent
        if not silent and self._owed:
            self.waiting[:0], self._owed = self._owed, []

    # ------------------------------------------------------------ the music
    def _quieter(self):
        choice = self._plugin.settings["music"]
        if self._music is not None or choice == "same":
            return
        if choice == "pause":
            self._music = "paused" if self._api.pause() else None
        else:
            self._music = "softer"
            self._api.set_level(int(choice) / 100, 0.3)

    def _back(self):
        if self._music == "softer":
            self._api.set_level(1, 1.2)
        elif self._music == "paused":
            self._api.resume()
        self._music = None

    def _changed(self):
        self._plugin.line_changed()

    def close(self):
        waiting = ([self._rolling[0]] if self._rolling else []) + self.waiting + self._owed
        self.waiting, self._rolling = [], None
        for playing in self.now:
            self._plugin.alert.end(playing.alert)
        self.now.clear()
        for item in waiting:
            self._answer(item, "stopped")
        self._back()

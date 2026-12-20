"""The alert on stream for a sound that plays. The OBS overlay plugin shows it, see its alerts.py; here is when, how it looks
(its variation) and what it says."""

import os

from .texts import KINDS as HOW
from .texts import kind_of

KINDS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
BIGGEST = 8_000_000             # bytes of a picture
LOOK = 1000                     # ms between looking if the OBS overlay plugin is (still) on
ANY = "any"                     # a different variation each time
# Those of the OBS overlay plugin, for while it's off. (It has the user's own ones too.)
VARIATIONS = {"card": "Card", "unlocked": "Unlocked", "bubble": "Speech bubble", "banner": "Banner", "letters": "Big letters",
              "line": "News line"}
SIGNS = {"chosen": "♪", "rolled": "⚄", "rare": "★"}


class Alert:
    def __init__(self, plugin):
        self.plugin, self.api = plugin, plugin.api
        self._last = None               # the alerts of the OBS plugin that know our look
        self._look()

    @property
    def obs(self):
        """The alerts of the OBS overlay plugin, or None while that's off or too old."""
        obs = self.api.shared("obs", "alerts")
        return obs if hasattr(obs, "variations") else None

    def _look(self):
        if self.obs is not self._last:
            self.changed()
            self.plugin.status_changed()
        self.api.after(LOOK, self._look)

    def changed(self):
        """Other choices, or another OBS plugin."""
        self._last = self.obs
        if self._last is not None:
            settings = self.plugin.settings
            self._last.set_look(settings["alert_size"], settings["alert_from"])
            self._last.examples = self._examples

    def _examples(self):
        """The sounds, for the page with the user's CSS."""
        return [{"name": s["name"], "group": s["group"], "color": self.color(s)} for s in self.plugin.sounds.all]

    def close(self):
        if self.obs is not None:
            self.obs.examples = None

    @property
    def variations(self):
        """{id: name}"""
        return self.obs.variations if self.obs is not None else VARIATIONS

    def color(self, sound):
        return sound.get("color") or self.plugin.sounds.color(sound) or ""

    def variation(self, sound, kind, bits=0):
        settings = self.plugin.settings
        choice = sound.get("variation") or bits and settings["look_bits"] or settings["look_" + kind]
        if choice == ANY:
            known = self.variations
            choice = self.plugin.texts.pick("variation", [v for v in self.plugin.settings["look_any"] if v in known]) or "card"
        return choice

    def _wanted(self, source):
        choice = self.plugin.settings["alert_for"]
        return source in ("points", "bits") or source == "chat" and choice != "points" or source == "you" and choice == "all"

    def show(self, item, seconds):
        """Show it for a sound that's about to play for this long. Returns (its number or 0, seconds to wait before the
        sound, as names roll by first)."""
        obs = self.obs
        if obs is None or not obs.watched or not self._wanted(item.source):
            return 0, 0
        return self._show(obs, item.sound, item.who, kind_of(item.sound, item.rolled), seconds, item.bits)

    def example(self, sound=None, kind=None, bits=0):
        """One without a sound, to find its place in OBS."""
        obs, sounds = self.obs, self.plugin.sounds
        if obs is not None:
            if sound is None:
                sound = sounds.pick() or {"id": "", "name": "Applause", "group": "", "often": "often"}
                kind = kind or kind_of(sound, True)
            self._show(obs, sound, "PixelFox", kind or "chosen", 4, bits)

    def _show(self, obs, sound, who, kind, seconds, bits=0):
        settings, sounds = self.plugin.settings, self.plugin.sounds
        text = self.plugin.texts.alert(sound, kind, bool(who and settings["alert_who"]), bits)
        roll = []
        if kind != "chosen" and settings["alert_roll"] and settings["alert_size"] != "small":
            roll = sounds.mixed([s["name"] for s in sounds.all if s["id"] != sound["id"]])[:12]
        gold = kind == "rare" and settings["alert_gold"]
        number = obs.show(sound["name"], text, who, SIGNS["rolled" if kind == "rare" and not gold else kind], self.picture(sound),
                          self.color(sound), max(seconds, settings["alert_least"]), roll, gold,
                          variation=self.variation(sound, kind, bits), group=sound["group"],
                          bits=bits, show_bits=settings["alert_bits"])
        return number, obs.roll if roll else 0

    def preview(self):
        """The address of a page with examples that look as chosen here."""
        settings = self.plugin.settings
        looks = [settings["look_" + kind] for kind in HOW]
        return self.obs.preview([settings["look_any"] or ["card"] if look == ANY else [look] for look in looks])

    def end(self, number):
        if number and self.obs is not None:
            self.obs.end(number)

    def picture(self, sound):
        """(bytes, kind) of the picture that the user chose for a sound, or None."""
        file = sound.get("picture")
        try:
            if file:
                # (A path that isn't kept yet comes from the window of a sound.)
                with open(os.path.join(self.api.data_dir, file), "rb") as f:
                    return f.read(BIGGEST + 1), KINDS[os.path.splitext(file)[1].lower()]
        except (OSError, KeyError):
            pass
        return None

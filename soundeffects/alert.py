"""The alert on stream for a sound that plays. The OBS overlay plugin shows it, see its alerts.py; here is when, how it looks
(its variation) and what it says."""

import inspect
import os
import time

from . import video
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
READY = 4.0                     # seconds that a sound waits at most until OBS has its video


class Alert:
    def __init__(self, plugin):
        self.plugin, self.api = plugin, plugin.api
        self._last = None               # the alerts of the OBS plugin that know our look
        self._videos = {}               # the number of an alert with a video -> when it was shown
        self._later = {}                # the number of the alert of a sound picked at random -> (what its video needs), until it rolled
        self._with = {}                 # that number -> the number of its video in its own box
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
            if hasattr(self._last, "name_boxes"):
                self._last.name_boxes({str(box["number"]): box["name"] for box in self.boxes})

    # ------------------------------------------------------------ boxes
    @property
    def boxes(self):
        """[{"number", "name", "look"}], the first one always."""
        boxes = self.plugin.settings["boxes"]
        return boxes if any(box["number"] == 1 for box in boxes) else [*video.BOXES, *boxes]

    @property
    def has_boxes(self):
        """Can the OBS overlay plugin show more than one box? (An older one can't.)"""
        return hasattr(self.obs, "box_link")

    def box(self, number):
        return next((box for box in self.boxes if box["number"] == number), self.boxes[0])

    def box_of(self, sound):
        """The box that shows its alert."""
        settings, own = self.plugin.settings, sound.get("box")
        number = int(own) if str(own).isdecimal() and any(box["number"] == int(own) for box in self.boxes) else \
            settings["box_video" if video.has(sound) else "box_other"]
        return self.box(number)

    def box_open(self, box):
        """Is this box open in OBS now?"""
        obs = self.obs
        return obs is not None and (obs.box_watched(str(box["number"])) if self.has_boxes else box["number"] == 1 and obs.watched)

    def video_file(self, sound):
        """The path of its video, if it has one that's there."""
        path = os.path.join(self.api.data_dir, sound["video"]) if video.has(sound) else ""
        return path if path and os.path.isfile(path) else None

    def clear_file(self, sound):
        """The path of the see-through copy of its video (its green screen taken out), if it has one: the newest that's made."""
        name = sound.get("video_clear") if video.has(sound) and video.key_of(sound) else ""
        path = os.path.join(self.api.data_dir, name) if name else ""
        return path if path and os.path.isfile(path) else None

    @property
    def knows_clear(self):
        """Can the OBS overlay plugin show a see-through video? (An older one shows black behind it.)"""
        try:
            return "clear" in inspect.signature(self.obs.show).parameters
        except (TypeError, ValueError):
            return False

    def waits(self, number):
        """Does the sound of this alert still wait until OBS has its video?"""
        later = self._later.pop(number, None)
        if later is not None and self.obs is not None:       # (its names have rolled by: now its video comes, in its own box)
            sound, who, kind, seconds, bits = later
            self._with[number] = self._show(self.obs, sound, who, kind, seconds, bits, "video")[0]
        if number in self._with:
            number = self._with[number]
        began = self._videos.get(number)
        if began is None:
            return False
        if self.obs is None or self.obs.ready(number) or time.monotonic() - began > READY:
            self._videos.pop(number, None)
            return False
        return True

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
        return source in ("points", "bits", "try") or source == "chat" and choice != "points" or source == "you" and choice == "all"

    def show(self, item, seconds):
        """Show it for a sound that's about to play for this long. Returns (its number or 0, seconds to wait before the
        sound, as names roll by first)."""
        obs = self.obs
        if obs is None or not self._wanted(item.source):
            return 0, 0
        kind, own = kind_of(item.sound, item.rolled), self.box_of(item.sound)
        main = self.box(self.plugin.settings["box_other"])
        if item.rolled and self.has_boxes and self.video_file(item.sound) and main["number"] != own["number"] and self.box_open(main):
            # (Picked at random, with a video: the dice roll in the main box, then the video plays in its own box.)
            number, wait = self._show(obs, item.sound, item.who, kind, seconds, item.bits, "card", main)
            if self.box_open(own):
                self._later[number] = (item.sound, item.who, kind, seconds, item.bits)
            return number, wait
        if not self.box_open(own):
            return 0, 0
        return self._show(obs, item.sound, item.who, kind, seconds, item.bits)

    def example(self, sound=None, kind=None, bits=0):
        """One without a sound, to find its place in OBS."""
        obs, sounds = self.obs, self.plugin.sounds
        if obs is not None:
            if sound is None:
                sound = sounds.pick() or {"id": "", "name": "Applause", "group": "", "often": "often"}
                kind = kind or kind_of(sound, True)
            self._show(obs, sound, "PixelFox", kind or "chosen", 4, bits)

    def _show(self, obs, sound, who, kind, seconds, bits=0, part="all", box=None):
        """part: "all", "card" (without its video, in box) or "video" (its video in its own box, without names rolling by)."""
        settings, sounds = self.plugin.settings, self.plugin.sounds
        text = self.plugin.texts.alert(sound, kind, bool(who and settings["alert_who"]), bits)
        roll = []
        if kind != "chosen" and part != "video" and settings["alert_roll"] and settings["alert_size"] != "small":
            roll = sounds.mixed([s["name"] for s in sounds.all if s["id"] != sound["id"]])[:12]
        gold = kind == "rare" and settings["alert_gold"]
        box, film, extra = box or self.box_of(sound), None, {}
        variation = box["look"] if box["look"] not in video.LOOKS else self.variation(sound, kind, bits)
        if self.has_boxes:
            film, clear = (self.video_file(sound), self.clear_file(sound)) if part != "card" else (None, None)
            clear = clear if film and clear and self.knows_clear else None
            if clear:
                film = clear
            if film:
                start = sounds.video_from(sound)
                shows = box["look"] if box["look"] in ("only", "full") else sound.get("video_shows") if box["look"] == "" else "box"
                extra = {"video": film, "only_video": {"only": True, "full": "full"}.get(shows, False),
                         "video_from": start, "motion": video.motion(sound, settings), "fit": video.fit(sound, settings)}
                if clear:
                    extra["clear"] = True
            extra["box"] = str(box["number"])
        # (One with a video goes when its video ends, in OBS: until then, with the time the sound may wait for it.)
        seconds = float(sound.get("video_length") or 0) - extra["video_from"] + READY + 1 if film else max(seconds, settings["alert_least"])
        number = obs.show(sound["name"], text, who, SIGNS["rolled" if kind == "rare" and not gold else kind], self.picture(sound),
                          self.color(sound), seconds, roll, gold,
                          variation=variation if variation in self.variations else "card", group=sound["group"],
                          bits=bits, show_bits=settings["alert_bits"], **extra)
        if film:
            self._videos[number] = time.monotonic()
        return number, obs.roll if roll else 0

    def preview(self):
        """The address of a page with examples that look as chosen here."""
        settings = self.plugin.settings
        looks = [settings["look_" + kind] for kind in HOW]
        return self.obs.preview([settings["look_any"] or ["card"] if look == ANY else [look] for look in looks])

    def end(self, number):
        self._later.pop(number, None)
        video = self._with.pop(number, None)
        if number and self.obs is not None:
            self.obs.end(number)
            if video:
                self.obs.end(video)
        for old in sorted(self._with)[:-20]:
            self._with.pop(old)

    def picture(self, sound):
        """(bytes, kind) of the picture that the user chose for a sound, or None. With a video: its first picture."""
        file = sound.get("video_still") if video.has(sound) else sound.get("picture")
        try:
            if file:
                # (A path that isn't kept yet comes from the window of a sound.)
                with open(os.path.join(self.api.data_dir, file), "rb") as f:
                    return f.read(BIGGEST + 1), KINDS[os.path.splitext(file)[1].lower()]
        except (OSError, KeyError):
            pass
        return None

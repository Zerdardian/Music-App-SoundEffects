"""The user's sounds: a copy of each file in the plugin's own data folder, what they set for it, and their groups.

A sound is a dict in the plugin's settings: id, file (its name in the data folder), name, group (a group's
name, or ""), volume (1 is as it is), often (see OFTEN), start and end (seconds; end 0: the end of the file)
and length (of the whole file). It can also have a command (for chat), says (its own texts for chat), added (when) and
plays (how often it played; both for sorting in the window), and for the alert in OBS: texts, a picture (a file in the data folder), a color and a variation; and a video, see video.py.
"""

import filecmp
import os
import random
import re
import shutil
import time
import uuid
from collections import OrderedDict

import numpy as np
import pygame

from .output import RATE

EXTENSIONS = (".wav", ".mp3", ".ogg", ".flac", ".opus")
LONGEST = 120                   # seconds, of a file
BIGGEST = 60_000_000            # bytes, of a file
REMEMBERED = 100_000_000        # bytes of sounds that stay ready to play
# id -> (name, how often it comes up next to the others)
OFTEN = {"often": ("Often", 3), "sometimes": ("Sometimes", 1), "rare": ("Rare", 0), "never": ("Never", 0)}
RARE = 1 / 50                   # how often a random sound is a rare one
COLORS = ("#5b8dd6", "#e0508a", "#4caf7a", "#e0a030", "#9b7fe0", "#3fb0b5", "#d66a4e", "#8d96a3")


class SoundError(Exception):
    """Why a file can't be used, for the user."""


def read(path):
    """The sound in a file: frames × 2 numbers from -1 to 1."""
    try:
        sound = pygame.sndarray.array(pygame.mixer.Sound(path))
        rate = pygame.mixer.get_init()[0]
    except (pygame.error, OSError, TypeError, ValueError, MemoryError):
        raise SoundError("it can't be played") from None
    if sound.dtype.kind in "iu":
        half = 2 ** (8 * sound.dtype.itemsize - 1)
        data = (sound.astype(np.float32) - (half if sound.dtype.kind == "u" else 0)) / half
    else:
        data = sound.astype(np.float32)
    if not data.size:
        raise SoundError("it's empty")
    data = data.reshape(len(data), -1)
    data = np.repeat(data, 2, axis=1) if data.shape[1] == 1 else data[:, :2]
    if rate != RATE:
        at = np.linspace(0, len(data) - 1, max(1, round(len(data) * RATE / rate)))
        data = np.stack([np.interp(at, np.arange(len(data)), data[:, i]) for i in (0, 1)], axis=1).astype(np.float32)
    return np.ascontiguousarray(data)


def without_silence(data):
    """(start, end) in seconds of where something can be heard."""
    loud = np.flatnonzero(np.abs(data).max(axis=1) > 0.01) if len(data) else ()
    if not len(loud):
        return 0.0, len(data) / RATE
    return max(0.0, loud[0] / RATE - 0.02), min(len(data) / RATE, loud[-1] / RATE + 0.05)


def name_of(path):
    name = re.sub(r"[\s_]+", " ", os.path.splitext(os.path.basename(path))[0]).strip()
    if "-" in name and " " not in name:
        name = name.replace("-", " ").strip()
    return (name[:1].upper() + name[1:])[:60] or "Sound"


def files_in(paths):
    """[(file, the name of the dropped folder it's in, or "")] of the sounds among files and folders."""
    found = []
    for path in paths:
        if os.path.isdir(path):
            for base, folders, files in os.walk(path):
                folders.sort(key=str.casefold)
                found += [(os.path.join(base, f), os.path.basename(path)) for f in sorted(files, key=str.casefold)
                          if f.lower().endswith(EXTENSIONS) and not f.startswith("._")]
        elif path.lower().endswith(EXTENSIONS):
            found.append((path, ""))
    return found


def in_group(sound, name):
    """Is the sound in this group? Its own group (its colour and CSS) or one of the others it's also in ("also")."""
    return sound.get("group", "") == name or name in sound.get("also", ())


def groups_of(sound):
    """All of its groups, its own first."""
    return [g for g in [sound.get("group", ""), *sound.get("also", ())] if g]


class Sounds:
    def __init__(self, plugin):
        self._plugin = plugin
        self._folder = plugin.api.data_dir
        os.makedirs(self._folder, exist_ok=True)        # a new one has no folder yet
        self._ready = OrderedDict()     # id -> its data, the one used last at the end
        self._last = None               # the id that was picked the last time

    @property
    def all(self):
        return self._plugin.settings["sounds"]

    @property
    def groups(self):
        """[{"name", "color"}]"""
        return self._plugin.settings["groups"]

    def get(self, sid):
        return next((s for s in self.all if s["id"] == sid), None)

    def within(self, group):
        """The sounds of a group (None: all of them)."""
        return [s for s in self.all if group is None or in_group(s, group)]

    def set_also(self, sound, names):
        """The other groups it's in, as well as its own (only groups that are there; not its own one)."""
        there = [g["name"] for g in self.groups]
        also = [n for n in dict.fromkeys(names) if n in there and n != sound.get("group", "")]
        if also:
            sound["also"] = also
        else:
            sound.pop("also", None)

    def color(self, sound):
        return next((g["color"] for g in self.groups if g["name"] == sound.get("group", "")), None)

    def file(self, sound):
        return os.path.join(self._folder, sound["file"])

    # ------------------------------------------------------------ playing
    def whole(self, sound, file=None):
        """Everything in its file (or another file of it). Raises SoundError."""
        file = file or sound["file"]
        key = sound["id"] if file == sound["file"] else sound["id"] + ":" + file
        data = self._ready.get(key)
        if data is None:
            path = os.path.join(self._folder, file)
            if not os.path.isfile(path):
                raise SoundError("its file is gone")
            data = self._ready[key] = read(path)
            while len(self._ready) > 1 and sum(d.nbytes for d in self._ready.values()) > REMEMBERED:
                self._ready.popitem(last=False)
        self._ready.move_to_end(key)
        return data

    @staticmethod
    def own_sound(sound):
        """Does the sound of its video play, from another file than its own? (Then it's all of it, as the video is.)"""
        return bool(sound.get("video") and sound.get("video_sound") == "own" and sound.get("video_audio")
                    and sound["video_audio"] != sound["file"])

    def video_from(self, sound):
        """Seconds into its video where it begins: where its sound begins, if that's the video's own."""
        same = sound.get("video_audio") == sound["file"] and sound.get("video_sound", "own") != "none"
        return float(sound["start"]) if sound.get("video") and same else 0.0

    def to_play(self, sound):
        """(the part of it that plays, how loud). A quiet sound can be made louder, but never so that it distorts."""
        if sound.get("video") and sound.get("video_sound") == "none":       # (silence, as long as the video)
            return np.zeros((max(1, int(float(sound.get("video_length") or 1) * RATE)), 2), np.float32), 0.0
        if self.own_sound(sound):
            data = self.whole(sound, sound["video_audio"])
        else:
            data = self.whole(sound)
            data = data[int(sound["start"] * RATE):int(sound["end"] * RATE) if sound["end"] else None]
        gain = sound["volume"]
        if gain > 1 and len(data):
            gain = min(gain, max(1.0, 1 / max(1e-6, float(np.abs(data).max()))))
        return data, gain

    @staticmethod
    def pickable(sound):
        """Can it be picked at random? Not when it's never picked, or turned off."""
        return sound["often"] != "never" and not sound.get("off")

    def pick(self, group=None):
        """A random one, or None: not the same twice in a row, if there are more."""
        sounds = [s for s in self.within(group) if self.pickable(s)]
        if len(sounds) > 1:
            sounds = [s for s in sounds if s["id"] != self._last]
        rare = [s for s in sounds if s["often"] == "rare"]
        usual = [s for s in sounds if s["often"] != "rare"]
        if not sounds:
            return None
        if not usual or rare and random.random() < RARE:
            sound = random.choice(rare)
        else:
            sound = random.choices(usual, [OFTEN[s["often"]][1] for s in usual])[0]
        self._last = sound["id"]
        return sound

    def chances(self, group=None):
        """{id: how likely pick() gives it, 0 to 1} for the sounds of a group, as pick() does it (leaving out that it doesn't
        give the last one again)."""
        sounds = [s for s in self.within(group) if self.pickable(s)]
        rare = [s for s in sounds if s["often"] == "rare"]
        usual = [s for s in sounds if s["often"] != "rare"]
        found = {s["id"]: 0.0 for s in self.within(group)}
        if not usual:
            found.update({s["id"]: 1 / len(rare) for s in rare})
            return found
        left = 1 - RARE if rare else 1
        found.update({s["id"]: RARE / len(rare) for s in rare})
        total = sum(OFTEN[s["often"]][1] for s in usual)
        found.update({s["id"]: left * OFTEN[s["often"]][1] / total for s in usual})
        return found

    @staticmethod
    def mixed(names):
        return random.sample(names, len(names))

    def named(self, text):
        """The sound that a viewer means with these words, or None."""
        def words(text):
            return re.sub(r"[\W_]+", " ", text.casefold()).split()
        typed, names = words(text), [(s, words(s["name"])) for s in self.all]
        for fits in (lambda name: name == typed, lambda name: name[:len(typed)] == typed, lambda name: set(typed) <= set(name)):
            found = next((s for s, name in names if typed and fits(name)), None)
            if found is not None:
                return found
        return None

    # ------------------------------------------------------------ changing
    def add_video(self, path, group="", name=""):
        """Make a sound of a whole video, with the video in its alert. Not on the app's thread: returns the sound, which isn't in the list
        yet (see keep_video). Raises SoundError."""
        from . import video
        try:
            if os.path.getsize(path) > BIGGEST * 8:
                raise SoundError("it's too big")
            made = video.make(path, self._folder)
            if not made["video_audio"]:         # (no sound in it: a silent one, so it plays like the others)
                made["video_audio"] = f"video-{uuid.uuid4().hex[:12]}.flac"
                from . import media
                try:
                    media.save(np.zeros((max(1, int(made["video_length"] * RATE)), 2), np.float32),
                               os.path.join(self._folder, made["video_audio"]))
                except SoundError:
                    self._delete(*video.files(made))
                    raise
            data = read(os.path.join(self._folder, made["video_audio"]))
        except OSError as exc:
            raise SoundError(exc.strerror or "it can't be read") from None
        sid = uuid.uuid4().hex[:12]
        sound = {"id": sid, "file": made["video_audio"], "name": name or name_of(path), "group": group, "volume": 1.0, "often": "often",
                 "start": 0.0, "end": 0.0, "length": round(len(data) / RATE, 3), **made, "video_shows": "box", "video_sound": "own",
                 "box": ""}
        return sound, data

    def keep_video(self, sound, data):
        """Put a sound of add_video() with the others (on the app's thread)."""
        self._ready[sound["id"]] = data
        sound["added"] = round(time.time())
        self.all.append(sound)

    def set_video(self, sound, made):
        """Give it another video (made by video.make, its files are in the folder already), or none (None)."""
        from . import video
        old = [file for file in video.files(sound) if file != sound["file"]]
        for key in ("video", "video_audio", "video_still", "video_still_at", "video_length", *video.CLEAR):
            sound.pop(key, None)            # (a see-through copy is of the old video: made again, see clearing.py)
        if made:
            sound.update(made)
            sound.setdefault("video_shows", "box")
            sound["video_sound"] = sound.get("video_sound") if sound.get("video_sound") in ("file", "none") else "file"
        for key in list(self._ready):
            if key.startswith(sound["id"] + ":"):
                self._ready.pop(key)
        self._delete(*(file for file in old if file not in video.files(sound)))

    def set_still(self, sound, made):
        """Another picture of its video (made by video.make_still, its files are in the folder already). Its see-through one only if
        it's of the see-through copy that it has now."""
        old = [sound.get("video_still")]
        sound.update(video_still=made["video_still"], video_still_at=made["video_still_at"])
        if made.get("video_clear_still") and made.get("clear_of") and made["clear_of"] == sound.get("video_clear"):
            old.append(sound.get("video_clear_still"))
            sound["video_clear_still"] = made["video_clear_still"]
        elif made.get("video_clear_still"):
            old.append(made["video_clear_still"])
        if not sound["video_still_at"]:
            sound.pop("video_still_at")
        self._delete(*old)

    def add(self, path, group=""):
        """Copy a file and make it a sound. Returns the sound, or None if it's there already. Raises SoundError."""
        try:
            if os.path.getsize(path) > BIGGEST:
                raise SoundError("it's too big")
            for other in self.all:
                mine = self.file(other)
                if os.path.isfile(mine) and os.path.getsize(mine) == os.path.getsize(path) and \
                        filecmp.cmp(mine, path, shallow=False):
                    return None
            if self.seconds(path) > LONGEST:
                raise SoundError(f"it's longer than {LONGEST // 60} minutes: take a part of it with “＋ Add › From a longer file…”")
            data = read(path)
            if len(data) > LONGEST * RATE:
                raise SoundError(f"it's longer than {LONGEST // 60} minutes: take a part of it with “＋ Add › From a longer file…”")
            sid = uuid.uuid4().hex[:12]
            file = f"sound-{sid}{os.path.splitext(path)[1].lower()}"
            shutil.copyfile(path, os.path.join(self._folder, file))
        except OSError as exc:
            raise SoundError(exc.strerror or "it can't be read") from None
        sound = {"id": sid, "file": file, "name": name_of(path), "group": group, "volume": 1.0, "often": "often",
                 "start": 0.0, "end": 0.0, "length": round(len(data) / RATE, 3), "added": round(time.time())}
        self._ready[sid] = data
        self.all.append(sound)
        return sound

    @staticmethod
    def seconds(path):
        """How long it is, without reading all of it; 0 if that isn't known."""
        try:
            import mutagen
            return mutagen.File(path).info.length
        except Exception:
            return 0

    def remove(self, sound):
        self._ready.pop(sound["id"], None)
        self._plugin.settings["sounds"] = [s for s in self.all if s["id"] != sound["id"]]
        from . import video
        self._delete(*{sound["file"], sound.get("picture"), *video.files(sound)})
        for key in list(self._ready):
            if key.startswith(sound["id"] + ":"):
                self._ready.pop(key)
        self._plugin.save()
        for shelf in self._plugin.channel.shelves:
            shelf.sound_gone(sound)

    def _delete(self, *files):
        for file in filter(None, files):
            try:
                os.remove(os.path.join(self._folder, file))
            except OSError:
                pass

    def set_picture(self, sound, path):
        """Keep a copy of this picture for its alert ("": none). Raises OSError."""
        old, file = sound.get("picture"), ""
        if path:
            file = f"picture-{uuid.uuid4().hex[:12]}{os.path.splitext(path)[1].lower()}"
            shutil.copyfile(path, os.path.join(self._folder, file))
        sound["picture"] = file
        self._delete(old)

    def move(self, sound, before):
        """Put it in front of another one (None: at the end)."""
        sounds = [s for s in self.all if s is not sound]
        sounds.insert(sounds.index(before) if before in sounds else len(sounds), sound)
        self._plugin.settings["sounds"] = sounds
        self._plugin.save()

    def add_group(self, name):
        """Returns its name; an existing one if it's the same but for capitals."""
        name = " ".join(name.split())[:30]
        same = next((g["name"] for g in self.groups if g["name"].casefold() == name.casefold()), None)
        if same or not name:
            return same or ""
        used = [g["color"] for g in self.groups]
        color = min(COLORS, key=used.count)
        self.groups.append({"name": name, "color": color})
        self._plugin.save()
        return name

    def rename_group(self, old, new):
        new = " ".join(new.split())[:30]
        if not new or any(g["name"].casefold() == new.casefold() for g in self.groups if g["name"] != old):
            return False
        for group in self.groups:
            if group["name"] == old:
                group["name"] = new
        for sound in self.within(old):
            if sound["group"] == old:
                sound["group"] = new
            if old in sound.get("also", ()):
                sound["also"] = [new if n == old else n for n in sound["also"]]
        self._plugin.save()
        for shelf in self._plugin.channel.shelves:
            shelf.group_renamed(old, new)
        return True

    def remove_group(self, name):
        """Its sounds stay: in the other groups they're in (the first one becomes their own), or without a group."""
        for sound in self.within(name):
            also = [n for n in sound.get("also", ()) if n != name]
            if sound["group"] == name:
                sound["group"] = also.pop(0) if also else ""
            if also:
                sound["also"] = also
            else:
                sound.pop("also", None)
        self._plugin.settings["groups"] = [g for g in self.groups if g["name"] != name]
        self._plugin.save()
        for shelf in self._plugin.channel.shelves:
            shelf.group_gone(name)

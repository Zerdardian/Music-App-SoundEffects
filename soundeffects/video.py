"""Sounds with a video: the video plays in the alert in OBS while the sound plays here. When it's added, the video is made once into
a small MP4 without sound that OBS can play (at most 720p), with its sound as a file of its own and its first picture. The user's own
file isn't changed. Making it takes a while: not on the app's thread.

A sound can then have: video (the MP4, a file in the data folder), video_audio (its sound, a file there too, or ""), video_still (its
first picture, a PNG), video_length (seconds), video_shows (see SHOWS), video_sound (see SOUNDS) and box ("": as the rules say, see
BOXES), the source in OBS that shows its alert.
"""

import os
import re
import uuid

from . import media
from .sounds import LONGEST, SoundError

HIGHEST = 720                   # pixels: the height of the video at most
STILL = (320, 180)              # of its first picture
SHOWS = {"box": "In the alert's box", "only": "Only the video", "full": "Only the video, filling the source"}
SOUNDS = {"own": "The video's own sound", "file": "This sound file, video silent", "none": "No sound"}
# The boxes: sources in OBS, each with its own alerts. A look is "" (as each sound says), "only" (only the video) or a variation.
BOXES = [{"number": 1, "name": "Main", "look": ""}]
LOOKS = {"": "As each sound says", "only": "Only the video", "full": "Only the video, filling the source"}
# How the alert of a sound with a video comes in and goes (the OBS overlay plugin moves it): id -> (coming in, going)
MOVES = {"none": ("At once", "At once"), "fade": ("Fades in", "Fades out"), "grow": ("Zooms in, from small", "Zooms out, to small"),
         "shrink": ("Zooms in, from big", "Zooms out, to big"), "left": ("Slides in from the left", "Slides out to the left"),
         "right": ("Slides in from the right", "Slides out to the right"), "top": ("Slides in from the top", "Slides out to the top"),
         "bottom": ("Slides in from the bottom", "Slides out to the bottom"), "pop": ("Pops in", "Pops out"),
         "blur": ("Blurs in", "Blurs out"), "wipe": ("Wipes in", "Wipes out"), "spin": ("Spins in", "Spins out")}
SPEEDS = {"short": ("Quick (0.3 seconds)", 0.3), "normal": ("Normal (0.7 seconds)", 0.7), "slow": ("Slow (1.5 seconds)", 1.5)}
FITS = {"whole": "The whole video, nothing cut off", "fill": "Fills the box, the edges cut off"}
# What a sound can have of its own (""/missing: as in the settings), and its setting
OWN = {"video_in": "video_in", "video_out": "video_out", "video_speed": "video_speed", "video_fit": "video_fit"}


def motion(sound, settings):
    """How its alert comes in and goes, for the OBS overlay plugin: {"in", "out", "time"}."""
    def own(key, known):
        value = sound.get(key) or settings[OWN[key]]
        return value if value in known else next(iter(known))
    return {"in": own("video_in", MOVES), "out": own("video_out", MOVES), "time": SPEEDS[own("video_speed", SPEEDS)][1]}


def fit(sound, settings):
    value = sound.get("video_fit") or settings["video_fit"]
    return value if value in FITS else "whole"


def SIZE_OF(path):
    return os.path.getsize(path) if os.path.isfile(path) else 0


def about(path):
    """{"length", "sound" (does it have sound?), "video" (a moving picture?), "wide", "high"}. Raises SoundError."""
    text = media._run("-i", path).stderr.decode("utf-8", "replace")
    long = re.search(r"Duration: (\d+):(\d\d):(\d\d(?:\.\d+)?)", text)
    streams = re.findall(r"^\s*Stream #.*", text, re.MULTILINE)
    pictures = [s for s in streams if " Video: " in s and "attached pic" not in s]
    if not pictures:
        raise SoundError("there's no video in it" if streams else "it can't be read")
    length = int(long[1]) * 3600 + int(long[2]) * 60 + float(long[3]) if long else 0
    if not length:
        raise SoundError("it doesn't say how long it is")
    size = re.search(r", (\d{2,5})x(\d{2,5})", pictures[0])
    return {"length": length, "sound": any(" Audio: " in s for s in streams), "video": True,
            "wide": int(size[1]) if size else 0, "high": int(size[2]) if size else 0}


def make(path, folder, start=0.0, end=0.0, sound=True):
    """Make the files of a video from this one, from start to end (0: the end), in this folder. Returns {"video", "video_audio"
    ("" if there's no sound, or sound is False), "video_still", "video_length"}, names of files in the folder. Raises SoundError."""
    info = about(path)
    end = min(end or info["length"], info["length"])
    seconds = end - start
    if seconds <= 0.05:
        raise SoundError("that part is too short")
    if seconds > LONGEST + 0.5:
        raise SoundError(f"it's longer than {LONGEST // 60} minutes")
    sid = uuid.uuid4().hex[:12]
    names = {"video": f"video-{sid}.mp4", "video_audio": f"video-{sid}.flac" if sound and info["sound"] else "",
             "video_still": f"video-{sid}.png"}
    at = ("-ss", f"{max(0.0, start):.3f}", "-t", f"{seconds:.3f}")
    made = []
    try:
        out = os.path.join(folder, names["video"])
        # (Even width and height, as H.264 wants; faststart: OBS can begin before it has all of it.)
        done = media._run("-y", *at, "-i", path, "-map", "0:v:0", "-an", "-sn", "-vf",
                          f"scale=-2:'min({HIGHEST},ih)',scale=trunc(iw/2)*2:trunc(ih/2)*2,fps='min(60,source_fps)'",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out)
        if done.returncode or not SIZE_OF(out):
            raise SoundError("the video can't be made")
        made.append(out)
        if names["video_audio"]:
            out = os.path.join(folder, names["video_audio"])
            done = media._run("-y", *at, "-i", path, "-map", "0:a:0", "-vn", "-ac", "2", "-c:a", "flac", "-sample_fmt", "s16", out)
            if done.returncode or not SIZE_OF(out):
                raise SoundError("its sound can't be read")
            made.append(out)
        still = media.picture(path, start, STILL)
        if still is None:
            raise SoundError("its picture can't be read")
        out = os.path.join(folder, names["video_still"])
        still.save(out)
        made.append(out)
    except (SoundError, OSError) as exc:
        for one in made:
            try:
                os.remove(one)
            except OSError:
                pass
        raise exc if isinstance(exc, SoundError) else SoundError(exc.strerror or "it can't be written") from None
    return {**names, "video_length": round(seconds, 3)}


def has(sound):
    """Does it have a video?"""
    return bool(sound.get("video"))


def files(sound):
    """The files of its video."""
    return [sound.get(key) for key in ("video", "video_audio", "video_still") if sound.get(key)]

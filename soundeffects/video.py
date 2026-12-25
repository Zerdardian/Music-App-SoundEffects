"""Sounds with a video: the video plays in the alert in OBS while the sound plays here. When it's added, the video is made once into
a small MP4 without sound that OBS can play (at most 720p), with its sound as a file of its own and its first picture. The user's own
file isn't changed. Making it takes a while: not on the app's thread.

A sound can then have: video (the MP4, a file in the data folder), video_audio (its sound, a file there too, or ""), video_still (its
picture, a PNG: its first frame, or the one at video_still_at seconds that the user chose, see make_still), video_length (seconds), video_shows (see SHOWS), video_sound (see SOUNDS) and box ("": as the rules say, see
BOXES), the source in OBS that shows its alert.

A green screen: "key" {"color" (see COLORS, or "#rrggbb" picked from the video), "amount" and "soft" (0-100), "spill" (take the green
glow off the edges)}. Then a see-through copy of the video is made once, in the background (see make_clear): video_clear (a WebM),
video_clear_still (its first picture, a PNG that's see-through) and video_clear_for (what it was made from, see made_for). Until a
new one is made, the old one plays.
"""

import json
import os
import re
import uuid

import numpy as np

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


# ------------------------------------------------------------ a green screen
COLORS = {"green": ("Green", "#00ff00"), "blue": ("Blue", "#0000ff")}
KEY = {"color": "green", "amount": 45, "soft": 20, "spill": True}       # the first choices


def key_of(sound):
    """Its green screen, {"color", "amount", "soft", "spill"}, or None."""
    key = sound.get("key")
    if not isinstance(key, dict):
        return None
    color = key.get("color") if key.get("color") in COLORS or re.fullmatch(r"#[0-9a-fA-F]{6}", str(key.get("color"))) else "green"
    return {"color": color, "amount": max(0, min(100, int(key.get("amount", KEY["amount"])))),
            "soft": max(0, min(100, int(key.get("soft", KEY["soft"])))), "spill": bool(key.get("spill", True))}


def rgb(key):
    color = COLORS[key["color"]][1] if key["color"] in COLORS else key["color"]
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _numbers(key):
    """(similarity, blend) for ffmpeg's chromakey."""
    return 0.05 + key["amount"] / 100 * 0.35, key["soft"] / 100 * 0.2


def _uv(r, g, b):
    """Colour without its lightness, as video keeps it (BT.601)."""
    return 128 - 0.148 * r - 0.291 * g + 0.439 * b, 128 + 0.439 * r - 0.368 * g - 0.071 * b


def difference(key, color):
    """How far a colour is from the key, as chromakey measures it (0: the same)."""
    ku, kv = _uv(*rgb(key))
    u, v = _uv(*color)
    return float(np.sqrt(((u - ku) ** 2 + (v - kv) ** 2) / (255 * 255 * 2)))


def amount_for(key, color):
    """The amount that takes this colour out too (at least the one it has)."""
    need = (difference(key, color) - 0.05 + 0.01) / 0.35 * 100
    return max(key["amount"], min(100, int(np.ceil(need))))


def keyed(picture, key):
    """A PIL picture (RGB) with its green screen taken out, about as make_clear does it: a see-through RGBA picture."""
    from PIL import Image
    pixels = np.asarray(picture.convert("RGB"), np.float32)
    r, g, b = pixels[..., 0], pixels[..., 1], pixels[..., 2]
    ku, kv = _uv(*rgb(key))
    u, v = _uv(r, g, b)
    diff = np.sqrt(((u - ku) ** 2 + (v - kv) ** 2) / (255 * 255 * 2))
    similar, blend = _numbers(key)
    alpha = np.clip((diff - similar) / blend, 0, 1) if blend > 1e-4 else (diff > similar).astype(np.float32)
    if key["spill"]:
        kr, kg, kb = rgb(key)
        if kb > kg:
            b = np.minimum(b, (r + g) / 2)
        else:
            g = np.minimum(g, (r + b) / 2)
    out = np.dstack([r, g, b, alpha * 255]).clip(0, 255).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def made_for(sound):
    """What its see-through video is made from: when this changes, it's made again."""
    key = key_of(sound)
    return json.dumps([sound.get("video"), key], sort_keys=True) if key and sound.get("video") else ""


def clear_ready(sound):
    """Is its see-through video made for how it is now?"""
    return bool(sound.get("video_clear")) and sound.get("video_clear_for") == made_for(sound)


def make_clear(sound, folder):
    """Make the see-through copy of its video, as its green screen says. Not on the app's thread. Returns {"video_clear",
    "video_clear_still", "video_clear_for"}, files in the folder. Raises SoundError."""
    key = key_of(sound)
    if key is None or not sound.get("video"):
        raise SoundError("it has no green screen")
    source = os.path.join(folder, sound["video"])
    if not os.path.isfile(source):
        raise SoundError("its video isn't there")
    similar, blend = _numbers(key)
    r, g, b = rgb(key)
    steps = f"chromakey=0x{r:02x}{g:02x}{b:02x}:{similar:.4f}:{blend:.4f}"
    if key["spill"]:
        steps += f",format=gbrap,despill=type={'blue' if b > g else 'green'},format=yuva420p"
    sid = uuid.uuid4().hex[:12]
    names = {"video_clear": f"video-{sid}.webm", "video_clear_still": f"video-{sid}-clear.png", "video_clear_for": made_for(sound)}
    out, still = os.path.join(folder, names["video_clear"]), os.path.join(folder, names["video_clear_still"])
    try:
        done = media._run("-y", "-i", source, "-map", "0:v:0", "-an", "-sn", "-vf", steps, "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p",
                          "-auto-alt-ref", "0", "-b:v", "0", "-crf", "32", "-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1", out, timeout=900)
        if done.returncode or not SIZE_OF(out):
            raise SoundError("the see-through video can't be made")
        done = media._run("-y", "-c:v", "libvpx-vp9", "-ss", f"{still_at(sound):.3f}", "-i", out, "-frames:v", "1", "-vf",
                          f"scale={STILL[0]}:{STILL[1]}:force_original_aspect_ratio=decrease", still)
        if done.returncode or not SIZE_OF(still):
            raise SoundError("its picture can't be made")
    except (SoundError, OSError) as exc:
        for one in (out, still):
            try:
                os.remove(one)
            except OSError:
                pass
        raise exc if isinstance(exc, SoundError) else SoundError(exc.strerror or "it can't be written") from None
    return names


def still_at(sound):
    """The moment of its video that its picture is from (seconds)."""
    try:
        return max(0.0, float(sound.get("video_still_at") or 0))
    except (TypeError, ValueError):
        return 0.0


def frame(folder, sound, at, size, clear=False):
    """(In the background.) Its video at that moment as a PIL picture that fits in size, or None. clear: of its see-through copy
    (with see-through parts), if that's made."""
    from PIL import Image
    import io
    if not clear:
        return media.picture(os.path.join(folder, sound["video"]), at, size)
    if not clear_ready(sound):
        return None
    done = media._run("-c:v", "libvpx-vp9", "-ss", f"{max(0, at):.3f}", "-i", os.path.join(folder, sound["video_clear"]), "-frames:v", "1",
                      "-vf", f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=decrease", "-f", "image2pipe", "-c:v", "png", "-")
    try:
        with Image.open(io.BytesIO(done.stdout)) as image:
            return image.convert("RGBA")
    except Exception:
        return None


def fps(folder, sound):
    """(In the background.) Frames a second of its video (30 if it can't be read)."""
    text = media._run("-i", os.path.join(folder, sound["video"])).stderr.decode("utf-8", "replace")
    found = re.search(r"Stream #.*Video:.*?(\d+(?:\.\d+)?) fps", text)
    return float(found[1]) if found and float(found[1]) > 0 else 30.0


def make_still(sound, folder, at):
    """(In the background.) Its picture from that moment of its video, and of its see-through copy if that's made. Returns
    {"video_still", "video_still_at", and "video_clear_still" and "clear_of" (that copy) if made}, new files in the folder. Raises SoundError."""
    at = max(0.0, min(float(at), float(sound.get("video_length") or 0)))
    picture = frame(folder, sound, at, STILL)
    if picture is None and at:
        at = max(0.0, at - 0.1)             # (the very end has no picture)
        picture = frame(folder, sound, at, STILL)
    if picture is None:
        raise SoundError("there's no picture at that moment")
    sid = uuid.uuid4().hex[:12]
    made = {"video_still": f"video-{sid}.png", "video_still_at": round(at, 3)}
    try:
        picture.save(os.path.join(folder, made["video_still"]))
        clear = frame(folder, sound, at, STILL, clear=True)
        if clear is not None:
            made.update(video_clear_still=f"video-{sid}-clear.png", clear_of=sound["video_clear"])
            clear.save(os.path.join(folder, made["video_clear_still"]))
    except OSError as exc:
        for key in ("video_still", "video_clear_still"):
            try:
                os.remove(os.path.join(folder, made.get(key, "")))
            except OSError:
                pass
        raise SoundError(exc.strerror or "it can't be written") from None
    return made


def still_of(sound):
    """The file of the first picture to show on its tile and key: see-through if its green screen is made, else as it is."""
    if not sound.get("video"):
        return ""
    return sound.get("video_clear_still") if sound.get("video_clear_still") and key_of(sound) else sound.get("video_still", "")


CLEAR = ("video_clear", "video_clear_still", "video_clear_for")


def on_black(picture):
    """A picture (maybe see-through) on black, as RGB."""
    from PIL import Image
    if picture.mode in ("RGBA", "LA", "P"):
        picture = picture.convert("RGBA")
        back = Image.new("RGBA", picture.size, (0, 0, 0, 255))
        return Image.alpha_composite(back, picture).convert("RGB")
    return picture.convert("RGB")


def has(sound):
    """Does it have a video?"""
    return bool(sound.get("video"))


def files(sound):
    """The files of its video."""
    return [sound.get(key) for key in ("video", "video_audio", "video_still", "video_clear", "video_clear_still") if sound.get(key)]

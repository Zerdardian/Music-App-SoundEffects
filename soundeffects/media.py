"""Reads longer files, videos too, with ffmpeg (a program of its own): how long they are, how loud they are all the way, a part of the
sound, and the picture at a moment. It only reads them. Everything here takes a while: not on the app's thread.
"""

import io
import os
import re
import shutil
import subprocess
import sys
import threading
import time

import numpy as np

from .output import RATE
from .sounds import EXTENSIONS, SoundError

VIDEO = (".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".flv", ".ts", ".wmv")
AUDIO = (*EXTENSIONS, ".m4a", ".aac", ".wma", ".aif", ".aiff")
ROUGH = 4000                    # numbers a second, to see how loud it is
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS} if sys.platform == "win32" else {}


def there():
    return shutil.which("ffmpeg") is not None


def _command(*args):
    # (Only files: a playlist that's dropped here can't make it get something from the internet.)
    return [shutil.which("ffmpeg") or "ffmpeg", "-hide_banner", "-protocol_whitelist", "file,pipe,fd,crypto,data", *args]


def _run(*args, given=None, timeout=90):
    try:
        feed = {"input": given} if given is not None else {"stdin": subprocess.DEVNULL}
        return subprocess.run(_command(*args), capture_output=True, timeout=timeout, **feed, **QUIET)
    except (OSError, subprocess.TimeoutExpired):
        raise SoundError("ffmpeg doesn't answer") from None


def about(path):
    """{"length" (seconds), "video" (does it have a moving picture?)}. Raises SoundError."""
    text = _run("-i", path).stderr.decode("utf-8", "replace")
    long = re.search(r"Duration: (\d+):(\d\d):(\d\d(?:\.\d+)?)", text)
    streams = re.findall(r"^\s*Stream #.*", text, re.MULTILINE)
    if not any(" Audio: " in s for s in streams):
        raise SoundError("there's no sound in it" if streams else "it can't be read")
    length = int(long[1]) * 3600 + int(long[2]) * 60 + float(long[3]) if long else 0
    if not length:
        raise SoundError("it doesn't say how long it is")
    return {"length": length, "video": any(" Video: " in s and "attached pic" not in s for s in streams)}


def part(path, start, seconds):
    """The sound from there: frames × 2 numbers from -1 to 1."""
    # (-ss before -i: it goes there right away, also in a video of hours.)
    done = _run("-ss", f"{max(0, start):.3f}", "-t", f"{seconds:.3f}", "-i", path, "-map", "0:a:0", "-vn", "-ac", "2", "-ar", str(RATE),
                "-f", "f32le", "-")
    data = np.frombuffer(done.stdout[:len(done.stdout) // 8 * 8], np.float32).reshape(-1, 2)
    if not len(data):
        raise SoundError("it can't be read" if done.returncode else "there's no sound at that moment")
    return data


def picture(path, at, size):
    """The video at that moment, as a PIL picture that fits in size, or None."""
    from PIL import Image
    done = _run("-ss", f"{max(0, at):.3f}", "-i", path, "-map", "0:v:0", "-frames:v", "1", "-vf",
                f"scale={size[0]}:{size[1]}:force_original_aspect_ratio=decrease", "-f", "image2pipe", "-c:v", "png", "-")
    try:
        with Image.open(io.BytesIO(done.stdout)) as image:
            return image.convert("RGB")
    except Exception:           # (there's no picture there, such as at the very end)
        return None


def save(data, path):
    """Write a part to a .flac file."""
    done = _run("-y", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-c:a", "flac", "-sample_fmt", "s16", path,
                given=np.clip(data, -1, 1).astype(np.float32).tobytes())
    if done.returncode or not os.path.isfile(path):
        raise SoundError("it can't be written")


class Frames:
    """The video from a moment on, as pictures of this size, read while it plays (see the Cutter's Listen). Only a few are kept: the
    reading waits when it's ahead of where the sound is."""
    AHEAD = 12                  # pictures that are read before they're needed

    def __init__(self, path, start, seconds, size, fps=15):
        self.size, self.fps = size, fps
        self.wanted = 0         # the number of the picture that's needed now (set by who shows them)
        self._path, self._start, self._seconds = path, start, seconds
        self._kept = {}         # number -> the bytes of a picture
        self._stopped, self._process = False, None
        threading.Thread(target=self._read, daemon=True, name="sound-effects-frames").start()

    def _read(self):
        wide, high = self.size
        try:
            self._process = subprocess.Popen(
                _command("-loglevel", "quiet", "-ss", f"{max(0, self._start):.3f}", "-t", f"{self._seconds:.3f}", "-i", self._path,
                         "-map", "0:v:0", "-an", "-vf", f"fps={self.fps},scale={wide}:{high}:force_original_aspect_ratio=decrease,"
                         f"pad={wide}:{high}:(ow-iw)/2:(oh-ih)/2", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **QUIET)
            with self._process as process:
                number = 0
                while not self._stopped:
                    while number > self.wanted + self.AHEAD and not self._stopped:
                        time.sleep(.01)
                    data = process.stdout.read(wide * high * 3)
                    if len(data) < wide * high * 3:
                        break
                    self._kept[number] = data
                    for old in [n for n in self._kept if n < self.wanted - 2]:
                        self._kept.pop(old, None)
                    number += 1
                process.kill()
        except OSError:
            pass

    def at(self, seconds):
        """The picture at that many seconds from the start, as a PIL picture, or None if it isn't read yet."""
        from PIL import Image
        self.wanted = max(0, int(seconds * self.fps))
        found = [n for n in list(self._kept) if n <= self.wanted]
        if not found:
            return None
        return Image.frombytes("RGB", self.size, self._kept[max(found)])

    def stop(self):
        self._stopped = True
        if self._process is not None:
            try:
                self._process.kill()
            except OSError:
                pass


class Loudness:
    """How loud the whole file is, in bars that fill up while it's read."""

    def __init__(self, path, length, bars):
        self.bars, self.known, self.over = np.zeros(bars, np.float32), 0, False
        self._path, self._length, self._stopped, self._process = path, length, False, None

    def read(self):
        size = max(1, int(self._length * ROUGH / len(self.bars)))       # numbers in one bar
        try:
            self._process = subprocess.Popen(
                _command("-loglevel", "quiet", "-i", self._path, "-map", "0:a:0", "-vn", "-ac", "1", "-ar", str(ROUGH), "-f", "s16le", "-"),
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **QUIET)
            with self._process as process:
                while self.known < len(self.bars) and not self._stopped:
                    data = process.stdout.read(size * 2)
                    if len(data) < 2:
                        break
                    now = np.frombuffer(data[:len(data) // 2 * 2], np.int16).astype(np.float32)
                    self.bars[self.known] = np.abs(now).max() / 32768
                    self.known += 1
                process.kill()
        except OSError:
            pass
        self.over = True

    def stop(self):
        self._stopped = True
        if self._process is not None:
            try:
                self._process.kill()
            except OSError:
                pass

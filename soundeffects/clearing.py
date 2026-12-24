"""Green screens: the see-through copies of videos, made one at a time in the background (see video.make_clear). A sound whose
green screen changed keeps playing its old copy (or its video as it is) until the new one is there."""

from . import video
from .sounds import SoundError


class Clearing:
    def __init__(self, plugin):
        self.plugin, self.api = plugin, plugin.api
        self.making = None              # the id of the sound whose copy is being made
        self.waiting = []               # ids of sounds that wait for theirs
        self.problems = {}              # id -> why its copy couldn't be made

    def state(self, sound):
        """"" (no green screen), "ready", "making", "waiting", "changed" (made again when it's saved) or "problem"."""
        if video.key_of(sound) is None or not sound.get("video"):
            return ""
        if video.clear_ready(sound):
            return "ready"
        if sound["id"] == self.making:
            return "making"
        if sound["id"] in self.waiting:
            return "waiting"
        return "problem" if sound["id"] in self.problems else "changed"

    def check(self, sound=None):
        """Make what's missing or out of date (of this sound, or of all of them); throw away copies that aren't wanted any more."""
        sounds = self.plugin.sounds
        changed = False
        for one in [sound] if sound is not None else list(sounds.all):
            if video.key_of(one) is None or not one.get("video"):
                if any(one.get(key) for key in video.CLEAR):
                    sounds._delete(one.get("video_clear"), one.get("video_clear_still"))
                    for key in video.CLEAR:
                        one.pop(key, None)
                    changed = True
                self.problems.pop(one["id"], None)
            elif not video.clear_ready(one) and one["id"] != self.making and one["id"] not in self.waiting:
                self.problems.pop(one["id"], None)
                self.waiting.append(one["id"])
        if changed:
            self.plugin.save()
            self._shown()
        self._next()

    def _next(self):
        if self.making is not None:
            return
        while self.waiting:
            sid = self.waiting.pop(0)
            sound = self.plugin.sounds.get(sid)
            if sound is not None and video.key_of(sound) is not None and not video.clear_ready(sound):
                break
        else:
            return
        self.making, wanted, folder = sid, dict(sound), self.api.data_dir

        def careful():
            try:
                return video.make_clear(wanted, folder), ""
            except SoundError as exc:
                return None, str(exc)
        self._shown()
        self.api.run_in_background(careful, lambda result, error: self._made(sid, *(result if error is None else (None, "something went wrong"))))

    def _made(self, sid, made, why):
        self.making = None
        sounds = self.plugin.sounds
        sound = sounds.get(sid)
        if made:
            if sound is not None and video.made_for(sound) == made["video_clear_for"]:
                old = [sound.get("video_clear"), sound.get("video_clear_still")]
                sound.update(made)
                sounds._delete(*old)
                self.plugin.save()
            else:                       # (it changed meanwhile, or it's gone: this one isn't wanted)
                sounds._delete(made["video_clear"], made["video_clear_still"])
        elif why:
            self.problems[sid] = why
            self.api.log(f"Sound effects: the green screen of {sound['name'] if sound else sid} can't be made: {why}")
        if sound is not None and made and not video.clear_ready(sound):
            self.check(sound)           # (changed while it was made: once more)
        self._shown()
        self._next()

    def _shown(self):
        if self.plugin.window is not None:
            self.plugin.window.redraw()

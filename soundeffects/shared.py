"""The sounds for other plugins, such as a command in chat that also plays one. They get this object with
api.shared("soundeffects", "player") (None while this plugin is off)."""

import os

from . import video
from .texts import CHAT, KIND_NAMES, WAYS, WORDS, chat_standard, lines, own_says

WHO = {"subs_vips": "subs"}             # what that plugin calls our choices
ALERT_TEXTS = ("IN THE ALERT", "What's under the name in the alert: the same texts for chat commands, channel points and Bits. A sound can "
               "have its own texts too (right-click its tile › Settings): those are said instead, in chat as well.", "Texts in the alert…")


class Player:
    def __init__(self, plugin):
        self.plugin = plugin

    # ------------------------------------------------------------ the commands, for a plugin that has them all in one list
    def standard(self):
        """As standard() in the Twitch plugin's extras.py: the command for a random sound, and those of sounds. ticks: {setting: text}"""
        settings = self.plugin.settings
        every = {"who": WHO.get(settings["chat_who"], settings["chat_who"]), "wait": settings["chat_wait"], "each": True,
                 "more": (*ALERT_TEXTS, self.plugin.open_texts)}
        return [{"key": "random", "name": settings["chat_word"], "first": "!sound", "on": settings["chat_random"],
                 "about": "Plays a random sound" + (", or the one they name" if settings["chat_pick"] else ""), "title": "Play a random sound",
                 "ticks": {"chat_pick": ("With a name after it, that sound", settings["chat_pick"])}, **every}] + [
                {"key": "sound:" + sound["id"], "name": sound["command"], "first": sound["command"], "on": None,
                 "about": f"Plays “{sound['name']}”", "title": f"Play “{sound['name']}”", **every}
                for sound in self.plugin.sounds.all if sound.get("command")]

    def change_standard(self, key, **values):
        """on (only of the random one), name, and the ticks."""
        if key == "random":
            names = {"on": "chat_random", "name": "chat_word"}
            self.plugin.change(**{names.get(name, name): value for name, value in values.items()})
            if self.plugin.page is not None:
                self.plugin.page.commands_changed()
            return
        sound = self.plugin.sounds.get(key.partition(":")[2])
        if sound is not None and values.get("name"):
            sound["command"] = values["name"]
            self.plugin.change()

    # ------------------------------------------------------------ the rewards, in the same way
    RULES = ("points_live", "points_break", "points_blocked", "bits_live", "bits_break", "bits_broken", "bits_first")

    def _shelf(self, key):
        """(the rewards or the Power-ups, the one that's meant)"""
        kind, _, rid = key.partition(":")
        shelf = self.plugin.channel.bits if kind == "bits" else self.plugin.channel
        return shelf, shelf.get(rid)

    def standard_rewards(self):
        """As standard_rewards() in the Twitch plugin's extras.py; also "full" (the key for other_names() there) and "plays" (see
        plays()). Those for Bits have no prompt."""
        channel, found = self.plugin.channel, []
        for kind, shelf in (("points", channel), ("bits", channel.bits)):
            for one in shelf.list:
                plays = shelf.plays(one["plays"])
                found.append({"key": f"{kind}:{one['id']}", "full": f"{self.plugin.api.id}:{one['id']}", "name": one["title"], "on": one["on"],
                              "price": one["cost"], "bits": kind == "bits", "cooldown": one["cooldown"], "most": one["most"],
                              "plays": one["plays"], "title": "Play a sound", "problem": shelf.problem(one),
                              "about": f"Plays “{plays}”" if one["plays"].startswith("sound:") else plays,
                              "more": (*ALERT_TEXTS, self.plugin.open_texts),
                              **({} if kind == "bits" else {"prompt": channel.about(one)})})
        return found

    def change_reward(self, key, **values):
        """on, name, price, cooldown, most, prompt and plays."""
        shelf, one = self._shelf(key)
        if one is None:
            return
        values = {{"name": "title", "price": "cost"}.get(k, k): v for k, v in values.items()}
        about = values.pop("prompt", None)
        about = about and "prompt" in one and shelf.typed_about(one, about)
        shelf.change(one, **values)
        if about is not None and "prompt" in one:       # ("": our own text, that follows what it plays)
            shelf.change(one, prompt=shelf.typed_about(one, about))

    def add_reward(self, bits=False):
        """A new one for a random sound, still turned off. Returns its key."""
        shelf = self.plugin.channel.bits if bits else self.plugin.channel
        return ("bits:" if bits else "points:") + shelf.add()["id"]

    def remove_reward(self, key):
        shelf, one = self._shelf(key)
        if one is not None:
            shelf.remove(one)

    def plays(self):
        """What a reward can play: {value: text}"""
        return {"all": "A random sound", **{"group:" + name: f"A random one of {name}" for name in self.groups()},
                **{"sound:" + sound["id"]: sound["name"] for sound in sorted(self.sounds(), key=lambda s: s["name"].casefold())}}

    def linked(self):
        """{the id of a Power-up that the streamer made on Twitch: what it plays}"""
        return self.plugin.channel.bits.linked

    def link(self, twitch_id, plays):
        """plays "": nothing."""
        self.plugin.channel.bits.link(twitch_id, plays)

    def rule(self, name):
        return self.plugin.settings[name]

    def change_rules(self, **values):
        self.plugin.change(**values)

    def paused(self, bits):
        """Why its rewards are paused now, or ""."""
        channel = self.plugin.channel
        return (channel.bits if bits else channel).why_paused()

    # ------------------------------------------------------------ what's said in chat, for the card in that plugin's windows (1.6.0)
    # A command, reward or Power-up shows the texts of its way. key: as in standard() or standard_rewards(), or "linked:" and Twitch's
    # id. The id of a text: its way and kind, such as "bits:rolled"; or of the own texts of a sound: "sound:", its id, ":" and the way
    # (the same as in the window of that sound, so they go back and forth).
    same_way = "Said in chat"           # (what "way" "" is called there)
    picks_one = True                    # one of the lines is picked each time: never all of them
    ways = {"none": "Not said"}

    def _of(self, key):
        """(its way, the kinds that it can play, the id of the one sound that it plays or "")"""
        kind, _, rest = key.partition(":")
        channel = self.plugin.channel
        if kind == "linked":
            plays = channel.bits.linked.get(rest, "all")
        elif kind in ("points", "bits"):
            one = (channel.bits if kind == "bits" else channel).get(rest)
            plays = one["plays"] if one is not None else "all"
        else:
            picks = key == "random" and self.plugin.settings["chat_pick"]
            return "command", ("rolled", "rare", "chosen") if picks else ("rolled", "rare") if key == "random" else ("chosen",), \
                "" if key == "random" else rest
        sound = plays[6:] if plays.startswith("sound:") else ""
        return "points" if kind == "points" else "bits", ("chosen",) if sound else ("rolled", "rare"), sound

    def text_groups(self, key):
        way, kinds, sound = self._of(key)
        own = [(f"sound:{sound}:{way}", "This sound only")] if self.plugin.sounds.get(sound) is not None else []
        return [(WAYS[way], own + [(f"{way}:{kind}", ("Every sound they choose" if own else KIND_NAMES[kind])) for kind in kinds])]

    def empty_said(self, tid):
        """What an empty text means, in the card."""
        return "Empty: the texts for every sound they choose are said." if tid.startswith("sound:") else ""

    def text(self, tid):
        if tid.startswith("sound:"):
            _, sid, way = tid.split(":")
            sound = self.plugin.sounds.get(sid) or {}
            return {"text": "\n".join(own_says(sound, way)), "standard": "", "way": "", "all": False, "part": False}
        way, _, kind = tid.partition(":")
        settings = self.plugin.settings
        return {"text": "\n".join(settings["chat_texts"][way][kind]), "standard": "\n".join(chat_standard(way)[kind]),
                "way": "" if settings["said"][way][kind] else "none", "all": False, "part": False}

    def change_text(self, tid, text, way, sends_all=False):
        if tid.startswith("sound:"):            # (always said: "Not said" is for the texts of every sound)
            _, sid, texts_way = tid.split(":")
            sound = self.plugin.sounds.get(sid)
            if sound is not None:
                says = {w: own_says(sound, w) for w in WAYS}
                says[texts_way] = lines(text, CHAT)
                sound["says"] = {w: them for w, them in says.items() if them}
                self.plugin.change()
            return
        texts_way, _, kind = tid.partition(":")
        settings = self.plugin.settings
        texts = {w: {k: list(them) for k, them in kinds.items()} for w, kinds in settings["chat_texts"].items()}
        said = {w: dict(kinds) for w, kinds in settings["said"].items()}
        texts[texts_way][kind], said[texts_way][kind] = lines(text, CHAT), way != "none"
        self.plugin.change(chat_texts=texts, said=said)

    def text_words(self, tid):
        return [(name, about) for name, about in WORDS if name != "bits" or tid.startswith("bits:") or tid.endswith(":bits")]

    def example(self, tid, line, way="", user="Ann"):
        sound = self.plugin.sounds.pick() or {"id": "", "name": "Applause", "group": "Crowd"}
        if tid.startswith("sound:"):
            sound = self.plugin.sounds.get(tid.split(":")[1]) or sound
        return self.plugin.texts.fill(line, sound, user, 100 if tid.startswith("bits:") or tid.endswith(":bits") else 0)

    def _twitch(self):
        return self.plugin.channel.twitch if self.plugin.channel is not None else None

    def connected(self):
        twitch = self._twitch()
        return twitch is not None and twitch.connected()

    def test_text(self, tid, line, way=""):
        """Say an example in the real chat. Returns what was said, or ""."""
        twitch = self._twitch()
        if twitch is None or not twitch.connected():
            return ""
        streamer = getattr(twitch, "streamer", "") or "Ann"
        return twitch.say(self.example(tid, line, way, streamer), streamer) or ""

    # ------------------------------------------------------------ the sounds
    def problem(self, what):
        """Why this (see play()) can't be played right now, or ""."""
        line, (kind, _, name) = self.plugin.line, what.partition(":")
        sound = self.plugin.sounds.get(name) if kind == "sound" else None
        if kind == "sound" and sound is None or kind != "sound" and \
                not any(self.plugin.sounds.pickable(one) for one in self.plugin.sounds.within(name if kind == "group" else None)):
            return "the sound is gone"
        if sound is not None and sound.get("off"):
            return "the sound is turned off"
        if line.silent:
            return "the sounds have no output"
        return "too many sounds are waiting" if len([i for i in line.waiting if not i.bits]) >= self.plugin.settings["most"] else ""

    def sounds(self):
        """[{"id", "name", "group"}]"""
        return [{key: sound[key] for key in ("id", "name", "group")} for sound in self.plugin.sounds.all]

    def picture_token(self, sid):
        """A short text that changes when the picture of a sound does ("" if it has none), so another plugin knows when to ask
        picture() again: such as the Stream helper dock in OBS, that shows it on the button of its reward."""
        sound = self.plugin.sounds.get(sid)
        file = sound and (sound.get("video_still") if video.has(sound) else sound.get("picture"))
        try:
            return f"{file}:{os.path.getmtime(os.path.join(self.plugin.api.data_dir, file)):.0f}" if file else ""
        except OSError:
            return ""

    def picture(self, sid):
        """(bytes, kind) of the picture of a sound (of a video: its first picture), or None."""
        sound = self.plugin.sounds.get(sid)
        return self.plugin.alert.picture(sound) if sound else None

    def groups(self):
        """Their names."""
        return [group["name"] for group in self.plugin.sounds.groups]

    def play(self, what="all", who="", alert=False):
        """what: "all" (a random one), "group:" and its name (a random one of that group) or "sound:" and its id. who: the
        viewer. It waits for its turn as the user chose; with alert (it belongs to something on
        screen) without the silence before it. There's no alert: that's for the other plugin. Returns the name of
        the sound, or "" if nothing plays."""
        kind, _, name = what.partition(":")
        sounds, rolled = self.plugin.sounds, kind != "sound"
        sound = sounds.pick(name if kind == "group" else None) if rolled else sounds.get(name)
        return sound["name"] if sound is not None and self.plugin.line.play(sound, who, "alert" if alert else "plugin", rolled) else ""

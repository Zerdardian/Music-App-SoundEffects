"""The sounds on the user's Twitch channel: rewards for channel points, and commands in chat. The Twitch plugin does the
talking (see its extras.py); here is what they play, and when they're paused.

A reward is a dict in the settings, see shelf.py; with prompt (what viewers read with it; "": ours). The Power-ups for Bits are
in bits.py.
"""

import time

from .bits import Bits
from .rising import Rising
from .shelf import LONGEST_ABOUT, Shelf
from .texts import kind_of

LOOK = 1000                     # ms between looking if the Twitch plugin is (still) on, and if the rewards are paused
ROLES = {"subs_vips": {"subscriber", "vip"}, "mods": set()}     # who can use commands; mods and the user always can
WHY = {"full": "Too many sounds are waiting right now.", "broken": "That sound can't be played right now.",
       "stopped": "The sounds were stopped.", "none": "There's no sound to play right now.",
       "off": "That sound is turned off right now."}


def command(text):
    """A command as the user means it: one word with a ! in front, or ""."""
    word = "".join(text.split()).lstrip("!")[:30]
    return "!" + word.casefold() if word else ""


class Channel(Shelf):
    SETTING, MORE = "rewards", {"prompt": ""}

    def __init__(self, plugin):
        super().__init__(plugin)
        self.bits = Bits(plugin, self)
        self.twitch = None              # the Twitch plugin's Extras
        self.rising = Rising(self)
        self._paused = None             # were the rewards paused, the last time we looked?
        self._answered = {}             # viewer -> when they last played a sound with a command
        self._look()

    # ------------------------------------------------------------ the rewards
    def _sync(self, changed=()):
        if self.twitch is not None:
            self.twitch.sync(self.api.id, changed)

    def _names(self):
        return self.twitch.reward_names(self.api.id) if self.twitch is not None else set()

    def _prompt(self, reward):
        what = f"“{self.plays(reward['plays'])}”" if reward["plays"].startswith("sound:") else "a random sound"
        return f"Plays {what} on stream. If it can't be played, you get your points back."

    def about(self, reward):
        """What viewers read with it."""
        return reward["prompt"] or self._prompt(reward)

    def typed_about(self, reward, text):
        """What to keep of what the user typed: "" if it's our own text (that follows what it plays), or nothing."""
        text = " ".join(text.split())[:LONGEST_ABOUT]
        return "" if text == self._prompt(reward) else text

    @property
    def shelves(self):
        return self, self.bits

    # ------------------------------------------------------------ pausing them
    def why_paused(self):
        """Why viewers can't use the rewards now, or ""."""
        settings = self.plugin.settings
        if settings["viewers_off"]:
            return "you turned the viewers' sounds off (Stream Deck)"
        if settings["points_live"] and (self.twitch is None or not self.twitch.live):
            return "you aren't streaming"
        if settings["points_break"] and self.api.starting_soon is not None:
            return "“Starting soon…” is on"
        if settings["points_break"] and self.api.on_break is not None:
            return "you're on a break"
        return ""

    def _look(self):
        twitch = self.api.shared("twitch", "extras")
        if twitch is not self.twitch:
            self.twitch = twitch
            self._paused = bool(self.why_paused())
            if twitch is not None:
                twitch.join(self.api.id, self)
            self.plugin.status_changed()
        else:
            self.look_again()
        self.rising.look_again()
        self.api.after(LOOK, self._look)

    def look_again(self):
        """Do the rewards have to be paused, or opened again?"""
        self.bits.look_again()
        paused = bool(self.why_paused())
        if paused != self._paused:
            self._paused = paused
            if self.twitch is not None and self.list:
                self.twitch.sync(self.api.id)
            self.plugin.status_changed()

    def status(self):
        """(what's needed, text) for the page: "plugin", "connect", "permission", "own" or ""."""
        if self.twitch is None:
            return "plugin", "This needs the Twitch plugin: turn it on in Settings › Plugins."
        need, text = self.twitch.status()
        if not need and not any(r["on"] for r in self.list):
            return "", "Off. Tick a reward to put it on your channel."
        why = self.why_paused()
        if not need and text.startswith("●") and why:
            return "", f"On your channel, but paused now: {why}."
        return need, text

    def problem(self, reward):
        return self.twitch.problem(self.api.id, reward["id"]) if self.twitch is not None and reward["on"] else ""

    # ------------------------------------------------------------ what the Twitch plugin asks and tells
    def rewards(self):
        closed = bool(self.why_paused())
        return {r["id"]: {"on": r["on"], "title": r["title"], "cost": r["cost"], "prompt": self.about(r),
                          "cooldown": r["cooldown"], "most": r["most"], "color": self.color(r), "closed": closed,
                          "changed": r["changed"]} for r in self.list}

    def reward_synced(self, rid, values):
        reward = self.get(rid)
        if reward is None:
            return
        if values.get("prompt") in ("", self._prompt(reward)):
            del values["prompt"]
        before = dict(reward)
        reward.update(values, changed=False)
        if reward != before:
            self.plugin.save()
        if values:
            self.plugin.rewards_changed()

    # (the Power-ups)
    def powerups(self):
        return self.bits.powerups()

    def powerup_synced(self, key, values):
        self.bits.synced(key, values)

    def powerup_used(self, key, use):
        self.bits.used(key, use)

    def powerups_linked(self):
        return list(self.bits.linked)

    def linked_used(self, twitch_id, use):
        self.bits.linked_used(twitch_id, use)

    def status_changed(self):
        self.look_again()
        self.plugin.status_changed()

    def reward_used(self, rid, use):
        reward, answer = self.get(rid), use["answer"]
        if reward is None or use["blocked"] and self.plugin.settings["points_blocked"]:
            answer("" if reward is None else "You can't use that here.", False)
            return
        user, random = use["user"], not reward["plays"].startswith("sound:")

        def done(sound, why):
            answer(WHY[why] if why else self.plugin.texts.chat(sound, user, kind_of(sound, random), "points"), not why)
            if not why:
                self.worked("points:" + rid, use, sound)
                self.rising.used(rid)
        self.play(reward["plays"], user, "points", done)

    def worked(self, key, use, sound):
        """For the plugin that has all rewards in its list (see shared.py): more can happen after it."""
        if hasattr(self.twitch, "reward_worked"):
            self.twitch.reward_worked(self.api.id, key, use, {"sound": sound["name"]})

    def play(self, plays, user, source, then, bits=0):
        """then(sound, "") once it plays, or then(None, why) if it doesn't."""
        kind, _, what = plays.partition(":")
        sounds, random = self.plugin.sounds, kind != "sound"
        sound = sounds.pick(what if kind == "group" else None) if random else sounds.get(what)
        if sound is None:
            then(None, "none")
            return
        self.plugin.line.play(sound, user, source, random, lambda why: then(sound, why), bits)

    # ------------------------------------------------------------ commands in chat
    @property
    def managed(self):
        """Does another plugin, such as Stream helper, have all commands in its own list? (See shared.py.)"""
        return getattr(self.twitch, "managed", False)

    def commands(self):
        settings = self.plugin.settings
        own = [s["command"] for s in self.plugin.sounds.all if s.get("command")]
        return own + ([settings["chat_word"]] if settings["chat_random"] and settings["chat_word"] else [])

    def command_problem(self, word, sound=None):
        """Why this word can't be a command, or "". sound: the one it's for, None: for a random one."""
        if not word:
            return ""
        owner = self.twitch.taken_by(word, self.api.id) if self.twitch is not None else ""
        if owner:
            return f"{word} is already a command of " + {"twitch": "the Twitch plugin", "streamhelper": "Stream helper"}.get(owner, owner) + "."
        for other in self.plugin.sounds.all:
            if other is not sound and other.get("command") == word:
                return f"{word} already plays “{other['name']}”."
        if sound is not None and word == self.plugin.settings["chat_word"]:
            return f"{word} is the command for a random sound."
        return ""

    def command_typed(self, word, rest, message):
        settings, sounds, mod = self.plugin.settings, self.plugin.sounds, message["mod"]
        who, word, rule = settings["chat_who"], word.casefold(), message.get("rule")     # (a rule: see managed())
        may = rule["may"] if rule else mod or who not in ROLES or bool(message["roles"] & ROLES[who])
        if not may or not mod and message["blocked"] and settings["points_blocked"] or settings["viewers_off"]:
            return
        now, viewer = time.monotonic(), (word, message["user_id"] if rule["each"] else "") if rule else message["user_id"]
        if not mod and now - self._answered.get(viewer, -1e9) < (rule["wait"] if rule else settings["chat_wait"]):
            return
        if word == settings["chat_word"] and settings["chat_random"]:
            plays, sound = "all", None
            if rest and settings["chat_pick"]:
                sound = sounds.named(rest)
                if sound is None:
                    return
        else:
            sound = next((s for s in sounds.all if s.get("command") == word), None)
            if sound is None:
                return
        plays = "sound:" + sound["id"] if sound else "all"
        if len(self._answered) > 5000:
            self._answered.clear()
        self._answered[viewer] = now

        def done(played, why):
            if why:
                self._answered.pop(viewer, None)            # (they can try again)
                return
            text = self.plugin.texts.chat(played, message["user"], kind_of(played, sound is None), "command")
            if text:
                message["answer"](text, "message")
            message.get("worked", lambda values: None)({"sound": played["name"]})
        self.play(plays, message["user"], "chat", done)

    def close(self):
        if not self.managed:            # (without us nothing would make them cheaper again)
            self.rising.look_again(everything=True)
        if self.twitch is not None:
            self.twitch.leave(self.api.id)

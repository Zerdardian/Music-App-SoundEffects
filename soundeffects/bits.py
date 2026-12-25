"""Power-ups: sounds that viewers pay for with Bits. The Twitch plugin does the talking (see its powerups.py); here is what
they play, and when they're paused.

Bits are real money, and Twitch has no way to give them back. So what's paid for always gets a place in the line, waits while
the sounds have no output, and the Power-ups are paused as soon as a sound can't be played.

"linked" are the Power-ups that the user made on Twitch: {Twitch's id: what it plays}. Those can't be changed or paused here.
"""

from .shelf import Shelf
from .sounds import in_group
from .texts import kind_of


class Bits(Shelf):
    SETTING = "powerups"
    COST, LOWEST, HIGHEST = 10, 10, 10_000
    HEADS = {"REWARD": "POWER-UP", "POINTS": "BITS"}

    def __init__(self, plugin, channel):
        super().__init__(plugin)
        self.channel = channel
        self._closed = None             # why each was paused, the last time we looked

    # ------------------------------------------------------------ the Twitch plugin
    @property
    def twitch(self):
        """The Twitch plugin's Extras, if it knows about Power-ups."""
        return self.channel.twitch if hasattr(self.channel.twitch, "sync_bits") else None

    def _sync(self, changed=()):
        if self.twitch is not None:
            self.twitch.sync_bits(self.api.id, changed)

    def _names(self):
        return self.twitch.bits_names(self.api.id) if self.twitch is not None else set()

    @property
    def others(self):
        """The Power-ups that the user made on Twitch."""
        return self.twitch.others_bits() if self.twitch is not None else []

    # ------------------------------------------------------------ those made on Twitch
    @property
    def linked(self):
        return self.plugin.settings["linked"]

    def link(self, twitch_id, plays):
        """plays "": nothing."""
        linked = {k: v for k, v in self.linked.items() if k != twitch_id}
        self.plugin.settings["linked"] = {**linked, twitch_id: plays} if plays else linked
        self._save()

    def group_renamed(self, old, new):
        super().group_renamed(old, new)
        self._relink(lambda plays: "group:" + new if plays == "group:" + old else plays)

    def group_gone(self, name):
        super().group_gone(name)
        self._relink(lambda plays: "all" if plays == "group:" + name else plays)

    def sound_gone(self, sound):
        super().sound_gone(sound)
        self._relink(lambda plays: "" if plays == "sound:" + sound["id"] else plays)

    def _relink(self, now):
        linked = {k: now(v) for k, v in self.linked.items() if now(v)}
        if linked != self.linked:
            self.plugin.settings["linked"] = linked
            self._save()

    # ------------------------------------------------------------ pausing them
    def why_paused(self):
        """Why viewers can't use them now, or ""."""
        settings = self.plugin.settings
        if settings["viewers_off"]:
            return "you turned the viewers' sounds off (Stream Deck)"
        if settings["bits_live"] and (self.channel.twitch is None or not self.channel.twitch.live):
            return "you aren't streaming"
        if settings["bits_break"] and self.api.starting_soon is not None:
            return "“Starting soon…” is on"
        if settings["bits_break"] and self.api.on_break is not None:
            return "you're on a break"
        if settings["bits_broken"] and self.plugin.line.silent:
            return "the sounds have no output. Choose one, or play a sound to try again"
        return ""

    def _one_closed(self, one, why):
        kind, _, what = one["plays"].partition(":")
        sounds = self.plugin.sounds
        there = sounds.get(what) if kind == "sound" else any(
            sounds.pickable(s) and (kind == "all" or in_group(s, what)) for s in sounds.all)
        return bool(why) or not there

    def look_again(self):
        if self.plugin.channel is None:         # (still being made)
            return
        why = self.why_paused()
        closed = why, [self._one_closed(one, why) for one in self.list]
        if closed != self._closed:
            first, self._closed = self._closed is None, closed
            if self.list and not first:
                self._sync()
            self.plugin.status_changed()

    def status(self):
        """(what's needed, text): "plugin", "connect", "permission", "own" or ""."""
        if self.channel.twitch is None:
            return "plugin", "This needs the Twitch plugin: turn it on in Settings › Plugins."
        if self.twitch is None:
            return "plugin", "This needs a newer Twitch plugin: update the player."
        need, text = self.twitch.bits_status()
        why = self.why_paused()
        if not need and text.startswith("●") and why and any(one["on"] for one in self.list):
            return "", f"On your channel, but paused now: {why}."
        return need, text

    def problem(self, one):
        return self.twitch.bits_problem(self.api.id, one["id"]) if self.twitch is not None and one["on"] else ""

    # ------------------------------------------------------------ what the Twitch plugin asks and tells
    def powerups(self):
        why = self.why_paused()
        return {one["id"]: {"on": one["on"], "title": one["title"], "bits": one["cost"], "cooldown": one["cooldown"], "most": one["most"],
                            "color": self.color(one), "closed": self._one_closed(one, why), "changed": one["changed"]} for one in self.list}

    def synced(self, key, values):
        one = self.get(key)
        if one is None:
            return
        before = dict(one)
        if "bits" in values:
            values["cost"] = values.pop("bits")
        one.update(values, changed=False)
        if one != before:
            self.plugin.save()
        if values:
            self.plugin.rewards_changed()

    def used(self, key, use):
        one = self.get(key)
        self._play(one["plays"] if one is not None else "all", use, "bits:" + key)

    def linked_used(self, twitch_id, use):
        self._play(self.linked.get(twitch_id, "all"), use)

    def _play(self, plays, use, key=""):
        """It's paid for, so it plays: another sound if this one is gone."""
        if plays.startswith("sound:") and (self.plugin.sounds.get(plays[6:]) or {"off": True}).get("off"):
            plays = "all"               # (gone or turned off: a random one, as Bits never go back)
        random, user, bits = not plays.startswith("sound:"), use["user"], use["bits"]

        def done(sound, why):
            if why:
                self.api.log(f"{user} paid {bits} Bits for “{use['title']}”, but it wasn't played ({why})")
                self.api.flash(f"{user} paid {bits} Bits for “{use['title']}”, but it wasn't played")
                use["answer"]("" if why == "stopped" else f"Sorry {user}, that sound can't be played right now.")
                return
            use["answer"](self.plugin.texts.chat(sound, user, kind_of(sound, random), "bits", bits))
            if key:
                self.channel.worked(key, use, sound)
        self.channel.play(plays, user, "bits", done, bits)

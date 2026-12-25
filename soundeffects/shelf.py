"""What viewers can buy to play a sound: a list of rewards (channel points, see channel.py) or Power-ups (Bits, see bits.py).

Each is a dict in the settings: id, on, title, cost, cooldown (seconds), most (times per stream, 0: no limit), plays ("all",
"group:" and its name, or "sound:" and its id) and changed (it still has to go to Twitch).
"""

import uuid

LONGEST_NAME = 45               # what Twitch allows
LONGEST_ABOUT = 200


class Shelf:
    SETTING = ""                # where the list is
    COST, LOWEST, HIGHEST = 200, 1, 1_000_000
    MORE = {}                   # what else one has
    HEADS = {}                  # other words above the list in Settings

    def __init__(self, plugin):
        self.plugin, self.api = plugin, plugin.api

    def _sync(self, changed=()):
        """Tell the Twitch plugin."""

    def _names(self):
        """Those that are taken by others on the channel, in small letters."""
        return set()

    @property
    def list(self):
        return self.plugin.settings[self.SETTING]

    def get(self, rid):
        return next((r for r in self.list if r["id"] == rid), None)

    def of(self, sound):
        """The reward that plays just this sound, or None."""
        return next((r for r in self.list if r["plays"] == "sound:" + sound["id"]), None)

    def add(self, **values):
        title = self.free_title(values.pop("title", "") or "Random sound effect")
        reward = {"id": uuid.uuid4().hex[:8], "on": False, "title": title, "cost": self.COST, "cooldown": 30, "most": 0,
                  "plays": "all", "changed": True, **self.MORE, **values}
        self.list.append(reward)
        self._save({reward["id"]})
        return reward

    def change(self, reward, **values):
        if "on" in values:
            reward.pop("with_sound", None)      # (turned on or off another way: not with its sound any more)
        if any(reward.get(k) != v for k, v in values.items()):
            reward.update(values, changed=True)
            self._save({reward["id"]})

    def remove(self, *rewards):
        self.plugin.settings[self.SETTING] = [r for r in self.list if r not in rewards]
        self._save()

    def _save(self, changed=()):
        self.plugin.save()
        self._sync(changed)
        self.plugin.rewards_changed()

    def taken(self, title, rid=""):
        """Is there another reward with this name? (Twitch wants them all to be different.)"""
        title = title.casefold()
        return any(r["title"].casefold() == title for r in self.list if r["id"] != rid) or \
            title in self._names()

    def free_title(self, title, rid=""):
        title = " ".join(title.split())[:LONGEST_NAME] or "Sound effect"
        name, n = title, 2
        while self.taken(name, rid):
            name, n = f"{title[:LONGEST_NAME - 4]} {n}", n + 1
        return name

    def price(self, typed):
        """The price in what the user typed, or 0 if there's none in it."""
        digits = "".join(c for c in typed if c in "0123456789")
        return max(self.LOWEST, min(int(digits[:9]), self.HIGHEST)) if digits.strip("0") else 0

    def plays(self, plays):
        """What "all", "group:…" or "sound:…" is, in words."""
        kind, _, what = plays.partition(":")
        if kind == "sound":
            sound = self.plugin.sounds.get(what)
            return sound["name"] if sound else "A sound that's gone"
        return f"Random: {what}" if kind == "group" else "Random: all sounds"

    def group_renamed(self, old, new):
        theirs = [r for r in self.list if r["plays"] == "group:" + old]
        for reward in theirs:
            reward.update(plays="group:" + new, changed=True)
        if theirs:
            self._save({r["id"] for r in theirs})

    def group_gone(self, name):
        """Its rewards are turned off: they'd play something else than viewers think."""
        gone = [r for r in self.list if r["plays"] == "group:" + name]
        for reward in gone:
            reward.update(plays="all", on=False, changed=True)
        if gone:
            self._save({r["id"] for r in gone})

    def sound_gone(self, sound):
        gone = [r for r in self.list if r["plays"] == "sound:" + sound["id"]]
        if gone:
            self.remove(*gone)

    def color(self, reward):
        kind, _, what = reward["plays"].partition(":")
        sounds = self.plugin.sounds
        if kind == "group":
            return next((g["color"] for g in sounds.groups if g["name"] == what), "")
        sound = sounds.get(what) if kind == "sound" else None
        return (sounds.color(sound) or "") if sound else ""

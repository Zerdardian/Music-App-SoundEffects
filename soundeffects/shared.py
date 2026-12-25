"""The sounds for other plugins, such as a command in chat that also plays one. They get this object with
api.shared("soundeffects", "player") (None while this plugin is off)."""


WHO = {"subs_vips": "subs"}             # what that plugin calls our choices


class Player:
    def __init__(self, plugin):
        self.plugin = plugin

    # ------------------------------------------------------------ the commands, for a plugin that has them all in one list
    def standard(self):
        """As standard() in the Twitch plugin's extras.py: the command for a random sound, and those of sounds. ticks: {setting: text}"""
        settings = self.plugin.settings
        every = {"who": WHO.get(settings["chat_who"], settings["chat_who"]), "wait": settings["chat_wait"], "each": True,
                 "more": ("WHAT IT SAYS", "In chat and in its alert: the same texts are for channel points and Bits.", "Texts of sounds…",
                          self.plugin.open_texts)}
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
                              "more": ("WHAT IT SAYS", "In chat and in its alert: the same texts are for every reward that plays a sound.",
                                       "Texts of sounds…", self.plugin.open_texts),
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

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

    # ------------------------------------------------------------ the sounds

    def sounds(self):
        """[{"id", "name", "group"}]"""
        return [{key: sound[key] for key in ("id", "name", "group")} for sound in self.plugin.sounds.all]

    def groups(self):
        """Their names."""
        return [group["name"] for group in self.plugin.sounds.groups]

    def play(self, what="all", who=""):
        """what: "all" (a random one), "group:" and its name (a random one of that group) or "sound:" and its id. who: the
        viewer. It waits for its turn as the user chose. There's no alert: that's for the other plugin. Returns the name of
        the sound, or "" if nothing plays."""
        kind, _, name = what.partition(":")
        sounds, rolled = self.plugin.sounds, kind != "sound"
        sound = sounds.pick(name if kind == "group" else None) if rolled else sounds.get(name)
        return sound["name"] if sound is not None and self.plugin.line.play(sound, who, "plugin", rolled) else ""

"""The sounds for other plugins, such as a command in chat that also plays one. They get this object with
api.shared("soundeffects", "player") (None while this plugin is off)."""


class Player:
    def __init__(self, plugin):
        self.plugin = plugin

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

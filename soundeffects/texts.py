"""What's said when a sound plays, in chat and under its name in the alert: lists of texts, and one of them is picked each time.

There's a list for each place (chat or alert) and kind (chosen, rolled or rare), and a sound can have its own: "says" for
chat and "texts" for the alert. An empty list of a sound means: those from the settings.
"""

import random

CHAT, ALERT = "chat", "alert"
KINDS = ("chosen", "rolled", "rare")
LONGEST = {CHAT: 300, ALERT: 100}
MOST = 50                       # texts in a list
OWN = {CHAT: "says", ALERT: "texts"}
POINTS = "channel points"
WORDS = [("user", "the viewer"), ("sound", "the name of the sound"), ("group", "the group it's in"),
         ("points", "what your channel points are called"), ("times", "how often it played since you started the player"), ("bits", "how many Bits it was: only used if it was paid with Bits")]
STANDARD = {
    CHAT: {"chosen": ["{user} plays “{sound}”", "{sound}, and it's {user}'s fault.", "“{sound}”! That's number {times}."],
           "rolled": ["{user} got “{sound}”!", "The dice say: {sound}. Thanks {user}!", "{user} wanted something nice. It's {sound}."],
           "rare": ["★ {user} got the rare “{sound}”!", "No way, {user}! “{sound}”!"]},
    ALERT: {"chosen": ["for {user}", "{user} had to", "thanks, {user}"],
            "rolled": ["{user} rolled the dice", "{user} tried their luck", "Blame {user}"],
            "rare": ["{user} got a rare one!", "1 in 50, and {user} got it"]}}
OLD_SAY = "{user} got “{sound}”!"       # the standard one from before 1.1.0


def lines(text, where):
    """The texts in what the user typed, one on each line."""
    return [line for line in (" ".join(line.split())[:LONGEST[where]] for line in text.splitlines()) if line][:MOST]


def standard():
    return {where: {kind: list(texts) for kind, texts in kinds.items()} for where, kinds in STANDARD.items()}


def carry_over(settings):
    """Settings from before 1.1.0: one text for chat, and one for the alert of a sound."""
    said = settings.pop("say_text", None)
    say = settings.pop("say", None)
    if "texts" not in settings:
        texts = settings["texts"] = standard()
        if said is not None and said != OLD_SAY:
            for kind in ("rolled", "rare"):
                texts[CHAT][kind] = [said] if said.strip() else []
        if say is not None:
            settings["say_rolled"] = settings["say_rare"] = bool(say)
    else:
        whole = standard()
        for where, kinds in whole.items():          # (nothing is missing)
            kept = settings["texts"].get(where) or {}
            kinds.update({kind: kept[kind] for kind in KINDS if isinstance(kept.get(kind), list)})
        settings["texts"] = whole
    for sound in settings["sounds"]:
        old = sound.pop("text", "")
        if old and not sound.get("texts"):
            sound["texts"] = [old]


def kind_of(sound, rolled):
    return "chosen" if not rolled else "rare" if sound["often"] == "rare" else "rolled"


class Texts:
    def __init__(self, plugin):
        self.plugin = plugin
        self.played = {}                # sound id -> how often since the player was started
        self._last = {}                 # list -> the text that was picked the last time

    def count(self, sound):
        self.played[sound["id"]] = self.played.get(sound["id"], 0) + 1

    def pick(self, key, texts):
        """One of these, not the same twice in a row if there are more."""
        texts = list(dict.fromkeys(texts))
        if len(texts) > 1:
            texts = [t for t in texts if t != self._last.get(key)]
        text = random.choice(texts) if texts else ""
        self._last[key] = text
        return text

    def of(self, where, sound, kind):
        """(a name for its list, the list) that this sound uses."""
        own = sound.get(OWN[where])
        return ((where, sound.get("id")), own) if own else ((where, kind), self.plugin.settings["texts"][where][kind])

    def fill(self, text, sound, user=None, bits=0):
        """user None: leave {user} as it is (the alert gives the name its own colour)."""
        channel = self.plugin.channel
        twitch = channel.twitch if channel is not None else None
        name = getattr(twitch, "points_name", lambda: "")() or POINTS
        values = {"sound": sound["name"], "group": sound["group"], "points": name,
                  "times": str(max(1, self.played.get(sound.get("id"), 0)))}
        if bits:
            values["bits"] = str(bits)
        if user is not None:
            values["user"] = user
        # (In one go, so a viewer called {sound} stays that.)
        parts = text.split("{")
        for i, part in enumerate(parts[1:], 1):
            word, end, rest = part.partition("}")
            parts[i] = values[word] + rest if end and word in values else "{" + part
        return "".join(parts)

    @staticmethod
    def _fitting(texts, bits):
        """Those with {bits} are for what was paid with Bits; if there are, they go first then."""
        about = [t for t in texts if "{bits}" in t]
        return about if bits and about else [t for t in texts if t not in about]

    def chat(self, sound, user, kind, bits=0):
        """What's said in chat, or "" for nothing. A sound's own texts are always said."""
        if not sound.get("says") and not self.plugin.settings["say_" + kind]:
            return ""
        key, texts = self.of(CHAT, sound, kind)
        return self.fill(self.pick(key, self._fitting(texts, bits)), sound, user, bits)[:450]

    def alert(self, sound, kind, named=True, bits=0):
        """The line in the alert, with {user} still in it. named: the viewer's name can be shown."""
        key, texts = self.of(ALERT, sound, kind)
        texts = self._fitting(texts, bits)
        if not named:
            texts = [t for t in texts if "{user}" not in t]
        return self.fill(self.pick(key, texts), sound, bits=bits)

"""Rewards for channel points that cost more each time they're used, and go back to their normal price later. Never for Bits.

settings["rising"] is {the id of a reward: {"add" (how much), "percent" (is that a percentage of the price?), "top" (the most it can
cost, 0: no limit), "back" (minutes after the last use that it goes back; 0: only with a new stream)}}. While it's more expensive
there are also "base" (the normal price), "now" (what we made of it) and "at" (when it was last used; 0: go back). Is the price not
"now" any more, then the user changed it, here or on Twitch: that's the normal one then.

Stream helper has all rewards in its list, and makes them more expensive itself (see its rising.py). While it's on, it does that for
these too, and what's chosen here goes there; ours only follows, for when Stream helper is off.
"""

import time
import tkinter as tk
from tkinter import ttk

MOST = 1_000_000                # what Twitch allows
RULES = ("add", "percent", "top", "back")
BACK = {0: "With a new stream", 5: "5 minutes after the last", 10: "10 minutes after the last", 30: "30 minutes after the last",
        60: "1 hour after the last"}
INTERRUPTED = 1800              # seconds: a stream that starts again within this is the same one
RED = "#ff6b6b"


def rules(rise):
    return {name: rise[name] for name in RULES} if rise else None


def next_price(rise, price):
    more = max(1, round(price * rise["add"] / 100)) if rise["percent"] else rise["add"]
    return max(price, min(price + more, rise["top"] or MOST, MOST))


def about(rise, price):
    """The first prices: "500, 550, 600…"."""
    them = [price]
    while len(them) < 4 and next_price(rise, them[-1]) != them[-1]:
        them.append(next_price(rise, them[-1]))
    return ", ".join(map(str, them)) + ("…" if next_price(rise, them[-1]) != them[-1] else "")


def short(rise):
    """For on a button."""
    if not rise:
        return "No"
    return f"+{rise['add']}{'%' if rise['percent'] else ''}" + (f", up to {rise['top']}" if rise["top"] else " each time")


class Rising:
    def __init__(self, channel):
        self.channel, self.plugin = channel, channel.plugin
        self._theirs = None             # Stream helper's, the last time we looked

    @property
    def all(self):
        if self.plugin.settings["rising"] is None:
            self.plugin.settings["rising"] = {}
        return self.plugin.settings["rising"]

    @property
    def theirs(self):
        """That of Stream helper, or None while it's off."""
        return self.plugin.api.shared("streamhelper", "rising") if self.channel.managed else None

    def _key(self, rid):
        return f"{self.plugin.api.id}:points:{rid}"

    def of(self, reward):
        theirs = self.theirs
        return (theirs.of(self._key(reward["id"])) if theirs is not None else self.all.get(reward["id"])) if reward else None

    def is_up(self, reward):
        rise = self.of(reward)
        return bool(rise) and "base" in rise and rise["now"] == reward["cost"] != rise["base"]

    def normal(self, reward):
        """What it costs when nobody used it yet."""
        return self.of(reward)["base"] if self.is_up(reward) else reward["cost"]

    def choose(self, reward, price, rise):
        """Its normal price, and add, percent, top and back, or None if it always costs the same. Returns what it has to cost now."""
        rise, before, theirs, rid = rules(rise), self.of(reward), self.theirs, reward["id"]
        keeps = self.is_up(reward) and before["base"] == price and rise is not None and reward["cost"] <= (rise["top"] or MOST)
        if rise is None:
            self.all.pop(rid, None)
        else:
            self.all[rid] = {**rise, **({key: before[key] for key in ("base", "now", "at")} if keeps and theirs is None else {})}
        self.plugin.save()
        if theirs is not None and (rise or before):
            theirs.choose({"id": self._key(rid), "price": reward["cost"]}, price, rise)
            theirs.plugin.changed()
        return reward["cost"] if keeps else price

    def used(self, rid):
        """Its sound played: the next one is more expensive."""
        reward = self.channel.get(rid)
        rise = self.all.get(rid)
        if self.channel.managed or not rise or reward is None:
            return
        price = next_price(rise, reward["cost"])
        rise.update(base=self.normal(reward), now=price, at=time.time())
        self.channel.change(reward, cost=price)
        self.plugin.save()

    def look_again(self, everything=False):
        """(Every second.) Do some go back? And is it still the same in Stream helper?"""
        theirs, settings = self.theirs, self.plugin.settings
        if theirs is not None:
            if self._theirs is not theirs and settings["rising"] is not None:
                self._back(True)
                for reward in self.channel.list:        # (it can have been changed here while that was off)
                    rise = rules(self.all.get(reward["id"]))
                    if rise != rules(self.of(reward)):
                        theirs.choose({"id": self._key(reward["id"]), "price": reward["cost"]}, self.normal(reward), rise)
                        theirs.plugin.changed()
            self._theirs = theirs
            now = {reward["id"]: rules(self.of(reward)) for reward in self.channel.list if self.of(reward)}
            if now != settings["rising"]:
                settings["rising"] = now
                self.plugin.save()
            return
        self._theirs = None
        if self.channel.managed:                        # (an older Stream helper)
            return
        if self.channel.twitch is not None and self.channel.twitch.live:
            now, before = time.time(), settings["live_at"]
            if now - before > 60:                       # (saved once a minute)
                if now - before > INTERRUPTED:
                    for rise in self.all.values():
                        if "base" in rise:
                            rise["at"] = 0
                settings["live_at"] = now
                self.plugin.save()
        self._back(everything)

    def _back(self, everything):
        for rid, rise in list(self.all.items()):
            reward = self.channel.get(rid)
            if reward is None:
                del self.all[rid]
            elif "base" in rise and (everything or not rise["at"] or rise["back"] and time.time() - rise["at"] >= rise["back"] * 60):
                price = rise["base"] if rise["now"] == reward["cost"] else reward["cost"]
                self.all[rid] = rules(rise)
                self.channel.change(reward, cost=price)
                self.plugin.save()


class RiseWindow:
    """How a reward gets more expensive. price: its normal price; done(rise) gets the rules, or None if it always costs the same."""

    def __init__(self, plugin, parent, price, rise, done, now=None):
        self.price, self.done, self.now = price, done, now
        colors, start = plugin.api.colors(), rise or {"add": 50, "percent": False, "top": 0, "back": 0}
        win = self.win = plugin.api.open_window("More expensive each time", "430x300")
        win.withdraw()
        win.resizable(False, False)
        win.transient(parent)
        page = ttk.Frame(win, padding=(22, 18, 22, 16))
        page.pack(fill="both", expand=True)
        self.on = tk.BooleanVar(win, bool(rise))
        self.tick = ttk.Checkbutton(page, text="More expensive each time it's used", variable=self.on, takefocus=0, command=self.show)
        self.tick.pack(anchor="w", pady=(0, 10))

        def row(text):
            line = ttk.Frame(page)
            line.pack(fill="x", pady=(0, 8))
            ttk.Label(line, text=text).pack(side="left")
            return line

        def typed(line, value):
            box = tk.Entry(line, width=9, bg=colors["PANEL"], fg=colors["FG"], insertbackground=colors["FG"], relief="flat",
                           font=("Segoe UI", 11), highlightthickness=1, highlightbackground=colors["TRACK_BG"],
                           highlightcolor=colors["ACCENT"], disabledbackground=colors["BG"], disabledforeground=colors["MUTED"])
            box.insert(0, value)
            box.pack(side="right", ipady=3)
            box.bind("<KeyRelease>", lambda e: self.show())
            return box

        def pick(line, choices, value, width):
            box = ttk.Combobox(line, state="readonly", width=width, values=choices)
            box.current(value)
            box.pack(side="right")
            box.bind("<<ComboboxSelected>>", lambda e: (box.selection_clear(), self.show()))
            return box
        line = row("Goes up by")
        self.percent = pick(line, ["points", "%"], int(start["percent"]), 7)
        self.add = typed(line, str(start["add"]))
        self.add.pack_configure(padx=8)
        self.top = typed(row("Never more than"), str(start["top"] or ""))
        self.backs = list(dict.fromkeys([*BACK, start["back"]]))
        self.back = pick(row("Goes back"), [BACK.get(n, f"{n} minutes after the last") for n in self.backs], self.backs.index(start["back"]), 25)
        self.note = ttk.Label(page, style="Muted.TLabel", wraplength=380, justify="left")
        self.note.pack(anchor="w")
        buttons = ttk.Frame(page)
        buttons.pack(side="bottom", fill="x")
        ttk.Button(buttons, text="OK", style="Accent.TButton", command=self.save).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=win.destroy).pack(side="right", padx=8)
        win.bind("<Return>", lambda e: self.save())
        win.bind("<Escape>", lambda e: win.destroy())
        self.show()
        win.update_idletasks()
        win.geometry(f"+{max(0, parent.winfo_rootx() + (parent.winfo_width() - 430) // 2)}+{max(0, parent.winfo_rooty() + 120)}")
        win.deiconify()
        before = parent.grab_current()
        win.grab_set()
        win.bind("<Destroy>", lambda e: e.widget is win and before is not None and before.winfo_exists() and before.grab_set(), add="+")
        win.focus_set()

    @staticmethod
    def _number(box):
        return min(int("".join(c for c in box.get() if c in "0123456789")[:9] or 0), MOST)

    def get(self):
        if not self.on.get():
            return None
        return {"add": self._number(self.add), "percent": self.percent.current() == 1, "top": self._number(self.top),
                "back": self.backs[self.back.current()]}

    def wrong(self):
        rise = self.get()
        if rise and not rise["add"]:
            return "How much more expensive does it get each time?"
        if rise and rise["top"] and rise["top"] <= self.price:
            return "“Never more than” has to be higher than the price."
        return ""

    def show(self):
        on = self.on.get()
        for box in (self.add, self.top):
            box.configure(state="normal" if on else "disabled")
        for box in (self.percent, self.back):
            box.configure(state="readonly" if on else "disabled")
        text = f"It always costs {self.price}." if not on else "" if self.wrong() else \
            about(self.get(), self.price) + (f"   (now {self.now})" if self.now else "")
        self.note.configure(text=text, foreground="")

    def save(self):
        wrong = self.wrong()
        if wrong:
            self.note.configure(text=wrong, foreground=RED)
            return
        rise = self.get()
        self.win.destroy()
        self.done(rise)

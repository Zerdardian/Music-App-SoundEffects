"""The window "Chances": how likely each sound of a group is, when a random one of it plays (a reward, a Power-up, the chat
command, the Stream Deck, ⚄ Random), and what plays a random one of that group."""

import tkinter as tk
from tkinter import ttk

from .sounds import OFTEN, RARE

ROW = 26
GOLD = "#e0b040"


def percent(part):
    if part <= 0:
        return "never"
    value = part * 100
    if value >= 10:
        return f"{value:.0f}%"
    if value >= 0.1:
        return f"{value:.1f}%"
    return "<0.1%"


class Chances:
    def __init__(self, window, group=None):
        self.window, self.plugin, self.api = window, window.plugin, window.api
        c = self.colors = self.api.colors()
        win = self.win = self.api.open_window("Chances", "440x560")
        win.withdraw()
        win.minsize(380, 320)
        win.transient(window.owner)
        page = ttk.Frame(win, padding=(18, 14, 18, 12))
        page.pack(fill="both", expand=True)
        top = ttk.Frame(page)
        top.pack(fill="x")
        ttk.Label(top, text="A random one from").pack(side="left")
        self.which = ttk.Combobox(top, state="readonly", width=22)
        self.which.pack(side="left", padx=(8, 0))
        self.which.bind("<<ComboboxSelected>>", lambda e: self.fill())
        self.used = ttk.Label(page, style="Muted.TLabel", wraplength=400, justify="left")
        self.used.pack(fill="x", pady=(8, 8))
        self.used.bind("<Configure>", lambda e: self.used.configure(wraplength=max(200, e.width)))
        foot = ttk.Label(page, style="Muted.TLabel", justify="left", text=(
            f"★ Rare ones share {RARE * 100:g} in 100 together; the others go by how often they come up (Often counts "
            f"{OFTEN['often'][1]}×, Sometimes 1×). The same sound never comes twice in a row, so right after one plays, the "
            "others are a bit more likely. Double-click a sound to change it."))
        foot.pack(side="bottom", fill="x", pady=(8, 0))
        foot.bind("<Configure>", lambda e: foot.configure(wraplength=max(200, e.width)))
        middle = ttk.Frame(page)
        middle.pack(fill="both", expand=True)
        self.bar = ttk.Scrollbar(middle, orient="vertical")
        self.canvas = tk.Canvas(middle, highlightthickness=0, borderwidth=0, bg=c["BG"], yscrollcommand=self.bar.set)
        self.bar.configure(command=self.canvas.yview)
        self.bar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._draw())
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 120) * 2, "units"))
        self.canvas.bind("<Double-Button-1>", self._open)
        self._rows = []
        self.fill(group)
        win.update_idletasks()
        owner = window.owner
        win.geometry(f"+{max(0, owner.winfo_rootx() + (owner.winfo_width() - 440) // 2)}"
                     f"+{max(0, owner.winfo_rooty() + (owner.winfo_height() - 560) // 3)}")
        win.deiconify()
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Destroy>", lambda e: e.widget is win and self._gone(), add="+")

    def _gone(self):
        if getattr(self.window, "chances", None) is self:
            self.window.chances = None

    def show(self, group):
        """Again, for this group."""
        self.fill(group)
        self.win.deiconify()
        self.win.lift()
        self.win.focus_set()

    @property
    def group(self):
        index = self.which.current()
        return None if index <= 0 else self._groups[index - 1]

    def fill(self, group=...):
        """The sounds again (something changed); group: show that one (None: all)."""
        sounds = self.plugin.sounds
        if group is ...:
            group = self.group
        self._groups = [g["name"] for g in sounds.groups]
        if group not in self._groups:
            group = None
        self.which.configure(values=["All sounds"] + self._groups)
        self.which.current(0 if group is None else self._groups.index(group) + 1)
        chances, mine = sounds.chances(group), {s["id"]: i for i, s in enumerate(sounds.all)}
        self._rows = sorted(sounds.within(group), key=lambda s: (-chances[s["id"]], mine[s["id"]]))
        self._chances = chances
        self.used.configure(text=self._used(group))
        self._draw()

    def _used(self, group):
        """What plays a random one of this group."""
        plays, channel = "all" if group is None else "group:" + group, self.plugin.channel
        names = [f"the reward “{r['title']}”" + ("" if r["on"] else " (off)") for r in channel.list if r["plays"] == plays]
        names += [f"the Power-up “{p['title']}”" + ("" if p["on"] else " (off)") for p in channel.bits.list if p["plays"] == plays]
        settings = self.plugin.settings
        if group is None and settings["chat_random"] and settings["chat_word"]:
            names.append(f"{settings['chat_word']} in chat")
        names.append("⚄ Random in the window")
        return "Picked like this by " + ", ".join(names[:-1]) + (" and " if len(names) > 1 else "") + names[-1] + "."

    def _draw(self):
        c, colors = self.canvas, self.colors
        c.delete("all")
        width = c.winfo_width()
        if width <= 10:
            return
        if not self._rows:
            c.create_text(width // 2, 30, text="No sounds here.", fill=colors["MUTED"], font=("Segoe UI", 10))
        elif not any(self._chances.values()):
            c.create_text(width // 2, 30, text="None of these is ever picked at random: see how often in their settings.",
                          width=width - 30, justify="center", fill=colors["MUTED"], font=("Segoe UI", 10))
        top_part = max(self._chances.values(), default=0) or 1
        bar_left, bar_right = int(width * .52), width - 64
        for i, sound in enumerate(self._rows):
            y, part = i * ROW, self._chances[sound["id"]]
            middle, rare = y + ROW // 2, sound["often"] == "rare"
            if i % 2:
                c.create_rectangle(0, y, width, y + ROW, fill=colors["PANEL"], outline="")
            color = self.plugin.sounds.color(sound) or colors["TRACK_BG"]
            c.create_rectangle(8, middle - 4, 16, middle + 4, fill=color, outline="")
            name = ("★ " if rare else "") + sound["name"]
            most = max(8, (bar_left - 34) // 7)
            c.create_text(24, middle, text=name if len(name) <= most else name[:most - 1] + "…", anchor="w",
                          fill=colors["FG"] if part else colors["MUTED"], font=("Segoe UI", 9))
            if part:
                c.create_rectangle(bar_left, middle - 3, bar_right, middle + 3, fill=colors["TRACK_BG"], outline="")
                c.create_rectangle(bar_left, middle - 3, bar_left + max(2, (bar_right - bar_left) * part / top_part), middle + 3,
                                   fill=GOLD if rare else colors["ACCENT"], outline="")
            c.create_text(width - 8, middle, text=percent(part), anchor="e", fill=(GOLD if rare else colors["FG"]) if part else colors["MUTED"],
                          font=("Segoe UI Semibold", 9))
        c.configure(scrollregion=(0, 0, width, max(c.winfo_height(), len(self._rows) * ROW)))

    def _open(self, event):
        index = int(self.canvas.canvasy(event.y) // ROW)
        if 0 <= index < len(self._rows):
            self.window.edit(self._rows[index])

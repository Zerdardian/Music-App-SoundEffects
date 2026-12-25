"""The tool in the player's Tools panel: the groups on the left, a pad for each sound, and what plays at the bottom.

The sounds can be sorted (only "My order" is the user's own, which they drag) and shown as pads, small pads or a list;
both are the same for every group, and stay as they're left (the settings "sort" and "show_as")."""

import os
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog

from . import media, video
from .video import on_black
from .chances import Chances
from .cutter import Cutter
from .editor import SoundEditor
from .slider import Slider
from .sounds import COLORS, EXTENSIONS, LONGEST, OFTEN, SoundError, Sounds, files_in
from .videowindow import AddVideo

# how they're shown: (least width, height, space between two)
SIZES = {"pads": (118, 92, 9), "small": (76, 60, 6), "list": (0, 28, 2)}
SORTS = (("mine", "My order (drag to sort)"), ("az", "A–Z"), ("new", "Newest first"), ("played", "Most played"),
         ("short", "Shortest first"), ("group", "By group"))
SHOWS = (("pads", "Pads"), ("small", "Small pads"), ("list", "A list"))
FILTERS = (("rare", "★  Rare ones"), ("video", "🎬  With a video"), ("reward", "●  With a reward"))
SIDE = 170                          # the width of the groups on the left
NARROW = 600                        # less wide than this: the groups are in a menu instead
DRAG = 8                            # pixels before a click becomes dragging
GOLD, VIOLET, BITS, GREEN = "#e0b040", "#9b7fe0", "#c77dff", "#3ecf6e"


def clock(seconds):
    seconds = max(1, round(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def mix(one, other, part):
    """A colour `part` of the way from `other` to `one`."""
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (one, other))
    return "#" + "".join(f"{round(y + (x - y) * part):02x}" for x, y in zip(a, b))


def played_length(sound):
    return (sound["end"] or sound["length"]) - sound["start"]


def around(x0, y0, x1, y1, part):
    """The points of the edge of a box, clockwise from the top left, for `part` of the way round."""
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
    left = 2 * ((x1 - x0) + (y1 - y0)) * max(0.0, min(1.0, part))
    points = [corners[0]]
    for (ax, ay), (bx, by) in zip(corners, corners[1:]):
        side = abs(bx - ax) + abs(by - ay)
        if left >= side:
            points.append((bx, by))
            left -= side
        else:
            t = left / side if side else 0
            points.append((ax + (bx - ax) * t, ay + (by - ay) * t))
            break
    return [n for p in points for n in p]


class SoundsWindow:
    def __init__(self, plugin, host):
        self.plugin, self.api, self.host = plugin, plugin.api, host
        self.group = None               # the one that's shown, None: all
        self.filters = set()            # of FILTERS: only the sounds that are all of these
        self._shown = []                # the sounds on the pads
        self._boxes = {}                # id -> (x, y, width, height) of its pad
        self._stills = {}               # the first picture of a video on its pad: (file, width, height) -> PhotoImage
        self._adding = []               # files that still have to be added
        self._press = None              # (sound, x, y) of the mouse button
        self._dragging = False          # True, or "no": it was dragged where that can't sort
        self._before = None             # where it would go: in front of this sound, or None
        self._over = None               # the id under the mouse
        self._narrow = False
        self._side_rows = []
        self.chances = None             # its window, while it's open
        win = self.win = host.frame

        # what plays, at the bottom
        bar = self.bar_frame = tk.Frame(win)
        bar.pack(side="bottom", fill="x", pady=(8, 0))
        self.dot = tk.Canvas(bar, width=10, height=10, highlightthickness=0, borderwidth=0)
        self.dot.pack(side="left", padx=(8, 6))
        self.now_label = tk.Label(bar, font=("Segoe UI Semibold", 10), anchor="w")
        self.now_label.pack(side="left")
        self.progress = tk.Canvas(bar, width=150, height=4, highlightthickness=0, borderwidth=0)
        self.progress.pack(side="left", padx=10)
        self.status = tk.Label(bar, font=("Segoe UI", 9), anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        self.where = tk.Label(bar, font=("Segoe UI", 9), cursor="hand2")
        self.where.pack(side="right", padx=(10, 4))
        self.where.bind("<Button-1>", lambda e: self.api.open_settings())
        self.volume = Slider(bar, self.api, 1, plugin.settings["volume"], self._volume, plugin.save, width=100)
        self.volume.pack(side="right")
        self.speaker = tk.Label(bar, text="🔊", font=("Segoe UI", 9))
        self.speaker.pack(side="right", padx=(10, 2))
        self.stop_button = tk.Button(bar, text="■  Stop", font=("Segoe UI", 9), relief="flat", borderwidth=0, padx=10, pady=3,
                                     cursor="hand2", command=self._stop)
        self.stop_button.pack(side="right")

        # the groups, on the left
        self.side = tk.Frame(win, width=SIDE)
        self.side.pack_propagate(False)
        self.side.pack(side="left", fill="y")

        main = self.main = tk.Frame(win)
        main.pack(side="left", fill="both", expand=True, padx=(14, 0))
        top = self.top = tk.Frame(main)
        top.pack(fill="x")
        self.add_button = tk.Menubutton(top, text="＋ Add  ▾", font=("Segoe UI Semibold", 9), relief="flat", borderwidth=0,
                                        padx=10, pady=4, cursor="hand2")
        self.add_menu = tk.Menu(self.add_button, tearoff=False)
        self.add_menu.add_command(label="Sounds…", command=self._choose)
        self.add_menu.add_command(label="From a longer file…", command=self.cut)
        self.add_menu.add_command(label="A video…", command=self._choose_video)
        self.add_button.configure(menu=self.add_menu)
        self.add_button.pack(side="left")
        self.random_button = tk.Button(top, font=("Segoe UI", 9), relief="flat", borderwidth=0, padx=10, pady=4, cursor="hand2",
                                       command=self._random)
        self.random_button.pack(side="left", padx=(8, 0))
        self.chances_button = tk.Button(top, text="％  Chances", font=("Segoe UI", 9), relief="flat", borderwidth=0, padx=10, pady=4,
                                        cursor="hand2", command=lambda: self.show_chances(self.group))
        self.chances_button.pack(side="left", padx=(8, 0))
        self.sort_button = tk.Menubutton(top, font=("Segoe UI", 9), relief="flat", borderwidth=0, padx=10, pady=4, cursor="hand2")
        self.sort_menu = tk.Menu(self.sort_button, tearoff=False, postcommand=self._fill_sort_menu)
        self.sort_button.configure(menu=self.sort_menu)
        self.sort_button.pack(side="right")
        self.search = tk.Entry(top, width=18, relief="flat", font=("Segoe UI", 10), highlightthickness=1)
        self.search.pack(side="right", ipady=3, padx=8)
        self.search.bind("<KeyRelease>", lambda e: self.fill())
        self.search_hint = tk.Label(top, text="⌕", font=("Segoe UI", 10))
        self.search_hint.pack(side="right")

        heading = self.heading = tk.Frame(main)
        heading.pack(fill="x", pady=(10, 8))
        self.title = tk.Label(heading, font=("Segoe UI Semibold", 13), anchor="w")
        self.title.pack(side="left")
        self.count = tk.Label(heading, font=("Segoe UI", 9), anchor="sw")
        self.count.pack(side="left", padx=(6, 0), pady=(4, 0))
        for widget in (self.title, self.count):
            widget.bind("<Button-1>", self._groups_menu)

        middle = tk.Frame(main)
        middle.pack(fill="both", expand=True)
        self.scroll = tk.Scrollbar(middle, orient="vertical")
        self.canvas = canvas = tk.Canvas(middle, width=10, height=10, highlightthickness=0, borderwidth=0,
                                         yscrollincrement=1, yscrollcommand=self.scroll.set)
        self.scroll.configure(command=canvas.yview)
        canvas.pack(side="left", fill="both", expand=True)
        canvas.bind("<Configure>", lambda e: self._draw())
        canvas.bind("<MouseWheel>", self._wheel)
        canvas.bind("<Motion>", self._motion)
        canvas.bind("<Leave>", lambda e: self._hover(None))
        canvas.bind("<ButtonPress-1>", self._pressed)
        canvas.bind("<B1-Motion>", self._moved_with)
        canvas.bind("<ButtonRelease-1>", self._released)
        canvas.bind("<Button-3>", self._menu)
        win.bind("<Configure>", self._fits, add="+")
        self.fill()
        self.settings_changed()
        self.line_changed()

    def shown(self):
        self.volume.set(self.plugin.settings["volume"])
        self.settings_changed()
        self.fill()

    def closed(self):
        self.plugin.window = None

    @property
    def owner(self):
        """What the windows it opens belong to: its own window, or the player's. (Windows brings that up together with them.)"""
        shell = self.host.shell
        return shell if self.host.outside and shell is not None and shell.winfo_exists() else self.api.root

    @property
    def sort(self):
        return self.plugin.settings.get("sort", "mine")

    @property
    def show_as(self):
        return self.plugin.settings.get("show_as", "pads")

    def _fits(self, event):
        if event.widget is not self.win:
            return
        narrow = event.width < NARROW
        if narrow != self._narrow:
            self._narrow = narrow
            if narrow:
                self.side.pack_forget()
                self.main.pack_configure(padx=0)
            else:
                self.side.pack(side="left", fill="y", before=self.main)
                self.main.pack_configure(padx=(14, 0))
            self._fill_heading()
        self.chances_button.configure(text="％" if event.width < 860 else "％  Chances")
        self.progress.pack_forget() if event.width < 760 else self.progress.pack(side="left", padx=10, after=self.now_label)

    def _paint(self):
        """The current colours, on what isn't ttk."""
        colors = self.api.colors()
        bg, panel, fg, muted = colors["BG"], colors["PANEL"], colors["FG"], colors["MUTED"]
        for widget in (self.bar_frame, self.main, self.top, self.heading, self.title.master, self.canvas.master):
            widget.configure(bg=bg)
        for widget in (self.dot, self.progress, self.canvas):
            widget.configure(bg=bg)
        self.side.configure(bg=panel)
        self.now_label.configure(bg=bg, fg=fg)
        for widget in (self.status, self.count, self.search_hint, self.speaker):
            widget.configure(bg=bg, fg=muted)
        self.where.configure(bg=bg, fg=muted)
        self.title.configure(bg=bg, fg=fg)
        for widget in (self.random_button, self.chances_button, self.stop_button):
            widget.configure(bg=panel, fg=fg, activebackground=colors["TRACK_BG"], activeforeground=fg)
        self.add_button.configure(bg=colors["ACCENT"], fg=colors["ON_ACCENT"], activebackground=colors["ACCENT_ACTIVE"],
                                  activeforeground=colors["ON_ACCENT"])
        self.sort_button.configure(bg=colors["TRACK_BG"], fg=colors["ACCENT"], activebackground=colors["TRACK_BG"],
                                   activeforeground=colors["ACCENT"])
        self.search.configure(bg=panel, fg=fg, insertbackground=fg, highlightbackground=colors["TRACK_BG"],
                              highlightcolor=colors["ACCENT"])
        self.scroll.configure(bg=panel, troughcolor=bg, activebackground=colors["TRACK_BG"])

    # ------------------------------------------------------------ groups
    def fill(self):
        """The groups and the pads again."""
        if self.group is not None and self.group not in [g["name"] for g in self.plugin.sounds.groups]:
            self.group = None
        self._paint()
        words = self.search.get().casefold().split()
        shown = [s for s in self.plugin.sounds.within(self.group)
                 if all(w in s["name"].casefold() for w in words) and all(self._is(s, f) for f in self.filters)]
        self._shown = self._sorted(shown)
        self._fill_side()
        self._fill_heading()
        self._draw()
        if self.chances is not None and self.chances.win.winfo_exists():
            self.chances.fill()

    def _is(self, sound, what):
        if what == "rare":
            return sound["often"] == "rare"
        if what == "video":
            return bool(sound.get("video"))
        reward, power = self.plugin.channel.of(sound), self.plugin.channel.bits.of(sound)
        return bool(reward and reward["on"] or power and power["on"])

    def _sorted(self, sounds):
        how, mine = self.sort, {s["id"]: i for i, s in enumerate(self.plugin.sounds.all)}
        if how == "az":
            return sorted(sounds, key=lambda s: s["name"].casefold())
        if how == "new":
            return sorted(sounds, key=lambda s: (-s.get("added", 0), -mine[s["id"]]))
        if how == "played":
            return sorted(sounds, key=lambda s: -s.get("plays", 0))
        if how == "short":
            return sorted(sounds, key=played_length)
        if how == "group":
            names = [g["name"] for g in self.plugin.sounds.groups]
            return sorted(sounds, key=lambda s: names.index(s["group"]) if s["group"] in names else len(names))
        return sounds

    def _fill_side(self):
        for row in self._side_rows:
            row.destroy()
        self._side_rows = []
        colors, sounds, side = self.api.colors(), self.plugin.sounds, self.side
        panel = colors["PANEL"]

        def label(text, top=8):
            row = tk.Label(side, text=text, bg=panel, fg=colors["MUTED"], font=("Segoe UI Semibold", 8), anchor="w", padx=12)
            row.pack(fill="x", pady=(top, 4))
            self._side_rows.append(row)

        def row(text, command, on=False, color=None, count=None, menu=None):
            bg = colors["TRACK_BG"] if on else panel
            box = tk.Frame(side, bg=bg, cursor="hand2")
            box.pack(fill="x")
            parts = [box]
            if color is not None:
                mark = tk.Frame(box, bg=color or bg, width=9, height=9)
                mark.pack(side="left", padx=(12, 0))
                parts.append(mark)
            name = tk.Label(box, text=text, bg=bg, fg=colors["ACCENT"] if on else colors["FG"], font=("Segoe UI", 9),
                            anchor="w", padx=12 if color is None else 7, pady=4)
            name.pack(side="left", fill="x", expand=True)
            parts.append(name)
            if count is not None:
                number = tk.Label(box, text=str(count), bg=bg, fg=colors["MUTED"], font=("Segoe UI", 9), padx=12)
                number.pack(side="right")
                parts.append(number)
            for widget in parts:
                widget.bind("<Button-1>", lambda e: command())
                if menu:
                    widget.bind("<Button-3>", menu)
            self._side_rows.append(box)
        label("GROUPS")
        row("All", lambda: self._show_group(None), self.group is None, count=len(sounds.all))
        for group in sounds.groups:
            name = group["name"]
            row(name if len(name) <= 16 else name[:15] + "…", lambda n=name: self._show_group(n), self.group == name, group["color"],
                len(sounds.within(name)), lambda e, n=name: self._group_menu(e, n))
        row("+  New group", self._new_group)
        label("SHOW", 16)
        for key, text in FILTERS:
            row(text, lambda k=key: self._filter(k), key in self.filters)

    def _fill_heading(self):
        name = "All sounds" if self.group is None else self.group
        shown, total = len(self._shown), len(self.plugin.sounds.within(self.group))
        self.title.configure(text=name + ("  ▾" if self._narrow else ""), cursor="hand2" if self._narrow else "")
        self.count.configure(text=str(total) if shown == total else f"{shown} of {total}")
        group = "All" if self.group is None else self.group
        self.random_button.configure(text=f"⚄  Random from {group if len(group) <= 14 else group[:13] + '…'}")
        self.sort_button.configure(text=f"⇅  {dict(SORTS)[self.sort].split(' (')[0]}  ▾")

    def _groups_menu(self, event):
        """When it's too narrow for the groups on the left."""
        if not self._narrow:
            return
        sounds = self.plugin.sounds
        menu = tk.Menu(self.win, tearoff=False)
        menu.add_command(label=f"All  ({len(sounds.all)})", command=lambda: self._show_group(None))
        for group in sounds.groups:
            menu.add_command(label=f"{group['name']}  ({len(sounds.within(group['name']))})",
                             command=lambda n=group["name"]: self._show_group(n))
        menu.add_command(label="+ New group…", command=self._new_group)
        menu.add_separator()
        ticks = []
        for key, text in FILTERS:
            tick = tk.BooleanVar(menu, key in self.filters)
            ticks.append(tick)
            menu.add_checkbutton(label=text, variable=tick, command=lambda k=key: self._filter(k))
        menu._ticks = ticks
        menu.tk_popup(event.x_root, event.y_root)

    def show_chances(self, group):
        """How likely each sound is when a random one plays."""
        if self.chances is not None and self.chances.win.winfo_exists():
            self.chances.show(group)
        else:
            self.chances = Chances(self, group)

    def _filter(self, key):
        self.filters ^= {key}
        self.fill()

    def _fill_sort_menu(self):
        menu, colors = self.sort_menu, self.api.colors()
        menu.delete(0, "end")
        self._sort_var = tk.StringVar(menu, self.sort)
        self._show_var = tk.StringVar(menu, self.show_as)
        menu.add_command(label="SORT", state="disabled")
        for key, text in SORTS:
            menu.add_radiobutton(label=text, value=key, variable=self._sort_var, command=lambda k=key: self._set(sort=k))
        menu.add_separator()
        menu.add_command(label="SHOW AS", state="disabled")
        for key, text in SHOWS:
            menu.add_radiobutton(label=text, value=key, variable=self._show_var, command=lambda k=key: self._set(show_as=k))

    def _set(self, **values):
        self.plugin.settings.update(values)
        self.plugin.save()
        self.fill()

    def _show_group(self, name):
        self.group = name
        self.fill()
        self.canvas.yview_moveto(0)

    def ask_group(self, win, now=""):
        return simpledialog.askstring("Group", "Name of the group:", initialvalue=now, parent=win)

    def _new_group(self):
        name = self.ask_group(self.win)
        if name and name.strip():
            self._show_group(self.plugin.sounds.add_group(name))

    def _group_menu(self, event, name):
        sounds = self.plugin.sounds
        menu = tk.Menu(self.win, tearoff=False)

        def rename():
            new = self.ask_group(self.win, name)
            if new and new.strip() and new.strip() != name:
                if not sounds.rename_group(name, new):
                    messagebox.showinfo("Group", "There's a group with that name already.", parent=self.win)
                elif self.group == name:
                    self.group = " ".join(new.split())[:30]
                self.fill()

        def remove():
            if not sounds.within(name) or messagebox.askyesno(
                    "Remove a group", f"Remove the group “{name}”? Its sounds stay, in their other groups or without a group.", parent=self.win):
                sounds.remove_group(name)
                self.fill()

        def recolor(color):
            next(g for g in sounds.groups if g["name"] == name)["color"] = color
            self.plugin.save()
            self.fill()
        menu.add_command(label="Play a random one", command=lambda: self.plugin.play_random(name))
        menu.add_command(label="Chances…", command=lambda: self.show_chances(name))
        menu.add_separator()
        menu.add_command(label="Rename…", command=rename)
        inside = tk.Menu(menu, tearoff=False)
        for color in COLORS:
            inside.add_command(label="■■■■", foreground=color, activeforeground=color, command=lambda c=color: recolor(c))
        menu.add_cascade(label="Colour", menu=inside)
        menu.add_command(label="Remove the group", command=remove)
        menu.tk_popup(event.x_root, event.y_root)

    # ------------------------------------------------------------ the pads
    def _draw(self):
        c, colors = self.canvas, self.api.colors()
        c.delete("all")
        self._boxes = {}
        width = c.winfo_width()
        if width <= 10:
            return
        if not self._shown:
            text = "No sounds yet.\n\nPress “＋ Add”, or drop sound files or a folder here.\nThe player makes a " \
                   "copy of them, so you can move your own files." if not self.plugin.sounds.all else \
                   "Nothing found." if self.search.get().strip() or self.filters else "No sounds in this group yet."
            c.create_text(width // 2, 60, text=text, anchor="n", justify="center", width=width - 40,
                          fill=colors["MUTED"], font=("Segoe UI", 10))
        least, high, gap = SIZES[self.show_as]
        columns = 1 if not least else max(1, (width + gap) // (least + gap))
        wide = (width - gap * (columns - 1)) // columns
        if self._stills and next(iter(self._stills))[1:] != (wide, high):
            self._stills = {}           # (another size)
        for i, sound in enumerate(self._shown):
            x, y = (i % columns) * (wide + gap), (i // columns) * (high + gap)
            self._boxes[sound["id"]] = (x, y, wide, high)
            (self._row if self.show_as == "list" else self._pad)(sound, x, y, wide, high, i)
        rows = -(-len(self._shown) // columns)
        tall = rows * (high + gap) - gap
        c.configure(scrollregion=(0, 0, width, max(c.winfo_height(), tall)))
        if (tall > c.winfo_height()) != bool(self.scroll.winfo_manager()):     # (only when they don't fit)
            if self.scroll.winfo_manager():
                self.scroll.pack_forget()
            else:
                self.scroll.pack(side="right", fill="y", before=c)
        self.moved()
        self._mark()

    def _marks(self, sound, small=False):
        """[(text, colour)] for the bottom right, the first one rightmost."""
        reward, power = self.plugin.channel.of(sound), self.plugin.channel.bits.of(sound)
        marks = [("★", GOLD)] if sound["often"] == "rare" else []
        if sound.get("off"):
            marks.insert(0, ("off", self.api.colors()["MUTED"]))
        if small:
            return marks
        if reward and reward["on"]:
            marks.insert(0, (f"● {reward['cost']}", VIOLET))
        if power and power["on"]:
            marks.insert(0, (f"◆ {power['cost']}", BITS))
        return marks

    def _video_mark(self, sound):
        if not sound.get("video"):
            return ""
        return "⏳" if self.plugin.clearing.state(sound) in ("making", "waiting") else "🎬"

    def _pad(self, sound, x, y, wide, high, i):
        c, colors, tag = self.canvas, self.api.colors(), "t" + sound["id"]
        small = self.show_as == "small"
        color = self.plugin.sounds.color(sound)
        fill = mix(color, colors["BG"], .22) if color else colors["PANEL"]
        edge = mix(color, colors["BG"], .55) if color else colors["TRACK_BG"]
        c.create_rectangle(x, y, x + wide - 1, y + high - 1, fill=fill, outline=edge, tags=(tag, "box" + sound["id"]))
        still = self._still(sound, wide - 2, high - 2)
        if still is not None:
            c.create_image(x + 1, y + 1, image=still, anchor="nw", tags=tag)
        mark = self._video_mark(sound)
        if mark:
            c.create_text(x + wide - 6, y + 4, text=mark, anchor="ne", fill=colors["FG"], font=("Segoe UI Emoji", 7 if small else 8), tags=tag)
        pad = 6 if small else 8
        length = c.create_text(x + pad, y + high - pad + 1, text=clock(played_length(sound)), anchor="sw", fill=colors["MUTED"],
                               font=("Segoe UI", 7 if small else 8), tags=tag)
        top = (c.bbox(length) or (0, y + high - 20))[1]
        name = c.create_text(x + pad, top, text=sound["name"], anchor="sw", fill=colors["MUTED" if sound.get("off") else "FG"], width=wide - 2 * pad,
                             font=("Segoe UI Semibold", 8 if small else 10), tags=tag)
        box = c.bbox(name)
        if box and box[1] < y + (16 if mark else 4):          # too long: shorter
            c.itemconfigure(name, text=self._short(sound["name"], wide - 2 * pad, 2 if small else 3))
        right = x + wide - pad
        for text, color in self._marks(sound, small):
            item = c.create_text(right, y + high - pad + 1, text=text, anchor="se", fill=color, font=("Segoe UI", 7 if small else 8), tags=tag)
            left = (c.bbox(item) or (right,))[0]
            if left < x + pad + 30:         # no room: the length is there
                c.delete(item)
            else:
                right = left - 5

    def _row(self, sound, x, y, wide, high, i):
        c, colors, tag = self.canvas, self.api.colors(), "t" + sound["id"]
        c.create_rectangle(x, y, x + wide, y + high, fill=colors["PANEL"] if i % 2 else colors["BG"], outline="",
                           tags=(tag, "box" + sound["id"]))
        middle = y + high // 2
        color = self.plugin.sounds.color(sound) or colors["TRACK_BG"]
        c.create_rectangle(x + 10, middle - 4, x + 18, middle + 4, fill=color, outline="", tags=tag)
        mark = self._video_mark(sound)
        group_at, length_at = x + max(150, int(wide * .5)), x + max(260, int(wide * .7))
        name = (mark + " " if mark else "") + sound["name"]
        c.create_text(x + 28, middle, text=self._short(name, group_at - x - 40, 1), anchor="w", fill=colors["MUTED" if sound.get("off") else "FG"],
                      font=("Segoe UI", 9), tags=tag)
        if wide > 340:
            group = sound["group"] or "No group"
            c.create_text(group_at, middle, text=self._short(group, length_at - group_at - 10, 1), anchor="w", fill=colors["MUTED"],
                          font=("Segoe UI", 9), tags=tag)
        c.create_text(length_at if wide > 340 else x + wide - 90, middle, text=clock(played_length(sound)), anchor="w",
                      fill=colors["MUTED"], font=("Segoe UI", 9), tags=tag)
        right = x + wide - 10
        for text, color in self._marks(sound):
            item = c.create_text(right, middle, text=text, anchor="e", fill=color, font=("Segoe UI", 9), tags=tag)
            right = (c.bbox(item) or (right,))[0] - 6

    def _still(self, sound, wide, high):
        """The first picture of its video, filling the pad, darker at the bottom (for the name), or None."""
        file = video.still_of(sound)
        if not file:
            return None
        key = (file, wide, high)
        if key not in self._stills:
            self._stills[key] = None
            try:
                from PIL import Image, ImageOps, ImageTk
                with Image.open(os.path.join(self.api.data_dir, file)) as image:
                    image = ImageOps.fit(on_black(image).convert("RGB"), (max(1, wide), max(1, high)))
                shade = Image.linear_gradient("L").resize(image.size).point(lambda v: int(v * .85))
                image = Image.composite(Image.new("RGB", image.size), image, shade)
                self._stills[key] = ImageTk.PhotoImage(image, master=self.win)
            except Exception:
                pass
        return self._stills[key]

    @staticmethod
    def _short(text, width, lines=2):
        """What fits on these lines, more or less."""
        most = max(6, width * lines // 8)
        return text if len(text) <= most else text[:most - 1].rstrip() + "…"

    def moved(self):
        """How far the sounds are that play: a green edge that runs round their pad, and the bar at the bottom."""
        c, colors = self.canvas, self.api.colors()
        c.delete("now")
        self.progress.delete("all")
        if not self.host.shown:
            return
        now = self.plugin.line.now
        for sound, voice, *_more in now:
            if sound["id"] in self._boxes:
                x, y, wide, high = self._boxes[sound["id"]]
                part = voice.position / voice.length if voice.length else 1
                if self.show_as == "list":
                    c.create_rectangle(x, y + high - 2, x + wide * part, y + high, fill=GREEN, outline="", tags="now")
                else:
                    c.create_rectangle(x, y, x + wide - 1, y + high - 1, outline=mix(GREEN, colors["BG"], .35), width=2, tags="now")
                    c.create_line(*around(x + 1, y + 1, x + wide - 2, y + high - 2, part), fill=GREEN, width=3, tags="now")
        width = int(self.progress["width"])
        self.progress.create_rectangle(0, 0, width, 4, fill=colors["TRACK_BG"], outline="")
        if now:
            voice = now[0][1]
            part = voice.position / voice.length if voice.length else 1
            self.progress.create_rectangle(0, 0, width * part, 4, fill=GREEN, outline="")
        self._show_output()             # (only known once it plays)

    def _mark(self):
        """The pads that play, the one under the mouse, and where a dragged one would go."""
        c, colors = self.canvas, self.api.colors()
        playing = {n[0]["id"] for n in self.plugin.line.now}
        for sid in self._boxes:
            c.itemconfigure("box" + sid, width=2 if sid == self._over and sid not in playing else 1)
            if sid == self._over:
                c.itemconfigure("box" + sid, outline=colors["MUTED"])
            else:
                sound = self.plugin.sounds.get(sid)
                color = sound and self.plugin.sounds.color(sound)
                c.itemconfigure("box" + sid, outline="" if self.show_as == "list" else
                                mix(color, colors["BG"], .55) if color else colors["TRACK_BG"])
        c.delete("place")
        if self._dragging is True:
            last = self._shown[-1]
            x, y, wide, high = self._boxes[(self._before or last)["id"]]
            gap = SIZES[self.show_as][2]
            if self.show_as == "list":
                y = max(1, y - gap // 2) if self._before else y + high + gap // 2
                c.create_line(x, y, x + wide, y, fill=colors["ACCENT"], width=3, tags="place")
            else:
                x = max(1, x - (gap + 1) // 2) if self._before else min(c.winfo_width() - 2, x + wide + gap // 2)
                c.create_line(x, y, x, y + high, fill=colors["ACCENT"], width=3, tags="place")
        self._dot()

    def _dot(self):
        self.dot.delete("all")
        on = bool(self.plugin.line.now)
        self.dot.create_oval(1, 1, 9, 9, fill=GREEN if on else self.api.colors()["TRACK_BG"], outline="")

    def line_changed(self):
        line, colors = self.plugin.line, self.api.colors()

        def named(item):
            return item.sound["name"] + (f", for {item.who}" if item.who else "")
        now = " + ".join(named(n) for n in line.now)
        self.now_label.configure(text=(now if len(now) < 40 else now[:39] + "…") if now else "Nothing playing",
                                 fg=colors["FG"] if now else colors["MUTED"])
        text = ""
        if line.next:
            item, left = line.next
            text = ("then: " if now else "Next" + (f" in {clock(max(1, round(left)))}" if left else "") + ": ") + named(item) + (
                f" +{len(line.waiting) - 1}" if len(line.waiting) > 1 else "")
        self.status.configure(text=text if len(text) < 50 else text[:49] + "…")
        self._mark()
        self.moved()

    def _stop(self):
        line = self.plugin.line
        if line.paid:
            many = "A sound" if line.paid == 1 else f"{line.paid} sounds"
            answer = messagebox.askyesnocancel(
                "Stop the sounds", f"{many} that viewers paid for with Bits would be stopped too, and Twitch can't give Bits back.\n\nStop "
                "everything? No: only stop the others.", default="no", icon="warning", parent=self.win)
            if answer is None:
                return
            if not answer:
                line.stop_unpaid()
                return
        line.stop()

    def redraw(self):
        """Something on the pads is different."""
        self._draw()

    def settings_changed(self):
        self.volume.set(self.plugin.settings["volume"])
        self._show_output()

    def _show_output(self):
        name = self.plugin.settings["output"]
        self.where.configure(text="Plays with the music" if not name else
                             f"{name[:24]} isn't there" if self.plugin.output.gone else name[:24])

    # ------------------------------------------------------------ the mouse
    def _wheel(self, event):
        if self.canvas.bbox("all") and self.canvas.yview() != (0.0, 1.0):
            self.canvas.yview_scroll(int(-event.delta / 120 * 60), "units")
        return "break"

    def _at(self, event):
        x, y = event.x, self.canvas.canvasy(event.y)
        sid = next((s for s, (bx, by, wide, high) in self._boxes.items() if bx <= x < bx + wide and by <= y < by + high), None)
        return self.plugin.sounds.get(sid) if sid else None

    def _motion(self, event):
        sound = self._at(event)
        self._hover(sound and sound["id"])

    def _hover(self, sid):
        if sid != self._over:
            self._over = sid
            self.canvas.configure(cursor="hand2" if sid else "")
            self._mark()

    def _pressed(self, event):
        sound = self._at(event)
        self.canvas.focus_set()
        self._press = (sound, event.x, event.y) if sound else None
        self._dragging = False

    def _moved_with(self, event):
        if self._press is None or self._dragging == "no" or \
                not self._dragging and abs(event.x - self._press[1]) + abs(event.y - self._press[2]) < DRAG:
            return
        if self.sort != "mine":
            self._dragging = "no"
            self.api.flash("Sorting by dragging only works in “My order”")
            return
        self._dragging = True
        x, y = event.x, self.canvas.canvasy(event.y)
        gap, before = SIZES[self.show_as][2], None
        for sound in self._shown:
            bx, by, wide, high = self._boxes[sound["id"]]
            if y < by + high + gap / 2 and (self.show_as == "list" and y < by + high / 2 or
                                            self.show_as != "list" and (x < bx + wide / 2 or y < by - gap / 2)):
                before = sound
                break
        self._before = before
        self._mark()

    def _released(self, event):
        press, dragging, self._press, self._dragging = self._press, self._dragging, None, False
        if press is None or dragging == "no":
            return
        if not dragging:
            self.plugin.line.play(press[0])
            return
        before = self._before
        if before is None:              # after the last one that's shown: not behind the other groups
            everything = self.plugin.sounds.all
            after = everything.index(self._shown[-1]) + 1
            before = everything[after] if after < len(everything) else None
        if before is not press[0]:
            self.plugin.sounds.move(press[0], before)
        self.fill()

    def _menu(self, event):
        sound = self._at(event)
        if sound is None:
            return
        sounds = self.plugin.sounds
        menu = tk.Menu(self.win, tearoff=False)
        menu.add_command(label="Play", command=lambda: self.plugin.line.play(sound))
        menu.add_command(label="Settings…", command=lambda: self.edit(sound))
        inside = tk.Menu(menu, tearoff=False)
        var = tk.StringVar(inside, sound["group"])
        for name in [g["name"] for g in sounds.groups] + [""]:
            inside.add_radiobutton(label=name or "No group", value=name, variable=var,
                                   command=lambda n=name: self._to_group(sound, n))
        inside.add_separator()

        def new():
            name = self.ask_group(self.win)
            if name and name.strip():
                self._to_group(sound, sounds.add_group(name))
        inside.add_command(label="New group…", command=new)
        menu.add_cascade(label="Group", menu=inside)
        also = tk.Menu(menu, tearoff=False)
        ticks = []
        for name in [g["name"] for g in sounds.groups if g["name"] != sound["group"]]:
            tick = tk.BooleanVar(also, name in sound.get("also", ()))
            ticks.append(tick)
            also.add_checkbutton(label=name, variable=tick, command=lambda n=name, t=tick: self._also(sound, n, t.get()))
        if not ticks:
            also.add_command(label="(no other groups)", state="disabled")
        menu.add_cascade(label="Also in", menu=also)
        menu._ticks = ticks
        menu.add_separator()
        on = tk.BooleanVar(menu, not sound.get("off"))
        menu.add_checkbutton(label="On (chat, rewards, Stream Deck, random)", variable=on, command=lambda: self._turn(sound, on.get()))
        often = tk.Menu(menu, tearoff=False)
        how = tk.StringVar(often, sound["often"])
        for key, (name, _) in OFTEN.items():
            often.add_radiobutton(label=name, value=key, variable=how, command=lambda k=key: self._often(sound, k))
        menu.add_cascade(label="Picked at random", menu=often, state="normal" if not sound.get("off") else "disabled")
        menu._more = (on, how)
        menu.add_separator()
        menu.add_command(label="Remove…", command=lambda: self.remove(sound, self.win))
        menu._var = var                 # (kept, or its tick is gone)
        menu.tk_popup(event.x_root, event.y_root)

    def _turn(self, sound, on):
        """On or off: an off sound is only played from here, never at random, by chat, a reward or the Stream Deck."""
        if on:
            sound.pop("off", None)
        else:
            sound["off"] = True
        self.plugin.save()
        self.fill()

    def _often(self, sound, often):
        sound["often"] = often
        self.plugin.save()
        self.fill()

    def _to_group(self, sound, name):
        sound["group"] = name
        self.plugin.sounds.set_also(sound, sound.get("also", ()))     # (not also in its own group)
        self.plugin.save()
        self.fill()

    def _also(self, sound, name, on):
        """In another group too, or not any more."""
        also = [n for n in sound.get("also", ()) if n != name] + ([name] if on else [])
        self.plugin.sounds.set_also(sound, also)
        self.plugin.save()
        self.fill()

    def edit(self, sound):
        SoundEditor(self.plugin, self, sound)

    def remove(self, sound, win):
        """Returns True if the user said yes."""
        if not messagebox.askyesno("Remove a sound", f"Remove “{sound['name']}”?\n\nThe player's copy of it is deleted. "
                                   "Your own file stays.", default="no", parent=win):
            return False
        self.plugin.line.forget(sound)
        self.plugin.sounds.remove(sound)
        self.fill()
        return True

    def _volume(self, value):
        self.plugin.settings["volume"] = self.plugin.output.volume = round(float(value), 2)

    def _random(self):
        if self.plugin.sounds.within(self.group) and self.plugin.play_random(self.group) is None \
                and self.plugin.sounds.pick(self.group) is None:
            self.api.flash("These sounds are never picked: see their settings")

    # ------------------------------------------------------------ adding
    def _back(self):
        """After a dialog of Windows (choosing a file, a message): in its own window, the tool comes back on top. (Windows gives the
        focus back to the main window instead, which then came over it.)"""
        def back(later=False):
            shell = self.host.shell
            if not self.host.outside or shell is None or not shell.winfo_exists():
                return
            if later:                   # only if the main window took it (not a window that opened since, such as Add a video)
                try:
                    now = shell.focus_get()
                except (KeyError, tk.TclError):
                    now = None
                if now is None or now.winfo_toplevel() is not shell.nametowidget("."):
                    return
            shell.lift()
            shell.focus_force()
        back()
        self.api.after(80, lambda: back(True))      # (also after what Windows does once the dialog is gone)

    def _choose(self):
        paths = filedialog.askopenfilenames(parent=self.win, title="Add sounds", filetypes=[
            ("Sounds and videos", " ".join("*" + e for e in (*EXTENSIONS, *media.VIDEO))), ("Sounds", " ".join("*" + e for e in EXTENSIONS)),
            ("All files", "*.*")])
        self._back()
        if paths:
            self.drop_files(list(paths))

    def _choose_video(self):
        path = filedialog.askopenfilename(parent=self.win, title="Add a video", filetypes=[
            ("Videos", " ".join("*" + e for e in media.VIDEO)), ("All files", "*.*")])
        self._back()
        if path:
            self.drop_files([path])

    def cut(self, path=None, keep_picture=False):
        """Take a sound out of a longer file. keep_picture: tick “Keep the picture” for a video."""
        return Cutter(self.plugin, self.group, path, keep_picture=keep_picture, owner=self.owner)

    @staticmethod
    def _is_long(path):
        """Is it a video, or longer than a sound may be?"""
        kind = os.path.splitext(path)[1].lower()
        return os.path.isfile(path) and (kind in media.VIDEO or kind in media.AUDIO and (
            kind not in EXTENSIONS or Sounds.seconds(path) > LONGEST))

    def drop_files(self, paths):
        """Add these files, and what's in these folders. For a longer one, the window opens where a part of it is chosen."""
        longer = next((path for path in paths if self._is_long(path)), None)
        if longer:
            paths = [path for path in paths if path != longer]
            if os.path.splitext(longer)[1].lower() in media.VIDEO and media.there():      # (a sound with its video, or a part of it)
                self.api.after(1, lambda: AddVideo(self.plugin, self, longer, self.group))
            else:
                self.api.after(1, lambda: self.cut(longer))
            if not paths:
                return
        files = files_in(paths)
        if not files:
            self.status.configure(text="No sounds in there: it has to be " + ", ".join(e[1:] for e in EXTENSIONS))
            return
        start = not self._adding
        self._adding += files
        if start:
            self._done, self._same, self._wrong = 0, 0, []
            self.api.after(1, self._add_next)

    def _add_next(self):
        """One at a time, so the window goes on."""
        path, folder = self._adding.pop(0)
        sounds = self.plugin.sounds
        try:
            if sounds.add(path, self.group or sounds.add_group(folder)) is None:
                self._same += 1
            else:
                self._done += 1
        except SoundError as exc:
            self._wrong.append((path, str(exc)))
        if self._adding:
            self.status.configure(text=f"Adding sounds… {len(self._adding)} to go")
            self.api.after(1, self._add_next)
            return
        self.plugin.save()
        if self.plugin.window is not self:
            return
        self.fill()
        parts = [f"{self._done} sound{'s' * (self._done != 1)} added"]
        if self._same:
            parts.append(f"{self._same} {'was' if self._same == 1 else 'were'} there already")
        self.status.configure(text=" · ".join(parts))
        if self._wrong:
            lines = [f"{path.replace(chr(92), '/').rsplit('/', 1)[-1]}: {why}" for path, why in self._wrong[:8]]
            if len(self._wrong) > 8:
                lines.append(f"and {len(self._wrong) - 8} more")
            messagebox.showinfo("Add sounds", f"{len(self._wrong)} file{'s' * (len(self._wrong) != 1)} couldn't be added:\n\n"
                                + "\n".join(lines), parent=self.win)
            self._back()

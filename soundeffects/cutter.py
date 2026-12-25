"""The window that takes a sound out of a longer file: a video, a long recording, or a song in the player. Only the part that's chosen is
kept, as a sound of its own; the file itself is only read."""

import os
import re
import tempfile
import tkinter as tk
from tkinter import filedialog, ttk

import numpy as np

from . import media, video
from .output import RATE
from .sounds import LONGEST, SoundError, name_of, without_silence
from .modal import wait_over

SIZE = (1010, 520)
WIDE, LOW, HIGH = 660, 46, 120          # of the drawings: the whole file, and a part of it
BARS = 220                              # of the whole file
VIEW = (280, 158)                       # of the picture
SHORTEST, NEAREST, FURTHEST = 0.05, 2.0, 150.0      # seconds: of a sound, and of the part that's shown
FIRST = 20.0                            # seconds that are shown at first
YELLOW, RED = "#e0a030", "#e5534b"
GET = "winget install Gyan.FFmpeg"


def clock(seconds, exact=True):
    """1:14:08.0"""
    tenths = max(0, round(seconds * 10)) if exact else max(0, int(seconds)) * 10
    whole = tenths // 10
    text = f"{whole // 3600}:{whole // 60 % 60:02d}:{whole % 60:02d}" if whole >= 3600 else f"{whole // 60}:{whole % 60:02d}"
    return text + (f".{tenths % 10}" if exact else "")


def moment(text):
    """The seconds in "1:14:08.5", "74:08" or "90", or None."""
    text = text.strip().replace(",", ".")
    if not re.fullmatch(r"(\d{1,6}:){0,2}\d{1,6}(\.\d*)?", text):
        return None
    seconds = 0.0
    for piece in text.split(":"):
        seconds = seconds * 60 + float(piece)
    return seconds


class Cutter:
    def __init__(self, plugin, group=None, path=None, song=None, keep_picture=False, owner=None):
        """path: start with this file; song: it's one of the player ({"title", "artist", "path"}); keep_picture: of a video, see
        the tick “Keep the picture”. owner: the window it's opened from (the player's if None)."""
        self._owner = owner
        self._keep_first = keep_picture
        self.plugin, self.api, self.colors = plugin, plugin.api, plugin.api.colors()
        self.path = self.song = None
        self.length, self.video = 0.0, False
        self.first, self.span = 0.0, FIRST      # what's shown of it, in seconds
        self.start = self.end = 0.0             # what's chosen
        self.at = None                          # where the user clicked: from there it plays
        self.taken = []                         # [(name, start, end)] of this file
        self._data = None                       # (from when, the sound there, how loud that is)
        self._loud = None                       # how loud the whole file is
        self._voice, self._voice_from = None, 0.0
        self._frames = None                     # the video while it plays (media.Frames), and the last one shown
        self._frame_shown = None
        self._edge = self._photo = self._timer = self._seen = self._songs = None
        self._asked = {}                        # what -> the number of the last question
        self._busy = False                      # is a sound being added?
        win = self.win = self.api.open_window("A sound from a longer file", "%dx%d" % SIZE)
        win.withdraw()
        win.resizable(False, False)
        win.transient(self._owner or self.api.root)
        self.whole = ttk.Frame(win, padding=(22, 16, 22, 16))
        self.whole.pack(fill="both", expand=True)
        self._make_choose()
        self._make_cut(group)
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Destroy>", lambda e: e.widget is win and self._gone(), add="+")
        win.update_idletasks()
        root = self._owner or self.api.root
        win.geometry(f"+{max(0, root.winfo_rootx() + (root.winfo_width() - SIZE[0]) // 2)}"
                     f"+{max(0, root.winfo_rooty() + (root.winfo_height() - SIZE[1]) // 3)}")
        win.deiconify()
        wait_over(win)
        self.choose()
        if path is not None:
            self.open(path, song)

    def _background(self, what, work, done, always=False):
        """done(result, why it didn't work). Only the answer to the last question of its kind is used, and none once the window is closed.
        always: those are used too."""
        number = self._asked[what] = self._asked.get(what, 0) + 1

        def careful():
            try:
                return work(), ""
            except SoundError as exc:
                return None, str(exc)

        def answer(result, error):
            if always or self.win.winfo_exists() and self._asked[what] == number:
                done(*(result if error is None else (None, "something went wrong")))
        self.api.run_in_background(careful, answer)

    def _entry(self, parent, width, changed=None):
        c = self.colors
        entry = tk.Entry(parent, width=width, bg=c["PANEL"], fg=c["FG"], insertbackground=c["FG"], relief="flat", font=("Segoe UI", 10),
                         highlightthickness=1, highlightbackground=c["TRACK_BG"], highlightcolor=c["ACCENT"])
        if changed is not None:
            entry.bind("<Return>", lambda e: changed())
            entry.bind("<FocusOut>", lambda e: changed())
        return entry

    # ------------------------------------------------------------ which file
    def _make_choose(self):
        page = self.chooser = ttk.Frame(self.whole)
        ttk.Label(page, text="A sound from a longer file", font=("Segoe UI Semibold", 15)).pack(anchor="w")
        ttk.Label(page, style="Muted.TLabel", text="A video, a long recording or a song. Only the part you choose is kept; the file itself "
                  "stays as it is.").pack(anchor="w", pady=(2, 14))
        self.computer = ttk.Button(page, text="From my computer…", style="Accent.TButton", takefocus=0, command=self._browse)
        self.computer.pack(anchor="w")
        self.why = ttk.Label(page, foreground=RED, wraplength=940, justify="left")
        self.why.pack(anchor="w", pady=(8, 0))
        self.no_tool = ttk.Frame(page)
        ttk.Label(self.no_tool, wraplength=940, justify="left", text="This needs ffmpeg, a free program that reads videos and sound files. "
                  "Open Windows' Terminal, paste this line and press Enter. Then start the player again.").pack(anchor="w", pady=(0, 6))
        line = self._entry(self.no_tool, 34)
        line.insert(0, GET)
        line.configure(state="readonly", readonlybackground=self.colors["PANEL"], font=("Consolas", 11))
        line.pack(side="left", ipady=4)
        ttk.Button(self.no_tool, text="Copy", takefocus=0, command=lambda: (self.win.clipboard_clear(), self.win.clipboard_append(GET))).pack(
            side="left", padx=8)
        box = self.songs_box = ttk.Frame(page)
        ttk.Label(box, text="FROM THE PLAYER", style="Section.TLabel").pack(anchor="w", pady=(10, 6))
        self.search = self._entry(box, 50)
        self.search.pack(anchor="w", ipady=4)
        self.search.bind("<KeyRelease>", lambda e: e.keysym not in ("Up", "Down", "Return") and self._find())
        for key, step in (("<Down>", 1), ("<Up>", -1)):
            self.search.bind(key, lambda e, step=step: self._step(step))
        self.search.bind("<Return>", lambda e: self._use_song())
        c = self.colors
        self.found = tk.Listbox(box, width=110, height=9, bg=c["PANEL"], fg=c["FG"], relief="flat", highlightthickness=0, borderwidth=0,
                                font=("Segoe UI", 10), activestyle="none", exportselection=False, selectbackground=c["TRACK_BG"],
                                selectforeground=c["ACCENT"])
        self.found.pack(anchor="w", pady=(6, 0))
        self.found.bind("<Double-Button-1>", lambda e: self._use_song())
        self.use = ttk.Button(box, text="Use this song", takefocus=0, command=self._use_song)
        self.use.pack(anchor="w", pady=(8, 0))
        self._hits = []

    def choose(self, why=""):
        """Show the page to choose a file."""
        self._stop()
        self.cut.pack_forget()
        self.chooser.pack(fill="both", expand=True)
        self.why.configure(text=why)
        ready = media.there()
        self.computer.state(["!disabled" if ready else "disabled"])
        (self.songs_box if ready else self.no_tool).pack(anchor="w", pady=(6, 0))
        if ready:
            self._find()
            self.search.focus_set()

    def _browse(self):
        kinds = [("Video and audio", " ".join("*" + e for e in media.VIDEO + media.AUDIO)), ("All files", "*.*")]
        path = filedialog.askopenfilename(parent=self.win, title="Choose a video or a sound file", filetypes=kinds)
        if path:
            self.open(path)

    def _find(self):
        words, self._hits = self.search.get().casefold().split(), []
        if words:
            if self._songs is None:
                self._songs = [(f"{s['title']} {s['artist']} {s['album']}".casefold(), s) for s in self.api.songs()]
            hits, typed = [song for text, song in self._songs if all(word in text for word in words)], " ".join(words)
            hits.sort(key=lambda s: not s["title"].casefold().startswith(typed))        # (those that start with it first)
            self._hits = hits[:50]
        self.found.delete(0, "end")
        for song in self._hits:
            self.found.insert("end", "  " + "   ·   ".join(filter(None, (
                song["title"], song["artist"], clock(song["length"] or 0, False)))))
        if self._hits:
            self.found.selection_set(0)
        elif words:
            self.found.insert("end", "  No song like that")
        self.use.state(["!disabled" if self._hits else "disabled"])

    def _step(self, step):
        if self._hits:
            now = max(0, min(len(self._hits) - 1, (self.found.curselection() or (0,))[0] + step))
            self.found.selection_clear(0, "end")
            self.found.selection_set(now)
            self.found.see(now)
        return "break"

    def _use_song(self):
        chosen = self.found.curselection()
        if chosen and chosen[0] < len(self._hits):
            song = self._hits[chosen[0]]
            self.open(song["path"], song)

    def open(self, path, song=None):
        if not media.there():
            self.choose()
            return
        path = os.path.abspath(path)
        self.why.configure(text="")
        self.computer.configure(text="Opening…")

        def done(about, why):
            self.computer.configure(text="From my computer…")
            if why:
                self.choose(f"“{os.path.basename(path)}” can't be used: {why}.")
            else:
                self._opened(path, song, about)
        self._background("file", lambda: media.about(path), done)

    def _opened(self, path, song, about):
        self._stop()
        self.path, self.song, self.length, self.video = path, song, about["length"], about["video"]
        self.taken, self._data, self.at, self._seen = [], None, None, None
        self._title = song["title"] if song else name_of(path)
        title = song["title"] if song else os.path.basename(path)
        self.title.configure(text=title if len(title) < 62 else title[:60] + "…")
        self.kind.configure(text=f"{'video' if self.video else song and song['artist'] or 'audio'}, {clock(self.length, False)}")
        self._photo = None
        self.view.configure(image="", text="" if self.video else "♪")
        if self.video:
            self.keep_tick.pack(anchor="w", pady=(8, 0), before=self.taken_head)
        else:
            self.keep_tick.pack_forget()
        self.chooser.pack_forget()
        self.cut.pack(fill="both", expand=True)
        self._name()
        self._fill_taken()
        self._tell("")
        if self._loud is not None:
            self._loud.stop()
        loud = self._loud = media.Loudness(path, self.length, BARS)
        self.api.run_in_background(loud.read)
        self._watch_loud(loud)
        self.start, self.end = (0.0, self.length) if self.length <= FIRST else (0.0, 0.0)
        self.show(0, FIRST, choose=True)
        if song and not self.video:
            self._background("picture", lambda: self.api.cover(song["path"], VIEW[1]), lambda image, why: self._show_picture(image))
        self.name.focus_set()

    # ------------------------------------------------------------ the page to cut
    def _make_cut(self, group):
        page, c = ttk.Frame(self.whole), self.colors
        self.cut = page
        head = ttk.Frame(page)
        head.pack(fill="x", pady=(0, 10))
        self.title = ttk.Label(head, font=("Segoe UI Semibold", 13))
        self.title.pack(side="left")
        self.kind = ttk.Label(head, style="Muted.TLabel")
        self.kind.pack(side="left", padx=10, pady=(4, 0))
        ttk.Button(head, text="Another file…", takefocus=0, command=self.choose).pack(side="right")

        low = ttk.Frame(page)
        low.pack(side="bottom", fill="x")
        tk.Frame(low, bg=c["TRACK_BG"], height=1).pack(fill="x", pady=(0, 12))
        ttk.Label(low, text="Name").pack(side="left")
        self.name = self._entry(low, 26)
        self.name.pack(side="left", ipady=4, padx=(8, 14))
        self.name.bind("<Return>", lambda e: self.add())
        ttk.Label(low, text="Group").pack(side="left")
        self.groups = [""] + [g["name"] for g in self.plugin.sounds.groups]
        self.group = ttk.Combobox(low, state="readonly", width=17, values=["No group"] + self.groups[1:])
        self.group.current(self.groups.index(group) if group in self.groups else 0)
        self.group.bind("<<ComboboxSelected>>", lambda e: self.group.selection_clear())
        self.group.pack(side="left", padx=8)
        self.add_button = ttk.Button(low, text="Add this sound", style="Accent.TButton", takefocus=0, command=self.add)
        self.add_button.pack(side="right")
        ttk.Button(low, text="Close", takefocus=0, command=self.close).pack(side="right", padx=8)

        side = ttk.Frame(page, width=VIEW[0])
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        box = tk.Frame(side, width=VIEW[0], height=VIEW[1], bg=c["PANEL"])
        box.pack()
        box.pack_propagate(False)
        self.view = tk.Label(box, bg=c["PANEL"], fg=c["MUTED"], font=("Segoe UI", 30))
        self.view.pack(fill="both", expand=True)
        self.keep_picture = tk.BooleanVar(self.win, self._keep_first)
        self.keep_tick = ttk.Checkbutton(side, text="Keep the picture: the video plays in its alert", variable=self.keep_picture, takefocus=0)
        self.keep_tick.pack(anchor="w", pady=(8, 0))
        self.taken_head = ttk.Label(side, text="TAKEN FROM THIS FILE", style="Section.TLabel")
        self.taken_head.pack(anchor="w", pady=(12, 6))
        self.taken_box = ttk.Frame(side)
        self.taken_box.pack(fill="x")

        left = ttk.Frame(page, width=WIDE)
        left.pack(side="left", fill="y")
        self.reading = self._above(left, "The whole file: click where it is. Yellow is what you took already.")
        self.all = tk.Canvas(left, width=WIDE, height=LOW, bg=c["PANEL"], highlightthickness=0, cursor="hand2")
        self.all.pack()
        for event in ("<ButtonPress-1>", "<B1-Motion>"):
            self.all.bind(event, lambda e: self.show(e.x / WIDE * self.length - self.span / 2, choose=True))
        self.where = self._above(left, "This part: drag the edges, scroll to zoom. Click to listen from there.", 10)
        near = self.near = tk.Canvas(left, width=WIDE, height=HIGH, bg=c["PANEL"], highlightthickness=0)
        near.pack()
        near.bind("<ButtonPress-1>", self._press)
        near.bind("<B1-Motion>", self._drag)
        near.bind("<ButtonRelease-1>", lambda e: setattr(self, "_edge", None))
        near.bind("<MouseWheel>", self._zoom)
        near.bind("<Motion>", lambda e: near.configure(cursor="sb_h_double_arrow" if self._close_to(e.x) else ""))

        row = ttk.Frame(left)
        row.pack(fill="x", pady=(10, 0))
        self.listen_button = ttk.Button(row, text="▶  Listen", width=10, takefocus=0, command=self.listen)
        self.listen_button.pack(side="left")
        for text, does in (("Start here", lambda: self._here("start")), ("End here", lambda: self._here("end")),
                           ("Cut off silence", self._no_silence)):
            ttk.Button(row, text=text, takefocus=0, command=does).pack(side="left", padx=(7, 0))
        self.to = self._entry(row, 10, lambda: self._typed("end"))
        self.to.pack(side="right", ipady=3)
        ttk.Label(row, text="to", style="Muted.TLabel").pack(side="right", padx=6)
        self.since = self._entry(row, 10, lambda: self._typed("start"))
        self.since.pack(side="right", ipady=3)
        ttk.Label(row, text="From", style="Muted.TLabel").pack(side="right", padx=6)
        row = ttk.Frame(left)
        row.pack(fill="x", pady=(8, 0))
        ttk.Label(row, text="Jump to", style="Muted.TLabel").pack(side="left")
        self.jump = self._entry(row, 10)
        self.jump.pack(side="left", padx=7, ipady=3)
        self.jump.bind("<Return>", lambda e: self._jump())
        ttk.Button(row, text="Go", width=4, takefocus=0, command=self._jump).pack(side="left")
        for text, step in (("◀ 10 s", -10), ("10 s ▶", 10)):
            ttk.Button(row, text=text, takefocus=0, command=lambda step=step: self.show(self.first + step, choose=True)).pack(
                side="left", padx=(7, 0))
        ttk.Label(row, text=f"({LONGEST // 60} minutes at most)", style="Muted.TLabel").pack(side="right")
        self.seconds = ttk.Label(row)
        self.seconds.pack(side="right", padx=5)
        self.told = ttk.Label(left, wraplength=WIDE, justify="left")
        self.told.pack(anchor="w", pady=(8, 0))

    @staticmethod
    def _above(page, text, top=0):
        """The line above a drawing. Returns the label at its end."""
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(top, 4))
        ttk.Label(row, style="Muted.TLabel", text=text).pack(side="left")
        label = ttk.Label(row, style="Muted.TLabel")
        label.pack(side="right")
        return label

    def _tell(self, text, wrong=False):
        self.told.configure(text=text, foreground=RED if wrong else self.colors["MUTED"])

    # ------------------------------------------------------------ what's shown
    def show(self, first, span=None, choose=False):
        """Show this part of the file. choose: is what was chosen not in it any more, then choose something there."""
        before = (self.first, self.span)
        self.span = max(min(NEAREST, self.length), min(span or self.span, FURTHEST, self.length))
        self.first = max(0.0, min(first, self.length - self.span))
        if choose and not (self.end > self.start < self.first + self.span and self.end > self.first):
            self._stop()
            self.start, self.at = self.first + self.span * .3, None
            self.end = min(self.first + self.span * .6, self.start + LONGEST)
        self.draw()
        if before != (self.first, self.span) or self._data is None:
            if self._timer is not None:
                self.win.after_cancel(self._timer)
            self._timer = self.win.after(120, self._load)
        self._ask_picture()

    def _load(self):
        """The sound of the part that's shown."""
        self._timer = None
        path, first, span = self.path, self.first, self.span

        def read():
            data = media.part(path, first, span)
            return data, np.abs(data).max(axis=1)

        def done(found, why):
            self._data = (first, *(found or (np.zeros((1, 2), np.float32), np.zeros(1, np.float32))))
            self.draw()
        self._background("data", read, done)

    def _ask_picture(self, at=None):
        """What's in the video at that moment."""
        if not self.video:
            return
        at = at if at is not None else self.at if self.at is not None else self.start
        path, at = self.path, min(at, self.length - .1)
        seen = self._seen
        if seen == (path, round(at, 1)):
            return
        seen = self._seen = (path, round(at, 1))

        def later():                    # (not for everything that's passed while it's dragged)
            if self._seen == seen:
                self._background("picture", lambda: media.picture(path, at, VIEW), lambda image, why: self._show_picture(image, clock(at)))
        self.win.after(150, later)

    def _show_picture(self, image, text=""):
        from PIL import ImageDraw, ImageFont, ImageTk
        if image is None:
            return
        if text:
            pen, font = ImageDraw.Draw(image), ImageFont.load_default(13)
            pen.rectangle((6, image.height - 25, 18 + pen.textlength(text, font=font), image.height - 6), fill="#101116")
            pen.text((12, image.height - 23), text, font=font, fill="#ffffff")
        self._photo = ImageTk.PhotoImage(image, master=self.win)
        self.view.configure(image=self._photo, text="")

    def _watch_loud(self, loud):
        if loud is not self._loud or not self.win.winfo_exists():
            return
        self._draw_all()
        self.reading.configure(text="" if loud.over else f"reading it… {round(loud.known / BARS * 100)}%")
        if not loud.over:
            self.win.after(250, lambda: self._watch_loud(loud))

    def _draw_all(self):
        canvas, c, step, bars = self.all, self.colors, WIDE / BARS, self._loud.bars
        canvas.delete("all")
        top = max(.05, float(bars.max()))
        for i in range(self._loud.known):
            half, x = max(1, bars[i] / top * (LOW / 2 - 4)), i * step + 1
            canvas.create_line(x, LOW / 2 - half, x, LOW / 2 + half, width=2, fill=c["MUTED"])
        for _, start, end in self.taken:
            x = start / self.length * WIDE
            canvas.create_rectangle(x, 0, max(x + 3, end / self.length * WIDE), LOW, fill=YELLOW, outline="")
        x = min(self.first / self.length * WIDE, WIDE - 6)
        canvas.create_rectangle(max(1, x), 1, max(x + 4, (self.first + self.span) / self.length * WIDE - 1), LOW - 2, outline=c["FG"], width=2)

    def _x(self, seconds):
        return (seconds - self.first) / self.span * WIDE

    def draw(self):
        canvas, c, step = self.near, self.colors, 4
        canvas.delete("all")
        first, last = self._x(self.start), self._x(self.end)
        if self._data is None:
            canvas.create_text(WIDE / 2, HIGH / 2, text="Reading…", fill=c["MUTED"], font=("Segoe UI", 10))
        else:
            since, _, loud = self._data
            edges = ((self.first - since + np.arange(WIDE // step + 1) * step / WIDE * self.span) * RATE).astype(int).clip(0, len(loud))
            top = max(.05, float(loud.max()))
            for i, (a, b) in enumerate(zip(edges, edges[1:])):
                x, half = i * step + 2, max(1, (float(loud[a:b].max()) if b > a else 0) / top * (HIGH / 2 - 6))
                canvas.create_line(x, HIGH / 2 - half, x, HIGH / 2 + half, width=2, fill=c["ACCENT"] if first <= x <= last else c["TRACK_BG"])
        for x in (first, last):
            if -1 <= x <= WIDE + 1:
                x = max(1, min(WIDE - 2, x))
                canvas.create_line(x, 0, x, HIGH, width=2, fill=c["FG"])
                canvas.create_rectangle(x - 5, HIGH / 2 - 12, x + 5, HIGH / 2 + 12, fill=c["FG"], outline="")
        self._draw_at()
        self.where.configure(text=f"{clock(self.first, False)} to {clock(self.first + self.span, False)}")
        self.seconds.configure(text=f"{self.end - self.start:.1f} seconds")
        for box, value in ((self.since, self.start), (self.to, self.end)):
            box.delete(0, "end")
            box.insert(0, clock(value))
        self._draw_all()

    def _playing_at(self):
        voice = self._voice
        return self._voice_from + voice.position if voice is not None and not voice.over else None

    def _draw_at(self):
        self.near.delete("at")
        at = self._now_at()
        if at is not None and self.first <= at <= self.first + self.span:
            x = self._x(at)
            self.near.create_line(x, 0, x, HIGH, width=2, fill=YELLOW, tags="at")

    def _now_at(self):
        """Where it plays now, or where the user clicked."""
        at = self._playing_at()
        return self.at if at is None else at

    # ------------------------------------------------------------ choosing the part
    def _close_to(self, x):
        edges = {"start": abs(x - self._x(self.start)), "end": abs(x - self._x(self.end))}
        edge = min(edges, key=edges.get)
        return edge if edges[edge] <= 9 else None

    def _put(self, edge, at):
        """Move an edge. It never gets longer than a sound may be: the other edge comes along then."""
        at, short = max(0.0, min(self.length, at)), max(SHORTEST, self.span * .1)
        if edge == "start":
            self.start = min(at, self.length - SHORTEST)
            if self.end < self.start + SHORTEST:
                self.end = self.start + short
            self.end = min(self.end, self.length, self.start + LONGEST)
        else:
            self.end = max(at, SHORTEST)
            if self.start > self.end - SHORTEST:
                self.start = self.end - short
            self.start = max(self.start, 0.0, self.end - LONGEST)

    def _press(self, event):
        self.near.focus_set()
        self._edge = self._close_to(event.x)
        if self._edge is None:
            self._stop()
            self.at = self.first + event.x / WIDE * self.span
            self._draw_at()
            self._ask_picture()

    def _drag(self, event):
        if self._edge is None:
            return
        at = self.first + max(0, min(WIDE, event.x)) / WIDE * self.span
        self._put(self._edge, min(at, self.end - SHORTEST) if self._edge == "start" else max(at, self.start + SHORTEST))
        self.at = None
        self.draw()
        self._ask_picture(self.start if self._edge == "start" else self.end)

    def _zoom(self, event):
        middle = self.first + event.x / WIDE * self.span
        span = max(min(NEAREST, self.length), min(self.span * (.8 if event.delta > 0 else 1.25), FURTHEST, self.length))
        self.show(middle - event.x / WIDE * span, span)
        return "break"

    def _here(self, edge):
        at = self._now_at()
        if at is None:
            self._tell("Click in the drawing first, or press this while you listen.")
            return
        self._put(edge, at)
        self.draw()

    def _typed(self, edge):
        if self.path is None:
            return
        value = moment((self.since if edge == "start" else self.to).get())
        if value is not None and abs(value - (self.start if edge == "start" else self.end)) >= .06:
            self._put(edge, value)
            if not self.first <= value <= self.first + self.span:
                self.show(value - self.span * (.2 if edge == "start" else .8))
        self.draw()

    def _jump(self):
        value = moment(self.jump.get())
        if value is None:
            self._tell("Type a moment such as 1:14:00, or 90 for a minute and a half.")
        else:
            self._tell("")
            self.show(min(value, self.length) - self.span * .3, choose=True)

    # ------------------------------------------------------------ its sound
    def _with(self, start, end, then):
        """then(the sound from start to end)."""
        if self._data is not None:
            since, data, _ = self._data
            if since <= start + .001 and (end - since) * RATE <= len(data) + RATE * .01:
                then(data[max(0, round((start - since) * RATE)):round((end - since) * RATE)])
                return
        path = self.path

        def done(data, why):
            if why:
                self._ready()
                self._tell(f"That part can't be read: {why}.", True)
            else:
                then(data)
        self._background("part", lambda: media.part(path, start, end - start), done)

    def listen(self):
        """What was chosen, or from where the user clicked. Stop, if it plays."""
        if self._playing_at() is not None:
            self._stop()
            return
        if self._busy:
            return
        start, end = self.start if self.at is None else self.at, self.end
        if self.at is not None and not self.start <= self.at < self.end - SHORTEST:
            end = self.first + self.span            # (outside of it: up to the end of what's shown)

        def play(data):
            self._voice, self._voice_from = self.plugin.line.listen_to(data), start
            self.listen_button.configure(text="■  Stop")
            self._stop_frames()
            if self.video:                      # (the video plays along, next to it)
                self._frames = media.Frames(self.path, start, len(data) / RATE, VIEW)
            self._watch()
        self._tell("")
        self._with(start, end, play)

    def _watch(self):
        if self._voice is None or not self.win.winfo_exists():
            return
        if self._voice.over:
            self._voice = None
            self.listen_button.configure(text="▶  Listen")
            self._stop_frames()
        else:
            self.api.after(40, self._watch)
            self._show_frame()
        self._draw_at()

    def _show_frame(self):
        frames, voice = self._frames, self._voice
        if frames is None or voice is None:
            return
        image = frames.at(voice.position)
        number = frames.wanted
        if image is not None and number != self._frame_shown:
            self._frame_shown = number
            self._seen = None               # (a click after this shows its own moment again)
            self._show_picture(image, clock(self._voice_from + voice.position))

    def _stop_frames(self):
        if self._frames is not None:
            self._frames.stop()
            self._frames, self._frame_shown = None, None

    def _stop(self):
        self._stop_frames()
        if self._voice is not None:
            self._voice.stop()
            self._voice = None
            self.listen_button.configure(text="▶  Listen")
            self._draw_at()

    def _no_silence(self):
        if self._busy:
            return
        start, end = self.start, self.end

        def cut(data):
            first, last = without_silence(data)
            if (self.start, self.end) == (start, end) and last - first >= SHORTEST:
                self.start, self.end, self.at = start + first, min(end, start + last), None
                self.draw()
        self._with(start, end, cut)

    # ------------------------------------------------------------ adding it
    def _name(self):
        """A name to start with: that of the file, with a number after the first."""
        self.name.delete(0, "end")
        self.name.insert(0, self._title[:52] + (f" {len(self.taken) + 1}" if self.taken else ""))
        self.name.select_range(0, "end")

    def _ready(self):
        self._busy = False
        self.add_button.state(["!disabled"])

    def add(self):
        if self._busy:
            return
        self._busy = True
        self.add_button.state(["disabled"])
        name, group = " ".join(self.name.get().split())[:60] or self._title[:60], self.groups[self.group.current()]
        source, start, end = self.path, self.start, self.end
        picture = self.video and self.keep_picture.get()

        def write(data):
            folder = tempfile.TemporaryDirectory(prefix="soundeffects-")
            path = os.path.join(folder.name, "part.flac")

            def written(_, why):
                sound = None
                try:
                    if not why:
                        sound = self.plugin.sounds.add(path, group)
                except SoundError as exc:
                    why = str(exc)
                finally:
                    folder.cleanup()
                if sound is not None:
                    sound["name"] = name
                    self.plugin.save()
                    if self.plugin.window is not None:
                        self.plugin.window.fill()
                if sound is not None and picture:   # (and its video, which takes a moment more)
                    self._background("video", lambda: video.make(source, self.api.data_dir, start, end, sound=False),
                                     lambda made, why: self._with_video(sound, made, why, name, source, start, end), always=True)
                elif self.win.winfo_exists():       # (it's added as well if the window was closed right after the click)
                    self._added(name, source, start, end, sound, why)
            self._background("save", lambda: media.save(data, path), written, always=True)
        self._with(start, end, write)

    def _with_video(self, sound, made, why, name, source, start, end):
        if made and sound in self.plugin.sounds.all:
            self.plugin.sounds.set_video(sound, {**made, "video_audio": sound["file"]})
            sound["video_sound"] = "own"
            self.plugin.save()
            if self.plugin.window is not None:
                self.plugin.window.fill()
        if self.win.winfo_exists():
            self._added(name, source, start, end, sound, "")
            if why:
                self._tell(f"“{name}” is with your sounds, but without its video: {why}.", True)

    def _added(self, name, source, start, end, sound, why):
        self._ready()
        if why:
            self._tell(f"It can't be added: {why}.", True)
        elif sound is None:
            self._tell("You have exactly this part already.")
        elif source == self.path:
            self.taken.append((name, start, end))
            self._fill_taken()
            self._draw_all()
            self._name()
            self._tell(f"“{name}” is with your sounds. Choose another part to take more from this file.")

    def _fill_taken(self):
        for child in self.taken_box.winfo_children():
            child.destroy()
        c = self.colors
        if not self.taken:
            ttk.Label(self.taken_box, text="Nothing yet", style="Muted.TLabel").pack(anchor="w")
        for name, start, end in self.taken[-5:]:
            row = tk.Frame(self.taken_box, bg=c["PANEL"], cursor="hand2")
            row.pack(fill="x", pady=(0, 4))
            tk.Label(row, text="✓", bg=c["PANEL"], fg=c["ACCENT"], font=("Segoe UI", 10)).pack(side="left", padx=(8, 4), pady=4)
            tk.Label(row, text=f"{end - start:.1f} s", bg=c["PANEL"], fg=c["MUTED"], font=("Segoe UI", 9)).pack(side="right", padx=8)
            tk.Label(row, text=name if len(name) < 28 else name[:26] + "…", bg=c["PANEL"], fg=c["FG"], font=("Segoe UI", 10)).pack(side="left")
            for part in (row, *row.winfo_children()):       # (back to that part)
                part.bind("<Button-1>", lambda e, start=start, end=end: self._back_to(start, end))

    def _back_to(self, start, end):
        self._stop()
        self.start, self.end, self.at = start, end, None
        span = max(self.span, (end - start) * 1.2)
        self.show((start + end - span) / 2, span)

    # ------------------------------------------------------------ closing
    def _gone(self):
        """(Also when the plugin is turned off.)"""
        self._stop_frames()
        if self._voice is not None:
            self._voice.stop()
            self._voice = None
        if self._loud is not None:
            self._loud.stop()

    def close(self):
        self._gone()
        self.win.destroy()

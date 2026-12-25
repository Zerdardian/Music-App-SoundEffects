"""The window “Its picture”: which frame of a sound's video is its picture (on its pad, its Stream Deck key and in its alert). It
only chooses the moment; the sound's window makes the picture, and keeps it when it's saved (see video.make_still)."""

import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from . import video
from .cutter import clock
from .greenscreen import checks
from .videowindow import background

VIEW = (280, 158)               # of a preview
SMALL = (64, 36)                # of a picture in the row
STRIP = 8                       # pictures in the row
WAIT = 120                      # ms after the last move before that frame is read


class StillPicker:
    def __init__(self, editor, sound, at, done):
        """sound: as it's in the sound's window (its video, its length, its green screen); done(at) when one is chosen."""
        self.editor, self.sound, self.done = editor, sound, done
        api = self.api = editor.plugin.api
        c = self.colors = api.colors()
        self.folder = api.data_dir
        self.length = max(0.0, float(sound.get("video_length") or 0))
        self.key = video.key_of(sound)
        self.step = 1 / 30                      # one frame (read when it opens)
        self.at = min(max(0.0, at), self.length)
        self._asked = 0                         # (only the last frame asked for is shown)
        self._waiting = None
        self._moving = False
        self._picture = None
        self._photos, self._strip = [], []
        self._back = checks(VIEW)

        win = self.win = api.open_window("Its picture", "620x480")
        win.withdraw()
        win.resizable(False, False)
        win.transient(editor.win)
        # (A label without a picture counts in letters: blank pictures keep these in pixels until the frames are there.)
        self._blank = tk.PhotoImage(master=win, width=VIEW[0], height=VIEW[1])
        self._blank_small = tk.PhotoImage(master=win, width=SMALL[0], height=SMALL[1])
        page = ttk.Frame(win, padding=(18, 14, 18, 14))
        page.pack(fill="both", expand=True)
        views = ttk.Frame(page)
        views.pack(anchor="w")
        self.views = []
        for n, text in enumerate(("AS IT IS", "WITH ITS GREEN SCREEN") if self.key else ("AS IT IS",)):
            side = ttk.Frame(views)
            side.pack(side="left", padx=(0, 14) if not n else 0)
            ttk.Label(side, text=text, style="Section.TLabel").pack(anchor="w", pady=(0, 6))
            view = tk.Label(side, bg=c["PANEL"], fg=c["MUTED"], text="…", image=self._blank, compound="center", bd=0)
            view.pack()
            self.views.append(view)
        strip = ttk.Frame(page)
        strip.pack(anchor="w", pady=(14, 0))
        for n in range(STRIP):
            box = tk.Label(strip, bg=c["PANEL"], image=self._blank_small, bd=0, highlightthickness=2,
                           highlightbackground=c["BG"], highlightcolor=c["BG"], cursor="hand2")
            box.pack(side="left", padx=(0, 4))
            box.bind("<Button-1>", lambda e, n=n: self._go(self._strip_at(n)))
            self._strip.append(box)
        self.where = ttk.Scale(page, from_=0, to=max(self.length, 0.01), orient="horizontal", command=self._slid)
        self.where.pack(fill="x", pady=(10, 0))
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="◀ A frame", takefocus=0, command=lambda: self._go(self.at - self.step)).pack(side="left")
        ttk.Button(row, text="A frame ▶", takefocus=0, command=lambda: self._go(self.at + self.step)).pack(side="right")
        self.time = ttk.Label(row, anchor="center")
        self.time.pack(side="left", fill="x", expand=True)
        ttk.Label(page, style="Muted.TLabel", wraplength=2 * VIEW[0] + 14, justify="left",
                  text="Click a picture in the row, drag the slider, or use ◀ ▶ (also the arrow keys) for one frame at a time. Only from "
                       "the part that plays. It shows on the sound's pad, its Stream Deck key and in its alert.").pack(anchor="w", pady=(10, 0))
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(14, 0))
        ttk.Button(row, text="Cancel", takefocus=0, command=self.close).pack(side="right")
        ttk.Button(row, text="Use this picture", style="Accent.TButton", takefocus=0, command=self._use).pack(side="right", padx=8)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda e: self.close())
        win.bind("<Left>", lambda e: self._go(self.at - self.step))
        win.bind("<Right>", lambda e: self._go(self.at + self.step))
        win.bind("<Return>", lambda e: self._use())
        win.update_idletasks()
        win.geometry("")                        # (as big as what's in it)
        owner = editor.win
        win.geometry(f"+{max(0, owner.winfo_rootx() + (owner.winfo_width() - win.winfo_reqwidth()) // 2)}"
                     f"+{max(0, owner.winfo_rooty() + (owner.winfo_height() - win.winfo_reqheight()) // 3)}")
        win.deiconify()
        # (The window of the sound keeps the clicks to itself: this one has them while it's open, and gives them back.)
        before = owner.grab_current()
        win.grab_set()
        win.bind("<Destroy>", lambda e: e.widget is win and before is not None and before.winfo_exists() and before.grab_set(), add="+")
        win.focus_set()
        self._show_at()
        self._ask()
        background(self.api, self._read_strip, self._got_strip)

    # ------------------------------------------------------------ the row of pictures
    def _strip_at(self, n):
        return self.length * n / STRIP

    def _read_strip(self):
        step = video.fps(self.folder, self.sound)
        return 1 / step, [video.frame(self.folder, self.sound, self._strip_at(n), SMALL) for n in range(STRIP)]

    def _got_strip(self, result, why):
        if result is None or not self.win.winfo_exists():
            return
        self.step, pictures = result
        self._photos = []
        for box, picture in zip(self._strip, pictures):
            if picture is not None:
                photo = ImageTk.PhotoImage(picture, master=self.win)
                self._photos.append(photo)
                box.configure(image=photo)
        self._show_at()

    # ------------------------------------------------------------ the moment
    def _last(self):
        """The last moment that has a picture."""
        return max(0.0, self.length - self.step)

    def _go(self, at):
        self.at = round(min(max(0.0, at), self._last()), 3)
        self._show_at()
        self._ask()

    def _slid(self, value):
        if self._moving:
            return
        self.at = min(max(0.0, float(value)), self._last())
        self._show_at(slider=False)
        self._ask()

    def _show_at(self, slider=True):
        self.time.configure(text=f"{clock(self.at)}  of  {clock(self.length)}" + ("  ·  the first frame" if self.at < self.step / 2 else ""))
        if slider:
            self._moving = True
            self.where.set(self.at)
            self._moving = False
        near = min(range(STRIP), key=lambda n: abs(self._strip_at(n) - self.at))
        for n, box in enumerate(self._strip):
            ring = "#4f8df7" if n == near and abs(self._strip_at(n) - self.at) < self.length / STRIP / 2 else self.colors["BG"]
            box.configure(highlightbackground=ring, highlightcolor=ring)

    def _ask(self):
        """Read the frame at self.at, shortly (not for every step of a slider that's dragged)."""
        if self._waiting is not None:
            self.win.after_cancel(self._waiting)
        self._waiting = self.win.after(WAIT, self._read)

    def _read(self):
        self._waiting = None
        self._asked += 1
        asked, at = self._asked, self.at
        background(self.api, lambda: video.frame(self.folder, self.sound, at, VIEW), lambda picture, why: self._got(asked, picture))

    def _got(self, asked, picture):
        if asked != self._asked or not self.win.winfo_exists():
            return
        self._picture = picture
        self._draw()

    def _draw(self):
        picture = self._picture
        if picture is None:
            for view in self.views:
                view.configure(image=self._blank, text="No picture here")
            return
        shown = [picture]
        if self.key:
            back = self._back.crop((0, 0, *picture.size))
            shown.append(Image.alpha_composite(back, video.keyed(picture, self.key)))
        self._view_photos = [ImageTk.PhotoImage(one, master=self.win) for one in shown]
        for view, photo in zip(self.views, self._view_photos):
            view.configure(image=photo, text="")

    # ------------------------------------------------------------ done
    def _use(self):
        at = self.at
        self.close()
        self.done(at)

    def close(self):
        if self._waiting is not None and self.win.winfo_exists():
            self.win.after_cancel(self._waiting)
            self._waiting = None
        self.win.destroy()

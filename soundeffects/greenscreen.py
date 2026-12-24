"""The window of a green screen: which colour is taken out of a video, how much and how softly, with a preview that plays the video
with it taken out. The see-through copy for OBS is made when the sound is saved (see clearing.py), not here."""

import time
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from . import media, video
from .slider import Slider

VIEW = (384, 216)               # of the preview
FPS = 15
BACKS = {"checks": "Checks", "black": "Black", "white": "White"}


def checks(size, step=12):
    """A checked background, as for see-through pictures."""
    picture = Image.new("RGBA", size, (58, 61, 70, 255))
    dark = Image.new("RGBA", (step, step), (42, 44, 51, 255))
    for y in range(0, size[1], step):
        for x in range((y // step % 2) * step, size[0], step * 2):
            picture.paste(dark, (x, y))
    return picture


class GreenScreen:
    def __init__(self, editor, path, length, key, done):
        """path: the MP4 of the video; key: its green screen now (None: off); done(key or None) when “Use it” is pressed."""
        self.editor, self.path, self.length, self.done = editor, path, max(0.1, float(length or 0.1)), done
        plugin = editor.plugin
        api, c = plugin.api, plugin.api.colors()
        self.api, self.colors = api, c
        self.key = dict(key or video.KEY)
        self._picked = self.key["color"] not in video.COLORS
        self._frames, self._began, self._at, self._playing = None, 0.0, 0.0, True
        self._picture = self._photo = None
        self._picking, self._first_pick = False, False
        self._backs = {"checks": checks(VIEW), "black": Image.new("RGBA", VIEW, (0, 0, 0, 255)),
                       "white": Image.new("RGBA", VIEW, (255, 255, 255, 255))}
        win = self.win = api.open_window("Green screen", "800x430")
        win.withdraw()
        win.resizable(False, False)
        win.transient(editor.win)
        page = ttk.Frame(win, padding=(18, 14, 18, 14))
        page.pack(fill="both", expand=True)
        body = ttk.Frame(page)
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, width=350)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        right = ttk.Frame(body)
        right.pack(side="right", fill="y")

        self.on = tk.BooleanVar(win, key is not None)
        ttk.Checkbutton(left, text="Take a colour out of the video (green screen)", variable=self.on, takefocus=0,
                        command=self._changed).pack(anchor="w", pady=(0, 12))
        row = ttk.Frame(left)
        row.pack(fill="x", pady=(0, 4))
        ttk.Label(row, text="Colour").pack(side="left")
        self.pick_button = ttk.Button(row, text="Pick from the video…", takefocus=0, command=self._pick)
        self.pick_button.pack(side="right")
        self.color_box = ttk.Combobox(row, state="readonly", width=10)
        self.color_box.pack(side="right", padx=6)
        self.color_box.bind("<<ComboboxSelected>>", self._color_chosen)
        self.swatch = tk.Frame(row, width=18, height=18, highlightthickness=1, highlightbackground=c["MUTED"])
        self.swatch.pack(side="right", padx=(0, 2))
        self.pick_words = ttk.Label(left, style="Muted.TLabel", wraplength=330, justify="left")
        self.pick_words.pack(anchor="w", pady=(0, 10))
        self.sliders = {}
        for name, text in (("amount", "How much is taken out"), ("soft", "Soft edge")):
            row = ttk.Frame(left)
            row.pack(fill="x", pady=(0, 8))
            ttk.Label(row, text=text).pack(side="left")
            number = ttk.Label(row, width=5, anchor="e")
            number.pack(side="right")
            slider = Slider(row, api, 100, self.key[name], lambda value, n=name: self._slid(n, value), lambda: None, width=150)
            slider.pack(side="right", padx=6)
            self.sliders[name] = (slider, number)
        self.spill = tk.BooleanVar(win, self.key["spill"])
        ttk.Checkbutton(left, text="Take the green glow off the edges", variable=self.spill, takefocus=0,
                        command=self._changed).pack(anchor="w", pady=(2, 10))
        ttk.Label(left, style="Muted.TLabel", wraplength=330, justify="left",
                  text="When you save the sound, a see-through copy of the video is made once for OBS. That takes a few seconds; "
                       "until it's there, the video plays as it was.").pack(anchor="w")

        ttk.Label(right, text="PREVIEW", style="Section.TLabel").pack(anchor="w", pady=(0, 6))
        self.view = tk.Canvas(right, width=VIEW[0], height=VIEW[1], highlightthickness=0, bd=0, bg="#000", cursor="")
        self.view.pack()
        self.view.bind("<Button-1>", self._clicked)
        row = ttk.Frame(right)
        row.pack(fill="x", pady=(6, 0))
        self.play_button = ttk.Button(row, text="⏸", width=3, takefocus=0, command=self._play_pause)
        self.play_button.pack(side="left")
        self.where = ttk.Scale(row, from_=0, to=self.length, orient="horizontal", command=self._scrolled)
        self.where.pack(side="left", fill="x", expand=True, padx=8)
        self.back = tk.StringVar(win, "checks")
        row = ttk.Frame(right)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, style="Muted.TLabel", text="Behind it:").pack(side="left")
        for one, text in BACKS.items():
            ttk.Radiobutton(row, text=text, value=one, variable=self.back, takefocus=0, command=self._draw).pack(side="left", padx=(8, 0))

        row = ttk.Frame(page)
        row.pack(fill="x", pady=(12, 0))
        ttk.Button(row, text="Cancel", takefocus=0, command=self.close).pack(side="right")
        ttk.Button(row, text="Use it", style="Accent.TButton", takefocus=0, command=self._use).pack(side="right", padx=8)
        win.protocol("WM_DELETE_WINDOW", self.close)
        self._show_choices()
        self._start(0.0)
        win.deiconify()
        # (The window of the sound keeps the clicks to itself: this one has them while it's open, and gives them back.)
        before = editor.win.grab_current()
        win.grab_set()
        win.bind("<Destroy>", lambda e: e.widget is win and before is not None and before.winfo_exists() and before.grab_set(), add="+")
        win.focus_set()
        self._tick()

    # ------------------------------------------------------------ the choices
    def _show_choices(self):
        names = [name for name, _ in video.COLORS.values()] + (["Picked"] if self._picked else [])
        self.color_box.configure(values=names)
        self.color_box.current(len(names) - 1 if self._picked else list(video.COLORS).index(self.key["color"]))
        self.swatch.configure(bg="#%02x%02x%02x" % video.rgb(self.key))
        for name, (slider, number) in self.sliders.items():
            slider.set(self.key[name])
            number.configure(text=f"{round(self.key[name])}%")
        on = self.on.get()
        for widget in (self.color_box, self.pick_button):
            widget.state((["readonly"] if widget is self.color_box else []) + ["!disabled"] if on else ["disabled"])
        if self._picking:
            self.pick_words.configure(text="Click on the background in the preview. Click more spots (shadows, creases) to take "
                                           "out a little more.")
        else:
            self.pick_words.configure(text="")
        self._draw()

    def _color_chosen(self, event=None):
        self.color_box.selection_clear()
        at = self.color_box.current()
        if at < len(video.COLORS):
            self.key["color"], self._picked = list(video.COLORS)[at], False
        self._show_choices()

    def _slid(self, name, value):
        self.key[name] = int(round(value))
        self.sliders[name][1].configure(text=f"{self.key[name]}%")
        self._draw()

    def _changed(self):
        self.key["spill"] = self.spill.get()
        if not self.on.get() and self._picking:
            self._pick()
        self._show_choices()

    def _pick(self):
        """Pick the colour by clicking on the video (again: stop picking)."""
        self._picking = not self._picking
        self._first_pick = self._picking
        self.pick_button.configure(text="Done picking" if self._picking else "Pick from the video…")
        self.view.configure(cursor="crosshair" if self._picking else "")
        if self._picking and self._playing:
            self._play_pause()          # (a picture that stands still is easier to click on)
        self._show_choices()

    def _clicked(self, event):
        if not self._picking or self._picture is None:
            return
        x, y = max(2, min(VIEW[0] - 3, event.x)), max(2, min(VIEW[1] - 3, event.y))
        spot = self._picture.crop((x - 2, y - 2, x + 3, y + 3)).resize((1, 1), Image.BOX).getpixel((0, 0))[:3]
        if self._first_pick:            # the first click: this is the colour
            self.key["color"], self._picked, self._first_pick = "#%02x%02x%02x" % spot, True, False
        else:                           # more clicks: take out enough to have these too
            self.key["amount"] = video.amount_for(self.key, spot)
        self._show_choices()

    def _use(self):
        self.done(dict(self.key, spill=self.spill.get()) if self.on.get() else None)
        self.close()

    # ------------------------------------------------------------ the preview
    def _start(self, at):
        if self._frames is not None:
            self._frames.stop()
        self._at = at
        self._frames = media.Frames(self.path, at, self.length - at + 0.5, VIEW, FPS)
        self._began = time.monotonic()

    def _now(self):
        return self._at + (time.monotonic() - self._began if self._playing else 0.0)

    def _play_pause(self):
        at = self._now()
        self._playing = not self._playing
        self.play_button.configure(text="⏸" if self._playing else "▶")
        if self._playing:
            self._start(at if at < self.length - 0.05 else 0.0)
        else:
            self._at = at

    def _scrolled(self, value):
        if getattr(self, "_moving", False):
            return
        at = float(value)
        if abs(at - self._now()) > 0.2:
            self._start(at)
            if not self._playing:
                self._began = time.monotonic()

    def _tick(self):
        if not self.win.winfo_exists():
            return
        at = self._now()
        if self._playing and at >= self.length:     # (round and round)
            self._start(0.0)
            at = 0.0
        if self._frames is not None:
            picture = self._frames.at(at - self._at)
            if picture is not None and picture is not self._picture:
                self._picture = picture
                self._draw()
        self._moving = True
        self.where.set(min(at, self.length))
        self._moving = False
        self.api.after(1000 // FPS, self._tick)

    def _draw(self):
        if self._picture is None:
            return
        back = self._backs[self.back.get()]
        if self.on.get() and not self._picking:
            shown = Image.alpha_composite(back, video.keyed(self._picture, dict(self.key, spill=self.spill.get())))
        else:
            shown = self._picture
        self._photo = ImageTk.PhotoImage(shown, master=self.win)
        self.view.delete("all")
        self.view.create_image(0, 0, image=self._photo, anchor="nw")

    def close(self):
        if self._frames is not None:
            self._frames.stop()
        self.win.destroy()

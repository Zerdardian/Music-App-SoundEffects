"""The small window when a video is added: a sound with its video, or only its sound (a part of it, in the Cutter)."""

import os
import tkinter as tk
from tkinter import ttk

from PIL import ImageTk

from . import media, video
from .sounds import LONGEST, SoundError
from .modal import wait_over

THUMB = (96, 54)


def length_words(seconds):
    seconds = max(1, round(seconds))
    return f"{seconds} second{'s' * (seconds != 1)}" if seconds < 60 else f"{seconds // 60}:{seconds % 60:02d}"


def background(api, work, done):
    """done(result, why) on the app's thread; why is the SoundError's text, or ""."""
    def careful():
        try:
            return work(), ""
        except SoundError as exc:
            return None, str(exc)
    api.run_in_background(careful, lambda result, error: done(*(result if error is None else (None, "something went wrong"))))


class AddVideo:
    def __init__(self, plugin, window, path, group=None):
        self.plugin, self.window, self.path, self.group = plugin, window, path, group
        api, c = plugin.api, plugin.api.colors()
        self.api, self.colors = api, c
        self._photo, self._about = None, None
        win = self.win = api.open_window("Add a video", "460x330")
        win.withdraw()
        win.resizable(False, False)
        win.transient(window.owner)
        page = ttk.Frame(win, padding=(18, 14, 18, 14))
        page.pack(fill="both", expand=True)
        top = ttk.Frame(page)
        top.pack(fill="x")
        box = tk.Frame(top, width=THUMB[0], height=THUMB[1], bg=c["PANEL"])
        box.pack(side="left")
        box.pack_propagate(False)
        self.thumb = tk.Label(box, bg=c["PANEL"], fg=c["MUTED"], text="…", font=("Segoe UI", 14))
        self.thumb.pack(fill="both", expand=True)
        words = ttk.Frame(top)
        words.pack(side="left", padx=12)
        name = os.path.basename(path)
        ttk.Label(words, text=name if len(name) < 40 else name[:38] + "…", font=("Segoe UI Semibold", 11)).pack(anchor="w")
        self.kind = ttk.Label(words, style="Muted.TLabel", text="Reading it…")
        self.kind.pack(anchor="w")
        self.how = tk.StringVar(win, "video")
        self.with_video = ttk.Radiobutton(page, text="A sound with its video", value="video", variable=self.how, takefocus=0)
        self.with_video.pack(anchor="w", pady=(14, 2))
        self.video_note = ttk.Label(page, style="Muted.TLabel", wraplength=410, justify="left",
                                    text="The whole video: its sound plays like every sound, the picture shows in the alert.")
        self.video_note.pack(anchor="w", padx=(22, 0))
        ttk.Radiobutton(page, text="Only its sound, a part of it…", value="part", variable=self.how, takefocus=0).pack(anchor="w", pady=(10, 2))
        ttk.Label(page, style="Muted.TLabel", wraplength=410, justify="left",
                  text="The window to take a part out of it. Tick “Keep the picture” there for a video too.").pack(anchor="w", padx=(22, 0))
        self.told = ttk.Label(page, wraplength=410, justify="left")
        self.told.pack(anchor="w", pady=(10, 0))
        row = ttk.Frame(page)
        row.pack(side="bottom", fill="x")
        self.add_button = ttk.Button(row, text="Add", style="Accent.TButton", takefocus=0, command=self.add)
        self.add_button.pack(side="left")
        ttk.Button(row, text="Cancel", takefocus=0, command=self.close).pack(side="left", padx=8)
        self.add_button.state(["disabled"])
        self.with_video.state(["disabled"])
        win.bind("<Escape>", lambda e: self.close())
        win.update_idletasks()
        root = window.owner
        win.geometry(f"+{max(0, root.winfo_rootx() + (root.winfo_width() - 460) // 2)}"
                     f"+{max(0, root.winfo_rooty() + (root.winfo_height() - 330) // 3)}")
        win.deiconify()
        wait_over(win)
        background(api, lambda: (video.about(path), media.picture(path, 0, THUMB)), self._read)

    def _read(self, result, why):
        if not self.win.winfo_exists():
            return
        self.add_button.state(["!disabled"])
        if why:
            self.kind.configure(text=f"It can't be read as a video: {why}.")
            self.how.set("part")
            return
        about, still = result
        self._about = about
        self.kind.configure(text=f"{length_words(about['length'])}, with picture{' and sound' if about['sound'] else ', without sound'}")
        if still is not None:
            self._photo = ImageTk.PhotoImage(still, master=self.win)
            self.thumb.configure(image=self._photo, text="")
        if about["length"] > LONGEST + 0.5:
            self.how.set("part")
            self.video_note.configure(text=f"It's longer than {LONGEST // 60} minutes: take a part of it below, and keep its picture there.")
        else:
            self.with_video.state(["!disabled"])

    def add(self):
        if self.how.get() == "part":
            path, group = self.path, self.group
            self.close()
            self.window.cut(path, keep_picture=True)
            return
        self.add_button.state(["disabled"])
        self.told.configure(text="Making the video ready for OBS… this takes a moment.", foreground=self.colors["FG"])
        sounds, group = self.plugin.sounds, self.group or ""

        def made(result, why):
            if result is not None:
                sounds.keep_video(*result)
                self.plugin.save()
                if self.plugin.window is not None:
                    self.plugin.window.fill()
                    self.plugin.window.status.configure(text=f"“{result[0]['name']}” added, with its video")
            if self.win.winfo_exists():
                if why:
                    self.add_button.state(["!disabled"])
                    self.told.configure(text=f"It can't be added: {why}.", foreground="#e5534b")
                else:
                    self.close()
        background(self.api, lambda: sounds.add_video(self.path, group), made)

    def close(self):
        self.win.destroy()

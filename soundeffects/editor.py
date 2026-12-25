"""The window to change one sound, with three tabs: the sound (its name, group and volume, how often it's picked, which part
plays), its alert in OBS and what's said, and what viewers play it with: its own reward and command."""

import os
import tkinter as tk
import webbrowser
from tkinter import colorchooser, filedialog, messagebox, ttk

import numpy as np
from PIL import Image, ImageTk

from . import media, video
from .cutter import clock
from .greenscreen import GreenScreen
from .stillpicker import StillPicker
from .alert import ANY, BIGGEST, KINDS, SIGNS
from .channel import command
from .output import RATE
from .rising import RiseWindow, short
from .settings import COOLDOWNS, PER_STREAM, RED, times, waiting
from .shelf import LONGEST_NAME
from .slider import Slider
from .sounds import OFTEN, SoundError, without_silence
from .textbox import TextBox
from .texts import ALERT, CHAT, WAYS, kind_of, own_says

SAYS_ORDER = ("points", "bits", "command")        # the ways of its own texts in chat, as the buttons show them
from .modal import wait_over

WIDE, HIGH = 500, 70            # of the drawing of the sound
SHORTEST = 0.05                 # seconds that stay between the edges
SIZE = (900, 740)               # of the window
THUMB = 32                      # pixels of its picture
TABS = ("Sound", "Alert and texts", "Viewers")
VIEW = (320, 102)               # of the drawing of its alert
FILM = (64, 36)                 # of the picture of its video
VIDEO_KEYS = ("video", "video_audio", "video_still", "video_still_at", "video_length")


class SoundEditor:
    def __init__(self, plugin, window, sound):
        self.plugin, self.window, self.sound = plugin, window, sound
        self.length = sound["length"] or 1
        self.start, self.end = sound["start"], sound["end"] or self.length
        self._peaks = None
        self._edge = None               # "start" or "end", while it's dragged
        self._voice = None
        api, colors = plugin.api, plugin.api.colors()
        self.colors = colors
        win = self.win = api.open_window("Sound effect", "%dx%d" % SIZE)
        win.withdraw()
        win.resizable(False, False)
        parent = window.owner if window is not None else api.root      # (Windows brings it up together with this one)
        win.transient(parent)
        whole = ttk.Frame(win, padding=(24, 18, 24, 18))
        whole.pack(fill="both", expand=True)
        buttons = ttk.Frame(whole)
        buttons.pack(side="bottom", fill="x")
        self._make_tabs(whole)
        page = ttk.Frame(self.tabs[0], width=WIDE)
        page.pack(side="left", fill="y")

        top = ttk.Frame(page)
        top.pack(fill="x")
        self.listen_btn = ttk.Button(top, text="▶  Listen", width=10, takefocus=0, command=self._listen)
        self.listen_btn.pack(side="left")
        ttk.Button(top, text="Cut off silence", takefocus=0, command=self._no_silence).pack(side="left", padx=8)
        self.time = ttk.Label(top, style="Muted.TLabel")
        self.time.pack(side="right")
        self.canvas = tk.Canvas(page, width=WIDE, height=HIGH, bg=colors["PANEL"], highlightthickness=0)
        self.canvas.pack(pady=(10, 0))
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: setattr(self, "_edge", None))
        self.canvas.bind("<Motion>", lambda e: self.canvas.configure(
            cursor="sb_h_double_arrow" if self._near(e.x) else ""))
        self.hint = ttk.Label(page, style="Muted.TLabel", text="Drag the edges to choose the part that plays. Your file "
                              "doesn't change.")
        self.hint.pack(anchor="w", pady=(6, 14))

        self.name = self._entry(self._row(page, "Name"), 30, sound["name"])
        self.name.pack(side="right", ipady=3)
        self.groups = [""] + [g["name"] for g in plugin.sounds.groups]
        self.group = ttk.Combobox(self._row(page, "Group"), state="readonly", width=32,
                                  values=["No group"] + self.groups[1:])
        self.group.current(self.groups.index(sound["group"]) if sound["group"] in self.groups else 0)
        self.group.pack(side="right")
        self.group.bind("<<ComboboxSelected>>", lambda e: (self.group.selection_clear(), self._show_also()))
        self._also = list(sound.get("also", []))        # the other groups it's in, as in this window
        c = self.colors
        self.also = tk.Menubutton(self._row(page, "Also in"), width=30, anchor="w", relief="flat", bd=0, padx=9, pady=4, takefocus=0,
                                  bg=c["BG"], fg=c["FG"], activebackground=c["PANEL"], activeforeground=c["FG"], disabledforeground=c["MUTED"],
                                  highlightthickness=1, highlightbackground=c["TRACK_BG"], font=("Segoe UI", 9), cursor="hand2")
        self.also.pack(side="right")
        self._show_also()
        row = self._row(page, "Volume")
        self.percent = ttk.Label(row, style="Muted.TLabel", width=6, anchor="e")
        self.percent.pack(side="right")
        self.volume = Slider(row, api, 2, sound["volume"], self._show_volume, lambda: None, 212)
        self.volume.pack(side="right")
        self._show_volume()
        self.often = ttk.Combobox(self._row(page, "When a random one is picked"), state="readonly", width=32,
                                  values=[name for name, _ in OFTEN.values()])
        self.often.current(list(OFTEN).index(sound["often"]))
        self.often.pack(side="right")
        ttk.Label(page, style="Muted.TLabel", text="Sometimes: 3 times less than often. Rare: about 1 in 50. Never: only if "
                  "you choose it yourself.", wraplength=WIDE, justify="left").pack(anchor="w")

        self._alert(self.tabs[1])
        low = ttk.Frame(self.tabs[2])
        low.pack(side="bottom", fill="x", pady=(0, 14))
        self._word(low)
        channel, now = plugin.channel, "All of them are in Settings › "
        points, bits = ["Stream helper › Rewards."] * 2 if channel.managed else ["Sound effects › Channel points.", "Sound effects › Power-ups."]
        self.own = [OwnOne(self, channel, "left", "CHANNEL POINTS", "Its own reward on my channel", "Points", 300, now + points),
                    OwnOne(self, channel.bits, "right", "BITS", "Its own Power-up on my channel", "Bits", 25, now + bits)]
        self.name.bind("<KeyRelease>", lambda e: [one.follow(self.name.get()) for one in self.own])
        self.show_tab(0)
        ttk.Button(buttons, text="Remove…", command=self._remove).pack(side="left")
        ttk.Button(buttons, text="Save", style="Accent.TButton", command=self._save).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=self.close).pack(side="right", padx=8)
        self.wrong = ttk.Label(buttons, foreground=RED, wraplength=520, justify="left")
        self.wrong.pack(side="left", padx=14)
        win.bind("<Return>", lambda e: self._save())
        win.bind("<Escape>", lambda e: self.close())
        win.protocol("WM_DELETE_WINDOW", self.close)
        for box in (self.group, self.often, *(one.cooldown for one in self.own), *(one.most for one in self.own)):
            box.bind("<<ComboboxSelected>>", lambda e: e.widget.selection_clear())
        self.group.bind("<<ComboboxSelected>>", lambda e: self._use_color(self._own_color), add="+")

        try:
            self._peaks = self._drawing(plugin.sounds.whole(sound))
        except SoundError as exc:
            self.hint.configure(text=f"This sound doesn't play: {exc}. Remove it, and add it again.")
            self.listen_btn.state(["disabled"])
        self._draw()
        win.update_idletasks()
        win.geometry(f"+{max(0, parent.winfo_rootx() + (parent.winfo_width() - SIZE[0]) // 2)}"
                     f"+{max(0, parent.winfo_rooty() + (parent.winfo_height() - SIZE[1]) // 3)}")
        win.deiconify()
        wait_over(win)
        self.name.focus_set()
        self.name.select_range(0, "end")

    @staticmethod
    def _row(page, text):
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(0, 8))
        ttk.Label(row, text=text).pack(side="left")
        return row

    def _entry(self, parent, width, text):
        colors = self.colors
        entry = tk.Entry(parent, width=width, bg=colors["PANEL"], fg=colors["FG"], insertbackground=colors["FG"], relief="flat",
                         font=("Segoe UI", 11), highlightthickness=1, highlightbackground=colors["TRACK_BG"],
                         highlightcolor=colors["ACCENT"], disabledbackground=colors["BG"], disabledforeground=colors["MUTED"])
        entry.insert(0, text)
        return entry

    # ------------------------------------------------------------ on stream
    @staticmethod
    def _head(page, text, top=14):
        ttk.Label(page, text=text, style="Section.TLabel").pack(anchor="w", pady=(top, 6))

    def _make_tabs(self, whole):
        row = ttk.Frame(whole)
        row.pack(fill="x", pady=(0, 14))
        self.heads, self.tabs = [], []
        for i, name in enumerate(TABS):
            box = tk.Frame(row, bg=self.colors["BG"], cursor="hand2")
            box.pack(side="left", padx=(0, 24))
            text = tk.Label(box, text=name, bg=self.colors["BG"], font=("Segoe UI Semibold", 11))
            text.pack(pady=(0, 4))
            line = tk.Frame(box, height=2)
            line.pack(fill="x")
            for part in (box, text, line):
                part.bind("<Button-1>", lambda e, i=i: self.show_tab(i))
            self.heads.append((text, line))
            self.tabs.append(ttk.Frame(whole))

    def show_tab(self, index):
        for i, ((text, line), tab) in enumerate(zip(self.heads, self.tabs)):
            on = i == index
            text.configure(fg=self.colors["FG" if on else "MUTED"])
            line.configure(bg=self.colors["ACCENT" if on else "BG"])
            tab.pack(fill="both", expand=True) if on else tab.pack_forget()
        if index == 1:
            self._draw_alert()

    def _alert(self, tab):
        """How it looks in OBS, and its own texts."""
        sound, alert = self.sound, self.plugin.alert
        page = ttk.Frame(tab, width=480)
        page.pack(side="left", fill="y")
        page.pack_propagate(False)
        side = ttk.Frame(tab, width=VIEW[0])
        side.pack(side="right", fill="y")
        side.pack_propagate(False)
        self._head(page, "HOW IT LOOKS", top=0)
        known, now = dict(alert.variations), sound.get("variation", "")
        if now and now != ANY and now not in known:         # (one of the user's, and the OBS overlay plugin is off)
            known[now] = f"{now} (not there now)"
        self.looks = ["", ANY, *known]
        self.look = ttk.Combobox(self._row(page, "Variation"), state="readonly", width=32,
                                 values=["As in the settings", "A different one each time", *known.values()])
        self.look.current(self.looks.index(now))
        self.look.pack(side="right")
        self.look.bind("<<ComboboxSelected>>", lambda e: (self.look.selection_clear(), self._draw_alert()))
        row = self._row(page, "Picture")
        self._picture = os.path.join(self.plugin.api.data_dir, sound["picture"]) if sound.get("picture") else ""
        self.no_picture = ttk.Button(row, text="None", takefocus=0, command=lambda: self._use_picture(""))
        self.no_picture.pack(side="right")
        ttk.Button(row, text="Choose…", takefocus=0, command=self._choose_picture).pack(side="right", padx=6)
        self.thumb = tk.Label(row, bg=self.colors["BG"], fg=self.colors["MUTED"], text="The sign ♪", font=("Segoe UI", 9))
        self.thumb.pack(side="right", padx=6)
        row = self._row(page, "Colour")
        self._own_color = sound.get("color", "")
        self.no_color = ttk.Button(row, text="Of its group", takefocus=0, command=lambda: self._use_color(""))
        self.no_color.pack(side="right")
        ttk.Button(row, text="Choose…", takefocus=0, command=self._choose_color).pack(side="right", padx=6)
        self.color_box = tk.Frame(row, width=32, height=22)
        self.color_box.pack(side="right", padx=6)
        self._video_part(page)
        self._head(page, "ITS OWN TEXTS, ONE ON EACH LINE", top=8)
        self.own_texts = {}
        ttk.Label(page, text="In the alert, under the name").pack(anchor="w", pady=(2, 3))
        box = self.own_texts[ALERT] = TextBox(self.plugin.api, page, ALERT, sound.get("texts", []), 2)
        box.frame.pack(fill="x", pady=(0, 6))
        # In chat: for each way on its own, the same texts as in the card of its reward, Power-up or command in Stream helper.
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(2, 3))
        ttk.Label(row, text="In Twitch chat").pack(side="left")
        self._says = {way: own_says(sound, way) for way in WAYS}
        self._says_shown, self._way_now = {way: list(them) for way, them in self._says.items()}, SAYS_ORDER[0]
        self._way = tk.StringVar(self.win, self._way_now)
        for way in SAYS_ORDER:
            ttk.Radiobutton(row, text=WAYS[way], value=way, variable=self._way, takefocus=0, command=self._other_way).pack(side="left", padx=(12, 0))
        box = self.own_texts[CHAT] = TextBox(self.plugin.api, page, CHAT, self._says[self._way_now], 2)
        box.frame.pack(fill="x", pady=(0, 6))
        ttk.Label(side, style="Muted.TLabel", wraplength=VIEW[0], justify="left",
                  text="Its own texts: one is picked each time. Empty: the texts of every sound (Settings › Sound effects › Texts, and in chat the "
                       "window of a reward in Stream helper). Type { for the viewer's name and more.").pack(side="bottom", anchor="w")

        self._head(side, "ABOUT HOW IT LOOKS", top=0)
        self.view = tk.Label(side, bd=0, bg=self.colors["BG"], fg=self.colors["MUTED"], font=("Segoe UI", 9), justify="left", wraplength=VIEW[0])
        self.view.pack(anchor="w")
        row = ttk.Frame(side)
        row.pack(fill="x", pady=(8, 0))
        self.try_button = ttk.Button(row, text="Try it in OBS", style="Accent.TButton", takefocus=0, command=self._try_alert)
        self.try_button.pack(side="left")
        ttk.Button(row, text="Another text", takefocus=0, command=self._draw_alert).pack(side="left", padx=8)
        self.tried = ttk.Label(side, style="Muted.TLabel", wraplength=VIEW[0], justify="left")
        self.tried.pack(anchor="w", pady=(6, 0))
        self._head(side, "ITS OWN CSS", top=14)
        ttk.Label(side, style="Muted.TLabel", wraplength=VIEW[0], justify="left", text="In your CSS this sound is called:").pack(anchor="w")
        self.css_name = self._entry(side, 20, "")
        self.css_name.configure(font=("Consolas", 10), readonlybackground=self.colors["PANEL"])
        self.css_name.pack(fill="x", pady=(4, 6), ipady=4)
        row = ttk.Frame(side)
        row.pack(fill="x")
        self.css_buttons = [ttk.Button(row, text="Copy", takefocus=0, command=self._copy_css),
                            ttk.Button(row, text="Save, and edit its CSS…", takefocus=0, command=self._edit_css)]
        for button in self.css_buttons:
            button.pack(side="left", padx=(0, 8))
        self.css_group = ttk.Label(side, style="Muted.TLabel", wraplength=VIEW[0], justify="left")
        self.css_group.pack(anchor="w", pady=(6, 0))
        self._video_moves(side)
        self.plugin.api.after(1000, self._watch_key)
        self._use_picture(self._picture)
        self._use_color(self._own_color)
        self.name.bind("<FocusOut>", lambda e: self._show_css())

    # ------------------------------------------------------------ its video
    def _video_part(self, page):
        sound, colors = self.sound, self.colors
        self._head(page, "VIDEO", top=6)
        self._video = {key: sound[key] for key in VIDEO_KEYS if sound.get(key)} or None
        self._made = []                 # files of videos that were chosen here, and not kept (yet)
        self._clear_still = {}          # a see-through picture made here with another frame: {"video_clear_still", "clear_of"}
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(0, 8))
        self.film = tk.Label(row, bg=colors["PANEL"], fg=colors["MUTED"], text="🎬", font=("Segoe UI", 12), width=6)
        self.film.pack(side="left")
        self.film_words = ttk.Label(row, style="Muted.TLabel", wraplength=230, justify="left")
        self.film_words.pack(side="left", padx=10)
        self.no_video = ttk.Button(row, text="None", takefocus=0, command=lambda: self._use_video(None))
        self.no_video.pack(side="right")
        self.choose_video = ttk.Button(row, text="Choose…", takefocus=0, command=self._choose_video)
        self.choose_video.pack(side="right", padx=6)
        row = self._row(page, "Its picture")
        self.first_frame = ttk.Button(row, text="The first", takefocus=0, command=lambda: self._use_still(0.0))
        self.first_frame.pack(side="right")
        self.other_frame = ttk.Button(row, text="Another frame…", takefocus=0, command=self._other_frame)
        self.other_frame.pack(side="right", padx=6)
        self.still_words = ttk.Label(row, style="Muted.TLabel")
        self.still_words.pack(side="right", padx=8)
        self.shows = ttk.Combobox(self._row(page, "Shows"), state="readonly", width=32, values=list(video.SHOWS.values()))
        self.shows.current(list(video.SHOWS).index(sound.get("video_shows") if sound.get("video_shows") in video.SHOWS else "box"))
        self.shows.pack(side="right")
        self.its_sound = ttk.Combobox(self._row(page, "Its sound"), state="readonly", width=32)
        self.its_sound.pack(side="right")
        boxes = self.plugin.alert.boxes
        self.box_numbers = [""] + [str(box["number"]) for box in boxes]
        self.box_choice = ttk.Combobox(self._row(page, "Box"), state="readonly", width=32,
                                       values=["As the rules say"] + [f"{box['number']} · {box['name']}" for box in boxes])
        now = str(sound.get("box") or "")
        self.box_choice.current(self.box_numbers.index(now) if now in self.box_numbers else 0)
        self.box_choice.pack(side="right")
        self.box_words = ttk.Label(page, style="Muted.TLabel", wraplength=480, justify="left")
        self.box_words.pack(anchor="w", pady=(0, 8))
        self._key = video.key_of(sound)         # its green screen, as in this window
        row = self._row(page, "Green screen")
        self.key_button = ttk.Button(row, text="Set up…", takefocus=0, command=self._set_key)
        self.key_button.pack(side="right")
        self.key_words = ttk.Label(row, style="Muted.TLabel")
        self.key_words.pack(side="right", padx=8)
        for box in (self.shows, self.its_sound, self.box_choice):
            box.bind("<<ComboboxSelected>>", lambda e: (e.widget.selection_clear(), self._show_video()))
        self._show_video()

    def _video_moves(self, side):
        """How the alert of its video comes in and goes, and how the video fits: its own, or as in the settings."""
        self._head(side, "ITS VIDEO COMES AND GOES", top=14)
        settings, self.moves = self.plugin.settings, {}
        for key, text, choices in (("video_in", "Comes in", {k: w[0] for k, w in video.MOVES.items()}),
                                   ("video_out", "Goes", {k: w[1] for k, w in video.MOVES.items()}),
                                   ("video_speed", "How fast", {k: w[0] for k, w in video.SPEEDS.items()}),
                                   ("video_fit", "The video", video.FITS)):
            standard = choices.get(settings[video.OWN[key]], "")
            ids = ["", *choices]
            row = ttk.Frame(side)
            row.pack(fill="x", pady=(0, 6))
            ttk.Label(row, text=text).pack(side="left")
            box = ttk.Combobox(row, state="readonly", width=27, values=[f"Standard: {standard.split(' (')[0].split(',')[0]}", *choices.values()])
            now = self.sound.get(key, "")
            box.current(ids.index(now) if now in ids else 0)
            box.pack(side="right")
            box.bind("<<ComboboxSelected>>", lambda e: e.widget.selection_clear())
            self.moves[key] = (box, ids)
        self._show_video()

    def _own_moves(self):
        """{key: its own choice, "" for as in the settings}"""
        return {key: ids[box.current()] for key, (box, ids) in getattr(self, "moves", {}).items()}

    def _sound_choices(self):
        """[(id, name)] of what can be heard with the video."""
        name = os.path.splitext(self.sound["file"])[1][1:].upper() or "sound"
        own = self._video and self._video.get("video_audio")
        same = own == self.sound["file"]
        choices = [("own", video.SOUNDS["own"])] if own else []
        if not same:
            choices.append(("file", f"This sound file ({name}), video silent"))
        return choices + [("none", video.SOUNDS["none"])]

    def _show_video(self):
        """What the part about its video says now."""
        has, alert = self._video is not None, self.plugin.alert
        now = self._sound_choice() if hasattr(self, "_sound_ids") else self.sound.get("video_sound", "own")
        choices = self._sound_choices()
        self._sound_ids = [one for one, _ in choices]
        self.its_sound.configure(values=[name for _, name in choices])
        self.its_sound.current(self._sound_ids.index(now) if now in self._sound_ids else 0)
        self._film = None
        if has:
            still = os.path.join(self.plugin.api.data_dir, self._video.get("video_still", ""))
            try:
                with Image.open(still) as image:
                    image = image.convert("RGB")
                    image.thumbnail(FILM)
                self._film = ImageTk.PhotoImage(image, master=self.win)
            except Exception:
                pass
            seconds = float(self._video.get("video_length") or 0)
            size = os.path.getsize(os.path.join(self.plugin.api.data_dir, self._video["video"])) \
                if os.path.isfile(os.path.join(self.plugin.api.data_dir, self._video["video"])) else 0
            big = f"{size / 1e6:.1f} MB" if size >= 100_000 else f"{max(1, round(size / 1000))} KB"
            self.film_words.configure(text=f"{round(seconds)} second{'s' * (round(seconds) != 1)} · {big}")
        else:
            self.film_words.configure(text="None. Choose an MP4 (or another video): it plays in the alert in OBS.")
        self.film.configure(image=self._film or "", text="" if self._film else "🎬", width=0 if self._film else 6)
        self.no_video.state(["!disabled" if has else "disabled"])
        at = video.still_at(self._video or {})
        if not has:
            self.still_words.configure(text="Only for a video")
        elif self._still_busy:
            self.still_words.configure(text="Taking that frame…")
        else:
            self.still_words.configure(text=f"At {clock(at)}" if at else "The first frame")
        self.other_frame.state(["!disabled" if has and not self._still_busy else "disabled"])
        self.first_frame.state(["!disabled" if has and at and not self._still_busy else "disabled"])
        for box in (self.shows, self.its_sound, *(box for box, _ in getattr(self, "moves", {}).values())):
            box.state(["readonly", "!disabled"] if has else ["disabled"])
        if hasattr(self, "_thumb"):          # (the picture row is made before this, its picture after)
            self.thumb.configure(text="Not used while there is a video" if has else "" if self._thumb else "The sign ♪",
                                 image="" if has else self._thumb or "")
        box = alert.box_of({**self.sound, "video": "1" if has else "", "box": self.box_numbers[self.box_choice.current()]})
        if alert.obs is None:
            words = "This needs the OBS overlay plugin: turn it on in Settings › Plugins."
        elif not alert.has_boxes:
            words = "Videos need a newer player: update it in Settings › About."
        elif not alert.box_open(box):
            words = f"Box {box['number']} · {box['name']} isn't open in OBS now: then only the sound plays. Its link is in Settings › " \
                    "Sound effects › Alert in OBS."
        else:
            words = f"Its alert shows in box {box['number']} · {box['name']}."
        self.box_words.configure(text=words, foreground=self.colors["MUTED"] if alert.box_open(box) else RED)
        self._show_key()
        self._draw_alert()

    def _show_also(self):
        """The other groups it's in: a list of ticks (not its own group)."""
        own = self.groups[self.group.current()]
        others = [name for name in self.groups[1:] if name != own]
        self._also = [name for name in self._also if name in others]
        menu = tk.Menu(self.also, tearoff=False)
        self._also_ticks = []
        for name in others:
            tick = tk.BooleanVar(menu, name in self._also)
            self._also_ticks.append(tick)
            menu.add_checkbutton(label=name, variable=tick, command=lambda n=name, t=tick: self._tick_also(n, t.get()))
        if not others:
            menu.add_command(label="(no other groups)", state="disabled")
        words = ", ".join(self._also) if self._also else "No other groups"
        self.also.configure(menu=menu, text=(words if len(words) <= 32 else words[:31] + "…").ljust(34) + "▾",
                            state="normal" if others else "disabled")

    def _tick_also(self, name, on):
        self._also = [n for n in self._also if n != name] + ([name] if on else [])
        self._show_also()

    def _set_key(self):
        if self._video is None:
            return
        path = os.path.join(self.plugin.api.data_dir, self._video["video"])
        GreenScreen(self, path, self._video.get("video_length"), self._key, self._use_key)

    def _use_key(self, key):
        self._key = key
        self._show_key()

    def _show_key(self):
        """What the green screen row says: off, or on and whether its see-through copy is there."""
        if not hasattr(self, "key_words") or not self.win.winfo_exists():
            return
        has = self._video is not None
        self.key_button.state(["!disabled" if has else "disabled"])
        if not has:
            words = "Only for a video"
        elif self._key is None:
            words = "Off"
        else:
            now = {**self.sound, **self._video, "key": self._key}
            state = self.plugin.clearing.state(now) if self._key == video.key_of(self.sound) and \
                self._video.get("video") == self.sound.get("video") else "changed"
            if state == "ready":
                size = video.SIZE_OF(os.path.join(self.plugin.api.data_dir, self.sound.get("video_clear", "")))
                words = f"On · see-through copy ready ({size / 1e6:.1f} MB)" if size >= 100_000 else "On · see-through copy ready"
            elif state in ("making", "waiting"):
                words = "On · the see-through copy is being made…"
            elif state == "problem":
                words = "On · its copy couldn't be made: " + self.plugin.clearing.problems.get(self.sound["id"], "")
            else:
                words = "On · made when you save"
        self.key_words.configure(text=words)

    def _watch_key(self):
        if self.win.winfo_exists():
            self._show_key()
            self.plugin.api.after(1000, self._watch_key)

    def _sound_choice(self):
        at = self.its_sound.current()
        return self._sound_ids[at] if 0 <= at < len(self._sound_ids) else "own"

    def _choose_video(self):
        if not media.there():
            messagebox.showinfo("Video", "This needs ffmpeg, a free program that reads videos. Add a sound with “＋ Add › From a longer file…” to see how "
                                "to get it.", parent=self.win)
            return
        path = filedialog.askopenfilename(parent=self.win, title="Video for the alert", filetypes=[
            ("Videos", " ".join("*" + kind for kind in media.VIDEO))])
        if not path:
            return
        self.choose_video.state(["disabled"])
        self.film_words.configure(text="Making the video ready for OBS…")
        folder = self.plugin.api.data_dir

        def careful():
            try:
                return video.make(path, folder), ""
            except SoundError as exc:
                return None, str(exc)

        def made(result, error):
            made, why = result if error is None else (None, "something went wrong")
            if made:
                self._made += video.files(made)
            if not self.win.winfo_exists():
                self._forget_made()
                return
            self.choose_video.state(["!disabled"])
            if why:
                self._show_video()
                messagebox.showinfo("Video", f"This video can't be used: {why}.", parent=self.win)
            else:
                self._use_video(made)
        self.plugin.api.run_in_background(careful, made)

    def _use_video(self, made):
        self._video = made
        self._clear_still = {}
        self._show_video()

    # ------------------------------------------------------------ its picture: another frame of its video
    _still_busy = False

    def _other_frame(self):
        if self._video is None:
            return
        StillPicker(self, {**self._now(), **self._video}, video.still_at(self._video), self._use_still)

    def _use_still(self, at):
        """Make its picture from that moment (kept when the sound is saved)."""
        if self._video is None or self._still_busy or abs(at - video.still_at(self._video)) < 0.001:
            return
        self._still_busy = True
        self._show_video()
        now, folder = {**self._now(), **self._video}, self.plugin.api.data_dir

        def careful():
            try:
                return video.make_still(now, folder, at), ""
            except SoundError as exc:
                return None, str(exc)

        def made(result, error):
            self._still_busy = False
            made, why = result if error is None else (None, "something went wrong")
            if made:
                self._made += [made[key] for key in ("video_still", "video_clear_still") if made.get(key)]
            if not self.win.winfo_exists():
                self._forget_made()
                return
            if made and self._video is not None and self._video.get("video") == now["video"]:
                self._video.update(video_still=made["video_still"], video_still_at=made["video_still_at"])
                if not made["video_still_at"]:
                    self._video.pop("video_still_at")
                self._clear_still = {key: made[key] for key in ("video_clear_still", "clear_of") if made.get(key)}
            self._show_video()
            self._draw_alert()
            if why:
                messagebox.showinfo("Its picture", f"That frame can't be taken: {why}.", parent=self.win)
        self.plugin.api.run_in_background(careful, made)

    def _forget_made(self, keep=()):
        for file in self._made:
            if file not in keep:
                try:
                    os.remove(os.path.join(self.plugin.api.data_dir, file))
                except OSError:
                    pass
        self._made = []

    def _other_way(self):
        self._says[self._way_now] = self.own_texts[CHAT].get()
        self._way_now = self._way.get()
        self.own_texts[CHAT].set(self._says[self._way_now])
        self._draw_alert()

    def _says_now(self, kept=None):
        """{way: its texts} as in the window. kept: as the sound has them now: only the ways changed here are replaced (Stream helper
        can have changed the others while the window was open)."""
        self._says[self._way_now] = self.own_texts[CHAT].get()
        says = dict(kept) if kept is not None else {}
        for way, them in self._says.items():
            if kept is None or them != self._says_shown[way]:
                says[way] = them
        return {way: them for way, them in says.items() if them}

    def _now(self):
        """The sound as it's in the window, without keeping it."""
        sound = {**self.sound, **self._values(), "variation": self.looks[self.look.current()], "color": self._own_color,
                 "picture": self._picture, "texts": self.own_texts[ALERT].get(), "says": self._says_now()}
        if hasattr(self, "box_choice"):
            for key in VIDEO_KEYS:
                sound.pop(key, None)
            sound.update(self._video or {}, video_shows=list(video.SHOWS)[self.shows.current()], video_sound=self._sound_choice(),
                         box=self.box_numbers[self.box_choice.current()], **self._own_moves())
            if self._key:
                sound["key"] = self._key
            else:
                sound.pop("key", None)
        return sound

    def _draw_alert(self):
        """About how it looks in OBS, with one of its texts; and what's said in chat."""
        if not hasattr(self, "css_group"):      # (still being made)
            return
        alert, texts, sound = self.plugin.alert, self.plugin.texts, self._now()
        obs, kind = alert.obs, kind_of(sound, True) if sound["often"] == "rare" else "chosen"
        self._image = None
        if obs is not None:
            picture = alert.picture(sound)
            self._image = ImageTk.PhotoImage(obs.picture(VIEW, alert.variation(sound, kind), title=sound["name"],
                                                         text=texts.alert(sound, kind), user="PixelFox", icon=SIGNS[kind], picture=picture and picture[0],
                                                         color=alert.color(sound), rare=kind == "rare"), master=self.win)
        self.view.configure(image=self._image or "", text="" if self._image else "This needs the OBS overlay plugin: turn it on in "
                                                                                  "Settings › Plugins.")
        way = getattr(self, "_way_now", "points")
        said = texts.chat(sound, "PixelFox", kind, way, 100 if way == "bits" else 0)
        self.tried.configure(text=f"In chat ({WAYS[way].lower()}): {said}" if said else f"Nothing in chat, if a viewer chooses it ({WAYS[way].lower()}).")
        for button in (self.try_button, *self.css_buttons):
            button.state(["!disabled" if obs is not None else "disabled"])
        self._show_css()

    def _try_alert(self):
        alert, sound = self.plugin.alert, self._now()
        if alert.obs is None:
            return
        box = alert.box_of(sound)
        if video.has(sound) and alert.has_boxes:       # (with its sound too: to see that they go together)
            self.plugin.line.stop_unpaid()
            self.plugin.line.play(sound, "PixelFox", source="try")
        else:
            alert.example(sound, kind_of(sound, sound["often"] == "rare"))
        if not alert.box_open(box):
            self.tried.configure(text=f"OBS doesn't show box {box['number']} · {box['name']} now. Is its source in the scene that's open?")

    def _show_css(self):
        obs, values = self.plugin.alert.obs, self._values()
        self.css = f"body.{obs.class_of(values['name'])}" if obs is not None else ""
        self.css_name.configure(state="normal")
        self.css_name.delete(0, "end")
        self.css_name.insert(0, self.css)
        self.css_name.configure(state="readonly")
        group = obs.class_of(values["group"], group=True) if obs is not None else ""
        self.css_group.configure(text=f"And its group: body.{group}" if group else "")

    def _copy_css(self):
        self.win.clipboard_clear()
        self.win.clipboard_append(self.css)

    def _edit_css(self):
        obs = self.plugin.alert.obs
        if obs is not None and self._save():
            obs.edit_css(self.sound["name"])

    def _choose_color(self):
        color = colorchooser.askcolor(self._own_color or self._group_color(), parent=self.win, title="Colour of the alert")[1]
        if color:
            self._use_color(color)

    def _group_color(self):
        group = self.groups[self.group.current()]
        return next((g["color"] for g in self.plugin.sounds.groups if g["name"] == group), None)

    def _use_color(self, color):
        self._own_color = color
        self.color_box.configure(bg=color or self._group_color() or self.colors["ACCENT"])
        self.no_color.state(["!disabled" if color else "disabled"])
        self._draw_alert()

    def _choose_picture(self):
        path = filedialog.askopenfilename(parent=self.win, title="Picture for the alert", filetypes=[
            ("Pictures, also moving ones", " ".join("*" + kind for kind in KINDS))])
        if path:
            self._use_picture(path)

    def _use_picture(self, path):
        """Show it; it's kept with Save."""
        self._thumb = None
        if path:
            try:
                if os.path.splitext(path)[1].lower() not in KINDS or os.path.getsize(path) > BIGGEST:
                    raise ValueError
                with Image.open(path) as image:
                    image = image.convert("RGBA")
                    image.thumbnail((THUMB, THUMB))
                self._thumb = ImageTk.PhotoImage(image, master=self.win)
            except Exception:           # (not a picture, or a broken one)
                if path != self._picture:
                    messagebox.showinfo("Picture", "This picture can't be used. It has to be a PNG, JPG, GIF or WebP of 8 MB at "
                                        "most.", parent=self.win)
                    path = self._picture
                    self._use_picture(path)
                    return
                path = ""
        self._picture = path
        has = getattr(self, "_video", None) is not None
        self.thumb.configure(image="" if has else self._thumb or "", text="Not used while there is a video" if has else "" if self._thumb else "The sign ♪")
        self.no_picture.state(["!disabled" if path else "disabled"])
        self._draw_alert()

    def _word(self, page):
        self._head(page, "ALSO PLAY IT", top=0)
        self.word = self._entry(self._row(page, "With a command in chat"), 18, self.sound.get("command", ""))
        self.word.pack(side="left", ipady=3, padx=12)
        ttk.Label(page, style="Muted.TLabel", wraplength=820, justify="left",
                  text="Such as !trombone. Empty: no command. Who can use it and how often is in Settings › Sound effects › Chat "
                       "commands. On a Stream Deck: add the key Music Player › Sound Effect, and choose this one.").pack(anchor="w")

    def _show_volume(self, value=None):
        self.percent.configure(text=f"{round(self.volume.get() * 100)}%")

    # ------------------------------------------------------------ the drawing
    @staticmethod
    def _drawing(data):
        """How loud it is, for each bar of 5 pixels (from 0 to 1)."""
        bars = WIDE // 5
        loud = np.abs(data).max(axis=1)
        peaks = [float(part.max()) if len(part) else 0.0 for part in np.array_split(loud, bars)]
        return [p / max(0.05, max(peaks)) for p in peaks]

    def _x(self, seconds):
        return seconds / self.length * WIDE

    def _draw(self):
        c, colors = self.canvas, self.colors
        c.delete("all")
        first, last = self._x(self.start), self._x(self.end)
        for i, peak in enumerate(self._peaks or ()):
            x, half = i * 5 + 2, max(1, peak * (HIGH / 2 - 6))
            c.create_line(x, HIGH / 2 - half, x, HIGH / 2 + half, width=3,
                          fill=colors["ACCENT"] if first <= x <= last else colors["TRACK_BG"])
        for x in (max(1, first), min(WIDE - 2, last)):
            c.create_line(x, 0, x, HIGH, width=2, fill=colors["FG"])
            c.create_rectangle(x - 4, HIGH / 2 - 9, x + 4, HIGH / 2 + 9, fill=colors["FG"], outline="")
        self.time.configure(text=f"{self.end - self.start:.1f} of {self.length:.1f} seconds"
                            if self.start or self.end < self.length else f"{self.length:.1f} seconds")

    def _near(self, x):
        edges = {"start": abs(x - self._x(self.start)), "end": abs(x - self._x(self.end))}
        edge = min(edges, key=edges.get)
        return edge if edges[edge] <= 9 else None

    def _press(self, event):
        self._edge = self._near(event.x)

    def _drag(self, event):
        if self._edge is None:
            return
        at = max(0.0, min(self.length, event.x / WIDE * self.length))
        if self._edge == "start":
            self.start = max(0.0, min(at, self.end - SHORTEST))
        else:
            self.end = min(self.length, max(at, self.start + SHORTEST))
        self._draw()

    def _no_silence(self):
        if self._peaks is not None:
            data = self.plugin.sounds.whole(self.sound)
            self.start, self.end = without_silence(data)
            self.end = min(self.length, max(self.end, self.start + SHORTEST))
            self._draw()

    # ------------------------------------------------------------ the buttons
    def _values(self):
        return {"name": " ".join(self.name.get().split())[:60] or self.sound["name"],
                "group": self.groups[self.group.current()], "often": list(OFTEN)[self.often.current()],
                "volume": round(self.volume.get(), 2), "start": round(self.start, 3),
                "end": 0.0 if self.end >= self.length - 0.005 else round(self.end, 3)}

    def _listen(self):
        if self._voice is not None and not self._voice.over:
            self._voice.stop()
            return
        self._voice = self.plugin.line.listen({**self.sound, **self._values()})
        if self._voice is not None:
            self.listen_btn.configure(text="■  Stop")
            self._watch()

    def _watch(self):
        if not self.win.winfo_exists():
            return
        if self._voice.over:
            self.listen_btn.configure(text="▶  Listen")
            self.canvas.delete("at")
            return
        x = self._x(self.start + self._voice.position)
        self.canvas.delete("at")
        self.canvas.create_line(x, 0, x, HIGH, fill=self.colors["FG"], tags="at")
        self.plugin.api.after(40, self._watch)

    def _save(self):
        channel, sound = self.plugin.channel, self.sound
        word = command(self.word.get())
        wrong = channel.command_problem(word, sound)
        wrong = wrong or next(filter(None, (one.wrong() for one in self.own)), "")
        if not wrong:
            kept = os.path.join(self.plugin.api.data_dir, sound["picture"]) if sound.get("picture") else ""
            try:
                if self._picture != kept:
                    self.plugin.sounds.set_picture(sound, self._picture)
            except OSError as exc:
                wrong = f"The picture can't be copied: {exc.strerror or exc}"
        if wrong:
            self.wrong.configure(text=wrong)
            return False
        old = {key: sound.get(key) for key in VIDEO_KEYS}
        if (self._video or {}).get("video") != old["video"]:
            self.plugin.sounds.set_video(sound, self._video)
        elif self._video and self._video.get("video_still") != old["video_still"]:
            self.plugin.sounds.set_still(sound, {**self._video, "video_still_at": video.still_at(self._video), **self._clear_still})
        self._forget_made(keep=video.files(sound))
        sound.update(self._values(), command=word, color=self._own_color, variation=self.looks[self.look.current()],
                     texts=self.own_texts[ALERT].get(), says=self._says_now({way: own_says(sound, way) for way in WAYS}),
                     video_shows=list(video.SHOWS)[self.shows.current()], video_sound=self._sound_choice(),
                     box=self.box_numbers[self.box_choice.current()])
        for key, value in self._own_moves().items():
            if value:
                sound[key] = value
            else:
                sound.pop(key, None)
        self.plugin.sounds.set_also(sound, self._also)
        if self._key and video.has(sound):
            sound["key"] = self._key
        else:
            sound.pop("key", None)
        if not video.has(sound):
            for key in ("video_shows", "video_sound", *video.OWN):
                sound.pop(key, None)
        self.plugin.save()
        self.plugin.clearing.check(sound)       # (its see-through copy, made again if its green screen or video changed)
        for one in self.own:
            one.keep()
        self.close()
        self.plugin.status_changed()
        if self.plugin.window is not None:
            self.plugin.window.fill()
        return True

    def _remove(self):
        if self.window.remove(self.sound, self.win):
            self.close()

    def close(self):
        if self._voice is not None and not self._voice.over:
            self._voice.stop()
        self._forget_made()
        self.win.destroy()


class OwnOne:
    """The reward or the Power-up that plays just this sound, in its window."""

    def __init__(self, editor, shelf, side, head, tick, price, cost, where):
        self.editor, self.shelf, self.sound = editor, shelf, editor.sound
        page = ttk.Frame(editor.tabs[2], width=400)
        page.pack(side=side, fill="y")
        page.pack_propagate(False)
        self.before = shelf.of(self.sound)
        now = self.before or {"on": False, "title": self.sound["name"], "cost": cost, "cooldown": 60, "most": 0}
        self.rising = getattr(shelf, "rising", None)            # (never for Bits)
        self.rise = self.rising.of(self.before) if self.rising else None
        if self.rising and self.before:
            now = {**now, "cost": self.rising.normal(self.before)}
        editor._head(page, head, top=0)
        self.on = tk.BooleanVar(editor.win, now["on"])
        ttk.Checkbutton(page, text=tick, variable=self.on, takefocus=0, command=self._turn).pack(anchor="w", pady=(0, 8))
        self.title = editor._entry(editor._row(page, "Name on Twitch"), 24, now["title"])
        self.cost = editor._entry(editor._row(page, price), 24, str(now["cost"]))
        for entry in (self.title, self.cost):
            entry.pack(side="right", ipady=3)
        self.rise_button = None
        if self.rising:
            self.rise_button = ttk.Button(editor._row(page, "More expensive each time"), text=short(self.rise), takefocus=0, command=self._rises)
            self.rise_button.pack(side="right")
        self._named = not self.before           # does its name follow that of the sound?
        self.title.bind("<Key>", lambda e: setattr(self, "_named", False))
        self.seconds = sorted({*COOLDOWNS, now["cooldown"]})
        self.cooldown = ttk.Combobox(editor._row(page, "Cooldown"), state="readonly", width=26, values=[waiting(s) for s in self.seconds])
        self.cooldown.current(self.seconds.index(now["cooldown"]))
        self.cooldown.pack(side="right")
        self.times = sorted({*PER_STREAM, now.get("most", 0)})
        self.most = ttk.Combobox(editor._row(page, "Per stream"), state="readonly", width=26, values=[times(n) for n in self.times])
        self.most.current(self.times.index(now.get("most", 0)))
        self.most.pack(side="right")
        self.about = None
        if hasattr(shelf, "about"):
            self._plays = {"plays": "sound:" + self.sound["id"], "prompt": (self.before or {}).get("prompt", "")}
            ttk.Label(page, text="Description on Twitch").pack(anchor="w", pady=(0, 4))
            self.about = editor._entry(page, 24, shelf.about(self._plays))
            self.about.pack(fill="x", ipady=3, pady=(0, 8))
        twitch = getattr(shelf, "twitch", None)
        if self.rising and hasattr(twitch, "rewards_page"):     # (channel points: Twitch doesn't let a program send its picture)
            row = editor._row(page, "Its picture")
            ttk.Button(row, text="Change on Twitch…  ↗", takefocus=0, command=lambda: webbrowser.open(twitch.rewards_page())).pack(side="right")
        self.shown, self.rise_before = self._values(), self.rise      # (as it is now: only what's changed here is kept)
        need, text = shelf.status()
        ttk.Label(page, style="Muted.TLabel", wraplength=395, justify="left", text=text if need else where).pack(anchor="w")
        self._turn()

    def _turn(self):
        on = self.on.get()
        for entry in filter(None, (self.title, self.cost, self.about)):
            entry.configure(state="normal" if on else "disabled")
        self.cooldown.configure(state="readonly" if on else "disabled")
        self.most.configure(state="readonly" if on else "disabled")
        if self.rise_button is not None:
            self.rise_button.state(["!disabled" if on else "disabled"])

    def _rises(self):
        def done(rise):
            self.rise = rise
            self.rise_button.configure(text=short(rise))
        self.rise_window = RiseWindow(self.editor.plugin, self.editor.win, self.shelf.price(self.cost.get()), self.rise, done,
                                      self.before["cost"] if self.before and self.rising.is_up(self.before) else None)

    def follow(self, name):
        if self._named:
            state = self.title["state"]
            self.title.configure(state="normal")
            self.title.delete(0, "end")
            self.title.insert(0, name[:LONGEST_NAME])
            self.title.configure(state=state)

    def _title(self):
        return " ".join(self.title.get().split())[:LONGEST_NAME] or self.sound["name"][:LONGEST_NAME]

    def wrong(self):
        """What's wrong with it, or ""."""
        if self.about is not None:              # (now, as the sound may get another name when it's saved)
            self._about = self.shelf.typed_about(self._plays, self.about.get())
        if not self.on.get():
            return ""
        power = self.shelf.SETTING == "powerups"
        if self.shelf.taken(self._title(), self.before["id"] if self.before else ""):
            return f"There's another {'Power-up' if power else 'reward'} called “{self._title()}”. Choose a different name."
        if not self.shelf.price(self.cost.get()):
            return f"How many {'Bits does its Power-up' if power else 'points does its reward'} cost?"
        if self.rise and self.rise["top"] and self.rise["top"] <= self.shelf.price(self.cost.get()):
            return "The most that its reward can cost has to be higher than its price: see “More expensive each time”."
        return ""

    def _values(self):
        values = {"on": True, "title": self._title(), "cost": self.shelf.price(self.cost.get()), "cooldown": self.seconds[self.cooldown.current()],
                  "most": self.times[self.most.current()]}
        if self.about is not None:
            values["prompt"] = self.shelf.typed_about(self._plays, self.about.get())
        return values

    def keep(self):
        """Only what was changed in this window: what was changed elsewhere while it was open (in Stream helper, for example) stays."""
        if self.on.get():
            values = self._values()
            if self.before is None:
                one = self.shelf.add(plays="sound:" + self.sound["id"], **values)
                if self.rising:
                    values["cost"] = self.rising.choose(one, values["cost"], self.rise)
                self.shelf.change(one, **values)
                return
            changed = {key: value for key, value in values.items() if value != self.shown.get(key) or key == "on" and not self.before["on"]}
            if self.rising and ("cost" in changed or self.rise != self.rise_before):
                changed["cost"] = self.rising.choose(self.before, values["cost"], self.rise)
            if changed:
                self.shelf.change(self.before, **changed)
        elif self.before and self.before["on"]:
            self.shelf.change(self.before, on=False)

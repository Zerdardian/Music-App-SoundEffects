"""The pages in Settings, under Plugins › Sound effects: Sound (the output, the music meanwhile, and the line), Channel
points, Power-ups (for Bits), Chat commands, Texts (for chat and the alert) and Alert in OBS."""

import os
import tkinter as tk
import webbrowser
from tkinter import messagebox, simpledialog, ttk

import numpy as np

from . import streamdeck, video
from .alert import ANY
from .channel import command
from .output import RATE, devices
from .shelf import LONGEST_NAME
from .rising import RiseWindow, short
from .slider import Slider
from .textbox import TextBox
from .texts import ALERT as IN_ALERT
from .texts import CHAT as IN_CHAT
from .texts import KINDS, WORDS, standard

PAGES = ("Sound", "Channel points", "Power-ups (Bits)", "Chat commands", "Texts", "Alert in OBS")
SOUND, POINTS, BITS, CHAT, TEXTS, ALERT = range(6)
WIDTH = 570                     # of longer texts
RED = "#ff6b6b"
PURPLE = "#a970ff"              # Bits
SAME = "The same as the music"
MUSIC = {"same": "Stays as it is", "70": "Goes a little softer, to 70%", "40": "Goes softer, to 40%",
         "15": "Goes very soft, to 15%", "pause": "Pauses"}
MORE = {"turn": "Waits for its turn", "together": "Plays at the same time", "replace": "Stops the one that plays"}
GAPS = (0, 1, 2, 3, 5, 10, 15, 20, 30, 60, 120, 300)
MOST = {n: str(n) for n in (3, 5, 10, 20, 50)}
LONGEST = {5: "5 seconds", 10: "10 seconds", 15: "15 seconds", 30: "30 seconds", 60: "1 minute", 0: "No limit"}
COOLDOWNS = (0, 10, 30, 60, 120, 300, 600, 1800, 3600)
PER_STREAM = (0, 1, 3, 5, 10, 25, 50)
WHO = {"all": "Everyone", "subs_vips": "Subscribers, VIPs and mods", "mods": "Only mods and me"}
WAITS = {0: "Not at all", 10: "10 seconds", 30: "30 seconds", 60: "1 minute", 120: "2 minutes", 300: "5 minutes",
         900: "15 minutes", 3600: "1 hour"}
SIZES = {"large": "Large", "small": "Small, for a busy game"}
FROM = {"left": "The left", "right": "The right", "top": "The top", "bottom": "The bottom"}
LEAST = {2: "2 seconds", 3: "3 seconds", 5: "5 seconds", 8: "8 seconds", 12: "12 seconds"}
KIND_NAMES = {"chosen": "A sound they choose", "rolled": "A random one", "rare": "A rare one"}
FOR = {"points": "Channel points and Bits", "chat": "Channel points, Bits and chat", "all": "Also when I play one"}


def waiting(seconds):
    """A cooldown in words."""
    if not seconds:
        return "None"
    for size, name in ((3600, "hour"), (60, "minute")):
        if seconds % size == 0:
            return f"{seconds // size} {name}{'s' * (seconds != size)}"
    return f"{seconds} seconds"


def times(most):
    return "No limit" if not most else "Once" if most == 1 else f"{most} times"


def tone():
    """Two short, soft notes, to hear where the sounds play."""
    def note(frequency, seconds):
        at = np.arange(int(seconds * RATE)) / RATE
        return 0.25 * np.sin(2 * np.pi * frequency * at) * np.minimum(1, at / 0.01) * np.exp(-at * 7)
    sound = np.concatenate([note(660, 0.18), note(880, 0.5)]).astype(np.float32)
    return np.stack([sound, sound], axis=1)


class SettingsPages:
    def __init__(self, plugin, host):
        self.plugin, self.host, self.win = plugin, host, host.win
        self.colors = plugin.api.colors()
        self._sound(host.frames[SOUND])
        self._points(host.frames[POINTS])
        self._bits(host.frames[BITS])
        self._chat(host.frames[CHAT])
        self._texts(host.frames[TEXTS])
        self._alert(host.frames[ALERT])
        self.refresh()

    def shown(self, index):
        self.refresh()

    def closed(self):
        if not self.plugin.channel.managed:     # (otherwise they were changed in that plugin's list, not here)
            self.rewards.keep()
            self.powerups.keep()
        self._keep_texts()
        self.plugin.page = None

    # ------------------------------------------------------------ parts
    @staticmethod
    def _head(page, text, first=False):
        ttk.Label(page, text=text, style="Section.TLabel").pack(anchor="w", pady=(0 if first else 18, 6))

    @staticmethod
    def _note(page, text, top=0):
        label = ttk.Label(page, text=text, style="Muted.TLabel", wraplength=WIDTH, justify="left")
        label.pack(anchor="w", pady=(top, 0))
        return label

    @staticmethod
    def _row(page, text, top=0):
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(top, 8))
        ttk.Label(row, text=text).pack(side="left")
        return row

    def _choice(self, page, setting, label, choices):
        now = self.plugin.settings[setting]
        if now not in choices:
            choices = {**choices, now: str(now)}
        box = ttk.Combobox(self._row(page, label), state="readonly", width=32, values=list(choices.values()))
        box.set(choices[now])
        box.pack(side="right")

        def chosen(event):
            self.plugin.change(**{setting: list(choices)[box.current()]})
            box.selection_clear()
            self.refresh()
        box.bind("<<ComboboxSelected>>", chosen)
        return box

    def _tick(self, page, setting, text, left=0):
        var = tk.BooleanVar(self.win, self.plugin.settings[setting])

        def changed():
            self.plugin.change(**{setting: var.get()})
            self.refresh()
        tick = ttk.Checkbutton(page, text=text, variable=var, takefocus=0, command=changed)
        tick.pack(anchor="w", padx=(left, 0), pady=(0, 4))
        tick.var = var                  # (kept, or it has no tick)
        return tick

    def entry(self, parent, width):
        colors = self.colors
        return tk.Entry(parent, width=width, bg=colors["PANEL"], fg=colors["FG"], insertbackground=colors["FG"], relief="flat",
                        font=("Segoe UI", 10), highlightthickness=1, highlightbackground=colors["TRACK_BG"],
                        highlightcolor=colors["ACCENT"], readonlybackground=colors["PANEL"])

    def _keep_texts(self):
        texts = {where: {kind: self.lists[where, kind].get() for kind in KINDS} for where in (IN_CHAT, IN_ALERT)}
        if texts != self.plugin.settings["texts"]:
            self.plugin.change(texts=texts)
        self._keep_word()

    # ------------------------------------------------------------ Sound
    def _sound(self, page):
        plugin = self.plugin
        self._head(page, "OUTPUT", first=True)
        self._note(page, "Give the sounds their own output, so you can set them apart from your music, in Wave Link or OBS "
                         "for example.")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(8, 0))
        self.output = ttk.Combobox(row, state="readonly", width=48, postcommand=self._fill_outputs)
        self.output.pack(side="left")
        self.output.bind("<<ComboboxSelected>>", self._output_chosen)
        ttk.Button(row, text="Test", command=self._test).pack(side="left", padx=8)
        self.where = self._note(page, "")
        row = self._row(page, "Volume of all sounds", top=10)
        self.percent = ttk.Label(row, style="Muted.TLabel", width=6, anchor="e")
        self.percent.pack(side="right")
        self.volume = Slider(row, plugin.api, 1, plugin.settings["volume"], self._volume, plugin.save, 200)
        self.volume.pack(side="right")
        self._volume(plugin.settings["volume"])

        self._head(page, "MEANWHILE, THE MUSIC")
        self._choice(page, "music", "While a sound plays", MUSIC)
        self._head(page, "MORE THAN ONE")
        self._choice(page, "more", "A new one while a sound plays", MORE)
        gaps = {seconds: waiting(seconds).replace("None", "No wait").replace("1 seconds", "1 second") for seconds in GAPS}
        self.gaps = [self._choice(page, "gap_you", "Wait between sounds that I play", gaps),
                     self._choice(page, "gap_viewers", "Wait between sounds from Twitch", gaps)]
        self._note(page, "How long it's quiet after a sound, before the next one that waits for its turn. Twitch: channel points, Bits, "
                         "commands, and what Stream helper plays. One that you play can go first meanwhile.").pack_configure(pady=(0, 10))
        self._choice(page, "most", "Most sounds that can wait", MOST)
        self._choice(page, "longest", "Longest sound (longer ones fade out)", LONGEST)
        bottom = ttk.Frame(page)            # (two columns: the page doesn't scroll)
        bottom.pack(fill="x")
        left, right = ttk.Frame(bottom), ttk.Frame(bottom)
        left.pack(side="left", anchor="n")
        right.pack(side="left", anchor="n", fill="x", expand=True, padx=(28, 0))
        self._head(left, "YOUR SOUNDS")
        self._tick(left, "break", "Stop the sounds when I start a “Break…”")
        row = ttk.Frame(left)
        row.pack(fill="x", pady=(12, 0))
        ttk.Button(row, text="Open my sounds", style="Accent.TButton", command=self._open).pack(side="left")
        ttk.Button(row, text="Open their folder", command=lambda: os.startfile(plugin.api.data_dir)).pack(
            side="left", padx=8)
        self._head(right, "STREAM DECK")
        row = ttk.Frame(right)
        row.pack(fill="x")
        self.deck_btn = ttk.Button(row, style="Accent.TButton", takefocus=0, command=self._install_deck)
        self.deck_text = ttk.Label(row, wraplength=190, justify="left")
        self.deck_text.pack(side="left")
        ttk.Label(right, text="Keys and dials for your sounds. They come with Sound effects.", style="Muted.TLabel",
                  wraplength=290, justify="left").pack(anchor="w", pady=(6, 0))
        self._deck_opened = False
        self._update_deck()
        self._fill_outputs()
        self._show_where()

    def _update_deck(self):
        """Runs while Settings is open: the plugin in the Stream Deck app, and the one that comes with Sound effects."""
        if not self.deck_text.winfo_exists():
            return
        here, new = streamdeck.installed(), streamdeck.included()
        can = new is not None and (here is None or here < new)
        if here is None:
            text = "The plugin for the Stream Deck isn't installed."
        elif can:
            text = f"Version {streamdeck.show(here)} is installed; {streamdeck.show(new)} is ready."
        else:
            text = f"✓ Installed: {streamdeck.show(here)}, up to date."
        if new is None:
            text += " Its file is missing: download Sound effects again."
        elif can and not streamdeck.has_app():
            can, text = False, "To use a Stream Deck, install Elgato's Stream Deck app first."
        elif can and self._deck_opened:
            text = "The Stream Deck app takes it from here." + (" Your keys stay as they are." if here else "")
        if not can:
            self._deck_opened = False
        self.deck_text.configure(text=text)
        self.deck_btn.configure(text="Install" if here is None else "Update")
        if can:
            self.deck_btn.pack(side="right", before=self.deck_text)
        else:
            self.deck_btn.pack_forget()
        self.win.after(1000, self._update_deck)

    def _install_deck(self):
        try:
            streamdeck.install()
            self._deck_opened = True
        except OSError as exc:
            messagebox.showerror("Can't open the plugin", str(exc), parent=self.win)

    def _fill_outputs(self):
        now = self.plugin.settings["output"]
        self.names = [""] + devices()
        if now not in self.names:
            self.names.append(now)
        self.output.configure(values=[SAME] + [n if n != now or n in devices() else f"{n} (not there now)"
                                               for n in self.names[1:]])
        self.output.current(self.names.index(now))

    def _output_chosen(self, event):
        self.output.selection_clear()
        self.plugin.line.stop_unpaid()
        self.plugin.change(output=self.names[self.output.current()])
        self._show_where()

    def _show_where(self):
        self.where.configure(text="Not there now: the sounds play where the music does, until it's back."
                             if self.plugin.settings["output"] and self.plugin.settings["output"] not in devices() else "")

    def _test(self):
        api, settings = self.plugin.api, self.plugin.settings
        voice = self.plugin.output.play(tone(), 1, 0, settings["output"] or api.output, api.output)
        api.after(600, lambda: voice.started and self.plugin.line.heard())
        self._show_where()

    def _volume(self, value):
        self.plugin.settings["volume"] = self.plugin.output.volume = round(float(value), 2)
        self.percent.configure(text=f"{round(float(value) * 100)}%")

    def show_volume(self):
        """It was changed somewhere else."""
        self.volume.set(self.plugin.settings["volume"])
        self._volume(self.plugin.settings["volume"])

    def _open(self):
        self.plugin.api.open_tool()
        self.plugin.api.root.lift()

    # ------------------------------------------------------------ Channel points
    def _points(self, page):
        self._note(page, "Viewers play a sound with their channel points. The Twitch plugin puts these rewards on your channel, and "
                         "they're paused while the player is closed. The line under a reward is its description: what viewers read when they click it.")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(10, 12))
        self.points_status = ttk.Label(row, wraplength=WIDTH - 150, justify="left")
        self.points_status.pack(side="left")
        self.points_button = ttk.Button(row, takefocus=0, command=self._open_twitch)

        bottom = ttk.Frame(page)            # (first, so it's always there: the rewards get what's left)
        bottom.pack(side="bottom", fill="x")
        row = ttk.Frame(bottom)
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="Add a reward", takefocus=0, command=lambda: self.rewards.add()).pack(side="left")
        problem = ttk.Label(row, foreground=RED, wraplength=WIDTH - 130, justify="left")
        problem.pack(side="left", padx=10)
        row = ttk.Frame(bottom)
        row.pack(fill="x", pady=(12, 0))
        ttk.Button(row, text="What's said in chat…", takefocus=0, command=lambda: self.host.show(TEXTS)).pack(side="left")
        self._head(bottom, "POINTS BACK")
        self._note(bottom, "Can't a sound play? Then viewers get their points back by themselves: also when you press Stop before it "
                           "was their turn.")
        ttk.Frame(bottom, height=8).pack()
        self._tick(bottom, "points_live", "Pause the rewards while I'm not streaming")
        self._tick(bottom, "points_break", "Pause them during “Starting soon…” and “Break…”")
        self._tick(bottom, "points_blocked", "Not for viewers I've blocked in the Twitch plugin")

        self.rewards = ShelfList(self, page, self.plugin.channel, problem, "No rewards yet. Add one for a random sound, or give a sound "
                                 "a reward of its own in its settings (right-click its tile).")

    def _open_twitch(self):
        if self.plugin.channel.twitch is None:
            return
        need, _text = self.plugin.channel.status()
        if need == "permission" and hasattr(self.plugin.channel.twitch, "allow"):
            self.plugin.channel.twitch.allow()
            return
        self.plugin.channel.twitch.open_settings(points=need != "connect")

    # ------------------------------------------------------------ Power-ups
    def _bits(self, page):
        self._note(page, "Viewers play a sound with Bits. These are Twitch's Custom Power-ups: they're next to your channel points on Twitch.")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(10, 12))
        self.bits_status = ttk.Label(row, wraplength=WIDTH - 150, justify="left")
        self.bits_status.pack(side="left")
        self.bits_button = ttk.Button(row, text="Log in again", takefocus=0, command=self._bits_login)

        bottom = ttk.Frame(page)
        bottom.pack(side="bottom", fill="x")
        row = ttk.Frame(bottom)
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="Add a Power-up", takefocus=0, command=lambda: self.powerups.add()).pack(side="left")
        problem = ttk.Label(row, foreground=RED, wraplength=WIDTH - 140, justify="left")
        problem.pack(side="left", padx=10)
        self._head(bottom, "MADE ON TWITCH YOURSELF")
        self.others_note = self._note(bottom, "")
        self.others = ttk.Frame(bottom)
        self.others.pack(fill="x", pady=(6, 0))
        self._others_now = None
        self._head(bottom, "BITS ARE REAL MONEY")
        self._note(bottom, "The player can't give Bits back. So a sound that's paid with Bits always gets a place in the line, also when "
                           "it's full, and “Stop” asks first.")
        ttk.Frame(bottom, height=8).pack()
        self._tick(bottom, "bits_first", "Bits go first in the line")
        self._tick(bottom, "bits_live", "Pause the Power-ups while I'm not streaming")
        self._tick(bottom, "bits_break", "Pause them during “Starting soon…” and “Break…”")
        self._tick(bottom, "bits_broken", "Pause them when the sounds have no output")
        self.powerups = ShelfList(self, page, self.plugin.channel.bits, problem, "No Power-ups yet. Add one for a random sound, or give a "
                                  "sound one of its own in its settings (right-click its tile).", 140)

    def _bits_login(self):
        if self.plugin.channel.bits.twitch is not None:
            self.plugin.channel.bits.twitch.log_in_bits()

    def _fill_others(self):
        """The user's own Power-ups: only what they play can be chosen."""
        bits, sounds = self.plugin.channel.bits, self.plugin.sounds
        choices = ["", "all"] + ["group:" + g["name"] for g in sounds.groups] + [
            "sound:" + s["id"] for s in sorted(sounds.all, key=lambda s: s["name"].casefold())]
        names = ["Plays nothing"] + [bits.plays(p) for p in choices[1:]]
        now = ([dict(one) for one in bits.others], names, dict(bits.linked))
        if now == self._others_now:
            return
        self._others_now = now
        self.others_note.configure(text="You change these on Twitch, but they can play a sound too. The player can't pause them." if bits.others else
                                   "None. If you make one on Twitch, it's here too, and can play a sound.")
        for child in self.others.winfo_children():
            child.destroy()
        for one in bits.others[:8]:
            row = ttk.Frame(self.others)
            row.pack(fill="x", pady=(0, 4))
            title = one["title"] if len(one["title"]) < 34 else one["title"][:32] + "…"
            ttk.Label(row, text=title + ("" if one["on"] else " (off)"), width=32).pack(side="left")
            ttk.Label(row, text=f"◆ {one['bits']}", foreground=PURPLE, width=9).pack(side="left")
            box = ttk.Combobox(row, state="readonly", width=30, values=names)
            plays = bits.linked.get(one["id"], "")
            box.current(choices.index(plays) if plays in choices else 0)
            box.pack(side="left")
            box.bind("<<ComboboxSelected>>", lambda e, i=one["id"]: (e.widget.selection_clear(), bits.link(i, choices[e.widget.current()])))

    # ------------------------------------------------------------ Chat commands
    def _chat(self, page):
        settings = self.plugin.settings
        self._note(page, "Viewers can also play a sound for free, by typing a command in your chat.")
        self.chat_status = ttk.Label(page, wraplength=WIDTH, justify="left")
        self.chat_status.pack(anchor="w", pady=(8, 0))
        self._head(page, "A RANDOM SOUND")
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(0, 4))
        self.random_tick = self._tick(row, "chat_random", "A random sound with the command")
        self.random_tick.pack(side="left", pady=0)
        self.word = self.entry(row, 16)
        self.word.insert(0, settings["chat_word"])
        self.word.pack(side="left", padx=10, ipady=3)
        for event in ("<Return>", "<FocusOut>"):
            self.word.bind(event, lambda e: self._keep_word())
        self.pick_tick = self._tick(page, "chat_pick", "", 22)
        self.word_problem = ttk.Label(page, foreground=RED, wraplength=WIDTH, justify="left")
        self._head(page, "A SOUND OF YOUR CHOICE")
        self.own_words = self._note(page, "")
        self._head(page, "RULES")
        self._choice(page, "chat_who", "Who can use them", WHO)
        self._choice(page, "chat_wait", "A viewer waits before the next one", WAITS)
        self._note(page, "You and your mods never have to wait. With too many sounds in the line already, a command does nothing. "
                         "Blocked viewers can't use them either, if you ticked that for the rewards.", top=4)

    def commands_changed(self):
        """Another plugin, that has all commands in its own list, changed ours."""
        settings = self.plugin.settings
        self.word.delete(0, "end")
        self.word.insert(0, settings["chat_word"])
        self.random_tick.var.set(settings["chat_random"])
        self.pick_tick.var.set(settings["chat_pick"])
        self._show_words()

    def _keep_word(self):
        word = command(self.word.get())
        wrong = self.plugin.channel.command_problem(word)
        if word and not wrong:
            if word != self.plugin.settings["chat_word"]:
                self.plugin.change(chat_word=word)
            if self.word.get() != word:
                self.word.delete(0, "end")
                self.word.insert(0, word)
        self._show_words(wrong)

    def _show_words(self, wrong=""):
        settings, word = self.plugin.settings, self.plugin.settings["chat_word"]
        self.pick_tick.configure(text=f"With a name after it, that sound: {word} " + (
            self.plugin.sounds.all[0]["name"].casefold()[:24] if self.plugin.sounds.all else "applause"))
        self.pick_tick.state(["!disabled" if settings["chat_random"] else "disabled"])
        if wrong:
            self.word_problem.configure(text=wrong)
            self.word_problem.pack(anchor="w", pady=(4, 0), after=self.pick_tick)
        else:
            self.word_problem.pack_forget()
        own = [(s["command"], s["name"]) for s in self.plugin.sounds.all if s.get("command")]
        more = f"   … and {len(own) - 12} more" if len(own) > 12 else ""
        text = "   ".join(f"{word} ({name})" for word, name in own[:12]) + more
        self.own_words.configure(text="Give a sound a command of its own in its settings: right-click its tile." + (
            f"\nNow: {text}" if own else ""))

    # ------------------------------------------------------------ Texts
    def _texts(self, page):
        self._note(page, "Type as many as you like, one on each line. Every time a sound plays, one of them is picked: never the same one twice in "
                         "a row. With an empty list, nothing is said.")
        grid = ttk.Frame(page)
        grid.pack(fill="x", pady=(12, 0))
        for column in (0, 1):
            grid.columnconfigure(column, weight=1, uniform="texts")
        for column, text in ((0, "IN TWITCH CHAT"), (1, "IN THE ALERT, UNDER THE NAME")):
            ttk.Label(grid, text=text, style="Section.TLabel").grid(row=0, column=column, sticky="w", padx=(0 if not column else 10, 0))
        self.lists = {}
        for i, kind in enumerate(KINDS):
            row = ttk.Frame(grid)
            row.grid(row=1 + 2 * i, column=0, columnspan=2, sticky="ew", pady=(8, 4))
            ttk.Label(row, text=KIND_NAMES[kind], font=("Segoe UI Semibold", 10)).pack(side="left")
            self._tick(row, "say_" + kind, "Say it in chat").pack(side="left", padx=12, pady=0)
            for column, where in enumerate((IN_CHAT, IN_ALERT)):
                box = self.lists[where, kind] = TextBox(self.plugin.api, grid, where, self.plugin.settings["texts"][where][kind], 4,
                                                        self._keep_texts)
                box.frame.grid(row=2 + 2 * i, column=column, sticky="ew", padx=(0 if not column else 10, 0))
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(12, 0))
        ttk.Button(row, text="Try one", style="Accent.TButton", takefocus=0, command=self._try_text).pack(side="left")
        ttk.Button(row, text="Back to the standard texts", takefocus=0, command=self._standard_texts).pack(side="left", padx=8)
        self.tried = ttk.Label(row, wraplength=330, justify="left")
        self.tried.pack(side="left", padx=6)
        self._head(page, "FILLED IN FOR YOU")
        self._note(page, "Type { in a text and this list opens, or click one to add it to the text you were typing.")
        self._box = None                # the one that the user was in last
        for box in self.lists.values():
            box.box.bind("<FocusIn>", lambda e: setattr(self, "_box", e.widget), add="+")
        self.words = self.plugin.api.field_list(page, WORDS, lambda: self._box or self.lists[IN_CHAT, "chosen"].box)
        self.words.frame.pack(anchor="w", pady=(6, 0))
        self._note(page, "A sound can have its own texts: right-click its tile › Settings. Those are always said in chat.", top=10)
        self._tries = 0

    def _try_text(self):
        self._keep_texts()
        plugin, kind = self.plugin, KINDS[(self._tries + 1) % 3]        # (a random one first)
        self._tries += 1
        sound = plugin.sounds.pick() or {"id": "", "name": "Applause", "group": "Crowd", "often": "often"}
        texts = plugin.settings["texts"]
        chat, alert = (plugin.texts.fill(plugin.texts.pick((where, kind), texts[where][kind]), sound, "PixelFox") or "nothing"
                       for where in (IN_CHAT, IN_ALERT))
        self.tried.configure(text=f"{KIND_NAMES[kind]}. Chat: {chat if plugin.settings['say_' + kind] else 'nothing (not ticked)'}\nAlert: {alert}")

    def _standard_texts(self):
        texts = standard()
        if texts != self.plugin.settings["texts"] and not messagebox.askyesno(
                "Texts", "Replace all texts on this page with the standard ones? The own texts of a sound stay.", parent=self.win):
            return
        for (where, kind), box in self.lists.items():
            box.set(texts[where][kind])
        self._keep_texts()

    # ------------------------------------------------------------ Alert in OBS
    def _alert(self, page):
        self._note(page, "When a viewer plays a sound, your stream shows its name and who it was, until the sound ends.")
        self._head(page, "IN OBS")
        self.alert_steps = ttk.Label(page, wraplength=WIDTH, justify="left")
        self.alert_steps.pack(anchor="w")
        row = self.alert_row = ttk.Frame(page)
        row.pack(fill="x", pady=(10, 0))
        ttk.Button(row, text="Show one now", takefocus=0, command=self.plugin.alert.example).pack(side="right")
        ttk.Button(row, text="With Bits", takefocus=0, command=lambda: self.plugin.alert.example(bits=25)).pack(side="right", padx=(0, 8))
        ttk.Button(row, text="Preview", takefocus=0, command=self._preview).pack(side="right", padx=(0, 8))
        self.copy_button = ttk.Button(row, text="Copy", style="Accent.TButton", takefocus=0, command=self._copy)
        self.copy_button.pack(side="right", padx=8)
        self.alert_link = self.entry(row, 20)
        self.alert_link.pack(side="left", fill="x", expand=True, ipady=4)
        self._boxes_part(page)

        self._head(page, "HOW IT LOOKS")
        self.looks = {}
        for kind in KINDS:
            box = self.looks[kind] = ttk.Combobox(self._row(page, KIND_NAMES[kind]), state="readonly", width=32)
            box.pack(side="right")
            box.bind("<<ComboboxSelected>>", lambda e, k=kind: self._look_chosen(k))
        self.bits_look = ttk.Combobox(self._row(page, "Paid with Bits"), state="readonly", width=32)
        self.bits_look.pack(side="right")
        self.bits_look.bind("<<ComboboxSelected>>", lambda e: self._bits_look_chosen())
        self.any_ticks = ttk.Frame(page)
        self.any_ticks.pack(fill="x")
        self._any = {}
        self._known = None
        for setting, label, choices in (("alert_size", "Size", SIZES), ("alert_from", "Comes in from", FROM),
                                        ("alert_least", "Stays at least", LEAST), ("alert_for", "Show it for", FOR)):
            self._choice(page, setting, label, choices)
        self._tick(page, "alert_roll", "Let names roll by first for a random one (not with a small alert)")
        self._tick(page, "alert_gold", "Make rare ones gold")
        self._tick(page, "alert_who", "Show the name of the viewer")
        self._tick(page, "alert_bits", "Show how many Bits it was, if it was paid with Bits")
        self._note(page, "A sound can have its own variation, picture, colour and texts: right-click its tile › Settings. The alert has the style and "
                         "colours of your song overlay. Its CSS is on OBS overlay › Styling › The alerts: you can make your own "
                         "variations there.", top=8)

    # ------------------------------------------------------------ boxes
    def _boxes_part(self, page):
        """More than one source in OBS, each with its own alerts: such as one for videos in the middle."""
        self._head(page, "BOXES: ONE BROWSER SOURCE IN OBS EACH")
        c = self.colors
        table = self.box_table = ttk.Treeview(page, columns=("number", "name", "link", "look"), show="headings", height=4,
                                              selectmode="browse")
        for column, text, wide in (("number", "#", 34), ("name", "Name", 110), ("link", "Link for OBS", 270), ("look", "Look", 150)):
            table.heading(column, text=text, anchor="w")
            table.column(column, width=wide, stretch=column == "link", anchor="w")
        table.pack(fill="x")
        table.bind("<<TreeviewSelect>>", lambda e: self._box_picked())
        row = ttk.Frame(page)
        row.pack(fill="x", pady=(8, 0))
        self.box_buttons = {}
        for key, text, command in (("copy", "Copy link", self._copy_box), ("add", "Add a box", self._add_box),
                                   ("rename", "Rename…", self._rename_box), ("remove", "Remove", self._remove_box)):
            button = self.box_buttons[key] = ttk.Button(row, text=text, takefocus=0, command=command)
            button.pack(side="left", padx=(0, 8))
        self.box_open = tk.Label(row, bg=c["BG"], fg=c["MUTED"], font=("Segoe UI", 9))
        self.box_open.pack(side="right")
        row = self._row(page, "Look of the chosen box", top=8)
        self.box_look = ttk.Combobox(row, state="readonly", width=32)
        self.box_look.pack(side="right")
        self.box_look.bind("<<ComboboxSelected>>", lambda e: (self.box_look.selection_clear(), self._box_look_chosen()))
        self.box_rules = {}
        for setting, text in (("box_video", "Sounds with a video go to"), ("box_other", "Other sounds go to")):
            box = self.box_rules[setting] = ttk.Combobox(self._row(page, text), state="readonly", width=32)
            box.pack(side="right")
            box.bind("<<ComboboxSelected>>", lambda e, s=setting: (e.widget.selection_clear(), self._box_rule_chosen(s)))
        self.box_note = self._note(page, "A sound can choose its own box in its window (tab Alert and texts). A sound picked at random "
                                         "(a random reward or command) always shows in box 1, the main one. The link may use the name "
                                         "too: ?box=videos. Each box shows its own alerts; the sounds still wait for their turn. An alert with a "
                                         "video goes as soon as its video ends (“Stays at least” is for the others).")
        self._head(page, "SOUNDS WITH A VIDEO")
        self._choice(page, "video_in", "Its alert comes in", {key: words[0] for key, words in video.MOVES.items()})
        self._choice(page, "video_out", "And goes, when the video ends", {key: words[1] for key, words in video.MOVES.items()})
        self._choice(page, "video_speed", "How fast", {key: words[0] for key, words in video.SPEEDS.items()})
        self._choice(page, "video_fit", "The video", video.FITS)
        self._note(page, "A sound can have its own: its window, tab Alert and texts.")
        self._fill_boxes()

    def _box_list(self):
        return [dict(box) for box in self.plugin.alert.boxes]

    def _keep_boxes(self, boxes):
        self.plugin.change(boxes=boxes)
        self.plugin.alert.changed()
        self._fill_boxes()

    def _picked_box(self):
        picked = self.box_table.selection()
        number = int(picked[0]) if picked else 1
        return next((box for box in self._box_list() if box["number"] == number), self._box_list()[0])

    def _look_names(self):
        known = self.plugin.alert.variations
        return {**video.LOOKS, **known}

    def _fill_boxes(self):
        alert, table = self.plugin.alert, self.box_table
        obs, looks = alert.obs, self._look_names()
        picked = table.selection()
        table.delete(*table.get_children())
        boxes = self._box_list()
        for box in boxes:
            link = obs.box_link(str(box["number"])) if alert.has_boxes else "(needs a newer player)" if obs is not None else ""
            table.insert("", "end", iid=str(box["number"]), values=(box["number"], box["name"], link, looks.get(box["look"], box["look"])))
        table.selection_set(picked if picked and table.exists(picked[0]) else ("1",))
        names = [f"{box['number']} · {box['name']}" for box in boxes]
        for setting, combo in self.box_rules.items():
            combo.configure(values=names)
            now = self.plugin.settings[setting]
            combo.current(next((i for i, box in enumerate(boxes) if box["number"] == now), 0))
        on = [str(box["number"]) for box in boxes if alert.box_open(box)]
        self.box_open.configure(text=("● " + " and ".join([", ".join(on[:-1]), on[-1]] if len(on) > 1 else on) + " open in OBS") if on
                                else "None open in OBS now" if obs is not None else "",
                                fg=self.colors["ACCENT" if on else "MUTED"])
        self._box_picked()

    def _box_picked(self):
        box, names = self._picked_box(), self._look_names()
        self.box_look.configure(values=list(names.values()))
        self.box_look.current(list(names).index(box["look"]) if box["look"] in names else 0)
        usable = self.plugin.alert.has_boxes
        self.box_buttons["copy"].state(["!disabled" if usable else "disabled"])
        self.box_buttons["add"].state(["!disabled" if usable and len(self._box_list()) < 9 else "disabled"])
        for key in ("rename", "remove"):
            self.box_buttons[key].state(["!disabled" if usable and (key == "rename" or box["number"] != 1) else "disabled"])

    def _copy_box(self):
        box, obs = self._picked_box(), self.plugin.alert.obs
        if obs is not None and self.plugin.alert.has_boxes:
            self.win.clipboard_clear()
            self.win.clipboard_append(obs.box_link(str(box["number"])))
            self.box_buttons["copy"].configure(text="Copied")
            self.win.after(1500, lambda: self.box_buttons["copy"].winfo_exists() and self.box_buttons["copy"].configure(text="Copy link"))

    def _ask_name(self, title, now=""):
        name = simpledialog.askstring(title, "Its name (the link can use it too):", initialvalue=now, parent=self.win)
        name = " ".join((name or "").split())[:24]
        if name and any(box["name"].casefold() == name.casefold() and box["name"] != now for box in self._box_list()):
            messagebox.showinfo(title, f"There's a box called “{name}” already.", parent=self.win)
            return ""
        return name

    def _add_box(self):
        boxes = self._box_list()
        number = next(n for n in range(2, 100) if all(box["number"] != n for box in boxes))
        name = self._ask_name("Add a box", "Videos" if number == 2 else f"Box {number}")
        if name:
            self._keep_boxes(boxes + [{"number": number, "name": name, "look": "only" if number == 2 else ""}])
            self.box_table.selection_set((str(number),))

    def _rename_box(self):
        box = self._picked_box()
        name = self._ask_name("Rename the box", box["name"])
        if name:
            self._keep_boxes([{**one, "name": name} if one["number"] == box["number"] else one for one in self._box_list()])

    def _remove_box(self):
        box = self._picked_box()
        if box["number"] == 1 or not messagebox.askyesno("Remove the box", f"Remove box {box['number']} · {box['name']}? Its sounds go to "
                                                         "the box of the rules.", parent=self.win):
            return
        settings = self.plugin.settings
        for setting in ("box_video", "box_other"):
            if settings[setting] == box["number"]:
                settings[setting] = 1
        for sound in self.plugin.sounds.all:
            if str(sound.get("box") or "") == str(box["number"]):
                sound["box"] = ""
        self._keep_boxes([one for one in self._box_list() if one["number"] != box["number"]])

    def _box_look_chosen(self):
        box, names = self._picked_box(), list(self._look_names())
        look = names[self.box_look.current()]
        self._keep_boxes([{**one, "look": look} if one["number"] == box["number"] else one for one in self._box_list()])

    def _box_rule_chosen(self, setting):
        boxes = self._box_list()
        self.plugin.change(**{setting: boxes[self.box_rules[setting].current()]["number"]})

    def _fill_looks(self):
        """The variations can be different ones: the user makes them in the OBS overlay plugin."""
        settings, known = self.plugin.settings, self.plugin.alert.variations
        self.look_ids = [ANY, *known]
        for kind, box in self.looks.items():
            now = settings["look_" + kind]
            box.configure(values=["A different one each time", *known.values()])
            box.current(self.look_ids.index(now if now in self.look_ids else "card"))
        self.bits_look.configure(values=["The same as the others", "A different one each time", *known.values()])
        now = settings["look_bits"]
        self.bits_look.current(0 if now not in self.look_ids else self.look_ids.index(now) + 1)
        if known != self._known:
            self._known = dict(known)
            for child in self.any_ticks.winfo_children():
                child.destroy()
            ttk.Label(self.any_ticks, text="Each time one of:", style="Muted.TLabel").grid(row=0, column=0, sticky="w", pady=(0, 4))
            for i, (vid, name) in enumerate(known.items()):
                var = self._any[vid] = tk.BooleanVar(self.win, vid in settings["look_any"])
                ttk.Checkbutton(self.any_ticks, text=name if len(name) < 18 else name[:16] + "…", variable=var, takefocus=0,
                                command=self._any_changed).grid(row=i // 4, column=i % 4 + 1, sticky="w", padx=(10, 0), pady=(0, 4))
        used = ANY in [settings["look_bits"], *(settings["look_" + kind] for kind in KINDS)] or any(s.get("variation") == ANY for s in self.plugin.sounds.all)
        for child in self.any_ticks.winfo_children():
            if isinstance(child, ttk.Checkbutton):
                child.state(["!disabled" if used else "disabled"])

    def _look_chosen(self, kind):
        box = self.looks[kind]
        self.plugin.change(**{"look_" + kind: self.look_ids[box.current()]})
        box.selection_clear()
        self._fill_looks()

    def _bits_look_chosen(self):
        at = self.bits_look.current()
        self.plugin.change(look_bits=self.look_ids[at - 1] if at else "")
        self.bits_look.selection_clear()
        self._fill_looks()

    def _any_changed(self):
        gone = [vid for vid in self.plugin.settings["look_any"] if vid not in self._known]      # (the OBS overlay plugin can be off)
        self.plugin.change(look_any=[vid for vid in self._known if self._any[vid].get()] + gone)

    def _copy(self):
        obs = self.plugin.alert.obs
        if obs is not None:
            self.win.clipboard_clear()
            self.win.clipboard_append(obs.link)
            self.copy_button.configure(text="Copied")
            self.win.after(1500, lambda: self.copy_button.winfo_exists() and self.copy_button.configure(text="Copy"))

    def _preview(self):
        if self.plugin.alert.obs is not None:
            webbrowser.open(self.plugin.alert.preview())

    def _show_link(self):
        obs = self.plugin.alert.obs
        link = obs.link if obs is not None else ""
        if obs is None:
            text = "This needs the OBS overlay plugin: turn it on in Settings › Plugins."
        else:
            text = "Under Sources, click + and choose Browser. Paste this link as the URL, and set Width to %d and Height to %d. For " \
                   "a bigger one, use double those numbers. Put it in every scene where you want to see the alerts. “Show one now” helps to find a good place." % obs.size
        self.alert_steps.configure(text=text)
        if self.alert_link.get() != link:
            self.alert_link.configure(state="normal")
            self.alert_link.delete(0, "end")
            self.alert_link.insert(0, link)
            self.alert_link.configure(state="readonly")
        for child in self.alert_row.winfo_children():
            if isinstance(child, ttk.Button):
                child.state(["!disabled" if obs is not None else "disabled"])

    # ------------------------------------------------------------ keeping up
    def refresh(self):
        channel = self.plugin.channel
        need, text = channel.status()
        self.points_status.configure(text=text, foreground=self.colors["ACCENT" if text.startswith("●") else "FG"])
        if need in ("connect", "permission", "own"):
            self.points_button.configure(text="Allow…" if need == "permission" else "Open Twitch")
            self.points_button.pack(side="left", padx=12)
        else:
            self.points_button.pack_forget()
        on = channel.twitch is not None and channel.twitch.connected()
        self.chat_status.configure(
            text="●  On: the Twitch plugin reads your chat" if on and channel.commands() else
            "Off. Turn one on below." if on else "This needs the Twitch plugin: turn it on in Settings › Plugins."
            if channel.twitch is None else "The Twitch plugin isn't connected to your chat now.",
            foreground=self.colors["ACCENT" if on and channel.commands() else "FG"])
        for box in self.gaps:
            box.state(["!disabled" if self.plugin.settings["more"] == "turn" else "disabled"])
        self.rewards.refresh()
        need, text = channel.bits.status()
        self.bits_status.configure(text=text, foreground=self.colors["ACCENT" if text.startswith("●") else "FG"])
        if need in ("connect", "own", "permission"):
            self.bits_button.configure(text="Connect to Twitch" if need == "connect" else "Allow…" if need == "permission" else "Log in again")
            self.bits_button.pack(side="left", padx=12)
        else:
            self.bits_button.pack_forget()
        self.powerups.refresh()
        self._fill_others()
        self._show_words()
        self._show_link()
        self._fill_looks()
        self._fill_boxes()


class ShelfList:
    """The list of rewards or Power-ups on its page. It gets the height that's left."""

    def __init__(self, page, parent, shelf, problem, empty, height=10):
        self.page, self.shelf, self.problem = page, shelf, problem
        self.rows = {}                  # id -> its RewardRow
        self.heads = ttk.Frame(parent)
        self.heads.pack(fill="x")
        middle = ttk.Frame(parent)
        middle.pack(fill="both", expand=True)
        self.bar = ttk.Scrollbar(middle, orient="vertical")
        self.canvas = tk.Canvas(middle, bg=page.colors["BG"], highlightthickness=0, borderwidth=0, width=10, height=height,
                                yscrollincrement=1, yscrollcommand=self.bar.set)
        self.bar.configure(command=self.canvas.yview)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inside = ttk.Frame(self.canvas)
        self._inside = self.canvas.create_window(0, 0, anchor="nw", window=self.inside)
        for widget in (self.inside, self.canvas):
            widget.bind("<Configure>", lambda e: self._fit())
        self.canvas.bind("<MouseWheel>", self.wheel)
        self.empty = ttk.Label(self.inside, style="Muted.TLabel", wraplength=WIDTH, justify="left", text=empty)

    def _fit(self):
        if not self.bar.winfo_exists():         # (the window is closing: its parts go one by one)
            return
        high, room = self.inside.winfo_reqheight(), self.canvas.winfo_height()
        self.canvas.itemconfigure(self._inside, width=self.canvas.winfo_width())
        self.canvas.configure(scrollregion=(0, 0, 1, max(high, room)))
        if (high > room > 1) != bool(self.bar.winfo_manager()):
            if self.bar.winfo_manager():
                self.bar.pack_forget()
            else:
                self.bar.pack(side="right", fill="y", before=self.canvas)

    def wheel(self, event):
        if self.inside.winfo_reqheight() > self.canvas.winfo_height():
            self.canvas.yview_scroll(int(-event.delta / 120 * 40), "units")
        return "break"

    def add(self):
        self.shelf.add()
        self.page.win.after(50, lambda: self.canvas.winfo_exists() and self.canvas.yview_moveto(1))

    def keep(self):
        for row in self.rows.values():
            row.keep()

    def refresh(self):
        shelf = self.shelf
        them = {one["id"]: one for one in shelf.list}
        if list(them) != list(self.rows):
            for rid in [rid for rid in self.rows if rid not in them]:
                self.rows.pop(rid).frame.destroy()
            for rid, one in them.items():
                if rid not in self.rows:
                    self.rows[rid] = RewardRow(self, one)
            if them:
                self.empty.pack_forget()
            if them and not self.heads.winfo_children():
                RewardRow.heads(self.heads, shelf)
        if not them:
            self.empty.pack(anchor="w", pady=8)
            for child in self.heads.winfo_children():
                child.destroy()
        for row in self.rows.values():
            row.refresh()
        self.problem.configure(text=next(filter(None, (
            shelf.problem(one) and f"“{one['title']}”: {shelf.problem(one)}" for one in shelf.list)), ""))


class RewardRow:
    """One reward on the Channel points page, or one Power-up."""
    COLUMNS = (("REWARD", 170), ("POINTS", 62), ("PLAYS", 158), ("COOLDOWN", 102), ("PER STREAM", 88))

    @classmethod
    def heads(cls, parent, shelf):
        ttk.Frame(parent, width=26, height=1).pack(side="left")
        for text, width in cls.COLUMNS:
            box = ttk.Frame(parent, width=width, height=20)
            box.pack_propagate(False)
            box.pack(side="left", padx=(0, 6))
            ttk.Label(box, text=shelf.HEADS.get(text, text), style="Section.TLabel").pack(side="left")

    def __init__(self, shown, reward):
        page = shown.page
        self.page, self.plugin, self.reward, self.shelf = page, page.plugin, reward, shown.shelf
        self._plays = []                # what's in the list: "all", "group:…" or "sound:…"
        self.frame = ttk.Frame(shown.inside)
        self.frame.pack(fill="x", pady=(0, 6))
        row = ttk.Frame(self.frame)
        row.pack(fill="x")
        self.on = tk.BooleanVar(page.win, reward["on"])
        edge = ttk.Frame(row, width=26, height=28)
        edge.pack_propagate(False)
        edge.pack(side="left")
        ttk.Checkbutton(edge, variable=self.on, takefocus=0, command=self._turn).pack(side="left")
        widths = [width for _text, width in self.COLUMNS]

        def box(width):
            frame = ttk.Frame(row, width=width, height=28)
            frame.pack_propagate(False)
            frame.pack(side="left", padx=(0, 6))
            return frame
        self.title = page.entry(box(widths[0]), 10)
        self.cost = page.entry(box(widths[1]), 5)
        self.plays = ttk.Combobox(box(widths[2]), state="readonly", postcommand=self._fill_plays)
        self.cooldown = ttk.Combobox(box(widths[3]), state="readonly")
        self.most = ttk.Combobox(box(widths[4]), state="readonly")
        for widget in (self.title, self.cost, self.plays, self.cooldown, self.most):
            widget.pack(fill="both", expand=True)
            widget.bind("<MouseWheel>", shown.wheel)
        self.about = None
        if "prompt" in reward:                  # (Power-ups have none)
            line = ttk.Frame(self.frame)
            line.pack(fill="x", padx=(26, 30), pady=(4, 6))
            self.rise = ttk.Button(line, takefocus=0, command=self._rises)
            self.rise.pack(side="right", padx=(6, 0))
            self.about = page.entry(line, 10)
            self.about.pack(side="left", fill="x", expand=True, ipady=3)
            self.about.bind("<MouseWheel>", shown.wheel)
        for entry in filter(None, (self.title, self.cost, self.about)):
            for event in ("<Return>", "<FocusOut>"):
                entry.bind(event, lambda e: self.keep())
        for combo, chosen in ((self.plays, self._plays_chosen), (self.cooldown, self._cooldown_chosen),
                              (self.most, self._most_chosen)):
            combo.bind("<<ComboboxSelected>>", lambda e, f=chosen: (e.widget.selection_clear(), f()))
        away = tk.Label(row, text="✕", bg=page.colors["BG"], fg=page.colors["MUTED"], cursor="hand2", font=("Segoe UI", 10))
        away.pack(side="left", padx=4)
        away.bind("<Button-1>", lambda e: self.shelf.remove(self.reward))

    def refresh(self):
        reward = self.reward = self.shelf.get(self.reward["id"])
        self.on.set(reward["on"])
        focus = self.page.win.focus_get()
        texts = [(self.title, reward["title"]), (self.cost, str(self._normal()))]
        if self.about is not None:
            rising = self.shelf.rising
            self.rise.configure(text="Same price each time" if not rising.of(reward) else short(rising.of(reward)) + (
                f" (now {reward['cost']})" if rising.is_up(reward) else ""))
            texts.append((self.about, self.shelf.about(reward)))
        for entry, value in texts:
            if entry is not focus and entry.get() != value:
                entry.delete(0, "end")
                entry.insert(0, value)
        self._fill_plays()
        self.seconds = sorted({*COOLDOWNS, reward["cooldown"]})         # (on Twitch it can be any number)
        self.cooldown.configure(values=[waiting(s) for s in self.seconds])
        self.cooldown.current(self.seconds.index(reward["cooldown"]))
        self.times = sorted({*PER_STREAM, reward["most"]})
        self.most.configure(values=[times(n) for n in self.times])
        self.most.current(self.times.index(reward["most"]))

    def _normal(self):
        """Its price when nobody used it yet."""
        return self.shelf.rising.normal(self.reward) if self.about is not None else self.reward["cost"]

    def _rises(self):
        self.keep()
        rising, reward = self.shelf.rising, self.reward

        def done(rise):
            now = self.shelf.get(reward["id"])
            if now is not None:
                self.shelf.change(now, cost=rising.choose(now, rising.normal(now), rise))
                self.plugin.rewards_changed()
        self.rise_window = RiseWindow(self.plugin, self.page.win, self._normal(), rising.of(reward), done,
                                      reward["cost"] if rising.is_up(reward) else None)

    def _fill_plays(self):
        sounds, channel, now = self.plugin.sounds, self.shelf, self.reward["plays"]
        self._plays = ["all"] + ["group:" + g["name"] for g in sounds.groups] + \
            ["sound:" + s["id"] for s in sorted(sounds.all, key=lambda s: s["name"].casefold())]
        if now not in self._plays:
            self._plays.append(now)
        self.plays.configure(values=[channel.plays(p) for p in self._plays])
        self.plays.current(self._plays.index(now))

    def _turn(self):
        on = self.on.get()
        self.keep()
        self.shelf.change(self.reward, on=on)

    def keep(self):
        """The name and the price, if Twitch accepts them."""
        reward, channel = self.reward, self.shelf
        title = " ".join(self.title.get().split())[:LONGEST_NAME] or reward["title"]
        if title != reward["title"]:
            title = channel.free_title(title, reward["id"])
        cost = channel.price(self.cost.get()) or self._normal()
        for entry, value in ((self.title, title), (self.cost, str(cost))):
            if entry.get() != value:
                entry.delete(0, "end")
                entry.insert(0, value)
        more = {}
        if self.about is not None:
            more["prompt"] = channel.typed_about(reward, self.about.get())
        if self.about is not None:
            rise = channel.rising.of(reward)
            if cost != self._normal():
                if rise and rise["top"] and rise["top"] <= cost:
                    rise = {**rise, "top": 0}           # (it would never go up)
                cost = channel.rising.choose(reward, cost, rise)
            else:
                cost = reward["cost"]
        channel.change(reward, title=title, cost=cost, **more)
        if more and self.about.get() != channel.about(self.reward):
            self.about.delete(0, "end")
            self.about.insert(0, channel.about(self.reward))

    def _plays_chosen(self):
        plays = self._plays[self.plays.current()]
        self.keep()
        self.shelf.change(self.reward, plays=plays)

    def _cooldown_chosen(self):
        self.shelf.change(self.reward, cooldown=self.seconds[self.cooldown.current()])

    def _most_chosen(self):
        self.shelf.change(self.reward, most=self.times[self.most.current()])

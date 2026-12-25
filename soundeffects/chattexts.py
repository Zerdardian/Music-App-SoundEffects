"""What's said in chat for one way (a command, channel points or Bits), in a small window of its own: from the pages in Settings,
when the Stream helper plugin doesn't show them in its own windows."""

import tkinter as tk
from tkinter import messagebox, ttk

from .modal import wait_over
from .textbox import TextBox
from .texts import CHAT, KIND_NAMES, KINDS, WAYS, WORDS, chat_standard

SIZE = (560, 640)


class ChatTexts:
    def __init__(self, plugin, parent, way):
        self.plugin, self.way = plugin, way
        settings = plugin.settings
        win = self.win = plugin.api.open_window(f"Said in chat · {WAYS[way]}", f"{SIZE[0]}x{SIZE[1]}")
        win.withdraw()
        win.resizable(False, False)
        win.transient(parent)
        page = ttk.Frame(win, padding=(22, 18, 22, 16))
        page.pack(fill="both", expand=True)
        ttk.Label(page, style="Muted.TLabel", wraplength=SIZE[0] - 50, justify="left", text=(
            "When a viewer plays a sound with " + {"command": "a command in chat", "points": "channel points", "bits": "Bits"}[way] +
            ". Type as many as you like, one on each line: one of them is picked each time, never the same one twice in a row.")).pack(anchor="w")
        self.ticks, self.lists, self._box = {}, {}, None
        for kind in KINDS:
            row = ttk.Frame(page)
            row.pack(fill="x", pady=(12, 4))
            ttk.Label(row, text=KIND_NAMES[kind], font=("Segoe UI Semibold", 10)).pack(side="left")
            var = self.ticks[kind] = tk.BooleanVar(win, settings["said"][way][kind])
            ttk.Checkbutton(row, text="Say it in chat", variable=var, takefocus=0).pack(side="left", padx=12)
            box = self.lists[kind] = TextBox(plugin.api, page, CHAT, settings["chat_texts"][way][kind], 3)
            box.frame.pack(fill="x")
            box.box.bind("<FocusIn>", lambda e: setattr(self, "_box", e.widget), add="+")
        words = [(name, about) for name, about in WORDS if name != "bits" or way == "bits"]
        plugin.api.field_list(page, words, lambda: self._box or self.lists["chosen"].box).frame.pack(anchor="w", pady=(10, 0))
        ttk.Label(page, style="Muted.TLabel", wraplength=SIZE[0] - 50, justify="left",
                  text="A sound can have its own texts: right-click its tile › Settings. Those are always said.").pack(anchor="w", pady=(8, 0))
        buttons = ttk.Frame(page)
        buttons.pack(side="bottom", fill="x")
        ttk.Button(buttons, text="Back to the standard texts", takefocus=0, command=self._standard).pack(side="left")
        ttk.Button(buttons, text="OK", style="Accent.TButton", command=self.save).pack(side="right")
        ttk.Button(buttons, text="Cancel", command=win.destroy).pack(side="right", padx=8)
        win.bind("<Escape>", lambda e: win.destroy())
        win.update_idletasks()
        win.geometry(f"+{max(0, parent.winfo_rootx() + (parent.winfo_width() - SIZE[0]) // 2)}+{max(0, parent.winfo_rooty() + 40)}")
        win.deiconify()
        wait_over(win, parent)
        win.focus_set()

    def _standard(self):
        if messagebox.askyesno("Texts", "Put the standard texts back in this window? The own texts of a sound stay.", parent=self.win):
            for kind, texts in chat_standard(self.way).items():
                self.lists[kind].set(texts)

    def save(self):
        settings, way = self.plugin.settings, self.way
        texts = {w: {k: list(them) for k, them in kinds.items()} for w, kinds in settings["chat_texts"].items()}
        said = {w: dict(kinds) for w, kinds in settings["said"].items()}
        texts[way] = {kind: box.get() for kind, box in self.lists.items()}
        said[way] = {kind: bool(var.get()) for kind, var in self.ticks.items()}
        if texts != settings["chat_texts"] or said != settings["said"]:
            self.plugin.change(chat_texts=texts, said=said)
        self.win.destroy()

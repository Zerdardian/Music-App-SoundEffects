"""A box for a list of texts, one on each line, with the {words} in colour."""

import re
import tkinter as tk

from .texts import WORDS, lines

FIELD = re.compile(r"\{(?:%s)\}" % "|".join(name for name, _ in WORDS))


class TextBox:
    def __init__(self, api, parent, where, texts, height, changed=lambda: None):
        colors = api.colors()
        self.where, self.changed = where, changed
        self.frame = tk.Frame(parent, bg=colors["PANEL"], highlightthickness=1, highlightbackground=colors["TRACK_BG"],
                              highlightcolor=colors["ACCENT"])
        self.box = tk.Text(self.frame, height=height, width=10, wrap="word", undo=True, bg=colors["PANEL"], fg=colors["FG"],
                           insertbackground=colors["FG"], selectbackground=colors["TRACK_BG"], selectforeground=colors["FG"], relief="flat",
                           font=("Segoe UI", 10), padx=8, pady=5, spacing1=1, spacing3=2, borderwidth=0, highlightthickness=0)
        self.box.pack(fill="both", expand=True)
        self.box.tag_configure("word", foreground=colors["ACCENT"])
        self.box.tag_configure("line", lmargin2=14)         # (a long text goes on a bit further in)
        self.box.bind("<<Modified>>", self._typed)
        self.box.bind("<FocusOut>", lambda e: self.changed())
        self.box.bind("<Tab>", self._next)
        self.box.bind("<Return>", self._new_line)
        self.box.bind("<MouseWheel>", self._wheel)
        api.field_menu(self.box, WORDS)
        self.set(texts)

    def _typed(self, event=None):
        if self.box.edit_modified():
            self.box.edit_modified(False)
            self._color()

    def _color(self):
        self.box.tag_add("line", "1.0", "end")
        self.box.tag_remove("word", "1.0", "end")
        for match in FIELD.finditer(self.box.get("1.0", "end")):
            self.box.tag_add("word", f"1.0+{match.start()}c", f"1.0+{match.end()}c")

    def _next(self, event):
        self.box.tk_focusNext().focus_set()
        return "break"

    def _new_line(self, event):
        """(Not the Save button of the window.)"""
        self.box.insert("insert", "\n")
        self.box.see("insert")
        return "break"

    def _wheel(self, event):
        self.box.yview_scroll(-1 if event.delta > 0 else 1, "units")
        return "break"

    def get(self):
        return lines(self.box.get("1.0", "end-1c"), self.where)

    def set(self, texts):
        self.box.delete("1.0", "end")
        self.box.insert("1.0", "\n".join(texts))
        self.box.edit_reset()
        self.box.edit_modified(False)
        self._color()

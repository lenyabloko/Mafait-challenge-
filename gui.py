"""The window: an output pane, rows of menu buttons and an input field, laid out like Thinknowlogy's.

Every button that ends with a full stop types that sentence for you, so the window does nothing
the console can't do. Buttons in <angle brackets> open a sub-menu. Python 3 with Tkinter, no packages:
    python3 gui.py [en|nl]
"""
import sys
import tkinter as tk
from tkinter import font as tkfont

from console import Console

FONTS = [("Arial", 10), ("Arial", 12), ("Arial", 14), ("Courier New", 11), ("Times New Roman", 12)]


class Window:
    def __init__(self, lang="en"):
        self.con = Console(lang)
        self.root = tk.Tk()
        self.font = tkfont.Font(family=FONTS[0][0], size=FONTS[0][1])
        self.submenu = None
        self.build()
        self.show(self.con.restart())
        self.refresh()

    # ---- layout
    def build(self):
        r = self.root
        r.geometry("760x720")
        r.minsize(560, 420)
        top = tk.Frame(r)
        top.pack(fill="both", expand=True, padx=4, pady=(4, 2))
        self.out = tk.Text(top, wrap="word", font=self.font, state="disabled", relief="sunken", bd=1)
        bar = tk.Scrollbar(top, command=self.out.yview)
        self.out.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.out.pack(side="left", fill="both", expand=True)

        self.input = tk.Entry(r, font=self.font)
        self.input.pack(fill="x", padx=4, pady=2)
        self.input.bind("<Return>", lambda e: self.type_in())
        self.input.focus_set()

        self.upper = tk.Frame(r)
        self.sub = tk.Frame(r)
        self.main = tk.Frame(r)
        for f in (self.upper, self.sub, self.main):
            f.pack(pady=2)
        self.guide = tk.Label(r, font=(FONTS[0][0], 9, "bold"))
        self.guide.pack(pady=(2, 6))

    def button(self, parent, text, command, enabled=True):
        b = tk.Button(parent, text=text, command=command, state="normal" if enabled else "disabled",
                      padx=6, pady=1)
        b.pack(side="left", padx=2)
        return b

    def refresh(self):
        """Rebuild the menu rows for the current language, user and sub-menu."""
        ui, c = self.con.ui, self.con.ui["commands"]
        self.root.title(ui["title"])
        self.guide.configure(text=ui["buttons"]["guide"])
        for f in (self.upper, self.sub, self.main):
            for w in f.winfo_children():
                w.destroy()

        say = lambda s: (lambda: self.say(s))
        for key in ("clear", "restart", "undo", "redo"):
            self.button(self.upper, c[key], say(c[key]))
        user = self.con.user
        nxt = {"guest": "expert", "expert": "developer", "developer": "guest"}[user]
        login = c["login"].format(ui[nxt])
        self.button(self.upper, login, say(login))
        if user == "developer":
            self.button(self.upper, c["test"], say(c["test"]))
        b = ui["buttons"]
        self.button(self.upper, b["more"], lambda: self.open("more"), self.submenu != "more")

        if self.submenu == "reasoning":
            for name in self.con.example_files():
                s = c["read"].format(name)
                self.button(self.sub, s, say(s))
        elif self.submenu == "more":
            for s in ui["more_examples"]:
                self.button(self.sub, s, say(s))
        elif self.submenu == "language":
            for code, other in self.con.langs.items():
                s = c["language"].format(other["language"])
                self.button(self.sub, other["language"], say(s), code != self.con.lang)
        elif self.submenu == "font":
            for fam, size in FONTS:
                current = (self.font.cget("family"), self.font.cget("size")) == (fam, size)
                self.button(self.sub, f"{fam} {size}", lambda f=fam, s=size: self.set_font(f, s), not current)

        if self.submenu:
            self.button(self.main, b["back"], lambda: self.open(None))
        else:
            self.button(self.main, b["reasoning"], lambda: self.open("reasoning"))
        self.button(self.main, b["language"], lambda: self.open("language"), self.submenu != "language")
        self.button(self.main, b["font"], lambda: self.open("font"), self.submenu != "font")
        self.button(self.main, c["help"], say(c["help"]))

    def open(self, submenu):
        self.submenu = submenu
        self.refresh()

    def set_font(self, family, size):
        self.font.configure(family=family, size=size)
        self.refresh()

    # ---- input and output
    def type_in(self):
        text = self.input.get()
        self.input.delete(0, "end")
        self.say(text)

    def say(self, text):
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        lang, user = self.con.lang, self.con.user
        lines = self.con.enter(text)
        said = text.strip().lower().rstrip(".") + "."
        if said == self.con.ui["commands"]["restart"].lower():
            self.clear_output()
            lines = lines[1:]
        self.show(lines)
        self.root.configure(cursor="")
        if (lang, user) != (self.con.lang, self.con.user):
            self.refresh()

    def clear_output(self):
        self.out.configure(state="normal")
        self.out.delete("1.0", "end")
        self.out.configure(state="disabled")

    def show(self, lines):
        self.out.configure(state="normal")
        for line in lines:
            self.out.insert("end", line + "\n")
        self.out.configure(state="disabled")
        self.out.see("end")

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    Window(sys.argv[1] if len(sys.argv) > 1 else "en").run()

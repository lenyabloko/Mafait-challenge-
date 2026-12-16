"""The console behind the window: every button types a sentence, and every sentence goes through here.

It numbers the sentences, sorts the reasoner's output into "My conclusions", "My assumptions",
"My questions" and so on, and handles the sentences that steer the program itself:
clear, restart, undo, redo, log in, help, read a file, change the language, information and
justification reports. Run `python3 console.py` for a text version without a window.
"""
import copy
import json
import re
from pathlib import Path

from reasoner import Grammar, Reasoner

HERE = Path(__file__).parent
LINE = "#" + "-" * 65
ORDER = ["confirmed_conclusion", "confirmed_assumption", "answered", "withdrawn", "concluded_assumption",
         "conclusion", "assumption", "question"]


def languages():
    """Every language that has both a grammar and an interface file."""
    out = {}
    for p in sorted((HERE / "interface").glob("*.json")):
        if (HERE / "grammar" / p.name).exists():
            out[p.stem] = json.loads(p.read_text(encoding="utf-8"))
    return out


class Console:
    def __init__(self, lang="en"):
        self.langs = languages()
        self.grammars = {}
        self.lang = lang
        self.user = "guest"
        self.restart()

    # ---- state
    @property
    def ui(self):
        return self.langs[self.lang]

    def grammar(self, lang):
        if lang not in self.grammars:
            self.grammars[lang] = Grammar(HERE / "grammar" / f"{lang}.json")
        return self.grammars[lang]

    def restart(self):
        self.reasoner = Reasoner(self.grammar(self.lang))
        self.number = 1
        self.undo_stack, self.redo_stack = [], []
        return list(self.ui["startup"])

    def clear(self):
        self.reasoner = Reasoner(self.grammar(self.lang))
        self.undo_stack, self.redo_stack = [], []
        return ["*", "* " + self.ui["replies"]["cleared"], "*"]

    def snapshot(self):
        r = self.reasoner
        return copy.deepcopy((r.kb, r.forms, r.plurals, r.groups, r.withdrawn, r.answered_by, self.number))

    def restore(self, snap):
        r = self.reasoner
        r.kb, r.forms, r.plurals, r.groups, r.withdrawn, r.answered_by, self.number = copy.deepcopy(snap)

    def prompt(self, text):
        return f"{self.number},{self.ui[self.user]}> {text}"

    # ---- one line of input
    def enter(self, text):
        text = text.strip()
        if not text:
            return []
        if text.startswith("#"):
            return [self.prompt(text)]
        echo = [self.prompt(text)]
        cmd = self.command(text)
        if cmd:
            return echo + cmd
        before = self.snapshot()
        typed = self.reasoner.tell_typed(text)
        if typed and typed[0][0] in ("error", "conflict"):
            return echo + self.notification(typed)
        self.undo_stack.append(before)
        self.redo_stack.clear()
        self.number += 1
        return echo + self.layout(typed)

    def enter_many(self, lines):
        out = []
        for line in lines:
            out += self.enter(line)
        return out

    # ---- sentences about the program itself
    def command(self, text):
        c, r = self.ui["commands"], self.ui["replies"]

        articles = {w.lower() for q in ("indef", "def") for w in self.reasoner.g.determiners[q]}

        def match(key):
            # an article in a command may be left out: "Display justification report about parents."
            words = c[key].split(" ")
            pat = "".join(("(?:" + re.escape(w) + " )?") if w.lower() in articles and i < len(words) - 1
                          else re.escape(w) + ("" if i == len(words) - 1 else " ")
                          for i, w in enumerate(words)).replace(re.escape("{0}"), "(.+?)")
            m = re.fullmatch(pat, text if text.endswith(".") else text + ".", re.IGNORECASE)
            return None if m is None else (m.group(1) if m.groups() else True)

        if match("clear"):
            return self.clear()
        if match("restart"):
            return self.restart()
        if match("undo"):
            if not self.undo_stack:
                return ["*", "* " + r["nothing_to_undo"], "*"]
            self.redo_stack.append(self.snapshot())
            self.restore(self.undo_stack.pop())
            return ["*", "* " + r["undone"].format(self.number), "*"]
        if match("redo"):
            if not self.redo_stack:
                return ["*", "* " + r["nothing_to_redo"], "*"]
            self.undo_stack.append(self.snapshot())
            undone = self.number
            self.restore(self.redo_stack.pop())
            return ["*", "* " + r["redone"].format(undone), "*"]
        if match("help"):
            return ["*"] + ["* " + h for h in self.ui["help"]] + ["*"]
        if match("test"):
            return self.regression_test()
        who = match("login")
        if who:
            for key in ("guest", "expert", "developer"):
                if self.ui[key].lower() == who.lower():
                    self.user = key
                    return ["*", "* " + r["logged_in"].format(self.ui[key]), "*"]
        name = match("language")
        if name:
            for code, ui in self.langs.items():
                if ui["language"].lower() == name.lower():
                    return self.change_language(code)
        path = match("read")
        if path:
            return self.read_file(path)
        about = match("justification")
        if about:
            return self.justification(about)
        about = match("information")
        if about:
            return self.information(about)
        return None

    def change_language(self, code):
        """Switch the language I read and write; what I know stays."""
        self.lang = code
        old = self.reasoner
        self.reasoner = Reasoner(self.grammar(code))
        r = self.reasoner
        r.kb, r.plurals, r.groups = old.kb, old.plurals, old.groups
        return ["*", "* " + self.ui["replies"]["language"], "*"]

    def read_file(self, name):
        p = HERE / "files" / f"{name}.txt"
        if not p.exists():
            return ["!", "! " + self.ui["replies"]["no_file"].format(name), "!"]
        return self.enter_many(p.read_text(encoding="utf-8-sig").splitlines())

    def regression_test(self):
        """Run every examples file in a fresh console and count the passing sentences."""
        import run_examples
        passed, total = run_examples.check(quiet=True)
        return ["*", "* " + self.ui["replies"]["test"].format(passed, total), "*"]

    # ---- layout, as in Thinknowlogy: '*' for my own words, '<' for sentences, '!' for problems
    def headed(self, kind):
        return ["*", "* " + self.ui["headers"][kind]]

    def layout(self, typed):
        out = []
        for kind in ORDER:
            lines = [t for k, t in typed if k == kind]
            if lines:
                out += self.headed(kind) + ["< " + t for t in lines]
        notes = [t for k, t in typed if k == "note"]
        for n in notes:
            out += ["*", "* " + n]
        if out:
            out.append("*" if notes else "<")
        return out

    @staticmethod
    def notification(typed):
        first, *rest = [t for _, t in typed]
        return ["!", "! " + first] + ["< " + t for t in rest] + (["<"] if rest else ["!"])

    def justification(self, about):
        found = self.reasoner.justification(about)
        if not found:
            return ["*", "* " + self.ui["replies"]["nothing_about"].format(about), "*"]
        out = []
        pad = "<" + " " * 19 + "- "
        for kind in ORDER:
            items = [(t, ways) for k, t, ways in found if k == kind]
            if not items:
                continue
            out += self.headed(kind)
            for text, ways in items:
                out.append(f"< {text} {self.ui['because']}")
                for i, way in enumerate(ways):
                    if i:
                        out.append("*" + " " * 19 + self.ui["and"])
                    out += [pad + p for p in way]
        return out + ["<"]

    def information(self, about):
        found = self.reasoner.information(about)
        if not found:
            return ["*", "* " + self.ui["replies"]["nothing_known"].format(about), "*"]
        out = []
        for kind in ["input"] + ORDER:
            lines = [t for k, t in found if k == kind]
            if lines:
                out += self.headed(kind) + ["< " + t for t in lines]
        return out + ["<"]

    # ---- what the window shows in its menus
    def example_files(self):
        folder = HERE / "files" / self.ui["folder"] / self.ui["reasoning_folder"]
        return [f"{self.ui['folder']}/{self.ui['reasoning_folder']}/{p.stem}" for p in sorted(folder.glob("*.txt"))]


def main():
    con = Console()
    for line in con.restart():
        print(line)
    try:
        while True:
            for line in con.enter(input(con.prompt("")))[1:]:
                print(line)
    except (EOFError, KeyboardInterrupt):
        print()


if __name__ == "__main__":
    main()

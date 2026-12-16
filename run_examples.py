"""Run each examples file through ONE reasoner, as one session, and compare with the expected output.

"> " given sentence, "< " required output (must appear, in this order), "? " optional output
(lines only Mafait writes; "  # " after one gives the reason Sentence Logic doesn't write it).
PASS means every required line appears; other lines are listed as notes.
"""
import sys
from pathlib import Path
from reasoner import Grammar, Reasoner

here = Path(__file__).parent


def check(quiet=False):
    say = (lambda *a: None) if quiet else print
    total = passed = unexplained = 0
    for path in sorted((here / "examples").glob("*.txt")):
        lang = path.stem.split("_")[0]            # en.txt, en_new.txt -> grammar/en.json
        g = Grammar(here / "grammar" / f"{lang}.json")
        r = Reasoner(g)                           # one reasoner per file: one session
        say(f"== {g.language}: {path.name}")
        cases, cur, reasons, seen = [], None, {}, set()
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("> "):
                cur = (line[2:], [], [])
                cases.append(cur)
            elif line.startswith("< "):
                cur[1].append(line[2:])
            elif line.startswith("? "):
                text, _, why = line[2:].partition("  # ")
                cur[2].append(text)
                reasons[text] = why
        for given, required, optional in cases:
            got = r.tell(given)
            it = iter(got)
            ok = all(any(x == y for y in it) for x in required)
            total += 1
            passed += ok
            say(f"{'PASS' if ok else 'FAIL'}  {given}")
            for s in got:
                say(f"      {' ' if s in required else ('o' if s in optional else '+')} {s}")
            for s in required:
                if s not in got:
                    say(f"      - {s}   (missing)")
            for s in optional:
                if s in got:
                    continue
                if s in seen:
                    say(f"      ^ {s}   (Mafait's line, written earlier)")
                else:
                    say(f"      . {s}   (Mafait's line, not written)")
                    say(f"          why: {reasons[s] or 'no reason given'}")
                    unexplained += not reasons[s]
            seen.update(got)
    if unexplained:
        say(f"{unexplained} of Mafait's lines not written and not explained")
    return passed, total


if __name__ == "__main__":
    passed, total = check()
    print(f"\n{passed} of {total} passed")
    print("marks: o = line also written by Mafait, + = extra line, - = missing, . = Mafait's line, not written, with the reason, ^ = written earlier")
    sys.exit(0 if passed == total else 1)

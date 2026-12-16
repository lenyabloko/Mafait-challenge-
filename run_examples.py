"""Run each examples file through ONE reasoner, as one session, and compare with the expected output.

"> " given sentence, "< " required output (must appear, in this order), "? " optional output
(Mafait's Block 8 lines). PASS means every required line appears; other lines are listed as notes.
"""
import sys
from pathlib import Path
from reasoner import Grammar, Reasoner

here = Path(__file__).parent
total = failed = 0
for path in sorted((here / "examples").glob("*.txt")):
    lang = path.stem.split("_")[0]            # en.txt, en_new.txt -> grammar/en.json
    g = Grammar(here / "grammar" / f"{lang}.json")
    r = Reasoner(g)                           # one reasoner per file: one session
    print(f"== {g.language}: {path.name}")
    cases, cur = [], None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("> "):
            cur = (line[2:], [], [])
            cases.append(cur)
        elif line.startswith("< "):
            cur[1].append(line[2:])
        elif line.startswith("? "):
            cur[2].append(line[2:])
    for given, required, optional in cases:
        got = r.tell(given)
        it = iter(got)
        ok = all(any(x == y for y in it) for x in required)
        total += 1
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {given}")
        for s in got:
            mark = " " if s in required else ("o" if s in optional else "+")
            print(f"      {mark} {s}")
        for s in required:
            if s not in got:
                print(f"      - {s}   (missing)")
        for s in optional:
            if s not in got:
                print(f"      . {s}   (Block 8 line, not written)")
print(f"\n{total - failed} of {total} passed")
print("marks: o = Block 8 line also written by Mafait, + = extra line, - = missing, . = Block 8 line not written")
sys.exit(1 if failed else 0)

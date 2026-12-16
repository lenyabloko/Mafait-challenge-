"""Run each language's examples through ONE reasoner and compare with Mafait's expected output."""
import sys
from pathlib import Path
from reasoner import Grammar, Reasoner

here = Path(__file__).parent
total = failed = 0
for lang in ("en", "nl"):
    g = Grammar(here / "grammar" / f"{lang}.json")
    r = Reasoner(g)
    print(f"== {g.language}")
    lines = (here / "examples" / f"{lang}.txt").read_text(encoding="utf-8").splitlines()
    cases, cur = [], None
    for line in lines:
        if line.startswith("> "):
            cur = (line[2:], [])
            cases.append(cur)
        elif line.startswith("< "):
            cur[1].append(line[2:])
    for given, expected in cases:
        got = r.tell(given)
        ok = got == expected
        total += 1
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {given}")
        for s in got:
            print(f"        {s}")
        if not ok:
            print(f"      expected: {expected}")
print(f"\n{total - failed} of {total} passed")
sys.exit(1 if failed else 0)

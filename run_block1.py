"""Run Block 1's examples in every language, each in a fresh reasoner, and compare."""
import sys
from pathlib import Path
from reasoner import Grammar, Reasoner

here = Path(__file__).parent
failed = 0
for lang in ("en", "nl"):
    g = Grammar(here / "grammar" / f"{lang}.json")
    print(f"== {g.language}")
    for line in (here / "examples" / f"block1_{lang}.txt").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        given, expected = (s.strip() for s in line.split("|"))
        got = Reasoner(g).tell(given)
        ok = got == [expected]
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {given}  ->  {' / '.join(got)}"
              + ("" if ok else f"   (expected: {expected})"))
print(f"\n{'All passed' if not failed else f'{failed} failed'}")
sys.exit(1 if failed else 0)

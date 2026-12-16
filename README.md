# Mafait challenge, Block 1 (direct conversions)

Run: `python3 run_block1.py` (examples) or `python3 reasoner.py en|nl` (type sentences on stdin).
Python 3 only, no packages.

## Result
All 12 Block 1 examples pass: Definitions 1, 2 and 3, both examples each, in English and Dutch,
taken from Mafait's English and Dutch PDFs (`examples/`).

## Design
- One generic engine (`reasoner.py`), no words in it. Each language is a grammar file (`grammar/en.json`, `grammar/nl.json`).
- A construction pattern is used both to read and to write. Each maps to a language-independent
  relation with named roles (`specification`, `part`, `characteristic`), so a sentence becomes logic, not text.
- Conclusions: a new fact is written out in every other construction of its relation, word by word,
  with articles chosen by a rule (English a/an by the next word's first letter). Known facts give no output.
- Nouns and names are never listed. Content words are whatever isn't a structure word of the grammar;
  proper nouns are capitalised. Multi-word nouns ("boiling point") work.

## Gaps and differences
- The grammar's constructions are written by hand, one per wording. They aren't output sentences, but a
  judge may see them as close. The equivalence itself comes only from two wordings sharing a relation.
- a/an goes by spelling, so "an hour" comes out "a hour" (no word lists allowed).
- A noun can't be a structure word ("part", "kind", "soort"...).
- "the" in Definition 1 is read but not kept (the output pattern always uses a/an).
- Dutch ieder/iedere is fixed per construction, as in Mafait's examples, not by noun gender.
- Only Block 1. Blocks 2-7 need real inference between facts, which this doesn't do yet.

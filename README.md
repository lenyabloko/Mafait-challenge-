# A generic reasoner for Mafait's challenge

Mafait's challenge: https://www.mafait.org/challenge

Run `python3 run_examples.py` to check the examples, or `python3 reasoner.py en|nl` to type sentences on stdin.
Python 3 only, no packages.

## Result
All 22 examples of Blocks 1 and 2 pass, in English (11) and Dutch (11).
Each language's examples run in **one** reasoner, one after another, so both blocks share one system.

## Design
- **One engine, no words in it.** `reasoner.py` knows no nouns, names or sentences. Each language is a grammar
  file: determiners, a few structure words, and sentence constructions.
- **Read into logic.** A sentence becomes noun phrases (name, "a/the X", "every X", "every kind of X",
  "a specific X", lists joined by "and") and then logic facts: `IS(subj, obj[, extra])` and
  `HAS(subj, obj[, extra])`, each with a certainty. "An engine is part of every car" and "Every car has an
  engine" are the same fact, `HAS(every car, an engine)`. A construction states only how its words map onto
  the logic, never which other sentence it equals.
- **Reason with generic rules** (in the engine, the same for every language and noun):
  1. Inversion: x is an n of y ⇔ y has an n called x (Definition 1).
  2. Membership: every F has an n, and x is an n ⇒ x is part of an F (5a, and 6a by chaining).
  3. Assumption: every F has an n and an m, and x is an n ⇒ x has probably an m (5b).
  4. Assumption: every F has an n and an m, and x has an n ⇒ x is probably an m (6b).
  Assumptions are drawn only from certain facts, never from other assumptions.
- **Write from logic.** A new fact read from input is written in every other construction that fits it
  (Definitions 2, 3); a derived fact in the first that fits. Facts that differ in one noun phrase are joined
  ("A parent and a child are part of every family"), with the verb made plural. Known facts give no output.
- **Learned, not listed:** a/an by the next word's first letter; Dutch ieder/iedere and de/het are taken from
  how the noun was used in the input.

## Gaps and differences
- Rules 1 to 4 are written as code. They are logic, not word knowledge, but a judge may want them derived too.
- a/an goes by spelling, so "an hour" comes out "a hour".
- A noun can't be a structure word ("part", "kind", "soort"...).
- Dutch "Iedere soort" and "ieder soort" are fixed per construction, as in Mafait's examples.
- For Peter and Willem, the Dutch PDF doesn't show the order of the two assumptions; the English order is used.
- Blocks 3 to 7 are not done yet. Numbers, plurals, past tense and questions still need adding.

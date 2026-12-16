# A generic reasoner for Mafait's challenge

Mafait's challenge: https://www.mafait.org/challenge

Run `python3 run_examples.py` to check the examples, or `python3 reasoner.py en|nl` to type sentences on stdin.
Python 3 only, no packages.

## Result
Blocks 1 to 7 pass: all 50 given sentences (25 English, 25 Dutch) produce every line Mafait's PDFs require.
Each language file runs in **one** reasoner as **one session**, so later blocks use what earlier blocks taught
(Block 4 uses Michael from Block 2; Block 6 knows James from Block 5).
Block 8 lines are optional; `run_examples.py` marks which ones are and aren't written.
`en_new.txt` and `nl_new.txt` run 19 more sentences each with other names and nouns (teams, coaches, mayors,
cats and dogs), to show nothing is fitted to Mafait's words. All 88 pass.

## Design
- **One engine, no words in it.** `reasoner.py` knows no nouns, names or sentences. Each language is a grammar
  file: determiners, a few structure words, three notification texts and sentence constructions.
- **Read into logic.** A sentence becomes noun phrases (names, "a/the X", "every X", "every kind of X",
  "a specific X", "3 apples", lists with "and", choices with "or") and then facts `IS`, `HAS` and
  `HAS_TOGETHER`, each with a tense (present/past), a negation and a certainty (certain/probable).
  A construction states only how its words map onto the logic; the same constructions are used to write.
- **Generic rules** (the same for every language and noun):
  1. Inversion: x is an n of y ⇔ y has an n called x, in the same tense (Definitions 1, 10).
  2. Membership: every F has an n, and x is an n ⇒ x is part of an F (5a, 6a).
  3. Assumption: every F has an n and an m, and x is an n [of y] ⇒ x has probably an m [y is probably an m of x] (5b).
  4. Assumption: every F has an n and an m, and x has an n [called y] ⇒ x is probably an m [of y] (6b).
  5. Syllogism: every n is an m, and x is (was) an n ⇒ x is (was) an m (11, 12).
  6. Elimination: x is an a or a b, and x is not an a ⇒ x is a b, which answers the question (13).
  7. Exclusive choice: every P is an a or a b ⇒ an a is probably not a b, and anyone who is (was) an a is
     probably not a b (Block 8 of 12); a sentence saying x is both is rejected (12).
  - Grouping: names with counts of the same noun are summed (7); names with the same noun are listed together
    (8); several "called" names of one noun are counted (9). A plural the input never showed is written as
    "[plural of 'n' is unknown]".
  - "the": "x is the n of y" allows one current holder; a new one makes the old one "previous" (14), and a past
    "x was the n of y" with no current holder means "y has no n anymore" (10).
  Assumptions are drawn only from certain facts, never from other assumptions.
- **Written word by word** from the facts: verb number from the nearest noun phrase, tense, a/an from the next
  word, Dutch ieder/iedere and de/het as the input used them. Sentences that differ in one noun phrase are joined.

## Gaps and differences
- All the rules above are written as code. They are logic, not word knowledge, but Mafait may want them derived
  from the sentences themselves (Definitions 5 to 14 are close to these rules word for word).
- Block 6, last line: the English PDF says "Alex is probably a man."; this writes "Alex is a man.", like the
  Dutch PDF, because the question was answered with certainty.
- Block 8 (optional): every Block 8 line is written, except where Mafait's two PDFs disagree with each other.
  English "John is probably a parent of Paul" comes out as "John has probably a child called Paul", as in the
  Dutch PDF. Dutch "Paul is waarschijnlijk een kind van Anna" comes out as "... van Jan en Anna", as in the
  English PDF.
- Plurals are only known from the input ("apples"); otherwise the unknown-plural note is written.
- a/an goes by spelling, so "an hour" comes out "a hour". A noun can't be a structure word ("part", "kind").
- Dutch: the order of the two assumptions for Peter and Willem, and the conflict and answer messages, follow the
  English PDF where the Dutch one was unclear to me.

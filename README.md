# Sentence Logic

A reasoner in restricted natural language, with a window that works like Menno Mafait's
[Thinknowlogy](https://www.mafait.org). It answers his [scientific challenge](https://www.mafait.org/challenge),
Blocks 1 to 9, in English and Dutch.

Sentence Logic is a separate program, written from scratch. It is not made by Menno Mafait and holds none
of his code or texts; his program, screenshots and example file were used only to see how it behaves.

![Sentence Logic demo: four sentences, a conclusion and its justification report](docs/demo.gif)

## Run it

Python 3, no packages.

```
python3 gui.py            # the window (needs Tkinter: python3-tk on Linux)
python3 gui.py nl         # the window in Dutch
python3 console.py        # the same, as text in a terminal
python3 run_examples.py   # regression test: 137 of 137 sentences pass
```

## In the browser

`index.html` runs the same Python code in the browser with Pyodide, so the page needs no server of its own.
To try it locally: `python3 -m http.server`, then open http://localhost:8000.

## The window

Like Thinknowlogy's:

- Output pane with numbered prompts, `N,Guest> sentence`. The number goes up only for an accepted sentence.
- Blocks marked `*` for my own words, `<` for sentences and `!` for problems: My conclusions, My assumptions,
  My questions, My assumptions that have been concluded, My conclusions that have been confirmed,
  My questions that have been answered, and notes like `You have entered plural noun "parents", which was unknown to me.`
- Buttons that type a sentence for you: Clear your mind. / Restart. / Undo. / Redo. / Login as Expert. / Help.
- Sub-menus: `<reasoning>` (read the example files), `<more examples>`, `<change language>`, `<change font>`, `<back>`.
- Sentences about the program itself: `Read the file "English/reasoning/Scientific challenge".`,
  `Display the justification report about Paul.`, `Display information about Alex.`,
  `Change the language to Nederlands.`, and a regression test for the Developer login.

Justification reports list each self-generated sentence with the sentences it was concluded from,
and every other way to the same conclusion after `and:`:

```
< Paul is not a girl. Because:
<                   - Paul is a son of John.
<                   - Every son is not a girl.
*                   and:
<                   - Paul is masculine.
<                   - Every girl is not masculine.
```

## How it works

- `grammar/<lang>.json`: the only place with words. Determiners, a few structure words, opposites
  (feminine/masculine), plural endings, and sentence constructions used both to read and to write.
- `reasoner.py`: sentences become facts (IS / HAS, tense, negation, certainty: certain, probably, possibly),
  and 13 generic rules draw conclusions, assumptions and questions until nothing new follows:
  inversion, membership, assumptions from "every F has an a and a b", syllogism, elimination,
  exclusive choice, opposites, syllogism between classes, exclusion by an adjective,
  alternatives ("every parent is a man or a woman, every man is masculine, every woman is feminine,
  so every parent is masculine or feminine"), a converse assumption ("a man is probably a person"),
  and contraposition ("every mother is a woman, John is probably not a woman, so John is probably not a mother").
- Knowledge stays consistent. After each sentence the reasoner checks what it knew before:
  - a question is answered as soon as one answer is known or probable ("John is a man" answers
    "Is John a man or a woman?", and through "probably not a mother" also "Is John a father or a mother?");
  - an assumption that certain knowledge contradicts is taken back, together with everything concluded
    only from it ("My assumptions that are no longer valid"), and a question it had answered is asked again;
  - a sentence whose consequences contradict certain knowledge is not accepted, and nothing of it is kept.
  Try it with the `Revising knowledge` file under `<reasoning>`.
- `console.py`: numbering, layout, undo/redo, commands, reports.
- `gui.py`: the window, in Tkinter.
- `interface/<lang>.json`: the window's own texts.
- `files/`: the example files behind the `<reasoning>` buttons.
- `examples/`: the regression test, with Mafait's expected lines.

## Where it differs from Thinknowlogy

The challenge asks the system to explain any difference. `python3 run_examples.py` prints each line
Thinknowlogy writes and Sentence Logic doesn't, with the reason (kept beside the line in `examples/*.txt`).
Of Thinknowlogy's 96 Block 8 lines, Sentence Logic writes 86 the same, 2 one sentence earlier, and leaves out 8.

- Anna is not "possibly a woman": nothing given says so, and leaning that way would need knowing that
  Anna is a woman's name, which the challenge rules out. Sentence Logic asks "Is Anna a man or a woman?", as for John.
- Alex is a man for certain (Block 6), so "Alex is masculine", not "probably masculine".
- James is known only in the past, so "James was probably not a woman", as Thinknowlogy writes "James was masculine".
- "John is probably a parent of Paul" is left out: "John is a parent of Paul" was just given as certain.
- "A boy is probably a person" comes right after "Every boy is masculine", one sentence before Thinknowlogy writes it.
- Extra lines: a conclusion about a class is also drawn for each known person in it ("James was not a girl"),
  and each person a choice applies to gets the question ("Is John a father or a mother?", "Is Paul a boy or a man?").
- "John has a son called Paul" without the comma the window writes, as in the PDF.
- The `<programming>` examples (Connect Four, Tower of Hanoi) and the family-definition files are not included.

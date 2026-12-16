"""Generic reasoner for Block 1 of Menno Mafait's challenge (mafait.org/challenge).

The engine knows no words, nouns or names. Everything language-specific lives in a
grammar file (grammar/<lang>.json): structure words, article rules and constructions.
Each construction is read AND written by the same pattern, and maps to a
language-independent relation with named roles (natural logic).

  read   : sentence  -> (relation, {role: value})        parse()
  reason : store the fact; every other construction of the same relation is an
           equivalent statement of it, so it is a conclusion  conclude()
  write  : (relation, roles) -> sentence, word by word     generate()
"""
import json, re, sys
from pathlib import Path

SLOT = re.compile(r"\{(\w+):([\w|]+)\}")


class Grammar:
    def __init__(self, path):
        g = json.loads(Path(path).read_text(encoding="utf-8"))
        self.language = g["language"]
        self.articles = g["articles"]
        self.constructions = g["constructions"]
        # Structure words: every literal word used by any construction or article.
        words = set()
        for c in self.constructions:
            for tok in c["pattern"].split():
                if not SLOT.fullmatch(tok):
                    words.update(w.lower() for w in tok.split("|"))
        for a in self.articles.values():
            words.update(f.lower() for f in a["forms"])
        self.structure_words = words
        for c in self.constructions:
            c["regex"] = self._compile(c["pattern"])
            c["literals"] = sum(1 for t in c["pattern"].split() if not SLOT.fullmatch(t))

    # ---- reading ---------------------------------------------------------
    def _compile(self, pattern):
        excl = "|".join(sorted(map(re.escape, self.structure_words), key=len, reverse=True))
        content = rf"(?!(?i:{excl})\b)"
        word = {"noun": content + r"[a-zà-ÿ][\wà-ÿ-]*",
                "proper": content + r"[A-ZÀ-Þ][\wà-ÿ-]*"}
        parts = []
        for tok in pattern.split():
            m = SLOT.fullmatch(tok)
            if not m:
                alts = "|".join(map(re.escape, tok.split("|")))
                parts.append(rf"(?i:{alts})")
            elif m.group(1) == "art":
                forms = [f for kind in m.group(2).split("|") for f in self.articles[kind]["forms"]]
                parts.append(rf"(?P<art{len(parts)}>(?i:{'|'.join(map(re.escape, forms))}))")
            else:
                w = word[m.group(2)]
                parts.append(rf"(?P<{m.group(1)}>{w}(?: {w})*)")
        return re.compile(r"^" + r" ".join(parts) + r"\.?$")

    def parse(self, sentence):
        s = " ".join(sentence.strip().split())
        hits = []
        for c in self.constructions:
            m = c["regex"].match(s)
            if m:
                roles = {k: v for k, v in m.groupdict().items() if not k.startswith("art")}
                hits.append((c["literals"], c, roles))
        if not hits:
            return None
        hits.sort(key=lambda h: -h[0])  # most specific construction wins
        _, c, roles = hits[0]
        return c["relation"], roles, c["id"]

    # ---- writing ---------------------------------------------------------
    def _article(self, kind, next_word):
        for rule in self.articles[kind]["choose"]:
            pat = rule.get("next_word_matches")
            if pat is None or re.search(pat, next_word):
                return rule["form"]

    def generate(self, construction, roles):
        toks = construction["pattern"].split()
        out = [None] * len(toks)
        # Fill slots and literals first; articles depend on the following word.
        for i, tok in enumerate(toks):
            m = SLOT.fullmatch(tok)
            if not m:
                out[i] = tok.split("|")[0]
            elif m.group(1) != "art":
                out[i] = roles[m.group(1)]
        for i, tok in enumerate(toks):
            if out[i] is None:
                kind = SLOT.fullmatch(tok).group(2).split("|")[0]
                out[i] = self._article(kind, out[i + 1])
        text = " ".join(out)
        return text[0].upper() + text[1:] + "."


class Reasoner:
    def __init__(self, grammar):
        self.g = grammar
        self.facts = {}  # (relation, frozen roles) -> construction id it was read with

    def tell(self, sentence):
        """Read one sentence; return the list of generated conclusions."""
        parsed = self.g.parse(sentence)
        if parsed is None:
            return [f"(not understood: {sentence.strip()})"]
        relation, roles, source = parsed
        key = (relation, frozenset(roles.items()))
        if key in self.facts:
            return []  # already known: nothing new to conclude
        self.facts[key] = source
        return [self.g.generate(c, roles) for c in self.g.constructions
                if c["relation"] == relation and c["id"] != source]


def main():
    lang = sys.argv[1] if len(sys.argv) > 1 else "en"
    r = Reasoner(Grammar(Path(__file__).parent / "grammar" / f"{lang}.json"))
    for line in sys.stdin:
        if line.strip():
            for c in r.tell(line):
                print(c)


if __name__ == "__main__":
    main()

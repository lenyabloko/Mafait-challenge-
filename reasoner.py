"""A generic natural-logic reasoner for Menno Mafait's challenge (mafait.org/challenge).

One system for every block. The engine holds no words: each language is a grammar
file (grammar/<lang>.json) that lists structure words and sentence constructions.

  read    sentence -> noun phrases -> logic facts  (IS / HAS, plus certainty)
  reason  generic rules over facts, the same for every language and every noun
  write   facts -> sentences, word by word, with the same constructions used to read

Logic
  IS(subj, obj[, extra])   "Paul is a son of John"        subj=Paul obj=son extra=John
  HAS(subj, obj[, extra])  "John has a son called Paul"   subj=John obj=son extra=Paul
  "An engine is part of every car" is HAS(every car, an engine) written another way.
"""
import json, re, sys
from dataclasses import dataclass, field, replace
from pathlib import Path


# ---------------------------------------------------------------- logic
@dataclass(frozen=True)
class NP:
    quant: str = field(compare=False)  # proper | every | indef | def
    words: str
    kind: bool = False         # "every kind of X"
    specific: bool = False     # "a specific X"
    form: str = field(default=None, compare=False)  # determiner as read (not identity)
    cls: str = field(default=None, init=False)       # identity: "a son" and "the son" are one

    def __post_init__(self):
        object.__setattr__(self, "cls", "common" if self.quant in ("indef", "def") else self.quant)


@dataclass(frozen=True)
class Fact:
    rel: str                   # IS | HAS
    subj: NP
    obj: NP
    extra: NP = None           # "of {extra}" / "called {extra}"


CERTAIN, PROBABLE = 2, 1


def is_common(np):
    return np.quant in ("indef", "def")


def universals(kb):
    """HAS(every F, a n) facts: what every member of a group has."""
    return [f for f in kb if f.rel == "HAS" and f.subj.quant == "every" and not f.subj.kind
            and is_common(f.obj) and f.extra is None]


def derive(kb):
    """Apply the generic rules once over the knowledge base. Yields (fact, certainty)."""
    U = universals(kb)
    for f, c in list(kb.items()):
        # Rule 1, inversion: "x is a n of y"  <=>  "y has a n called x"
        if f.extra is not None and f.subj.quant == "proper" and f.extra.quant == "proper" and is_common(f.obj):
            rel = "HAS" if f.rel == "IS" else "IS"
            yield Fact(rel, f.extra, NP("indef", f.obj.words), f.subj), c
    for f, c in list(kb.items()):
        if f.subj.quant != "proper" or not is_common(f.obj):
            continue
        for u in U:
            if u.obj.words != f.obj.words:
                continue
            others = [v for v in U if v.subj == u.subj and v.obj.words != u.obj.words]
            if f.rel == "IS":
                # Rule 2, membership: every F has a n, and x is a n  =>  x is part of an F
                yield Fact("HAS", NP("indef", u.subj.words), f.subj), c
                # Rule 3, assumption: ... and every F has an m  =>  x has probably an m
                # (assumptions are only drawn from certain facts, never from other assumptions)
                for v in others if c == CERTAIN else []:
                    yield Fact("HAS", f.subj, NP("indef", v.obj.words)), PROBABLE
            elif f.rel == "HAS":
                # Rule 4, assumption: every F has a n and an m, and x has a n  =>  x is probably an m
                for v in others if c == CERTAIN else []:
                    yield Fact("IS", f.subj, NP("indef", v.obj.words)), PROBABLE


# ---------------------------------------------------------------- grammar
TOKEN = re.compile(r"\{(\w+)(?::(\w+))?\}|\[(\w+)\]|(\S+)")


class Grammar:
    def __init__(self, path):
        g = json.loads(Path(path).read_text(encoding="utf-8"))
        self.__dict__.update(g)
        self.dets = sorted(((q, f.split()) for q, forms in self.determiners.items() for f in forms),
                           key=lambda d: -len(d[1]))
        words = {self.specific, self.__dict__["and"], self.probable}
        words |= {w for _, f in self.dets for w in f}
        for c in self.constructions:
            c["tokens"] = [m.groups() for m in TOKEN.finditer(c["pattern"])]
            for slot, typ, opt, lit in c["tokens"]:
                if lit:
                    words |= set(re.split(r"[|~]", lit))
            c["literals"] = sum(1 for t in c["tokens"] if t[3])
        self.structure = {w.lower() for w in words}

    # ---- noun phrases
    def content(self, w):
        return w.lower() not in self.structure

    def parse_np(self, toks):
        if toks and all(t[0].isupper() and self.content(t) for t in toks):
            return NP("proper", " ".join(toks))
        low = [t.lower() for t in toks]
        for quant, form in self.dets:
            if low[:len(form)] == form:
                rest, specific = toks[len(form):], False
                if rest and rest[0].lower() == self.specific:
                    rest, specific = rest[1:], True
                if rest and all(t[0].islower() and self.content(t) for t in rest):
                    kind = quant == "every_kind"
                    return NP("every" if kind else quant, " ".join(rest), kind, specific, " ".join(form))
        return None

    def parse_np_list(self, toks):
        parts, cur = [], []
        for t in toks + [None]:
            if t is None or t == "," or t.lower() == self.__dict__["and"]:
                np = self.parse_np(cur)
                if np is None:
                    return None
                parts.append(np)
                cur = []
            else:
                cur.append(t)
        return parts

    # ---- sentences
    def parse(self, sentence):
        toks = re.findall(r"[^\s,]+|,", sentence.strip().rstrip("."))
        best = None
        for c in self.constructions:
            for slots, probable in self._match(c, c["tokens"], toks, {}, False):
                if best is None or c["literals"] > best[0]["literals"]:
                    best = (c, slots, probable)
        if best is None:
            return None
        c, slots, probable = best
        facts = []
        for s in slots.get("subj", [None]):
            for o in slots.get("obj", [None]):
                e = slots.get("extra", [None])[0]
                facts.append(Fact(c["relation"], s, o, e))
        return c, facts, PROBABLE if probable else CERTAIN

    def _match(self, c, pat, toks, slots, probable):
        if not pat:
            if not toks:
                yield slots, probable
            return
        slot, typ, opt, lit = pat[0]
        if opt:
            if toks and toks[0].lower() == self.probable:
                yield from self._match(c, pat[1:], toks[1:], slots, True)
            yield from self._match(c, pat[1:], toks, slots, probable)
        elif lit:
            if toks and toks[0].lower() in lit.lower().replace("~", "|").split("|"):
                yield from self._match(c, pat[1:], toks[1:], slots, probable)
        else:
            for end in range(1, len(toks) + 1):
                span = toks[:end]
                if typ == "noun":
                    if not all(t[0].islower() and self.content(t) for t in span):
                        continue
                    nps = [NP("indef", " ".join(span))]
                else:
                    nps = self.parse_np_list(span)
                if not nps:
                    continue
                sets = c.get("sets", {}).get(slot)
                if sets:
                    nps = [replace(n, **sets) for n in nps]
                if self.fits_slot(c, slot, nps[0]):
                    yield from self._match(c, pat[1:], toks[end:], {**slots, slot: nps}, probable)

    def fits_slot(self, c, slot, np):
        req = c.get("requires", {}).get(slot)
        if req and np.quant not in req:
            return False
        if "specific" in c.get("forbid", {}).get(slot, []) and np.specific:
            return False
        for k, v in c.get("sets", {}).get(slot, {}).items():
            if getattr(np, k) != v:
                return False
        return True

    def fits(self, c, fact):
        has_extra = any(t[0] == "extra" for t in c["tokens"])
        return (c["relation"] == fact.rel and has_extra == (fact.extra is not None)
                and all(self.fits_slot(c, s, getattr(fact, s)) for s in ("subj", "obj")
                        if getattr(fact, s) is not None)
                and (not has_extra or self.fits_slot(c, "extra", fact.extra)))

    # ---- writing
    def write(self, c, values, certainty, forms):
        out = []      # words; None marks an indefinite article still to choose
        last = None
        for slot, typ, opt, lit in c["tokens"]:
            if opt:
                if certainty == PROBABLE:
                    out.append(self.probable)
            elif lit:
                alts = lit.split("~")
                out.append((alts[1] if len(alts) > 1 and last and len(last) > 1 else alts[0]).split("|")[0])
            else:
                nps = values[slot]
                last = nps
                implied = c.get("sets", {}).get(slot, {})
                for i, np in enumerate(nps):
                    if i == len(nps) - 1 and i:
                        out.append(self.__dict__["and"])
                    elif i:
                        out[-1] += ","
                    out += [np.words] if typ == "noun" else self.write_np(np, implied, forms)
        for i, w in enumerate(out):
            if w is None:
                nxt = out[i + 1]
                out[i] = next(r["form"] for r in self.indef_choice
                              if re.search(r.get("next_word_matches", ""), nxt))
        text = " ".join(out)
        return text[0].upper() + text[1:] + "."

    def write_np(self, np, implied, forms):
        if np.quant == "proper":
            return [np.words]
        if np.kind and "kind" not in implied:
            det = [self.determiners["every_kind"][0]]
        elif np.quant == "every":
            det = [forms.get(("every", np.words), self.determiners["every"][0])]
        elif np.quant == "def":
            det = [forms.get(("def", np.words), self.determiners["def"][0])]
        else:
            det = [None]
        spec = [self.specific] if np.specific and "specific" not in implied else []
        return det + spec + [np.words]


# ---------------------------------------------------------------- reasoner
class Reasoner:
    def __init__(self, grammar):
        self.g = grammar
        self.kb = {}            # Fact -> certainty, in the order learned
        self.forms = {}         # (quant, noun) -> determiner form read with it

    def learn(self, fact, certainty):
        if self.kb.get(fact, 0) >= certainty:
            return False
        self.kb[fact] = certainty
        return True

    def tell(self, sentence):
        parsed = self.g.parse(sentence)
        if parsed is None:
            return [f"(not understood: {sentence.strip()})"]
        source, facts, certainty = parsed
        for f in facts:   # remember which determiner form each noun takes (Dutch de/het, ieder/iedere)
            for np in (f.subj, f.obj):
                if np.quant in self.g.learn_forms and not np.kind and np.form:
                    self.forms[np.quant, np.words] = np.form
        new = [f for f in facts if self.learn(f, certainty)]
        # The same facts, written in every other construction that can express them.
        frames = [(c, f, certainty) for f in new for c in self.g.constructions
                  if c is not source and self.g.fits(c, f)]
        out = self.render(frames)
        # Conclusions and assumptions: apply the rules until nothing new follows.
        while True:
            derived = [(f, c) for f, c in derive(self.kb) if self.learn(f, c)]
            if not derived:
                break
            out += self.render([(next(c for c in self.g.constructions if self.g.fits(c, f)), f, cert)
                                for f, cert in derived])
        return out

    def render(self, frames):
        """Write frames, joining those that differ in one noun phrase only ("a parent and a child")."""
        groups = []
        for c, f, cert in frames:
            vals = {s: [getattr(f, s)] for s in ("subj", "obj", "extra") if getattr(f, s) is not None}
            for g in groups:
                if g[0] is c and g[2] == cert and g[1].keys() == vals.keys():
                    diff = [s for s in vals if vals[s] != g[1][s]]
                    if len(diff) == 1:
                        g[1][diff[0]] = g[1][diff[0]] + vals[diff[0]]
                        break
            else:
                groups.append((c, vals, cert))
        return [self.g.write(c, vals, cert, self.forms) for c, vals, cert in groups]


def main():
    lang = sys.argv[1] if len(sys.argv) > 1 else "en"
    r = Reasoner(Grammar(Path(__file__).parent / "grammar" / f"{lang}.json"))
    for line in sys.stdin:
        if line.strip():
            for s in r.tell(line):
                print(s)


if __name__ == "__main__":
    main()

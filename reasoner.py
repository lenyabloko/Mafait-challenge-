"""A generic natural-logic reasoner for Menno Mafait's challenge (mafait.org/challenge).

One system for every block, run as one session. The engine holds no words: each
language is a grammar file (grammar/<lang>.json) with determiners, a few structure
words, notification texts and sentence constructions.

  read    sentence -> noun phrases -> facts  IS / HAS / HAS_TOGETHER
          with tense (present/past), negation and certainty (certain/probable/possible)
  reason  generic rules over facts, the same for every language and every noun
  write   facts -> sentences, word by word, with the same constructions used to read
"""
import copy, json, re, sys
from dataclasses import dataclass, field, replace
from pathlib import Path

CERTAIN, PROBABLE, POSSIBLE = 2, 1, 0


def chain(a, b):
    """Certainty of a conclusion drawn from two premises: two assumptions make a possibility."""
    return b if a == CERTAIN else a if b == CERTAIN else POSSIBLE


# ================================================================ logic
@dataclass(frozen=True)
class NP:
    quant: str = field(compare=False)   # proper every indef def count plural and or adj
    words: str = ""
    kind: bool = False                  # "every kind of X"
    specific: bool = False              # "a specific X"
    adj: str = None                     # new | previous
    count: int = None                   # "3 apples"
    plural_given: bool = False          # words is already a plural form (as read)
    parts: tuple = ()                   # members of an and/or group
    form: str = field(default=None, compare=False)   # determiner as read
    cls: str = field(default=None, init=False)       # identity: "a son" and "the son" are one

    def __post_init__(self):
        object.__setattr__(self, "cls", "common" if self.quant in ("indef", "def") else self.quant)

    @property
    def common(self):
        return self.quant in ("indef", "def") and not self.adj


def is_class(np):
    """ "every man" (certain) or "a man" (in "A man is probably a person"): a statement about a class."""
    return np.quant in ("every", "indef") and not np.kind and not np.adj and not np.specific


def group(quant, nps):
    return nps[0] if len(nps) == 1 else NP(quant, parts=tuple(nps))


@dataclass(frozen=True)
class Fact:
    rel: str                    # IS | HAS | HAS_TOGETHER
    subj: NP
    obj: NP
    extra: NP = None            # "of {extra}" / "called {extra}"
    tense: str = "present"
    neg: bool = False


@dataclass
class Meta:
    certainty: int
    current: bool = True        # False: archived ("previous")
    unique: bool = False        # read with "the": only one holder at a time
    source: str = "derived"     # "input": the user said it; "derived": self-generated
    because: list = field(default_factory=list)   # each entry: the premises of one justification


class KB(dict):
    """Fact -> Meta, in the order learned."""

    def holds(self, f, certain=True):
        m = self.get(f)
        return m is not None and m.current and (m.certainty == CERTAIN or not certain)

    def facts(self, rel=None, certain=False):
        return [(f, m) for f, m in list(self.items())
                if m.current and (rel is None or f.rel == rel) and (m.certainty == CERTAIN or not certain)]

    def is_a(self, x, words, tense="present", certain=True):
        """x is a <words>, with or without a relation ("John is a parent of Paul" counts)."""
        return [(f, m) for f, m in self.facts("IS", certain) if f.subj == x and not f.neg
                and f.obj.common and f.obj.words == words and f.tense == tense]


def universals(kb):
    """HAS(every F, an n): what every member of a group has."""
    return [f for f, m in kb.facts("HAS", certain=True) if f.subj.quant == "every" and not f.subj.kind
            and f.obj.common and f.extra is None and not f.neg]


def is_group(f):
    return f.rel == "HAS_TOGETHER" or f.subj.quant == "and" or (f.extra is not None and f.extra.quant == "and")


def group_key(f):
    return f.rel, f.obj.words, None if f.subj.quant == "and" else f.subj, f.tense


def statements(kb, certain=False):
    """Statements about a class: "every n is (not) X" and "an n is probably (not) X"."""
    return [(f, m) for f, m in kb.facts("IS", certain) if f.extra is None and is_class(f.subj)
            and f.obj.quant in ("indef", "adj", "or") and not (f.subj.quant == "indef" and m.certainty == CERTAIN)]


def about_class(np, certainty):
    return NP("every" if certainty == CERTAIN else "indef", np.words)


def noun_or(np):
    return np.quant == "or" and all(p.quant == "indef" for p in np.parts)


def derive(kb, opposites=(), late=False):
    """Apply the generic rules once. Yields (fact, certainty, note, premises).
    late: the converse rule, used only once nothing else follows."""
    U = universals(kb)
    S = statements(kb)
    if late:
        yield from converse(kb, S)
        yield from contraposition(kb, S)
        return
    for f, m in kb.facts():
        c = m.certainty
        # Rule 1, inversion: x is an n of y  <=>  y has an n called x  (same tense)
        if (f.rel in ("IS", "HAS") and f.extra is not None and f.extra.quant == "proper"
                and f.subj.quant == "proper" and f.obj.common and not f.neg):
            rel = "HAS" if f.rel == "IS" else "IS"
            yield Fact(rel, f.extra, NP("indef", f.obj.words), f.subj, f.tense), c, None, (f,)

    for f, m in kb.facts():
        c = m.certainty
        if f.subj.quant != "proper" or not f.obj.common or f.neg or f.tense != "present":
            continue
        for u in U:
            if u.obj.words != f.obj.words:
                continue
            others = [v for v in U if v.subj == u.subj and v.obj.words != u.obj.words]
            together = Fact("HAS", u.subj, group("and", [v.obj for v in U if v.subj == u.subj]))
            if f.rel == "IS":
                # Rule 2, membership: every F has an n, and x is an n  =>  x is part of an F
                yield Fact("HAS", NP("indef", u.subj.words), f.subj), c, None, (f, ("alt", u))
            # Rules 3 and 4, assumptions from the other members of F (only from certain facts):
            #   x is an n [of y]  =>  x has probably an m   [y is probably an m of x]
            #   x has an n [called y]  =>  x is probably an m   [of y]
            for v in others if c == CERTAIN else []:
                m_np = NP("indef", v.obj.words)
                if f.rel == "IS" and f.extra is None:
                    yield Fact("HAS", f.subj, m_np), PROBABLE, None, (together, f)
                elif f.rel == "IS":
                    yield Fact("IS", f.extra, m_np, f.subj), PROBABLE, None, (together, f)
                elif f.rel == "HAS":
                    yield Fact("IS", f.subj, m_np, f.extra), PROBABLE, None, (together, f)

    # Rule 5, syllogism: every n is (not) X, and x is (was) an n  =>  x is (was) (not) X
    for u, um in S:
        for f, m in kb.facts("IS"):
            if (f.subj.quant != "proper" or f.neg or not f.obj.common or f.obj.words != u.subj.words
                    or (u.obj.quant == "or" and u.neg)):
                continue
            if u.obj.quant == "or" and any(kb.holds(Fact("IS", f.subj, p, None, f.tense), False)
                                           or kb.holds(Fact("IS", f.subj, p, None, f.tense, True))
                                           for p in u.obj.parts):
                continue                      # the question is already answered, or half answered
            yield Fact("IS", f.subj, u.obj, None, f.tense, u.neg), chain(m.certainty, um.certainty), None, (f, u)

    # Rule 6, elimination: x is an a or a b, and x is (probably) not an a  =>  x is (probably) a b
    for q, qm in kb.facts("IS"):
        if q.subj.quant != "proper" or q.obj.quant != "or":
            continue
        nots = {p: Fact("IS", q.subj, p, None, q.tense, True) for p in q.obj.parts}
        left = [p for p in q.obj.parts if not kb.holds(nots[p], False)]
        if len(left) == 1:
            c = qm.certainty
            for p in q.obj.parts:
                if p != left[0]:
                    c = chain(c, kb[nots[p]].certainty)
            source = tuple(qm.because[0]) if qm.source == "derived" and qm.because else (q,)
            yield Fact("IS", q.subj, left[0], None, q.tense), c, ("answered", q) if c != POSSIBLE else None, \
                source + tuple(nots[p] for p in q.obj.parts if p != left[0])

    # Rule 7, exclusive choice: every P is an a or a b  =>  an a is probably not a b
    for u, um in kb.facts("IS", certain=True):
        if u.subj.quant != "every" or not noun_or(u.obj) or u.neg:
            continue
        for a in u.obj.parts:
            for b in u.obj.parts:
                if b != a:
                    yield Fact("IS", NP("indef", a.words), NP("indef", b.words), neg=True), PROBABLE, None, (u,)

    # Rule 8, opposites: every n is X  =>  every n is not the opposite of X
    for u, um in S:
        if um.certainty == CERTAIN and u.obj.quant == "adj" and not u.neg:
            for a, b in opposites:
                other = b if u.obj.words == a else a if u.obj.words == b else None
                if other:
                    yield Fact("IS", u.subj, NP("adj", other), neg=True), CERTAIN, None, (u,)

    # Rule 9, syllogism between classes: every a is a b, and every b is (not) X  =>  every a is (not) X
    for u, um in S:
        if um.certainty != CERTAIN or u.neg or u.obj.quant != "indef":
            continue
        for v, vm in S:
            if v.subj.words != u.obj.words or (vm.certainty != CERTAIN and v.neg):
                continue
            targets = v.obj.parts if v.obj.quant == "or" else (v.obj,)
            if any(t.words == u.subj.words for t in targets):
                continue
            yield Fact("IS", about_class(u.subj, vm.certainty), v.obj, None, "present", v.neg), \
                vm.certainty, None, (u, v)

    # Rule 10, exclusion: a is X and every b is not X (X an adjective)  =>  a is not a b
    for v, vm in S:
        if vm.certainty != CERTAIN or not v.neg or v.obj.quant != "adj" or v.subj.quant != "every":
            continue
        for f, m in kb.facts("IS"):
            if f.neg or f.obj != v.obj or f.extra is not None or f.subj.words == v.subj.words:
                continue
            if f.subj.quant == "proper":
                yield Fact("IS", f.subj, NP("indef", v.subj.words), None, f.tense, True), m.certainty, None, (f, v)
            elif f.subj.quant == "every" and m.certainty == CERTAIN:
                yield Fact("IS", f.subj, NP("indef", v.subj.words), neg=True), CERTAIN, None, (f, v)

    # Rule 11, alternatives: every P is an a or a b, and every a and every b is (not) X  =>  every P is (not) X;
    # every a is X and every b is Y (adjectives)  =>  every P is X or Y
    for u, um in S:
        if um.certainty != CERTAIN or u.neg or u.subj.quant != "every" or not noun_or(u.obj):
            continue
        parts = u.obj.parts
        about = {p.words: [(v, vm) for v, vm in S if v.subj.words == p.words
                           and (vm.certainty == CERTAIN or not v.neg)] for p in parts}
        for v, vm in about[parts[0].words]:
            if v.obj.quant == "or" or v.obj.words == u.subj.words or v.obj in parts:
                continue
            found = [(v, vm)]
            for p in parts[1:]:
                w = [(x, xm) for x, xm in about[p.words] if x.obj == v.obj and x.neg == v.neg]
                if not w:
                    break
                found.append(max(w, key=lambda e: e[1].certainty))
            else:
                c = min(xm.certainty for _, xm in found)
                yield Fact("IS", about_class(u.subj, c), v.obj, None, "present", v.neg), c, None, \
                    (u,) + tuple(x for x, _ in reversed(found))
        adjs = []
        for p in parts:
            a = next((v for v, vm in about[p.words] if vm.certainty == CERTAIN and not v.neg
                      and v.obj.quant == "adj" and v.subj.quant == "every"), None)
            if a is None:
                break
            adjs.append(a)
        else:
            if len({a.obj for a in adjs}) == len(adjs):
                yield Fact("IS", u.subj, group("or", [a.obj for a in adjs])), CERTAIN, None, \
                    (u,) + tuple(reversed(adjs))


def converse(kb, S):
    """Rule 12: every P is X or Y, and every a is X  =>  an a is probably a P.
    Only for a class that is not yet known as a kind of something (P and a alike)."""
    def placed(words):
        return any(v.subj.words == words and not v.neg and v.obj.quant == "indef" for v, _ in S)
    for u, um in S:
        if (um.certainty != CERTAIN or u.neg or u.subj.quant != "every" or u.obj.quant != "or"
                or noun_or(u.obj) or placed(u.subj.words)):
            continue
        for v, vm in S:
            if (vm.certainty == CERTAIN and not v.neg and v.subj.quant == "every" and v.obj in u.obj.parts
                    and v.subj.words != u.subj.words and not placed(v.subj.words)):
                yield Fact("IS", NP("indef", v.subj.words), NP("indef", u.subj.words)), PROBABLE, None, (v, u)


def contraposition(kb, S):
    """Rule 13: every n is X, and x is (probably) not X  =>  x is (probably) not an n.
    Only for what isn't known another way, once the other rules have nothing more to add."""
    for u, um in S:
        if um.certainty != CERTAIN or u.neg or u.subj.quant != "every" or u.obj.quant not in ("indef", "adj"):
            continue
        for f, m in kb.facts("IS"):
            if (f.subj.quant == "proper" and f.neg and f.extra is None and f.obj == u.obj
                    and f.obj.cls == u.obj.cls):
                g = Fact("IS", f.subj, NP("indef", u.subj.words), None, f.tense, True)
                if not kb.holds(g, False):
                    yield g, m.certainty, None, (f, u)


def conflicts(kb, facts):
    """Exclusive "or": every P is an a or a b, so nobody is both an a and a b."""
    for u, _ in kb.facts("IS"):
        if u.subj.quant != "every" or u.obj.quant != "or":
            continue
        words = {p.words for p in u.obj.parts}
        for f in facts:
            if f.rel != "IS" or f.neg or not f.obj.common or f.obj.words not in words:
                continue
            for g in facts + [g for g, _ in kb.facts("IS", certain=True)]:
                if (g.rel == "IS" and g.subj == f.subj and not g.neg and g.obj.common
                        and g.obj.words in words and g.obj.words != f.obj.words):
                    return u
    return None


# ================================================================ grammar
TOKEN = re.compile(r"\{(\w+)(?::(\w+))?\}|\[(\w+)\]|(\S+)")


class Grammar:
    def __init__(self, path):
        g = json.loads(Path(path).read_text(encoding="utf-8"))
        self.__dict__.update(g)
        self.AND, self.OR = g["and"], g["or"]
        self.dets = sorted(((q, f.split()) for q, forms in self.determiners.items() for f in forms),
                           key=lambda d: -len(d[1]))
        self.opposites = [tuple(o) for o in g.get("opposites", [])]
        words = {self.specific, self.AND, self.OR, self.probable, self.possible, *self.adjectives.values()}
        words |= {w for _, f in self.dets for w in f}
        for c in self.constructions:
            c["tokens"] = [m.groups() for m in TOKEN.finditer(c["pattern"])]
            c["tenses"] = ("present", "past") if "/" in c["pattern"] else ("present",)
            for slot, typ, opt, lit in c["tokens"]:
                if lit:
                    words |= set(re.split(r"[|~/]", lit))
            c["literals"] = sum(1 for t in c["tokens"] if t[3])
        self.structure = {w.lower() for w in words}

    def content(self, w):
        return w.lower() not in self.structure and w not in ",?"

    # ---- noun phrases
    def parse_np(self, toks):
        if not toks:
            return None
        low = [t.lower() for t in toks]
        caps = lambda ts: ts and all(t[0].isupper() and self.content(t) for t in ts)
        if caps(toks):
            return NP("proper", " ".join(toks))
        for form in self.determiners["def"]:          # "the United States"
            if low[0] == form and caps(toks[1:]):
                return NP("proper", " ".join([form] + toks[1:]))
        if toks[0].isdigit() and len(toks) > 1 and all(t[0].islower() and self.content(t) for t in toks[1:]):
            return NP("count", " ".join(toks[1:]), count=int(toks[0]), plural_given=int(toks[0]) != 1)
        adjs = {v: k for k, v in self.adjectives.items()}
        for quant, form in self.dets:
            if low[:len(form)] == form:
                rest, specific, adj = toks[len(form):], False, None
                if rest and rest[0].lower() in adjs:
                    rest, adj = rest[1:], adjs[rest[0].lower()]
                if rest and rest[0].lower() == self.specific:
                    rest, specific = rest[1:], True
                if rest and all(t[0].islower() and self.content(t) for t in rest):
                    kind = quant == "every_kind"
                    return NP("every" if kind else quant, " ".join(rest), kind, specific, adj,
                              form=" ".join(form))
        if len(toks) == 1 and toks[0][0].islower() and self.content(toks[0]) and not toks[0].isdigit():
            return NP("adj", toks[0])           # "feminine": a word that says what something is like
        return None

    def parse_np_list(self, toks):
        """Noun phrases joined by commas and "and" (a list) or by "or" (one choice)."""
        parts, cur, mode = [], [], "and"
        for t in toks + [None]:
            if t is None or t == "," or t.lower() in (self.AND, self.OR):
                np = self.parse_np(cur)
                if np is None:
                    return None
                parts.append(np)
                cur = []
                if t is not None and t.lower() == self.OR:
                    mode = "or"
            else:
                cur.append(t)
        return [group("or", parts)] if mode == "or" and len(parts) > 1 else parts

    # ---- sentences
    def parse(self, sentence):
        toks = re.findall(r"[^\s,?]+|[,?]", sentence.strip().rstrip("."))
        best = None
        for c in self.constructions:
            for slots, state in self._match(c, c["tokens"], toks, {}, {"probable": None, "tense": None}):
                if best is None or c["literals"] > best[0]["literals"]:
                    best = (c, slots, state)
        if best is None:
            return None
        c, slots, state = best
        tense = state["tense"] or "present"
        neg = c.get("fact", {}).get("neg", False)
        facts = [Fact(c["relation"], s, o, slots.get("extra", [None])[0], tense, neg)
                 for s in slots.get("subj", [None]) for o in slots.get("obj", [None])]
        return c, facts, CERTAIN if state["probable"] is None else state["probable"]

    def _match(self, c, pat, toks, slots, state):
        if not pat:
            if not toks:
                yield slots, state
            return
        slot, typ, opt, lit = pat[0]
        if opt:
            for word, level in ((self.probable, PROBABLE), (self.possible, POSSIBLE)):
                if toks and toks[0].lower() == word:
                    yield from self._match(c, pat[1:], toks[1:], slots, {**state, "probable": level})
            yield from self._match(c, pat[1:], toks, slots, state)
        elif lit:
            if not toks:
                return
            for i, side in enumerate(lit.split("/")):
                if toks[0].lower() in re.split(r"[|~]", side.lower()):
                    tense = state["tense"] if "/" not in lit else ("present", "past")[i]
                    yield from self._match(c, pat[1:], toks[1:], slots, {**state, "tense": tense})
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
                if slot == "extra" and len(nps) > 1:
                    nps = [group("and", nps)]
                sets = c.get("sets", {}).get(slot)
                if sets:
                    nps = [replace(n, **sets) for n in nps]
                if all(self.fits_slot(c, slot, n) for n in nps):
                    yield from self._match(c, pat[1:], toks[end:], {**slots, slot: nps}, state)

    def fits_slot(self, c, slot, np):
        req = c.get("requires", {}).get(slot)
        if req and np.quant not in req:
            return False
        if "specific" in c.get("forbid", {}).get(slot, []) and np.specific:
            return False
        return all(getattr(np, k) == v for k, v in c.get("sets", {}).get(slot, {}).items())

    def fits(self, c, f):
        has_extra = any(t[0] == "extra" for t in c["tokens"])
        return (c["relation"] == f.rel and has_extra == (f.extra is not None)
                and f.tense in c["tenses"] and f.neg == c.get("fact", {}).get("neg", False)
                and all(self.fits_slot(c, s, getattr(f, s)) for s in ("subj", "obj", "extra")
                        if getattr(f, s) is not None))

    def singular(self, words):
        """Candidate singular forms of a plural, from the grammar's plural endings."""
        return [words[:len(words) - len(pl)] + sg for pl, sg in self.plural_endings if words.endswith(pl)]

    # ---- writing
    def plural(self, words, plurals):
        return plurals.get(words) or self.messages["unknown_plural"].format(words)

    def alternative(self, f):
        """The second construction that can express a fact ("A parent is part of every family")."""
        fit = [c for c in self.constructions if self.fits(c, f)]
        return fit[1] if len(fit) > 1 else fit[0] if fit else None

    def write(self, c, f, certainty, forms, plurals):
        toks = c["tokens"]
        out, vals = [], {s: getattr(f, s) for s in ("subj", "obj", "extra")}
        many = lambda np: np is not None and np.quant == "and"
        for i, (slot, typ, opt, lit) in enumerate(toks):
            if opt:
                if certainty != CERTAIN:
                    out.append(self.probable if certainty == PROBABLE else self.possible)
            elif lit:
                side = lit.split("/")[1 if "/" in lit and f.tense == "past" else 0]
                prev = next((vals[t[0]] for t in reversed(toks[:i]) if t[0]), None)
                near = prev if prev is not None else next((vals[t[0]] for t in toks[i:] if t[0]), None)
                alts = side.split("~")
                out.append(alts[1 if len(alts) > 1 and many(near) else 0].split("|")[0])
            else:
                implied = c.get("sets", {}).get(slot, {})
                out += [vals[slot].words] if typ == "noun" else self.write_np(vals[slot], implied, forms, plurals)
        for i, w in enumerate(out):
            if w is None:
                out[i] = next(r["form"] for r in self.indef_choice
                              if re.search(r.get("next_word_matches", ""), out[i + 1]))
        text = " ".join(out).replace(" ,", ",").replace(" ?", "?")
        return text[0].upper() + text[1:] + ("" if text.endswith("?") else ".")

    def write_np(self, np, implied, forms, plurals):
        if np.quant in ("and", "or"):
            out = []
            for i, p in enumerate(np.parts):
                if i == len(np.parts) - 1:
                    out.append(self.AND if np.quant == "and" else self.OR)
                elif i:
                    out[-1] += ","
                out += self.write_np(p, {}, forms, plurals)
            return out
        if np.quant in ("proper", "adj"):
            return [np.words]
        if np.quant == "plural":
            return [self.plural(np.words, plurals)]
        if np.quant == "count":
            return [str(np.count), np.words if np.plural_given or np.count == 1 else self.plural(np.words, plurals)]
        if np.kind and "kind" not in implied:
            det = [self.determiners["every_kind"][0]]
        elif np.quant == "every":
            det = [forms.get(("every", np.words), self.determiners["every"][0])]
        elif np.quant == "def":
            det = [forms.get(("def", np.words), self.determiners["def"][0])]
        else:
            det = [None]                          # a/an: chosen once the next word is known
        adj = [self.adjectives[np.adj]] if np.adj else []
        spec = [self.specific] if np.specific and "specific" not in implied else []
        return det + adj + spec + [np.words]


# ================================================================ reasoner
class Reasoner:
    def __init__(self, grammar):
        self.g = grammar
        self.kb = KB()
        self.forms = {}       # (quant, noun) -> determiner form read with it (Dutch de/het, ieder/iedere)
        self.plurals = {}     # singular -> plural, when the input has shown both
        self.groups = {}      # noun -> order in which a group of names was first formed
        self.learned = set()  # facts learned while reading the current sentence
        self.withdrawn = set()    # assumptions taken back because newer knowledge contradicts them
        self.restored = set()     # questions asked again in the current sentence
        self.answered_by = {}     # question -> the fact that answered it

    # ---- keeping the knowledge consistent
    def exclusive(self, f):
        """The certain facts that rule f out through an exclusive choice:
        every P is an a or a b, and x is an a  =>  x is not a b."""
        if f.rel != "IS" or f.neg or f.subj.quant != "proper" or not f.obj.common or f.extra is not None:
            return []
        out = []
        for u, _ in self.kb.facts("IS", certain=True):
            if u.subj.quant != "every" or not noun_or(u.obj) or u.neg:
                continue
            words = {p.words for p in u.obj.parts}
            if f.obj.words not in words:
                continue
            out += [g for g, _ in self.kb.facts("IS", certain=True)
                    if g.subj == f.subj and g.tense == f.tense and not g.neg and g.extra is None
                    and g.obj.common and g.obj.words in words and g.obj.words != f.obj.words]
        return out

    def contradicted(self, f, certainty):
        """An assumption that certain knowledge rules out."""
        if certainty == CERTAIN or f.rel != "IS" or f.obj.quant == "or":
            return False
        return self.kb.holds(replace(f, neg=not f.neg)) or bool(self.exclusive(f))

    def withdraw(self, f, frames):
        self.kb[f].current = False
        self.withdrawn.add(f)
        for q, a in list(self.answered_by.items()):   # a question answered by it is asked again
            if a == f and q in self.kb and not self.kb[q].current:
                self.kb[q].current = True
                del self.answered_by[q]
                self.restored.add(q)
                frames.append((q, self.kb[q].certainty))

    def revise(self, frames):
        """Take back the assumptions that certain knowledge now contradicts, and everything that was
        concluded only from them. Returns the facts taken back."""
        dead = lambda p: (p[1] if isinstance(p, tuple) else p) in self.withdrawn \
            and not self.kb[p[1] if isinstance(p, tuple) else p].current
        out = []
        while True:
            gone = [f for f, m in self.kb.facts() if self.contradicted(f, m.certainty)]
            gone += [f for f, m in self.kb.facts() if f not in gone and m.source == "derived" and m.because
                     and all(any(dead(p) for p in why) for why in m.because)]
            if not gone:
                return out
            for f in gone:
                self.withdraw(f, frames)
            out += gone

    def answer_questions(self):
        """x is an a or a b, and x is (probably) an a  =>  the question about x has been answered."""
        out = []
        for q, qm in self.kb.facts("IS"):
            if q.subj.quant != "proper" or q.obj.quant != "or" or q.neg:
                continue
            hits = [Fact("IS", q.subj, p, None, q.tense) for p in q.obj.parts]
            hits = [h for h in hits if self.kb.holds(h, False) and self.kb[h].certainty != POSSIBLE]
            if hits:
                self.answered_by[q] = max(hits, key=lambda h: self.kb[h].certainty)
                out.append(q)
        return out

    def inconsistency(self):
        """A certain fact and its negation, or two certain answers to an exclusive choice.
        Returns the earlier fact that the newest knowledge conflicts with."""
        for f, m in self.kb.facts("IS", certain=True):
            if f.subj.quant != "proper" or f.obj.quant == "or" or f.extra is not None or f.neg:
                continue
            other = replace(f, neg=True)
            if self.kb.holds(other):
                return other if f in self.learned else f
            clash = self.exclusive(f)
            if clash:
                old = [g for g in [f] + clash if g not in self.learned]
                return old[0] if old else f
        return None

    def learn(self, f, certainty, unique=False, source="derived", because=None):
        m = self.kb.get(f)
        if m is not None and m.current and m.certainty >= certainty:
            if (because and m.source == "derived" and because not in m.because
                    and not any(f in w for p in because if p in self.kb for w in self.kb[p].because)):
                m.because.append(because)      # another way to the same conclusion
            return False
        if f.subj.quant == "indef" and certainty != CERTAIN and self.kb.holds(self.twin(f)):
            return False                       # "an n is probably X" when every n is X
        if self.contradicted(f, certainty):
            return False                       # an assumption that certain knowledge rules out
        self.kb[f] = Meta(certainty, True, unique or (m.unique if m else False), source,
                          [because] if because else [])
        self.learned.add(f)
        return True

    @staticmethod
    def twin(f):
        """ "Every man is not a woman" for "A man is probably not a woman", and the other way round."""
        q = {"indef": "every", "every": "indef"}.get(f.subj.quant)
        return replace(f, subj=NP(q, f.subj.words)) if q and is_class(f.subj) else None

    def first_fit(self, f):
        return next((c for c in self.g.constructions if self.g.fits(c, f)), None)

    def tell(self, sentence):
        return [text for _, text in self.tell_typed(sentence)]

    def tell_typed(self, sentence):
        """Read one sentence; return (kind, sentence) pairs. Kinds: conclusion, assumption, question,
        answered_note, answered, conflict, confirmed_conclusion, confirmed_assumption, note, error."""
        self.learned, self.restored = set(), set()
        snapshot = copy.deepcopy((self.kb, self.forms, self.plurals, self.groups, self.withdrawn, self.answered_by))
        consistent = self.inconsistency() is None
        parsed = self.g.parse(sentence)
        if parsed is None:
            return [("error", self.g.messages["not_understood"].format(sentence.strip()))]
        source, facts, certainty = parsed
        notes = []
        facts = [self.learn_plural(f, notes) for f in facts]

        clash = conflicts(self.kb, facts)
        if clash:
            return [("conflict", self.g.messages["conflict"]), ("conflict", self.write(clash, CERTAIN))]

        for f in facts:
            for np in (f.subj, f.obj):
                if np.quant in self.g.learn_forms and not np.kind and np.form:
                    self.forms[np.quant, np.words] = np.form

        # What the user says that I had already concluded or assumed is confirmed.
        confirmed = []
        for f in facts:
            m = self.kb.get(f)
            if m is not None and m.current and m.source == "derived":
                confirmed.append((f, m.certainty))
                m.source, m.certainty = "input", max(m.certainty, certainty)
        done = {f for f, _ in confirmed}

        frames = []           # (fact, certainty[, construction]) or ("msg", key), in order
        reoccurred = {f for f in facts if f in self.kb and not self.kb[f].current}
        new = [f for f in facts if f not in done and self.learn(f, certainty, f.obj.quant == "def", "input")]
        # The same facts, written in every other construction that can express them.
        frames += [(f, certainty, c) for f in new for c in self.g.constructions
                   if c is not source and self.g.fits(c, f)]
        for f in new:
            frames += self.unique_roles(f, f in reoccurred)

        # Conclusions and assumptions: apply the rules until nothing new follows. After each round,
        # take back what the new knowledge contradicts, and note the questions it answers.
        concluded, answered, late = [], [], False
        withdrawn = self.revise(frames)
        while True:
            derived = [(f, c, note) for f, c, note, why in derive(self.kb, self.g.opposites, late)
                       if self.learn(f, c, because=why)]
            withdrawn += self.revise(frames)
            for q in self.answer_questions():
                if q not in answered:
                    frames += [("msg", "answered"), (q, self.kb[q].certainty)]
                    answered.append(q)
            if not derived:
                if late:
                    break
                late = True
                continue
            late = False
            for f, c, note in derived:
                if note and note[0] == "answered":
                    self.answered_by[note[1]] = f
                    if note[1] not in answered:
                        frames.append(("msg", "answered"))
                        frames.append((note[1], self.kb[note[1]].certainty))
                        answered.append(note[1])
                old = self.twin(f) if c == CERTAIN else None
                if old is not None and self.kb.holds(old, False):
                    self.kb[old].current = False      # the assumption is now a conclusion
                    if old not in self.learned:
                        concluded.append(f)
                        continue
                frames.append((f, c))
        # an assumption that became a conclusion in the same sentence is said once
        frames = [fr for fr in frames if not (isinstance(fr[0], Fact) and len(fr) == 2 and fr[0] in self.kb
                                              and (not self.kb[fr[0]].current or self.kb[fr[0]].certainty > fr[1]))]
        for q in answered:
            self.kb[q].current = False        # an answered question is no longer asked
        again = self.restored & set(answered)   # answered differently now: the new answer says it
        if again:
            keep = []
            for i, fr in enumerate(frames):
                if isinstance(fr[0], Fact) and fr[0] in again:
                    continue
                if fr == ("msg", "answered") and i + 1 < len(frames) and frames[i + 1][0] in again:
                    continue
                keep.append(fr)
            frames = keep

        # Knowledge that contradicts itself is not accepted: the sentence is undone.
        clash = self.inconsistency() if consistent else None
        if clash:
            self.kb, self.forms, self.plurals, self.groups, self.withdrawn, self.answered_by = snapshot
            return [("conflict", self.g.messages["conflict"]), ("conflict", self.write(clash, CERTAIN))]

        frames += self.groupings(new + [fr[0] for fr in frames if isinstance(fr[0], Fact)])
        kinds = {CERTAIN: "confirmed_conclusion", PROBABLE: "confirmed_assumption"}
        taken_back = [f for f in dict.fromkeys(withdrawn) if f not in self.learned and not self.kb[f].current]
        return ([(kinds[c], self.write(f, c)) for f, c in confirmed]
                + [("withdrawn", self.write(f, self.kb[f].certainty)) for f in taken_back]
                + [("concluded_assumption", self.write(f, CERTAIN)) for f in concluded]
                + self.render(frames) + [("note", n) for n in notes])

    def learn_plural(self, f, notes):
        """ "Paul has 2 parents, called John and Anna": if I already know that Paul has 2 of something
        called John and Anna, then "parents" is the plural of that noun."""
        n = f.obj
        if n.quant != "count" or not n.plural_given or n.count == 1:
            return f
        singular = next((s for s, p in self.plurals.items() if p == n.words), None)
        if singular is None:
            for g, _ in self.kb.facts(f.rel):
                if ((g.subj, g.extra, g.tense, g.neg) == (f.subj, f.extra, f.tense, f.neg)
                        and g.obj.quant == "count" and g.obj.count == n.count and not g.obj.plural_given):
                    singular = g.obj.words
                    self.plurals[singular] = n.words
                    notes.append(self.g.messages["learned_plural"].format(n.words))
                    break
        return f if singular is None else replace(f, obj=NP("count", singular, count=n.count))

    # ---- definite roles: "the president of y" has one holder at a time
    def unique_roles(self, f, reoccurred):
        if f.rel != "IS" or f.extra is None or not self.kb[f].unique or f.subj.quant != "proper":
            return []
        n, y = f.obj.words, f.extra
        same_role = lambda g: (g.rel == "IS" and g.extra == y and g.obj.common and g.obj.words == n
                               and g.subj != f.subj and not g.neg)
        frames = []
        if f.tense == "past":
            # x was the n of y, and nobody is now  =>  y has no n anymore
            if not any(same_role(g) and g.tense == "present" for g, _ in self.kb.facts("IS")):
                none = Fact("HAS", y, NP("indef", n), None, "present", True)
                self.learn(none, CERTAIN, because=(Fact("HAS", y, NP("indef", n), f.subj, "past"),))
                frames.append((none, CERTAIN))
            return frames
        holders = [g for g, m in self.kb.facts("IS") if same_role(g) and g.tense == "present" and m.unique]
        if not holders:
            return frames
        inverse = lambda g: Fact("HAS", y, NP("indef", n), g.subj)
        for g in holders:                         # archive the previous holder
            self.kb[g].current = False
            if inverse(g) in self.kb:
                self.kb[inverse(g)].current = False
        self.learn(inverse(f), CERTAIN)           # known, but said with "new" below
        frames.append((Fact("HAS", y, NP("indef", n, adj="new"), f.subj), CERTAIN))
        frames += [(Fact("HAS", y, NP("indef", n, adj="previous"), g.subj), CERTAIN) for g in holders]
        if reoccurred:
            frames.append((Fact("HAS", y, NP("indef", n), f.subj, "past"), CERTAIN))
        return frames

    # ---- grouping of knowledge (counts, names, members)
    def groupings(self, items):
        frames, kb = [], self.kb
        news = [i if isinstance(i, Fact) else i[0] for i in items]
        for f in news:
            if f not in kb or not kb[f].current or kb[f].certainty != CERTAIN or f.tense != "present" or f.neg:
                continue
            # x has 3 apples, y has 4 apples  =>  x and y have 7 apples together
            if f.rel == "HAS" and f.obj.quant == "count" and f.subj.quant == "proper":
                owners = [(g.subj, g.obj.count) for g, _ in kb.facts("HAS", True)
                          if g.obj.quant == "count" and g.obj.words == f.obj.words and g.subj.quant == "proper"
                          and g.tense == "present" and not g.neg]
                if len(owners) > 1:
                    frames.append((Fact("HAS_TOGETHER", group("and", [o for o, _ in owners]),
                                        NP("count", f.obj.words, count=sum(n for _, n in owners),
                                           plural_given=f.obj.plural_given)), CERTAIN,
                                   tuple(g for g, _ in kb.facts("HAS", True) if g.obj.quant == "count"
                                         and g.obj.words == f.obj.words and g.subj in [o for o, _ in owners])))
            # x has an n called y, and an n called z  =>  x has 2 n, called y and z
            if f.rel == "HAS" and f.extra is not None and f.obj.common and not kb[f].unique:
                why = tuple(g for g, m in kb.facts("HAS", True)
                            if g.subj == f.subj and g.obj.common and g.obj.words == f.obj.words
                            and g.extra is not None and g.tense == "present" and not g.neg)
                named = [g.extra for g in why]
                if len(named) > 1:
                    frames.append((Fact("HAS", f.subj, NP("count", f.obj.words, count=len(named)),
                                        group("and", named)), CERTAIN, why))
            # x is an n, y is an n  =>  x and y are n (plural)
            if f.rel == "IS" and f.subj.quant == "proper" and f.obj.common:
                names = []
                for g, m in kb.facts("IS", True):
                    if (g.subj.quant == "proper" and not g.neg and g.obj.common and g.obj.words == f.obj.words
                            and g.tense == "present" and g.subj not in names):
                        names.append(g.subj)
                if len(names) > 1:
                    order = self.groups.setdefault(f.obj.words, [f.subj] + [n for n in names if n != f.subj])
                    order += [n for n in names if n not in order]
                    frames.append((Fact("IS", group("and", [n for n in order if n in names]),
                                        NP("plural", f.obj.words)), CERTAIN,
                                   tuple(g for g, _ in kb.facts("IS", True) if g.subj in names and not g.neg
                                         and g.obj.common and g.obj.words == f.obj.words and g.tense == "present")))
        # once a group sentence is written, its single sentences are not
        done, result = set(), []
        for f, c, why in frames:
            if f in done or not self.learn(f, c, because=why):
                continue
            done.add(f)
            result.append((f, c))
            for g, m in kb.facts(f.rel):            # a bigger group replaces the smaller one
                if g != f and is_group(g) and group_key(g) == group_key(f):
                    m.current = False
        return result

    def render(self, frames):
        """Write the frames as (kind, sentence). Sentences that differ in one noun phrase only are joined
        ("A parent and a child are part of every family"); single sentences that a grouped one already
        says ("x has 2 n, called y and z") are left out."""
        covered = {(f.subj, f.obj.words) for f, *_ in frames if isinstance(f, Fact) and f.rel == "HAS"
                   and f.obj.quant == "count" and f.extra is not None}
        items, answered = [], False
        for fr in frames:
            if fr[0] == "msg":
                items.append(["msg", self.g.messages[fr[1]], None, fr[1] + "_note"])
                answered = fr[1] == "answered"
                continue
            f, c = fr[0], fr[1]
            if f.rel == "HAS" and f.extra is not None and f.obj.common and (f.subj, f.obj.words) in covered:
                continue
            if len(fr) == 2:
                f = self.with_siblings(f, c)
            k = fr[2] if len(fr) > 2 else self.first_fit(f)
            kind = "answered" if answered else self.kind(f, c)
            answered = False
            if k is None:
                items.append(["msg", f"({f})", None, "error"])
                continue
            for it in items:
                if (it[0] is k and it[2] == c and it[3] == kind and kind != "question" and not f.neg
                        and self.join(it, f)):
                    break
            else:
                items.append([k, f, c, kind])
        out = [(kind, f if k == "msg" else
                self.g.write(k, f, CERTAIN if kind == "question" else c, self.forms, self.plurals))
               for k, f, c, kind in items]
        return list(dict.fromkeys(out))

    @staticmethod
    def kind(f, c):
        if f.rel == "IS" and f.obj.quant == "or" and f.subj.quant == "proper":
            return "question"
        return "conclusion" if c == CERTAIN else "assumption"

    # ---- what I know, and why
    @staticmethod
    def about(f, target):
        """Knowledge about a name or a noun: the sentences in which it is the subject
        ("John is part of a family" too: the family has John)."""
        if f.rel == "HAS" and f.obj.quant == "proper" and f.obj.words == target:
            return True
        return f.subj.words == target or any(p.words == target for p in f.subj.parts)

    @staticmethod
    def mentions(f, target):
        nps = [f.subj, f.obj] + ([f.extra] if f.extra is not None else [])
        nps += [p for np in list(nps) for p in np.parts]
        return any(np.words == target for np in nps)

    def target(self, words):
        """A name or a noun as the user typed it; a plural if I learned it, or if its singular is a noun I know."""
        learned = next((s for s, p in self.plurals.items() if p == words), None)
        if learned:
            return learned
        if any(self.mentions(f, words) for f in self.kb):
            return words
        return next((s for s in self.g.singular(words) if any(self.mentions(f, s) for f in self.kb)), words)

    def information(self, words):
        t = self.target(words)
        return [("input" if m.source == "input" else self.kind(f, m.certainty), self.write(f, m.certainty, True))
                for f, m in self.kb.facts() if self.about(f, t) and not f.obj.adj and not is_group(f)]

    def covered(self, f):
        """ "Paul has a parent called John" when "Paul has 2 parents, called John and Anna" is known."""
        return f.rel == "HAS" and f.extra is not None and f.extra.quant == "proper" and any(
            g.obj.quant == "count" and g.obj.words == f.obj.words and f.extra in g.extra.parts
            for g, _ in self.kb.facts("HAS") if g.subj == f.subj and g.extra is not None and g.tense == f.tense)

    def premise(self, p):
        if isinstance(p, tuple):                   # ("alt", fact): said the other way
            f = p[1]
            return self.g.write(self.g.alternative(f), f, CERTAIN, self.forms, self.plurals)
        c = self.kb[p].certainty if p in self.kb else CERTAIN
        if p.rel == "IS" and p.extra is not None:
            p = self.with_siblings(p, c)
        return self.write(p, c, True)

    def justification(self, words):
        """Self-generated knowledge about a name or noun, each with the facts it was concluded from.
        Returns (kind, sentence, [[premise sentence, ...], ...]); several lists mean several ways.
        Conclusions that differ only in "of x" are joined: "Paul is probably a child of John and Anna"."""
        t = self.target(words)
        found, joined = [], {}
        for f, m in self.kb.facts():
            if m.source != "derived" or not m.because or not self.about(f, t) or is_group(f) or self.covered(f):
                continue
            ways = []
            for why in m.because:
                way = [self.premise(p) for p in why]
                if way not in ways:
                    ways.append(way)
            key = None
            if f.rel == "IS" and f.extra is not None and f.extra.quant == "proper":
                key = (f.rel, f.subj, f.obj, f.tense, f.neg, m.certainty)
            if key in joined:
                entry = joined[key]
                entry[0] = replace(entry[0], extra=group("and", list(entry[0].extra.parts or (entry[0].extra,))
                                                          + [f.extra]))
                for i, way in enumerate(ways):
                    if i < len(entry[2]):
                        entry[2][i] += [p for p in way if p not in entry[2][i]]
                    else:
                        entry[2].append(way)
                entry[2][:] = [w for i, w in enumerate(entry[2]) if w not in entry[2][:i]]
                continue
            entry = [f, m.certainty, ways]
            found.append(entry)
            if key:
                joined[key] = entry
        out = []
        for f, c, ways in found:
            kind = self.kind(f, c)
            out.append((kind, self.write(f, CERTAIN if kind == "question" else c), ways))
        return out

    def with_siblings(self, f, c):
        """A conclusion about x and y is said together with the same, earlier ones about x and z:
        "Paul is probably a child of John and Anna"."""
        if f.extra is None or f.extra.quant != "proper":
            return f
        same = [g.extra for g, m in self.kb.facts(f.rel) if m.certainty == c and g.extra is not None
                and g.extra.quant == "proper" and (g.subj, g.obj, g.tense, g.neg) == (f.subj, f.obj, f.tense, f.neg)]
        return replace(f, extra=group("and", same)) if len(same) > 1 and f.extra in same else f

    @staticmethod
    def join(item, f):
        g = item[1]
        if (g.rel, g.tense, g.neg) != (f.rel, f.tense, f.neg):
            return False
        slots = ("subj", "obj", "extra")
        if any((getattr(g, s) is None) != (getattr(f, s) is None) for s in slots):
            return False
        diff = [s for s in slots if getattr(g, s) != getattr(f, s)]
        if len(diff) != 1 or (g.rel == "IS" and diff[0] != "extra"):
            return False
        a, b = getattr(g, diff[0]), getattr(f, diff[0])
        parts = a.parts if a.quant == "and" else (a,)
        if b in parts or b.quant not in ("proper", "indef", "def") \
                or any(p.quant not in ("proper", "indef", "def") or p.cls != b.cls for p in parts):
            return False
        item[1] = replace(g, **{diff[0]: group("and", list(parts) + [b])})
        return True

    def write(self, f, c, statement=False):
        """statement=True: "Alex is a man or a woman." in place of the question."""
        k = next((k for k in self.g.constructions if self.g.fits(k, f)
                  and not (statement and k["pattern"].endswith("?"))), None)
        return self.g.write(k, f, c, self.forms, self.plurals) if k else f"({f})"


def main():
    lang = sys.argv[1] if len(sys.argv) > 1 else "en"
    r = Reasoner(Grammar(Path(__file__).parent / "grammar" / f"{lang}.json"))
    for line in sys.stdin:
        if line.strip():
            for s in r.tell(line):
                print(s)


if __name__ == "__main__":
    main()

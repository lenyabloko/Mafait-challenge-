"""A generic natural-logic reasoner for Menno Mafait's challenge (mafait.org/challenge).

One system for every block, run as one session. The engine holds no words: each
language is a grammar file (grammar/<lang>.json) with determiners, a few structure
words, notification texts and sentence constructions.

  read    sentence -> noun phrases -> facts  IS / HAS / HAS_TOGETHER
          with tense (present/past), negation and certainty (certain/probable)
  reason  generic rules over facts, the same for every language and every noun
  write   facts -> sentences, word by word, with the same constructions used to read
"""
import json, re, sys
from dataclasses import dataclass, field, replace
from pathlib import Path

CERTAIN, PROBABLE = 2, 1


# ================================================================ logic
@dataclass(frozen=True)
class NP:
    quant: str = field(compare=False)   # proper every indef def count plural and or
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


def derive(kb):
    """Apply the generic rules once. Yields (fact, certainty, notes)."""
    U = universals(kb)
    for f, m in kb.facts():
        c = m.certainty
        # Rule 1, inversion: x is an n of y  <=>  y has an n called x  (same tense)
        if (f.rel in ("IS", "HAS") and f.extra is not None and f.extra.quant == "proper"
                and f.subj.quant == "proper" and f.obj.common and not f.neg):
            rel = "HAS" if f.rel == "IS" else "IS"
            yield Fact(rel, f.extra, NP("indef", f.obj.words), f.subj, f.tense), c, None

    for f, m in kb.facts():
        c = m.certainty
        if f.subj.quant != "proper" or not f.obj.common or f.neg or f.tense != "present":
            continue
        for u in U:
            if u.obj.words != f.obj.words:
                continue
            others = [v for v in U if v.subj == u.subj and v.obj.words != u.obj.words]
            if f.rel == "IS":
                # Rule 2, membership: every F has an n, and x is an n  =>  x is part of an F
                yield Fact("HAS", NP("indef", u.subj.words), f.subj), c, None
            # Rules 3 and 4, assumptions from the other members of F (only from certain facts):
            #   x is an n [of y]  =>  x has probably an m   [y is probably an m of x]
            #   x has an n [called y]  =>  x is probably an m   [of y]
            for v in others if c == CERTAIN else []:
                m_np = NP("indef", v.obj.words)
                if f.rel == "IS" and f.extra is None:
                    yield Fact("HAS", f.subj, m_np), PROBABLE, None
                elif f.rel == "IS":
                    yield Fact("IS", f.extra, m_np, f.subj), PROBABLE, None
                elif f.rel == "HAS":
                    yield Fact("IS", f.subj, m_np, f.extra), PROBABLE, None

    # Rule 5, syllogism: every n is an m, and x is (was) an n  =>  x is (was) an m
    for u, um in kb.facts("IS"):
        if u.subj.quant != "every" or u.neg:
            continue
        for f, m in kb.facts("IS"):
            if (f.subj.quant == "proper" and not f.neg and f.obj.common
                    and f.obj.words == u.subj.words):
                yield Fact("IS", f.subj, u.obj, None, f.tense), min(m.certainty, um.certainty), None

    # Rule 6, elimination: x is an a or a b, and x is not an a  =>  x is a b
    for q, qm in kb.facts("IS"):
        if q.subj.quant != "proper" or q.obj.quant != "or":
            continue
        left = [p for p in q.obj.parts if not kb.holds(Fact("IS", q.subj, p, None, q.tense, True))]
        if len(left) == 1:
            yield Fact("IS", q.subj, left[0], None, q.tense), qm.certainty, ("answered", q)


    # Rule 7, exclusive choice: every P is an a or a b  =>  an a is probably not a b,
    # and anyone who is (was) an a is probably not a b
    for u, um in kb.facts("IS", certain=True):
        if u.subj.quant != "every" or u.obj.quant != "or" or u.neg:
            continue
        for a in u.obj.parts:
            for b in u.obj.parts:
                if b == a:
                    continue
                yield Fact("IS", NP("indef", a.words), NP("indef", b.words), neg=True), PROBABLE, None
                for f, m in kb.facts("IS"):
                    if f.subj.quant == "proper" and not f.neg and f.obj.common and f.obj.words == a.words:
                        yield Fact("IS", f.subj, NP("indef", b.words), neg=True), PROBABLE, None


def conflicts(kb, facts):
    """Exclusive "or": every P is an a or a b, so nobody is both an a and a b."""
    for u, _ in kb.facts("IS"):
        if u.subj.quant != "every" or u.obj.quant != "or":
            continue
        words = {p.words for p in u.obj.parts}
        for f in facts:
            if f.rel != "IS" or f.neg or not f.obj.common or f.obj.words not in words:
                continue
            for g in facts + [g for g, _ in kb.facts("IS")]:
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
        words = {self.specific, self.AND, self.OR, self.probable, *self.adjectives.values()}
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
            for slots, state in self._match(c, c["tokens"], toks, {}, {"probable": False, "tense": None}):
                if best is None or c["literals"] > best[0]["literals"]:
                    best = (c, slots, state)
        if best is None:
            return None
        c, slots, state = best
        tense = state["tense"] or "present"
        neg = c.get("fact", {}).get("neg", False)
        facts = [Fact(c["relation"], s, o, slots.get("extra", [None])[0], tense, neg)
                 for s in slots.get("subj", [None]) for o in slots.get("obj", [None])]
        return c, facts, PROBABLE if state["probable"] else CERTAIN

    def _match(self, c, pat, toks, slots, state):
        if not pat:
            if not toks:
                yield slots, state
            return
        slot, typ, opt, lit = pat[0]
        if opt:
            if toks and toks[0].lower() == self.probable:
                yield from self._match(c, pat[1:], toks[1:], slots, {**state, "probable": True})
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

    # ---- writing
    def plural(self, words, plurals):
        return plurals.get(words) or self.messages["unknown_plural"].format(words)

    def write(self, c, f, certainty, forms, plurals):
        toks = c["tokens"]
        out, vals = [], {s: getattr(f, s) for s in ("subj", "obj", "extra")}
        many = lambda np: np is not None and np.quant == "and"
        for i, (slot, typ, opt, lit) in enumerate(toks):
            if opt:
                if certainty == PROBABLE:
                    out.append(self.probable)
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
        if np.quant == "proper":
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

    def learn(self, f, certainty, unique=False):
        m = self.kb.get(f)
        if m is not None and m.current and m.certainty >= certainty:
            return False
        self.kb[f] = Meta(certainty, True, unique or (m.unique if m else False))
        return True

    def first_fit(self, f):
        return next((c for c in self.g.constructions if self.g.fits(c, f)), None)

    def tell(self, sentence):
        parsed = self.g.parse(sentence)
        if parsed is None:
            return [f"(not understood: {sentence.strip()})"]
        source, facts, certainty = parsed

        clash = conflicts(self.kb, facts)
        if clash:
            return [self.g.messages["conflict"], self.write(clash, CERTAIN)]

        for f in facts:
            for np in (f.subj, f.obj):
                if np.quant in self.g.learn_forms and not np.kind and np.form:
                    self.forms[np.quant, np.words] = np.form

        frames = []           # (fact, certainty[, construction]) or ("msg", key), in order
        reoccurred = {f for f in facts if f in self.kb and not self.kb[f].current}
        new = [f for f in facts if self.learn(f, certainty, f.obj.quant == "def")]
        # The same facts, written in every other construction that can express them.
        frames += [(f, certainty, c) for f in new for c in self.g.constructions
                   if c is not source and self.g.fits(c, f)]
        for f in new:
            frames += self.unique_roles(f, f in reoccurred)

        # Conclusions and assumptions: apply the rules until nothing new follows.
        while True:
            derived = [(f, c, note) for f, c, note in derive(self.kb) if self.learn(f, c)]
            if not derived:
                break
            for f, c, note in derived:
                if note and note[0] == "answered":
                    frames.append(("msg", "answered"))
                    frames.append((note[1], self.kb[note[1]].certainty))
                frames.append((f, c))

        frames += self.groupings(new + [fr[0] for fr in frames if isinstance(fr[0], Fact)])
        return self.render(frames)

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
                frames.append((Fact("HAS", y, NP("indef", n), None, "present", True), CERTAIN))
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
                                           plural_given=f.obj.plural_given)), CERTAIN))
            # x has an n called y, and an n called z  =>  x has 2 n, called y and z
            if f.rel == "HAS" and f.extra is not None and f.obj.common and not kb[f].unique:
                named = [g.extra for g, m in kb.facts("HAS", True)
                         if g.subj == f.subj and g.obj.common and g.obj.words == f.obj.words
                         and g.extra is not None and g.tense == "present" and not g.neg]
                if len(named) > 1:
                    frames.append((Fact("HAS", f.subj, NP("count", f.obj.words, count=len(named)),
                                        group("and", named)), CERTAIN))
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
                                        NP("plural", f.obj.words)), CERTAIN))
        # once a group sentence is written, its single sentences are not
        done, result = set(), []
        for fr in frames:
            if fr[0] in done or not self.learn(*fr):
                continue
            done.add(fr[0])
            result.append(fr)
        return result

    def render(self, frames):
        """Write the frames. Sentences that differ in one noun phrase only are joined
        ("A parent and a child are part of every family"); single sentences that a
        grouped one already says ("x has 2 n, called y and z") are left out."""
        covered = {(f.subj, f.obj.words) for f, *_ in frames if isinstance(f, Fact) and f.rel == "HAS"
                   and f.obj.quant == "count" and f.extra is not None}
        items = []
        for fr in frames:
            if fr[0] == "msg":
                items.append(["msg", self.g.messages[fr[1]], None])
                continue
            f, c = fr[0], fr[1]
            if f.rel == "HAS" and f.extra is not None and f.obj.common and (f.subj, f.obj.words) in covered:
                continue
            if len(fr) == 2:
                f = self.with_siblings(f, c)
            k = fr[2] if len(fr) > 2 else self.first_fit(f)
            if k is None:
                items.append(["msg", f"({f})", None])
                continue
            for it in items:
                if it[0] is k and it[2] == c and self.join(it, f):
                    break
            else:
                items.append([k, f, c])
        lines = [f if k == "msg" else self.g.write(k, f, c, self.forms, self.plurals) for k, f, c in items]
        return list(dict.fromkeys(lines))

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
        if len(diff) != 1:
            return False
        a, b = getattr(g, diff[0]), getattr(f, diff[0])
        parts = a.parts if a.quant == "and" else (a,)
        if b in parts or b.quant not in ("proper", "indef", "def") \
                or any(p.quant not in ("proper", "indef", "def") or p.cls != b.cls for p in parts):
            return False
        item[1] = replace(g, **{diff[0]: group("and", list(parts) + [b])})
        return True

    def write(self, f, c):
        k = self.first_fit(f)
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

#!/usr/bin/env python3
"""Generate the spatial word-problem tests and the problem list.

  scripts/generate.py [--kbdir DIR]

Reads scripts/spatial_data.py and writes
  tests/SPnnn_slug.kif.tq       one test per problem
  spatial_word_problems.md      the problems, their formalization and answers

It also checks every problem against the SUMO files the tests load (KB_FILES):
  * every relation, function, class and attribute a problem uses must be
    defined there (problem individuals such as Book1 are exempt);
  * an Object whose class SUMO does not place under SelfConnectedObject or
    Region (most artifacts: SUMO has (subclass Artifact Object) only) gets
    (instance X CorpuscularObject), so that relations whose arguments must be
    self-connected objects (contains, hole, top, bottom) apply to it;
  * an individual used as an argument gets that argument's domain class, for
    example (instance H HoleRegion) for (hole H X).  SUMO's domain declarations
    entail these types, but Sigma-rs uses them only as preconditions (guards).
Each test names the files it needs with the TQ meta-predicate (file F):
Merge.kif and Mid-level-ontology.kif always, the file that defines each SUMO
term the problem uses and the files that define that term's superclasses,
and background.kif when the problem uses one of its rules.

It exits non-zero, writing nothing, when a check fails.
"""
import argparse, os, re, sys, textwrap

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from spatial_data import PROBLEMS  # noqa: E402

KB_FILES = ["Merge.kif", "Mid-level-ontology.kif", "Objects.kif", "Food.kif",
            "Geography.kif", "Transportation.kif", "Economy.kif"]
LOGICAL = {"and", "or", "not", "=>", "<=>", "exists", "forall", "equal"}
TOKEN = re.compile(r'\(|\)|"[^"]*"|[^\s()]+')


def parse(text):
    """Parse one KIF form into nested lists of strings."""
    toks = TOKEN.findall(text)
    pos = 0

    def form():
        nonlocal pos
        t = toks[pos]; pos += 1
        if t != "(":
            return t
        out = []
        while toks[pos] != ")":
            out.append(form())
        pos += 1
        return out
    f = form()
    if pos != len(toks):
        raise ValueError(f"trailing text in {text!r}")
    return f


def fmt(node, indent=0):
    """SUMO layout: each nested form but a quantifier's variable list starts a
    new line two spaces in; atoms and closing parens stay on the current line."""
    if not isinstance(node, list):
        return node
    out = "(" + (fmt(node[0], indent) if node else "")
    for i, el in enumerate(node[1:], 1):
        if isinstance(el, list) and not (i == 1 and node[0] in ("exists", "forall")):
            out += "\n" + "  " * (indent + 1) + fmt(el, indent + 1)
        elif isinstance(el, list):
            out += " " + fmt(el, indent + 1)
        else:
            out += " " + el
    return out + ")"


class KB:
    def __init__(self, kbdir):
        self.terms, self.sup, self.domain, self.file = set(), {}, {}, {}
        decl = re.compile(r"^\((instance|subclass|subrelation|subAttribute|domain|range|domainSubclass)"
                          r" ([A-Za-z0-9_-]+) ([A-Za-z0-9_-]+)", re.M)
        dom = re.compile(r"^\(domain ([A-Za-z0-9_-]+) ([0-9]+) ([A-Za-z0-9_-]+)\)", re.M)
        for f in KB_FILES:
            text = open(os.path.join(kbdir, f), encoding="utf-8", errors="replace").read()
            for m in decl.finditer(text):
                self.terms.add(m.group(2))
                self.file.setdefault(m.group(2), f)
                if m.group(1) == "subclass":
                    self.sup.setdefault(m.group(2), set()).add(m.group(3))
            for m in dom.finditer(text):
                self.domain[(m.group(1), int(m.group(2)))] = m.group(3)

    def is_class(self, c):
        return c in self.sup

    def supers(self, c):
        seen, todo = set(), [c]
        while todo:
            for s in self.sup.get(todo.pop(), ()):
                if s not in seen:
                    seen.add(s); todo.append(s)
        return seen


def sumo_symbols(node, out):
    """Collect the symbols in SUMO positions: heads, instance classes, attributes."""
    if not isinstance(node, list) or not node:
        return
    head = node[0]
    if isinstance(head, str) and head not in LOGICAL:
        out.add(head)
    if head in ("exists", "forall"):
        sumo_symbols(node[2], out)
        return
    if head == "instance" and len(node) == 3 and isinstance(node[2], str):
        out.add(node[2])
    if head == "orientation" and len(node) == 4 and isinstance(node[3], str):
        out.add(node[3])
    if head == "attribute" and len(node) == 3 and isinstance(node[2], str):
        out.add(node[2])
    for el in node[1:]:
        sumo_symbols(el, out)


BASE_FILES = ["Merge.kif", "Mid-level-ontology.kif"]


def needed_files(p, kb):
    """The (file F) list for problem p, in KB_FILES order."""
    forms = [parse(f) for f in p["facts"] if not f.startswith(";;")] + [parse(p["query"])]
    used = set()
    for f in forms:
        sumo_symbols(f, used)
    files = set(BASE_FILES)
    for t in used:
        for c in {t} | kb.supers(t):
            if c in kb.file:
                files.add(kb.file[c])
    out = [f for f in KB_FILES if f in files]
    return out + (["background.kif"] if p["rules"] else [])


def check_and_type(p, kb):
    """Return (errors, extra typing facts) for problem p."""
    errors, extra = [], []
    forms = [parse(f) for f in p["facts"] if not f.startswith(";;")] + [parse(p["query"])]
    used = set()
    for f in forms:
        sumo_symbols(f, used)
    for s in sorted(used):
        if not s.startswith("?") and s not in kb.terms:
            errors.append(f"SP{p['n']:03d}: {s} is not a SUMO term in {', '.join(KB_FILES)}")
    # The classes each problem individual is known to belong to.
    known = {}
    for f in forms[:-1]:
        if isinstance(f, list) and f[0] == "instance" and kb.is_class(f[2]):
            known.setdefault(f[1], set()).update(kb.supers(f[2]) | {f[2]})
    for x, classes in list(known.items()):
        if "Collection" in classes:
            errors.append(f"SP{p['n']:03d}: {x} is a Collection, not a physical object")
        elif "Object" in classes and not classes & {"SelfConnectedObject", "Region"}:
            extra.append(f"(instance {x} CorpuscularObject)")
            classes.update(kb.supers("CorpuscularObject") | {"CorpuscularObject"})
    # SUMO's domain declarations type the arguments of a ground fact; Sigma-rs
    # reads them only as preconditions, so state the types they imply.
    for f in forms[:-1]:
        if not (isinstance(f, list) and f and f[0] not in LOGICAL and f[0] != "instance"):
            continue
        for i, arg in enumerate(f[1:], 1):
            c = kb.domain.get((f[0], i))
            if c is None or not isinstance(arg, str) or arg.startswith("?") or arg in kb.terms:
                continue
            classes = known.setdefault(arg, set())
            if c not in classes:
                extra.append(f"(instance {arg} {c})")
                classes.update(kb.supers(c) | {c})
    return errors, extra


def wrap(text, prefix=";; "):
    return "\n".join(textwrap.wrap(text, 80 - len(prefix), initial_indent=prefix,
                                   subsequent_indent=prefix))


def tq_text(p, extra, files):
    sid = f"SP{p['n']:03d}"
    lines = [f";; Spatial word problem {sid} ({p['slug']}), from spatial_word_problems.md.",
             wrap("Problem: " + p["text"]),
             wrap("Expected answer: " + p["answer"])]
    if p["rules"]:
        lines.append(wrap("Background rules (background.kif): " + ", ".join(p["rules"])))
    if p["sumo"]:
        lines.append(wrap("SUMO axioms used: " + "; ".join(p["sumo"])))
    lines += [";; Generated by scripts/generate.py from scripts/spatial_data.py; edit that file.",
              f"(note {sid}_{p['slug']})", "(category SpatialWordProblems)", "(time 60)"]
    lines += [f"(file {f})" for f in files] + [""]
    for f in p["facts"]:
        lines.append(f if f.startswith(";;") else fmt(parse(f)))
    if extra:
        lines.append(";; Types SUMO leaves implicit: an artifact is a CorpuscularObject (SUMO")
        lines.append(";; has only (subclass Artifact Object)), and an argument has its relation's")
        lines.append(";; domain class (Sigma-rs reads domains only as preconditions).")
        lines += extra
    lines += ["", "(query", "  " + fmt(parse(p["query"]), 1) + ")", "", "(answer yes)", ""]
    return "\n".join(lines)


def md_text(problems):
    out = ["# Spatial word problems", "",
           "One hundred everyday spatial reasoning problems, each formalized in SUMO",
           "(SUO-KIF) as a test in `tests/`.  This file is generated by",
           "`scripts/generate.py` from `scripts/spatial_data.py`.", "",
           "Each test states the problem's facts, adds the types SUMO leaves implicit",
           "(an artifact is a `CorpuscularObject`; an argument belongs to its relation's",
           "domain class), and asks a conjecture that is true of the expected answer.",
           "`SBnn` names a rule of `background.kif`.", ""]
    cat = None
    for p in problems:
        if p["cat"] != cat:
            cat = p["cat"]
            out += [f"## {cat}", ""]
        out += [f"### SP{p['n']:03d} {p['slug']}", "", p["text"], "",
                f"**Answer:** {p['answer']}", "", "```", fmt(parse(p["query"])), "```", ""]
        used = []
        if p["rules"]:
            used.append("background rules " + ", ".join(p["rules"]))
        if p["sumo"]:
            used.append("SUMO: " + "; ".join(p["sumo"]))
        if used:
            out += ["Uses " + "; ".join(used) + ".", ""]
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--kbdir", default=os.environ.get("KBDIR", os.path.expanduser("~/workspace/sumo")))
    args = ap.parse_args()
    kb = KB(args.kbdir)
    nums = [p["n"] for p in PROBLEMS]
    errors = [] if nums == list(range(1, len(nums) + 1)) else ["problem numbers are not 1..N in order"]
    typed = {}
    for p in PROBLEMS:
        e, extra = check_and_type(p, kb)
        errors += e
        typed[p["n"]] = extra
    if errors:
        print("\n".join(errors), file=sys.stderr)
        sys.exit(1)
    tdir = os.path.join(ROOT, "tests")
    os.makedirs(tdir, exist_ok=True)
    for old in os.listdir(tdir):
        if old.endswith(".kif.tq"):
            os.remove(os.path.join(tdir, old))
    for p in PROBLEMS:
        with open(os.path.join(tdir, f"SP{p['n']:03d}_{p['slug']}.kif.tq"), "w") as fh:
            fh.write(tq_text(p, typed[p["n"]], needed_files(p, kb)))
    with open(os.path.join(ROOT, "spatial_word_problems.md"), "w") as fh:
        fh.write(md_text(PROBLEMS))
    print(f"wrote {len(PROBLEMS)} tests to tests/ and spatial_word_problems.md")


if __name__ == "__main__":
    main()

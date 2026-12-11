#!/usr/bin/env python3
"""Fill the results section of report.md from a run's CSV.

  scripts/report.py [results/results.csv [results/fullkb.csv]]

Replaces the text between the markers
  <!-- results:start -->  and  <!-- results:end -->
in report.md with tables built from the CSV that scripts/run_tests.sh writes
(test,backend,status,seconds) and the problem table in scripts/spatial_data.py.
The optional second CSV is a FULLKB=1 run (no SInE selection) of the problems
some prover did not prove; it adds a table comparing the two.
Everything outside the markers is left as written.
"""
import collections, csv, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from spatial_data import PROBLEMS  # noqa: E402

PROVERS = [("embedded", "Vampire (embedded)"), ("e", "E"), ("native", "SUPr")]
START, END = "<!-- results:start -->", "<!-- results:end -->"
SHORT = {"Theorem": "Thm", "Timeout": "T/O", "GaveUp": "GaveUp",
         "CounterSatisfiable": "CSat", "Hang": "Hang", "Error": "Error"}


def cell(r):
    if r is None:
        return "-"
    s = SHORT.get(r["status"], r["status"])
    return f"{s} {float(r['seconds']):.1f}s" if r["status"] == "Theorem" else s


def fullkb_table(res, full_rows):
    full = collections.defaultdict(dict)
    for r in full_rows:
        full[r["test"]][r["backend"]] = r
    out = ["### The same problems without axiom selection", "",
           "Each problem that some prover did not prove, run again with `--full-kb`: the",
           "whole knowledge base goes to the prover instead of SInE's selection.  Each cell",
           "shows the result with selection, then without.  The E results without selection",
           "come from E run on Sigma-rs's `--full-kb --keep` TPTP output with Geography.kif's",
           "ternary `connected` axiom removed (see below).", "",
           "| test | " + " | ".join(n for _, n in PROVERS) + " |", "|---|" + "---|" * len(PROVERS)]
    slug = {f"SP{p['n']:03d}": p["slug"] for p in PROBLEMS}
    for t in sorted(full):
        out.append(f"| {t} {slug.get(t, '')} | " + " | ".join(
            f"{cell(res[t].get(b))} / {cell(full[t].get(b))}" for b, _ in PROVERS) + " |")
    return out + [""]


def build(rows, full_rows=None):
    res = collections.defaultdict(dict)
    for r in rows:
        res[r["test"]][r["backend"]] = r
    proved = lambda t, b: res[t].get(b, {}).get("status") == "Theorem"
    ids = [f"SP{p['n']:03d}" for p in PROBLEMS]
    out = []

    out += ["### Overall", "",
            "| prover | proved | not proved | median time of a proof |",
            "|---|---:|---:|---:|"]
    for b, name in PROVERS:
        times = sorted(float(res[t][b]["seconds"]) for t in ids if proved(t, b))
        med = f"{times[len(times) // 2]:.1f} s" if times else "-"
        n = sum(proved(t, b) for t in ids)
        out.append(f"| {name} | {n} | {len(ids) - n} | {med} |")
    any_n = sum(any(proved(t, b) for b, _ in PROVERS) for t in ids)
    all_n = sum(all(proved(t, b) for b, _ in PROVERS) for t in ids)
    out += ["", f"Proved by at least one prover: **{any_n}**.  By all three: **{all_n}**.  "
            f"By none: **{len(ids) - any_n}**.", ""]

    out += ["### Statuses", "",
            "| prover | " + " | ".join(SHORT) + " |", "|---|" + "---:|" * len(SHORT)]
    for b, name in PROVERS:
        c = collections.Counter(res[t].get(b, {}).get("status", "-") for t in ids)
        out.append(f"| {name} | " + " | ".join(str(c.get(s, 0)) for s in SHORT) + " |")
    out += ["", "Thm = Theorem (proved); T/O = Timeout; CSat = CounterSatisfiable (the "
            "prover saturated the selected axioms without a proof, so an axiom the proof "
            "needs was not selected or not translated); GaveUp = stopped incomplete; "
            "Hang = killed after ignoring the time limit.", ""]

    out += ["### By category", "", "| category | problems | " +
            " | ".join(n for _, n in PROVERS) + " |", "|---|---:|" + "---:|" * len(PROVERS)]
    cats = collections.OrderedDict()
    for p in PROBLEMS:
        cats.setdefault(p["cat"], []).append(f"SP{p['n']:03d}")
    for cat, ts in cats.items():
        out.append(f"| {cat} | {len(ts)} | " +
                   " | ".join(str(sum(proved(t, b) for t in ts)) for b, _ in PROVERS) + " |")
    out.append("")

    out += ["### Where the provers disagree", "",
            "| pattern (Vampire, E, SUPr) | problems |", "|---|---|"]
    pats = collections.defaultdict(list)
    for t in ids:
        key = "".join("+" if proved(t, b) else "-" for b, _ in PROVERS)
        pats[key].append(t)
    for key in sorted(pats, key=lambda k: (-k.count("+"), k)):
        label = ", ".join(f"{n} {'yes' if c == '+' else 'no'}" for (_, n), c in zip(PROVERS, key))
        out.append(f"| {label} | {len(pats[key])}: {' '.join(pats[key])} |")
    out.append("")

    if full_rows:
        out += fullkb_table(res, full_rows)

    out += ["### Every test", "", "| test | category | " + " | ".join(n for _, n in PROVERS) +
            " | background rules |", "|---|---|" + "---|" * len(PROVERS) + "---|"]
    for p in PROBLEMS:
        t = f"SP{p['n']:03d}"
        out.append(f"| {t} {p['slug']} | {p['cat']} | " +
                   " | ".join(cell(res[t].get(b)) for b, _ in PROVERS) +
                   f" | {' '.join(p['rules']) or '-'} |")
    out.append("")
    return "\n".join(out)


def main():
    csv_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "results", "results.csv")
    rows = list(csv.DictReader(open(csv_path)))
    full_rows = list(csv.DictReader(open(sys.argv[2]))) if len(sys.argv) > 2 else None
    path = os.path.join(ROOT, "report.md")
    text = open(path).read()
    if START not in text or END not in text:
        sys.exit(f"report.py: {path} has no {START} ... {END} section")
    head, rest = text.split(START, 1)
    _, tail = rest.split(END, 1)
    open(path, "w").write(head + START + "\n" + build(rows, full_rows) + END + tail)
    print(f"report.md: results section rebuilt from {os.path.relpath(csv_path, ROOT)}")


if __name__ == "__main__":
    main()

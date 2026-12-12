# Spatial word problems in SUMO

One hundred everyday spatial reasoning problems, formalized in
[SUMO](https://github.com/ontologyportal/sumo) (SUO-KIF) as Sigma-rs test
queries (`.kif.tq`), and proved with the three theorem provers Sigma-rs can
drive: its embedded Vampire, the E prover, and its native prover SUPr.

The problems cover vertical and horizontal order, compass directions, contact
and proximity, containment, holes (`hole`, `HoleRegion`, `HoleHostFn` and the
`fills` family), substances (`Substance` versus `CorpuscularObject`), parts and
surfaces, and size.  The formalizations use only SUMO's own spatial terms:
`orientation` with `PositionalAttribute`s such as `On`, `Above`, `Left`,
`Inside`, `Near`, `Adjacent` and `Surrounded`; and `SpatialRelation`s such as
`connected`, `meetsSpatially`, `overlapsSpatially`, `contains`, `properlyFills`,
`completelyFills`, `partiallyFills`, `hole`, `covers`, `penetrates`, `between`,
`larger` and `exactlyLocated`.

| file | contents |
|---|---|
| `spatial_word_problems.md` | the 100 problems, their answers and queries (generated) |
| `tests/SPnnn_slug.kif.tq` | one Sigma-rs test per problem (generated) |
| `background.kif` | 21 commonsense rules (SB01-SB22; SB12 removed as inconsistent with SUMO) SUMO lacks, written with SUMO terms only |
| `proposed_sumo_additions.kif` | the new SUMO modeling: the background rules in general form plus new spatial terms (now in SUMO) |
| `proposed_tests/` | checks of the proposed hole types (H1-H6) and fluid layering (L1-L5); H1 and L5 are consistency checks whose queries must not be proved |
| `results/proposed.csv` | the 100 problems run against SUMO alone, which now includes the proposed additions (no `background.kif`) |
| `results/proposed_tests.csv` | the `proposed_tests/` checks, run against SUMO alone |
| `report.md` | results, prover comparison, SUMO and Sigma-rs findings, and advice on new spatial axioms |
| `results/results.csv` | the latest run: test, prover, SZS status, seconds |
| `results/fullkb.csv` | the problems some prover missed, rerun without axiom selection (`FULLKB=1`) |
| `scripts/spatial_data.py` | the problems and their formalizations: **edit this** |
| `scripts/generate.py` | writes the tests and the problem list, and checks every term against SUMO |
| `scripts/run_tests.sh` | builds the knowledge base and runs every test on every prover |
| `scripts/report.py` | rebuilds the results section of `report.md` from a run |
| `update.sh` | regenerates the tests, commits, and pushes to GitHub |

## Running the tests

You need Sigma-rs (`sumo`), a SUMO checkout, and E.

```bash
python3 scripts/generate.py --kbdir ~/workspace/sumo
mkdir -p logs/run
SUMO=sumo KBDIR=~/workspace/sumo EPROVER=eprover LIMIT=60 JOBS=4 LOGDIR=logs/run \
  scripts/run_tests.sh results/results.csv
python3 scripts/report.py --logs logs/run --fullkb-logs logs/fullkb \
  results/results.csv results/fullkb.csv
```

`report.py --logs` checks every proof: one that does not use the negated
conjecture is reported as ContradictoryAxioms (the axioms are inconsistent),
not as proved, and a Theorem with no printed proof (SUPr prints none) is marked
unverified.  `results/fullkb.csv` and `logs/fullkb` come from rerunning the
problems no prover proved with `FULLKB=1 LOGDIR=logs/fullkb`.

`run_tests.sh` loads Merge.kif, Mid-level-ontology.kif, Objects.kif, Food.kif,
Geography.kif, Transportation.kif and Economy.kif with `background.kif`.  An
older Merge.kif's axiom locating contents at their container (stated with
`contains` backwards; see `report.md`) is removed from the copy loaded.  Every test runs
with `--lang fof`: the problems need no arithmetic.  `BACKENDS` chooses the
provers (default `"embedded e native"`); `BACKGROUND=proposed_sumo_additions.kif`
runs the tests with the proposed SUMO additions in place of `background.kif`.

Every test names the files it needs with the TQ meta-predicate `(file F)`:
`Merge.kif` and `Mid-level-ontology.kif`, the SUMO file that defines each term
the test uses (and its superclasses), and `background.kif` (or, in
`proposed_tests/`, `proposed_sumo_additions.kif`) when it needs those rules.
`generate.py` writes these lines.  `run_tests.sh` stops if a test names a file
it does not load, and with `TQFILES=1` runs each test against a knowledge base
of exactly its own files, to check that they are enough.

## Adding tests and refinements

1. Add or change a problem in `scripts/spatial_data.py` (and, if it needs a new
   general rule, in `background.kif`, using SUMO terms only).
2. `python3 scripts/generate.py` checks that every relation, class and attribute
   is a SUMO term, and rewrites `tests/` and `spatial_word_problems.md`.
3. Run the tests and `scripts/report.py` as above.
4. `./update.sh -m "what changed"` commits everything and pushes it to GitHub.

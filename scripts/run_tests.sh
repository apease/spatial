#!/bin/bash
# run_tests.sh -- run the spatial word problems (tests/SP*.kif.tq) through Sigma-rs
# with its embedded Vampire, the E prover and the native SUPr prover.
#
#   scripts/run_tests.sh OUT.csv [TEST.kif.tq ...]
#
# With no tests named, runs every tests/SP*.kif.tq.  Writes one CSV row per test
# and prover: test,backend,status,seconds.  status is the SZS status Sigma-rs
# reports, Hang when the run had to be killed (the prover ignored its time
# limit), or Error.
#
# Environment:
#   SUMO      the sumo executable (default: sumo)
#   KBDIR     the directory holding SUMO's .kif files (default: ~/workspace/sumo)
#   EPROVER   the E executable (default: eprover)
#   DB        the LMDB database to build and use (default: a temporary directory)
#   LIMIT     the prover time limit in seconds (default: 60)
#   JOBS      tests run at the same time (default: 4)
#   BACKENDS  the provers to run (default: "embedded e native"):
#             embedded (Vampire linked into Sigma-rs), e (E), native (SUPr)
#   LANG_TPTP the TPTP dialect (default: fof; the problems need no arithmetic)
#   LOGDIR    if set, each run's output is written to LOGDIR/TEST.BACKEND.log
#   FULLKB    if 1, pass --full-kb: no SInE selection, the whole knowledge base
#             goes to the prover (a diagnostic for selection failures)
#   BACKGROUND the rules file loaded with SUMO (default: background.kif); set it
#             to proposed_sumo_additions.kif to test the proposed SUMO additions
#
# The knowledge base is SUMO's Merge.kif, Mid-level-ontology.kif, Objects.kif,
# Food.kif, Geography.kif and Transportation.kif, plus background.kif.  Merge.kif
# is loaded with one axiom corrected (see report.md): SUMO states
#   (=> (contains ?SMALL ?BIG) (partlyLocated ?SMALL ?BIG))
# but the first argument of contains is the container, so as written the
# container is located in its contents.  The copy loaded here has
#   (=> (contains ?BIG ?SMALL) (partlyLocated ?SMALL ?BIG)).
# A Merge.kif that already has the correction is loaded unchanged.
#
# SIGMA_PINNED_OWNERSHIP_DISABLE=1 is set: without it Sigma-rs's SInE leaves out
# background rules that share no rare symbol with the query.
#
# Each run gets its own copy of the database, so a run killed for ignoring its
# time limit cannot exhaust the LMDB reader table.
set -u
out=${1:?usage: run_tests.sh OUT.csv [TEST.kif.tq ...]}
shift
here=$(cd "$(dirname "$0")/.." && pwd)
SUMO=${SUMO:-sumo}
KBDIR=${KBDIR:-$HOME/workspace/sumo}
EPROVER=${EPROVER:-eprover}
LIMIT=${LIMIT:-60}
JOBS=${JOBS:-4}
BACKENDS=${BACKENDS:-"embedded e native"}
LANG_TPTP=${LANG_TPTP:-fof}
FULLKB=${FULLKB:-0}
BACKGROUND=${BACKGROUND:-$here/background.kif}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
DB=${DB:-$work/spatial.lmdb}

python3 - "$KBDIR/Merge.kif" "$work/Merge.kif" <<'EOF'
import sys
text = open(sys.argv[1], encoding="utf-8", errors="replace").read()
old = "(=>\n  (contains ?SMALL ?BIG)\n  (partlyLocated ?SMALL ?BIG))"
new = "(=>\n  (contains ?BIG ?SMALL)\n  (partlyLocated ?SMALL ?BIG))"
if text.count(old) == 1:
    text = text.replace(old, new)
elif " ".join(new.split()) not in " ".join(text.split()):
    sys.exit("run_tests.sh: the contains/partlyLocated axiom was not found in Merge.kif")
open(sys.argv[2], "w", encoding="utf-8").write(text)
EOF
[ -f "$work/Merge.kif" ] || exit 1

if [ ! -d "$DB" ]; then
  "$SUMO" -q --db "$DB" load -f "$work/Merge.kif" -f "$KBDIR/Mid-level-ontology.kif" \
    -f "$KBDIR/Objects.kif" -f "$KBDIR/Food.kif" -f "$KBDIR/Geography.kif" \
    -f "$KBDIR/Transportation.kif" -f "$BACKGROUND" </dev/null >/dev/null 2>&1 \
    || { echo "run_tests.sh: loading the knowledge base failed" >&2; exit 1; }
fi

[ $# -eq 0 ] && set -- "$here"/tests/SP*.kif.tq

export SUMO DB LIMIT LOGDIR EPROVER LANG_TPTP FULLKB SIGMA_PINNED_OWNERSHIP_DISABLE=1
echo "test,backend,status,seconds" > "$out"
for f in "$@"; do for b in $BACKENDS; do echo "$b $f"; done; done | xargs -P "$JOBS" -L 1 bash -c '
  b=$0 f=$1
  n=$(basename "$f" .kif.tq)
  db=$(mktemp -d); cp "$DB/data.mdb" "$db/"
  full=""; [ "$FULLKB" = 1 ] && full=--full-kb
  s=$(date +%s.%N)
  r=$(timeout -k 10 $((LIMIT + 30)) "$SUMO" -q --ugly --db "$db" test --backend "$b" \
      --eprover "$EPROVER" --lang "$LANG_TPTP" --timeout "$LIMIT" $full "$f" </dev/null 2>&1)
  rc=$?
  e=$(date +%s.%N)
  rm -rf "$db"
  [ -n "${LOGDIR:-}" ] && printf "%s\n" "$r" > "$LOGDIR/$n.$b.log"
  st=$(printf "%s\n" "$r" | grep -oE "SZS status [A-Za-z]+" | head -1 | cut -d" " -f3)
  [ $rc -eq 124 ] && st=Hang
  printf "%s,%s,%s,%.1f\n" "${n%%_*}" "$b" "${st:-Error}" "$(echo "$e - $s" | bc)"' >> "$out"
{ head -n 1 "$out"; tail -n +2 "$out" | sort; } > "$work/sorted.csv" && cp "$work/sorted.csv" "$out"

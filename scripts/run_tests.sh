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
#   TQFILES   if 1, run each test against a knowledge base of exactly the files
#             its (file F) meta-predicates name, instead of the whole set below:
#             a check that those files are enough for the test's answer
#
# Every test names the files it needs with (file F).  Before running, each
# name is checked against the files loaded: SUMO files come from KBDIR,
# background.kif is BACKGROUND (so BACKGROUND=proposed_sumo_additions.kif
# stands in for it), and other names are files of this repository.  A test that
# names a file that is not loaded stops the run.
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

LOADED="Merge.kif Mid-level-ontology.kif Objects.kif Food.kif Geography.kif Transportation.kif"
resolve() {
  case "$1" in
    Merge.kif) echo "$work/Merge.kif" ;;
    background.kif) echo "$BACKGROUND" ;;
    *) if [ -f "$KBDIR/$1" ]; then echo "$KBDIR/$1"; else echo "$here/$1"; fi ;;
  esac
}
files_of() { grep -oE '^\(file [^)]+\)' "$1" | sed 's/^(file //; s/)$//'; }

[ $# -eq 0 ] && set -- "$here"/tests/SP*.kif.tq

TQFILES=${TQFILES:-0}
bad=0
for f in "$@"; do
  for x in $(files_of "$f"); do
    if [ "$TQFILES" = 1 ]; then
      [ -f "$(resolve "$x")" ] || { echo "run_tests.sh: $f: (file $x) not found" >&2; bad=1; }
    else
      case " $LOADED background.kif $(basename "$BACKGROUND") " in
        *" $x "*) ;;
        *) echo "run_tests.sh: $f: (file $x) is not loaded" >&2; bad=1 ;;
      esac
    fi
  done
done
[ $bad = 0 ] || exit 1

load() {
  local db=$1; shift
  local args=()
  for x in "$@"; do args+=(-f "$(resolve "$x")"); done
  "$SUMO" -q --db "$db" load "${args[@]}" </dev/null >/dev/null 2>&1 \
    || { echo "run_tests.sh: loading $* failed" >&2; exit 1; }
}

: > "$work/dbmap"
if [ "$TQFILES" = 1 ]; then
  for f in "$@"; do
    key=$(files_of "$f" | tr '\n' ' ')
    db="$work/tq-$(printf "%s" "$key" | md5sum | cut -c1-12).lmdb"
    [ -d "$db" ] || load "$db" $key
    printf "%s %s\n" "$f" "$db" >> "$work/dbmap"
  done
else
  [ -d "$DB" ] || load "$DB" $LOADED background.kif
  for f in "$@"; do printf "%s %s\n" "$f" "$DB" >> "$work/dbmap"; done
fi

export SUMO LIMIT LOGDIR EPROVER LANG_TPTP FULLKB SIGMA_PINNED_OWNERSHIP_DISABLE=1
echo "test,backend,status,seconds" > "$out"
while read -r f kbdb; do for b in $BACKENDS; do echo "$b $f $kbdb"; done; done < "$work/dbmap" |
  xargs -P "$JOBS" -L 1 bash -c '
  b=$0 f=$1 kbdb=$2
  n=$(basename "$f" .kif.tq)
  db=$(mktemp -d); cp "$kbdb/data.mdb" "$db/"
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

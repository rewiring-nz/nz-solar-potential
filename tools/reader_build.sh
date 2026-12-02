#!/bin/bash
# Read then build each named region with the line reader leading.
#
#   tools/reader_build.sh "<region> <region> ..."
#
# One region at a time: tools/line_reader_faces.py writes the reader's faces
# to data/student_faces, then src/run_district_build.sh --force builds the
# region from them. The switches are the reader-led recipe of the 1 Dec
# district rebuild (BACKLOG.md, "Roof lines"): the round switches and the
# surveyed outline as the reader's edge for the read, v89's build switches
# plus the reader-build ones for the build.
#
# RESUMABLE. A region that built with no failed stage leaves a marker in
# $READER_DONE_DIR (default ~/dr_done) and is skipped on the next run, so a
# spot stop costs the region in hand and nothing else. Every region's v89
# layout is copied to ~/v89_layouts/<region>/ before anything is rebuilt, for
# before/after renders.
#
# READER_IDS_FILE=<file of building ids> reads only those buildings again
# (one region at a time) and builds the whole region.
#
# The same script runs on the build VM and on each clone of a split run
# (tools/split_reader.sh), so one machine and many build the same thing.
set -u
cd "$(dirname "$0")/.."
REGIONS=${1:?regions, space separated}
DONE=${READER_DONE_DIR:-$HOME/dr_done}
LOGS=${READER_LOG_DIR:-$HOME}
MODEL=${SOLAR_LINE_READER_MODEL:-$PWD/data/models/L_all.pt}
JOBS=${READER_JOBS:-15}
[ -f "$MODEL" ] || { echo "no reader model at $MODEL"; exit 1; }
mkdir -p "$DONE"
for r in $REGIONS; do
  mkdir -p "$HOME/v89_layouts/$r"
  [ -f "$HOME/v89_layouts/$r/panel_layouts.geojson" ] || \
    cp "data/regions/$r/panel_layouts.geojson" "data/regions/$r/image_shift.json" "$HOME/v89_layouts/$r/" 2>/dev/null
done
export SOLAR_LINE_READER=graph SOLAR_LINES_ARCH=vitb14 SOLAR_LINE_READER_MODEL="$MODEL" \
  SOLAR_LINE_STRAIGHT=1 SOLAR_LINE_PLANES=1 SOLAR_LINE_EDGE_FIT=1 SOLAR_ST_KEEP_EDGE=1 \
  SOLAR_LINE_READER_SURVEY_EDGE=1
export SOLAR_POINT_MERGE_LOOSE=1 SOLAR_ROOF_EDGE=survey SOLAR_POINT_GAP_SEAMS=1 \
  SOLAR_READ_MAIN_PLANE=1 SOLAR_KEEP_READ_FACES=1 SOLAR_STUDENT_LEADS=1 SOLAR_KEEP_UNREAD_FACE=1
left=0
for r in $REGIONS; do
  # A locality id holds slashes (<council>/<town>/<suburb>): markers and logs
  # take its flat form, as src/region_ids.file_slug does. With the id itself
  # the log's folder did not exist, so the redirect failed and the build
  # never ran (caught on the 2 Dec 2026 clones before their read ended).
  s=$(printf '%s' "$r" | sed 's|/|__|g')
  [ -f "$DONE/$s" ] && continue
  # the moment this region starts, for a caller that packs what it wrote
  [ -n "${READER_REGION_START:-}" ] && touch "$READER_REGION_START"
  if [ -f "${READER_FACES_DIR:-/nonexistent}/$s" ]; then
    # the read was done before and its faces put back (a clone relaunched
    # after a preemption: tools/split_reader.sh): build only
    echo "=== $r read before: faces restored, not read again ==="
  else
  echo "=== $r reading $(date -u +%FT%TZ) ==="
  if [ -n "${READER_IDS_FILE:-}" ]; then
    # Only the listed buildings are read again (one id a line), and their
    # old faces go first: a building whose inputs changed (a newer surface
    # from src/merge_surfaces.py) must not keep the reading of what stood
    # there before. Every other building keeps the reading it has.
    IDS=$(tr -s ' \n' ' ' < "$READER_IDS_FILE")
    for i in $IDS; do rm -f "data/student_faces/$i.json"; done
    # shellcheck disable=SC2086
    .venv/bin/python tools/line_reader_faces.py "$r" --ids $IDS --out data/student_faces --jobs "$JOBS" 2>&1 \
      | grep -v "xFormers\|warn" | tail -2
  else
  .venv/bin/python tools/line_reader_faces.py "$r" --out data/student_faces --jobs "$JOBS" 2>&1 \
    | grep -v "xFormers\|warn" | tail -2
  fi
  [ -n "${READER_AFTER_READ:-}" ] && "$READER_AFTER_READ" "$r"
  fi
  echo "=== $r building $(date -u +%FT%TZ) ==="
  ./src/run_district_build.sh --force --regions "$r" > "$LOGS/dr_build_$s.out" 2>&1
  f=$(grep -c FAILED "$LOGS/dr_build_$s.out")
  echo "=== $r built: $f failed $(date -u +%FT%TZ) ==="
  # A finish step that fails does not stop a build (it needs the network),
  # and the build log stays on the machine. Island Bay and Hillcrest both
  # reached the map's gate with an empty address search this way (2 Dec
  # 2026). The warning is repeated here, and the address step gets one more
  # try followed by the emit that reads it.
  grep "WARN:" "$LOGS/dr_build_$s.out" | sed 's/^ */  /'
  if grep -q "WARN: add_addresses failed" "$LOGS/dr_build_$s.out"; then
    if .venv/bin/python src/run_stage.py add_addresses "$r" >> "$LOGS/dr_build_$s.out" 2>&1 \
       && .venv/bin/python src/run_stage.py emit_region "$r" >> "$LOGS/dr_build_$s.out" 2>&1; then
      echo "  addresses: second try worked, region emitted again"
    else
      echo "  ADDRESSES STILL MISSING for $r: run add_addresses and emit_region before the combine"
    fi
  fi
  if [ "$f" = 0 ] && grep -q "=== complete" "$LOGS/dr_build_$s.out"; then
    touch "$DONE/$s"
    [ -n "${READER_AFTER_REGION:-}" ] && "$READER_AFTER_REGION" "$r"
  else
    left=$((left + 1))
  fi
done
echo "=== pass over: $left region(s) not built $(date -u +%FT%TZ) ==="
[ "$left" = 0 ]

#!/bin/bash
# Keep, and put back, what a build wrote for named regions.
#
#   tools/keep_regions.sh save    <label> "<region> <region> ..."
#   tools/keep_regions.sh restore <label>
#   tools/keep_regions.sh list
#
# THE RULE. A test build of regions that are on the live map saves them first
# and restores them before the next combine that is to be published.
#
# THE REASON. A build overwrites data/regions/<r> and data/out/<r>, and the
# combine publishes whatever is on disk. On 2 Dec 2026 the Queenstown basin
# was rebuilt with an unreviewed switch; only the layouts had been kept, so
# putting the 11 regions back for a release meant rebuilding them (1.9 VM
# hours) instead of copying them.
#
# WHAT IS KEPT. Per region: everything under data/out/<r> (what the combine
# reads), and from data/regions/<r> every file the build writes, which is
# everything except the fetched inputs (rasters, outlines, tile lists). The
# reader's faces under data/student_faces are inputs to a build, not outputs,
# and are left alone. Copies go to ~/kept_regions/<label>/.
set -u -o pipefail
cd "$(dirname "$0")/.."
KEPT=${KEEP_DIR:-$HOME/kept_regions}
INPUTS='--exclude=*_mosaic.tif --exclude=*_footprints --exclude=building_outlines*.geojson --exclude=pointcloud_tiles.txt --exclude=locality.json --exclude=survey_pins.json --exclude=display_tiles --exclude=previous_imagery --exclude=dsm_points_survey.tif'
# A build is running when a shell is running one of the build scripts. The
# pattern is anchored to the start of the command line: an unanchored one
# also matched the ssh command that called this script with "reader_build"
# somewhere in its text, and refused a save on an idle VM (2 Dec 2026).
building() { pgrep -f '^(/usr)?(/bin/)?(ba)?sh ([^ ]*/)?(run_district_build|reader_build)\.sh' > /dev/null; }
cmd=${1:-}; LABEL=${2:-}
case "$cmd" in
  save)
    # regions given as separate words are all kept: a save that took only the
    # first word kept one region of three and said nothing (3 Dec 2026)
    [ $# -ge 3 ] || { echo "regions, space separated"; exit 2; }
    shift 2; REGIONS="$*"
    [ -n "$LABEL" ] || { sed -n '2,6p' "$0"; exit 2; }
    [ -e "$KEPT/$LABEL" ] && { echo "$KEPT/$LABEL exists: a kept copy is never overwritten"; exit 1; }
    building && { echo "a build is running: its regions are half written"; exit 1; }
    for r in $REGIONS; do
      [ -d "data/out/$r" ] || { echo "no data/out/$r: nothing built to keep"; exit 1; }
    done
    for r in $REGIONS; do
      mkdir -p "$KEPT/$LABEL/out/$r" "$KEPT/$LABEL/regions/$r"
      # tar, not rsync: the build VM has no rsync (2 Dec 2026)
      tar -C "data/out/$r" -cf - . | tar -C "$KEPT/$LABEL/out/$r" -xf - || exit 1
      # shellcheck disable=SC2086
      tar -C "data/regions/$r" $INPUTS -cf - . | tar -C "$KEPT/$LABEL/regions/$r" -xf - || exit 1
      echo "$r" >> "$KEPT/$LABEL/regions.txt"
    done
    git rev-parse HEAD > "$KEPT/$LABEL/commit.txt" 2>/dev/null
    echo "kept $(wc -l < "$KEPT/$LABEL/regions.txt" | tr -d ' ') region(s) as $LABEL ($(du -sh "$KEPT/$LABEL" | cut -f1))"
    ;;
  restore)
    [ -f "$KEPT/$LABEL/regions.txt" ] || { echo "no kept copy $LABEL in $KEPT"; exit 1; }
    building && { echo "a build is running: restore afterwards"; exit 1; }
    while read -r r; do
      # data/out/<r> is replaced whole, so a file the later build added does
      # not survive; data/regions/<r> is overlaid, its inputs untouched
      rm -rf "data/out/$r.restoring" && mkdir -p "data/out/$r.restoring" \
        && tar -C "$KEPT/$LABEL/out/$r" -cf - . | tar -C "data/out/$r.restoring" -xf - \
        && rm -rf "data/out/$r" && mv "data/out/$r.restoring" "data/out/$r" || exit 1
      tar -C "$KEPT/$LABEL/regions/$r" -cf - . | tar -C "data/regions/$r" -xf - || exit 1
      echo "restored $r"
    done < "$KEPT/$LABEL/regions.txt"
    echo "next: src/combine_regions.py, then the deploy gate"
    ;;
  list)
    for d in "$KEPT"/*/; do
      [ -f "$d/regions.txt" ] && echo "$(basename "$d"): $(wc -l < "$d/regions.txt" | tr -d ' ') region(s), commit $(cut -c1-8 "$d/commit.txt" 2>/dev/null)"
    done
    ;;
  *) sed -n '2,6p' "$0"; exit 2 ;;
esac

#!/bin/bash
# A reader-led rebuild split over clones of the build VM.
#
#   tools/split_reader.sh launch  <tag> "<regions for clone 1>" "<regions for clone 2>" ...
#   tools/split_reader.sh status  <tag>
#   tools/split_reader.sh collect <tag>          # on the build VM
#
# WHY. One 16-core machine reads and builds about two regions an hour (14 of
# the district's 35 regions in 7.5 h on 30 Nov); the reader is about 60% of
# that. Regions are independent, so N machines take a share each.
#
# HOW. `launch` starts one spot clone per region list through
# tools/vm_start.sh --clone, which holds the limits in data/vm_budget.json
# (clones alive at once, hours each, the month's cap). A clone checks out the
# commit this was launched from, runs tools/reader_build.sh on its regions,
# and after each region uploads every file under data/ that the region's read
# and build wrote to gs://<bucket>/split_<tag>/<clone>/<region>.tar. It
# deletes itself when its list is done. A clone Google takes back loses the
# region in hand only: `status` lists the regions with no tar, and a second
# `launch` with those finishes them.
#
# `collect` runs on the build VM (never mid-build): it unpacks every tar over
# the checkout. src/combine_regions.py and the deploy gate follow as for any
# build.
#
# SOLAR_READ_FACE_GRID set at launch is carried to every clone (off when
# unset), so a split run can build with the own-edge panel grid.
# SPLIT_SWITCHES="SOLAR_X=1 SOLAR_Y=0.03" carries any other SOLAR_* switches;
# they are recorded with the launch.
#
# SPLIT_FETCH=1 at launch has each clone fetch its own regions from the open
# stores before it reads them (src/fetch_regions.py, then the input audit; a
# region the audit does not call ok is not built and is named in fetch.out).
# The image then needs no inputs for these regions, a batch is not limited to
# what the build VM's disk holds, and the download divides over the clones.
# The region's tar then also carries its fetched inputs except the photos
# (outlines, locality, pins, surfaces), which the build VM does not hold and
# the merge, roof fit and terrain tiles read. The pins must be committed.
#
# NEEDS the `solar-worker` image (tools/fleet.sh image) taken from a build VM
# that holds the reader model and the regions' inputs.
set -u
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"
BUCKET=${SOLAR_BUCKET:-gs://solar-potential-map-data}
PROJECT=${PROJECT:-solar-potential-map-512020}
cmd=${1:-}; TAG=${2:-}
[ -n "$cmd" ] && [ -n "$TAG" ] || { sed -n '2,7p' "$0"; exit 2; }
case "$TAG" in *[!a-z0-9_]*) echo "tag: lower-case letters, digits and _ only"; exit 2 ;; esac
DEST="$BUCKET/split_$TAG"

make_job() {   # the script a clone runs as j in ~/solar-map
  cat <<EOS
#!/bin/bash
# written by tools/split_reader.sh launch $TAG
set -u
cd ~/solar-map
MD=http://metadata.google.internal/computeMetadata/v1/instance
ME=\$(curl -sf -H "Metadata-Flavor: Google" "\$MD/name")
ZONE=\$(curl -sf -H "Metadata-Flavor: Google" "\$MD/zone" | sed 's|.*/||')
REGIONS=\$(curl -sf -H "Metadata-Flavor: Google" "\$MD/attributes/regions")
# A clone that cannot check out the commit builds nothing: it used to go on
# with the image's own code, and said so only in a log that died with it.
if ! { git fetch -q origin && git checkout -q --detach $COMMIT; } > ~/checkout.out 2>&1; then
  { echo "COULD NOT CHECK OUT $COMMIT on \$ME (image is at \$(git rev-parse --short HEAD)); nothing built"; cat ~/checkout.out; git status --short | head -20; } > ~/reader_build.out
  gcloud storage cp -q ~/reader_build.out "$DEST/\$ME/reader_build.out"
  gcloud compute instances delete "\$ME" --zone "\$ZONE" --quiet
  exit 1
fi
rm -rf ~/dr_done                      # the image's markers belong to the VM it was taken from
cat > ~/after_region.sh <<'EOA'
#!/bin/bash
# THIS REGION'S OWN FILES, as one tar named by the region id's flat form (a
# locality id holds slashes): what the build wrote under data/regions/<r>
# (not the fetched inputs, which the build VM holds), all of data/out/<r>,
# and the reader's faces written or restored since this region started.
# It used to be every file under data/ newer than the clone's first region:
# that carried a failed earlier region's half-built files inside the next
# region's tar, and the clone's own combined map (its image's regions plus
# one), which then replaced the build VM's pmtiles, summaries and snapshot
# on collect.
cd ~/solar-map
s=\$(printf '%s' "\$1" | sed 's|/|__|g')
{ if [ "\${SPLIT_FETCH:-0}" = 1 ]; then
    # fetched here, so the build VM has none of it: everything but the photos
    find "data/regions/\$1" -type f -not -name '*imagery*' -not -path '*_footprints/*' -print0
  else
  find "data/regions/\$1" -type f -newer ~/region_start \\
    -not -name '*_mosaic.tif' -not -path '*_footprints/*' -not -name 'building_outlines.geojson' \\
    -not -name 'pointcloud_tiles.txt' -not -name 'locality.json' -not -name 'survey_pins.json' -print0
  fi
  find "data/out/\$1" -type f -print0
  find data/student_faces -type f -newer ~/region_start -print0
} | tar -cf ~/\$s.tar --null -T - && gcloud storage cp -q ~/\$s.tar "\$SPLIT_DEST/\$s.tar" && rm ~/\$s.tar
EOA
chmod +x ~/after_region.sh
cat > ~/after_read.sh <<'EOA'
#!/bin/bash
# the reader's faces for this region, uploaded when the read ends: the read
# is most of a clone's hours, and a clone taken back during the build would
# otherwise lose it (Somerfield, 2 Dec 2026: five hours, twice)
cd ~/solar-map
s=\$(printf '%s' "\$1" | sed 's|/|__|g')
find data/student_faces -type f -newer ~/region_start -print0 \\
  | tar -cf ~/\$s.faces.tar --null -T - && gcloud storage cp -q ~/\$s.faces.tar "$DEST/faces/\$s.tar" && rm ~/\$s.faces.tar
EOA
chmod +x ~/after_read.sh
touch ~/region_start
# faces a clone before this one read: put back, and the read is skipped
mkdir -p ~/faces_done
for r in \$REGIONS; do
  s=\$(printf '%s' "\$r" | sed 's|/|__|g')
  gcloud storage cp -q "$DEST/faces/\$s.tar" ~/\$s.faces.tar 2>/dev/null \\
    && tar -xmf ~/\$s.faces.tar -C ~/solar-map && touch ~/faces_done/\$s && rm ~/\$s.faces.tar   # -m: restored faces are new files here, so the region's tar takes them
done
export SPLIT_DEST="$DEST/\$ME" READER_AFTER_REGION=\$HOME/after_region.sh \\
  READER_AFTER_READ=\$HOME/after_read.sh READER_FACES_DIR=\$HOME/faces_done \\
  READER_REGION_START=\$HOME/region_start
export SPLIT_FETCH=${SPLIT_FETCH:-0}
if [ "\$SPLIT_FETCH" = 1 ]; then
  # this clone's own inputs, then the audit: only a region it calls ok is built
  .venv/bin/python src/fetch_regions.py \$REGIONS > ~/fetch.out 2>&1
  echo "fetch ended rc=\$? \$(date -u +%FT%TZ)" >> ~/fetch.out
  .venv/bin/python tools/audit_region_inputs.py > ~/audit.out 2>&1
  OK=""
  for r in \$REGIONS; do
    row=\$(grep -F "  \$r " ~/audit.out | head -1)
    case "\$row" in
      *missing*|*PROBLEM*|"") echo "NOT BUILT \$r: \${row:-no audit row}" >> ~/fetch.out ;;
      *" ok"*) OK="\$OK \$r" ;;
      *) echo "NOT BUILT \$r: \$row" >> ~/fetch.out ;;
    esac
  done
  gcloud storage cp -q ~/fetch.out "\$SPLIT_DEST/fetch.out"
  REGIONS=\$OK
  [ -n "\$REGIONS" ] || { gcloud compute instances delete "\$ME" --zone "\$ZONE" --quiet; exit 1; }
fi
# build switches outside the reader-led recipe, as set where launch ran
export SOLAR_READ_FACE_GRID=${SOLAR_READ_FACE_GRID:-0}
${SPLIT_SWITCHES:+export $SPLIT_SWITCHES}
bash tools/reader_build.sh "\$REGIONS" > ~/reader_build.out 2>&1
gcloud storage cp -q ~/reader_build.out "\$SPLIT_DEST/reader_build.out"
# each region's build log: the only record of a step that failed on a clone
for f in ~/dr_build_*.out; do [ -f "\$f" ] && gcloud storage cp -q "\$f" "\$SPLIT_DEST/logs/"; done
tar -C ~/solar-map/data -cf ~/build_logs.tar build_logs 2>/dev/null && gcloud storage cp -q ~/build_logs.tar "\$SPLIT_DEST/logs/build_logs.tar"
gcloud compute instances delete "\$ME" --zone "\$ZONE" --quiet
EOS
}

case "$cmd" in
  launch)
    shift 2
    [ $# -ge 1 ] || { echo "give one region list per clone"; exit 2; }
    [ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "uncommitted changes: a clone builds a pushed commit"; exit 1; }
    # SPLIT_COMMIT builds a pushed commit other than HEAD (a relaunch after
    # the branch moved on) without touching this checkout.
    for sw in ${SPLIT_SWITCHES:-}; do
      case "$sw" in SOLAR_[A-Z0-9_]*=[A-Za-z0-9._-]*) ;; *) echo "SPLIT_SWITCHES: '$sw' is not SOLAR_NAME=value"; exit 2 ;; esac
    done
    COMMIT=$(git rev-parse "${SPLIT_COMMIT:-HEAD}") || exit 1
    git fetch -q origin && [ -n "$(git branch -r --contains "$COMMIT")" ] || { echo "$COMMIT is not pushed: a clone could not check it out"; exit 1; }
    # The launch is recorded in the bucket: status compares these regions
    # with the tars that arrived. A clone Google takes back is deleted and
    # leaves no other trace (Somerfield's, 2 Dec 2026, 20 minutes in).
    STAMP=$(date -u +%Y%m%dT%H%M%SZ)
    REC=$(mktemp); { echo "commit $COMMIT"; echo "switches SOLAR_READ_FACE_GRID=${SOLAR_READ_FACE_GRID:-0} ${SPLIT_SWITCHES:-} SPLIT_FETCH=${SPLIT_FETCH:-0}"; for regions in "$@"; do for r in $regions; do echo "region $r"; done; done; } > "$REC"
    gcloud storage cp -q "$REC" "$DEST/launch_$STAMP.txt" || { echo "could not record the launch in $DEST"; exit 1; }
    rm -f "$REC"
    JOB=$(mktemp); make_job > "$JOB"
    [ "${SPLIT_PRINT_JOB:-0}" = 1 ] && cat "$JOB"
    i=0
    for regions in "$@"; do
      i=$((i + 1))
      # the time in the name: a second launch under one tag does not collide
      # with clones of the first that are still alive
      bash tools/vm_start.sh --clone "split-$(echo "$TAG" | tr _ -)-$i-$(date -u +%H%M%S)" "$regions" tools/clone_startup.sh "$JOB" || { echo "clone $i not started"; exit 2; }
    done
    rm -f "$JOB"
    ;;
  status)
    echo "clones alive:"; gcloud compute instances list --project="$PROJECT" --filter="labels.role=solar-split" \
      --format="table(name,zone.basename(),status,creationTimestamp.date('%H:%M'),metadata.items.regions)"
    echo "regions uploaded:"; gcloud storage ls "$DEST/**.tar" 2>/dev/null | grep -v "/faces/\|/logs/" | sed "s|$DEST/||"
    # launched and not uploaded: still building if its clone is alive above,
    # lost with its clone if not (launch those again)
    DONE=$(gcloud storage ls "$DEST/**.tar" 2>/dev/null | grep -v "/faces/\|/logs/" | sed 's|.*/||; s|\.tar$||')
    echo "launched, no upload yet:"
    gcloud storage cat "$DEST/launch_*.txt" 2>/dev/null | sed -n 's/^region //p' | sort -u | while read -r r; do
      printf '%s\n' "$DONE" | grep -qxF "$(printf '%s' "$r" | sed 's|/|__|g')" || echo "  $r"
    done
    ;;
  collect)
    # anchored to the start of the command line, so the ssh command that
    # runs this is not itself taken for a build (tools/keep_regions.sh)
    pgrep -f '^(/usr)?(/bin/)?(ba)?sh ([^ ]*/)?(run_district_build|reader_build)\.sh' > /dev/null && { echo "a build is running here: collect afterwards"; exit 1; }
    mkdir -p "$HOME/split_$TAG" && gcloud storage cp -q -r "$DEST/*" "$HOME/split_$TAG/" || exit 1
    # A tar is unpacked once. A second collect under the same tag (after a
    # relaunch finished the regions a preempted clone owed) must not unpack
    # the first ones again: what was done to them on this VM since, such as
    # the address step run again, would be overwritten (2 Dec 2026).
    # SPLIT_COLLECT_ALL=1 unpacks every tar regardless.
    SEEN="$HOME/split_$TAG/.collected"; touch "$SEEN"
    n=0; NEW=""
    for t in "$HOME/split_$TAG"/*/*.tar; do
      case "$t" in */faces/*|*/logs/*) continue ;; esac   # a clone's faces and logs are not region outputs
      key="$(basename "$(dirname "$t")")/$(basename "$t")"
      if [ "${SPLIT_COLLECT_ALL:-0}" != 1 ] && grep -qxF "$key" "$SEEN"; then echo "already unpacked: $key"; continue; fi
      tar -xf "$t" -C "$REPO_ROOT" && echo "$key" >> "$SEEN" && n=$((n + 1)) && NEW="$NEW $(basename "$t" .tar | sed 's|__|/|g')" && echo "unpacked $(basename "$(dirname "$t")")/$(basename "$t" .tar | sed 's|__|/|g')"
    done
    # ADDRESSES ARE ADDED HERE, NOT ON THE CLONE. A clone cannot read the
    # LINZ key: it is in Secret Manager, outside a clone's access scopes
    # ("LINZ_API_KEY not set and not readable from Secret Manager", in every
    # clone's build log, Dec 2026), so each region arrived with an empty
    # address search. The build VM can read the key.
    # each new region's own build log, FROM THE CLONE THAT BUILT IT. Every
    # clone's log bundle also holds the logs its disk image carried for every
    # other region; taking a region's log from whichever bundle came last
    # failed Island Bay's acceptance check with another clone's stale
    # open-horizon warning while its own build log was clean (3 Dec 2026).
    for r in $NEW; do
      flat="$(printf '%s' "$r" | sed 's|/|__|g')"
      for t in "$HOME/split_$TAG"/*/"$flat.tar"; do
        lt="$(dirname "$t")/logs/build_logs.tar"
        [ -f "$lt" ] && tar -xf "$lt" -C "$REPO_ROOT/data" "build_logs/$flat.log" 2>/dev/null \
          && echo "build log of $r from $(basename "$(dirname "$t")")"
      done
    done
    for r in $NEW; do
      n_addr=$(.venv/bin/python -c "import json,sys; print(len(json.load(open('data/out/'+sys.argv[1]+'/addresses.json'))))" "$r" 2>/dev/null || echo 0)
      if [ "${n_addr:-0}" = 0 ]; then
        echo "addresses for $r..."
        .venv/bin/python src/run_stage.py add_addresses "$r" > /dev/null 2>&1 \
          && .venv/bin/python src/run_stage.py emit_region "$r" > /dev/null 2>&1 \
          && echo "  $(.venv/bin/python -c "import json,sys; print(len(json.load(open('data/out/'+sys.argv[1]+'/addresses.json'))))" "$r") addresses" \
          || echo "  FAILED: run add_addresses and emit_region for $r by hand"
      fi
    done
    echo "$n region(s) unpacked; next: tools/check_region.py <regions>, src/combine_regions.py, then the deploy gate"
    ;;
  *) sed -n '2,7p' "$0"; exit 2 ;;
esac

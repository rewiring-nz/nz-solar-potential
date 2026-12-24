#!/bin/bash
# Startup script of the GPU machine made by `tools/vm_start.sh --gpu`: train
# the roof-line reader on every fold with one photo encoder and leave the
# models, logs and each fold's unseen-roof maps in the private bucket.
#
# The recipe is run J's (the reader the scorecard's fold models come from):
# typed_set9, the paid-reader roofs and four folds of drawn roofs three times
# each, batch 4, 16 epochs. Only the encoder differs (READER_ARCH, default
# vitl14) and the run's letter (READER_RUN, default W), so a score against J
# measures the encoder and nothing else.
#
# Everything it needs comes from the repository (public) and from
# gs://solar-potential-map-data: the training set, the folds, the DINOv2
# code as cached on the Mac and the encoder's published weights. Results go
# to gs://solar-potential-map-data/gpu-runs/<run>/ after every fold: the
# machine is a spot VM and its disk goes with it. A fold already there is
# skipped, so a machine started again after a preemption carries on.
# The machine powers itself off when the last fold is done.
set -u
exec > /var/log/reader_job.log 2>&1
ARCH=$(curl -sf -H Metadata-Flavor:Google "http://metadata/computeMetadata/v1/instance/attributes/reader-arch" || echo vitl14)
RUN=$(curl -sf -H Metadata-Flavor:Google "http://metadata/computeMetadata/v1/instance/attributes/reader-run" || echo W)
REF=$(curl -sf -H Metadata-Flavor:Google "http://metadata/computeMetadata/v1/instance/attributes/reader-ref" || echo main)
B=gs://solar-potential-map-data
OUT=$B/gpu-runs/$RUN
say() { echo "=== $(date -u +%FT%TZ) $*"; gcloud storage cp -q /var/log/reader_job.log "$OUT/job.log" > /dev/null 2>&1; }
export HOME=/root
for _ in $(seq 60); do nvidia-smi > /dev/null 2>&1 && break; sleep 10; done
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || { say "no GPU: stopping"; poweroff; exit 1; }
PY=$(command -v python3); [ -x /opt/conda/bin/python ] && PY=/opt/conda/bin/python
cd /opt && rm -rf solar-map && git clone -q --depth 1 --branch "$REF" https://github.com/rewiring-nz/nz-solar-potential.git solar-map && cd solar-map \
  || { say "clone failed: stopping"; poweroff; exit 1; }
$PY -m pip install -q scipy shapely rasterio scikit-image pillow pyproj PyMaxflow 2>&1 | tail -2
mkdir -p data/line_set/runs "$HOME/.cache/torch/hub/checkpoints"
gcloud storage rsync -r -q "$B/mac-data/line_set/typed_set9" data/line_set/typed_set9
gcloud storage cp -q "$B/mac-data/line_set/folds.json" data/line_set/folds.json
gcloud storage rsync -r -q "$B/models/facebookresearch_dinov2_main" "$HOME/.cache/torch/hub/facebookresearch_dinov2_main"
W=$HOME/.cache/torch/hub/checkpoints/dinov2_${ARCH}_pretrain.pth
if ! gcloud storage cp -q "$B/models/dinov2_${ARCH}_pretrain.pth" "$W"; then
  # not in the bucket yet: the encoder's published weights from Meta's own host, kept in the bucket for next time
  curl -sSfL -o "$W" "https://dl.fbaipublicfiles.com/dinov2/dinov2_${ARCH}/dinov2_${ARCH}_pretrain.pth" \
    && gcloud storage cp -q "$W" "$B/models/" || { say "no encoder weights: stopping"; poweroff; exit 1; }
fi
say "set: $(ls data/line_set/typed_set9/hand | wc -l) drawn, $(ls data/line_set/typed_set9/vision | wc -l) paid-reader roofs; encoder $ARCH; run $RUN at $(git log --oneline -1)"
R=data/line_set/runs
for k in 0 1 2 3 4; do
  if gcloud storage ls "$OUT/${RUN}_fold$k.done" > /dev/null 2>&1; then say "fold $k done before"; continue; fi
  say "fold $k training"
  SOLAR_LINES_ARCH=$ARCH $PY tools/train_roof_lines.py data/line_set/typed_set9 --train vision --val hand \
    --folds 5 --fold $k --fold-file data/line_set/folds.json --repeat-val-kind 3 --batch 4 --epochs 16 \
    --out $R/${RUN}_fold$k.pt > $R/${RUN}_fold$k.log 2>&1
  grep -q "^best" $R/${RUN}_fold$k.log || { tail -5 $R/${RUN}_fold$k.log; gcloud storage cp -q $R/${RUN}_fold$k.log "$OUT/"; say "fold $k FAILED"; continue; }
  say "fold $k trained: $(grep '^best' $R/${RUN}_fold$k.log); reading its unseen roofs"
  SOLAR_LINES_ARCH=$ARCH SOLAR_LINES_ONLY_FOLD=$k SOLAR_LINES_SET=data/line_set/typed_set9 SOLAR_LINES_FOLDS=data/line_set/folds.json \
    $PY tools/experiments/heldout_maps.py "$R/${RUN}_fold{}.pt" data/line_set/heldout_$RUN > $R/${RUN}_heldout$k.log 2>&1
  gcloud storage cp -q $R/${RUN}_fold$k.pt $R/${RUN}_fold$k.log $R/${RUN}_heldout$k.log "$OUT/"
  gcloud storage rsync -r -q data/line_set/heldout_$RUN "$OUT/heldout_$RUN"
  echo done | gcloud storage cp -q - "$OUT/${RUN}_fold$k.done"
  say "fold $k stored"
done
say "=== complete"
poweroff

#!/usr/bin/env bash
# Long-running jobs, prepared 2026-12-08 and meant to be started by hand (or by Claude on request) AFTER a reboot. Idempotent and resumable: run it again
# after any interruption and it continues. Nothing in it deletes anything.
#   nohup tools/overnight_jobs.sh > /dev/null 2>&1 &          # log: ../uncompressed_HE_samples/overnight_jobs.log
# 1. Copy the example iSyntax files 3 4 5 6 7 8 9 10 11 13 from the Box folder to the local WSL folder ../example_ISYNTAX_files (a file is copied to
#    <name>.part and renamed only when the copy is complete, so a half-copied file is never mistaken for a finished one; a leftover partial file
#    with the final name, such as 4.isyntax after the interrupted first attempt, is simply overwritten).
# 2. Download the largest file of BioImage Archive S-BIAD3807 (Test_265_1417_Slide2_4480_84_604.tif, about 4.6 GB, 27,016 x 50,736 px per the record)
#    over https and over ftp in parallel, each into its own folder, resuming with curl -C -. The watcher (tools/v1_analysis/wait_tiff_then_report.sh) writes
#    ../uncompressed_HE_samples/tags_report_S-BIAD3807_Slide2.txt (+ .log) as soon as one copy is a complete valid uncompressed TIFF, and stops the other
#    download. SlideScape is NOT launched (LAUNCH=0). The unused partial copy in the other folder can be deleted by hand afterwards.
set -u
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"            # .../dregula
REPO="$ROOT/libisyntax"; LOG="$ROOT/uncompressed_HE_samples/overnight_jobs.log"
SRC="$ROOT/iSyntax_DICOM_Conversion_2026/example_isyntax_files"; DST="$ROOT/example_ISYNTAX_files"
N=Test_265_1417_Slide2_4480_84_604.tif; BASE=https://ftp.ebi.ac.uk/biostudies/fire/S-BIAD/807/S-BIAD3807/Files
H="$ROOT/uncompressed_HE_samples/S-BIAD3807_Slide2"; F="$ROOT/uncompressed_HE_samples/S-BIAD3807_Slide2_ftp"
mkdir -p "$H" "$F" "$(dirname "$LOG")"
log() { echo "$(date -Is) $*" >> "$LOG"; }
log "overnight_jobs.sh started (pid $$)"

# ---- 2. downloads and watcher first (network-bound, runs while the Box copy below is disk-bound)
pgrep -f 'curl.*Slide2_4480_84_604' > /dev/null || {
  ( for i in $(seq 1 150); do curl -sS --fail -L -C - -m 900 -o "$H/$N" "$BASE/$N" 2>> "$LOG.https" && { log "https download complete"; break; }; sleep 20; done ) &
  ( for i in $(seq 1 150); do curl -sS -C - -m 900 -o "$F/$N" "ftp://ftp.ebi.ac.uk/biostudies/fire/S-BIAD/807/S-BIAD3807/Files/$N" 2>> "$LOG.ftp" && { log "ftp download complete"; break; }; sleep 20; done ) &
}
pgrep -f 'wait_tiff_then_report.sh.*Slide2' > /dev/null || \
  EXPECT_H=50736 EXPECT_W=27016 MIN_BYTES=4112000000 LAUNCH=0 "$REPO/tools/v1_analysis/wait_tiff_then_report.sh" \
    "$ROOT/uncompressed_HE_samples/tags_report_S-BIAD3807_Slide2.txt" "$H/$N" "$F/$N" > /dev/null 2>&1 &

# ---- 1. copy the example iSyntax files (resume-safe, no deletion)
for n in 3 4 5 6 7 8 9 10 11 13; do
  s="$SRC/$n.isyntax"; d="$DST/$n.isyntax"
  [ -f "$s" ] || { log "source missing: $s"; continue; }
  if [ -f "$d" ] && [ "$(stat -c %s "$s")" = "$(stat -c %s "$d")" ]; then log "$n.isyntax already complete"; continue; fi
  log "copying $n.isyntax ($(stat -c %s "$s") bytes)"
  if cp "$s" "$d.part" && [ "$(stat -c %s "$s")" = "$(stat -c %s "$d.part")" ] && mv -f "$d.part" "$d"; then log "copied $n.isyntax"; else log "COPY FAILED for $n.isyntax"; fi
done
log "copy step finished; waiting for the downloads (background loops and watcher)"
wait
log "overnight_jobs.sh finished"

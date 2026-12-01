#!/usr/bin/env bash
# LINEAR master: one measured gain to the loudness target + a peak limiter, then mux the mix onto
# the rendered picture (video stream copied). A linear gain keeps the ducking and the end-card lift as mixed.
# Usage: bash master.sh <render.mp4> <mix.wav> <final.mp4> [target_LUFS=-14]
set -euo pipefail
VID="$1"; MIX="$2"; OUT="$3"; TARGET="${4:--14}"
measure() { ffmpeg -nostdin -i "$1" -vn -af ebur128=peak=true -f null - 2>&1 | awk '/^ +I:/{i=$2} /^ +Peak:/{p=$2} END{print i, p}'; }
read -r I0 _ <<<"$(measure "$MIX")"
GAIN=$(python3 -c "print(round($TARGET - ($I0), 2))")
TMP="$(mktemp -d)"
for pass in 1 2; do                                     # limiting eats a little loudness: re-measure once and top up
  # limit 0.79 = -2.0 dBFS: AAC adds ~0.7 dB of inter-sample peak
  ffmpeg -nostdin -loglevel error -y -i "$MIX" -af "volume=${GAIN}dB,alimiter=limit=0.79:attack=5:release=60:level=false" -c:a pcm_s24le "$TMP/m.wav"
  read -r I1 _ <<<"$(measure "$TMP/m.wav")"
  [ "$pass" = 1 ] && GAIN=$(python3 -c "print(round($GAIN + ($TARGET) - ($I1), 2))")
done
ffmpeg -nostdin -loglevel error -y -i "$VID" -i "$TMP/m.wav" -map 0:v -map 1:a -c:v copy -c:a aac -b:a 256k -shortest -movflags +faststart "$OUT"
read -r IF PF <<<"$(measure "$OUT")"
echo "mix $I0 LUFS -> gain ${GAIN} dB -> final $IF LUFS, peak $PF dBFS (after AAC): $OUT"
rm -rf "$TMP"

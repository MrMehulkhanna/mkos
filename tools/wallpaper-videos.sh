#!/usr/bin/env bash
# Turns the frames of tools/blender-wallpapers.py into the live wallpapers and their still pictures.
#   tools/wallpaper-videos.sh FRAMES_DIR FRAME_COUNT [scene …]
# Only finished scenes are used. Every video loops without a seam and is made for hardware decoding (H.264, 8 bit).
set -euo pipefail
frames=$1 want=$2; shift 2
out=$(cd "$(dirname "$0")/.." && pwd)/desktop/wallpapers
[ $# -gt 0 ] || set -- $(ls "$frames")
for s in "$@"; do
    have=$(find "$frames/$s" -name '[0-9]*.png' | wc -l)
    [ "$have" -eq "$want" ] || { echo "$s: $have of $want frames, not yet"; continue; }
    colour="scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p"
    for crf in 17 19 21 23 25 27; do                    # the best quality that stays under 12 MB
        nice ffmpeg -v error -y -framerate 30 -i "$frames/$s/%04d.png" -vf "$colour" -an -c:v libx264 -preset slow -crf $crf -g 60 \
            -x264-params "aq-mode=3:aq-strength=0.9:deblock=-1,-1" -profile:v high -level 5.1 \
            -colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv -movflags +faststart "$out/live/live-mk-$s.mp4.new.mp4" </dev/null
        [ "$(stat -c %s "$out/live/live-mk-$s.mp4.new.mp4")" -gt 12000000 ] || break
    done
    mv "$out/live/live-mk-$s.mp4.new.mp4" "$out/live/live-mk-$s.mp4"
    ffmpeg -v error -y -i "$frames/$s/0000.png" -q:v 2 -pix_fmt yuvj444p "$out/mk-$s.jpg" </dev/null
    echo "$s: crf $crf, $(du -h "$out/live/live-mk-$s.mp4" | cut -f1)"
done

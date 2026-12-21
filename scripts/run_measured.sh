#!/bin/sh
# Runs music-maker inside the container and reports time and peak memory.
#   docker compose run --rm --entrypoint sh app /app/scripts/run_measured.sh run SONG --auto
started=$(date +%s)
music-maker "$@" &
run=$!
most=0
while kill -0 $run 2>/dev/null; do
    now=$(awk '$1 == "anon" || $1 == "shmem" { sum += $2 } END { printf "%d", sum / 1048576 }' /sys/fs/cgroup/memory.stat)
    [ "$now" -gt "$most" ] && most=$now
    sleep 1
done
wait $run
code=$?
echo "MEASURED exit $code, $(($(date +%s) - started)) s, peak $most MB without file cache"
exit $code

#!/bin/bash
# Story 5.15. No query or -f: let lastgenre and fetchart skip existing tags.
set -u
here=$(cd -- "$(dirname -- "$0")" && pwd) || exit 1
# A copy run from /tmp on the Pi still uses the original installation.
if [[ $here == /tmp ]]; then
    cd /home/pi/musik || exit 1
else
    cd -- "$here/.." || exit 1
fi
export BEETSDIR="$PWD"
python=${MUSIK_PYTHON:-.venv/bin/python}
limit=${MUSIK_BACKFILL_ATTEMPTS:-20}
delay=${MUSIK_BACKFILL_DELAY:-240}
log=${MUSIK_BACKFILL_LOG:-/tmp/backfill.log}
if [[ ! $limit =~ ^[1-9][0-9]*$ || ! $delay =~ ^[0-9]+$ ]]; then
    echo "Ungültige Versuchsanzahl oder Wartezeit" >&2
    exit 2
fi
attempt_log=$(mktemp) || exit 1
trap 'rm -f -- "$attempt_log"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

backfill_step() {
    local step=$1 i rc
    local -a codes
    for ((i=1; i<=limit; i++)); do
        echo "=== $step Versuch $i/$limit $(date '+%F %T') ==="
        "$python" -m musik.backfill "$step" 2>&1 | tee -a "$log" > "$attempt_log"
        codes=("${PIPESTATUS[@]}")
        rc=${codes[0]}
        if ((codes[1] != 0)); then
            echo "$step Protokollfehler" >&2
            return 1
        fi
        if ((rc == 0)); then
            echo "$step OK $(date '+%T')"
            return 0
        fi
        echo "$step fehlgeschlagen (Exit $rc)" >&2
        tail -3 "$attempt_log" >&2
        # Classify only this attempt. Older lock errors must not turn a
        # configuration or usage error into another four-minute wait.
        if ((i == limit)); then return "$rc"; fi
        if ((rc != 75)) && ! grep -Eiq \
            'database (table )?is locked|temporarily unavailable|timed? out|HTTP (429|503)' "$attempt_log"; then
            return "$rc"
        fi
        sleep "$delay" || return 1
    done
    return 1
}

genre=0
art=0
probe=0
backfill_step lastgenre || genre=$?
backfill_step fetchart || art=$?
# Only execute a probe explicitly selected by the operator.
if [[ -n ${MUSIK_BACKFILL_PROBE:-} ]]; then
    "$python" "$MUSIK_BACKFILL_PROBE" > "$attempt_log" || probe=$?
    head -1 "$attempt_log"
    echo "genre_probe Exit $probe"
fi
echo "=== backfill-retry fertig $(date '+%F %T') lastgenre=$genre fetchart=$art ==="
for rc in "$genre" "$art" "$probe"; do
    if ((rc != 0 && rc != 75)); then exit "$rc"; fi
done
if ((genre || art || probe)); then exit 75; fi
exit 0

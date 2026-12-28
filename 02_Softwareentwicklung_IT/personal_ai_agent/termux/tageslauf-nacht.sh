#!/data/data/com.termux/files/usr/bin/bash
#
# tageslauf-nacht.sh - laesst den Tagesimport auch ohne Oeffnen der App laufen (Issue #519).
#
#   bash termux/tageslauf-nacht.sh --einrichten   wiederkehrenden Auftrag bei Android anmelden
#   bash termux/tageslauf-nacht.sh                der Auftrag selbst (ruft Android auf)
#
# Android weckt den Auftrag etwa alle 6 Stunden. tools/handy/tageslauf.py arbeitet dann nur, wenn der
# Schalter in der App an ist und der Tag noch nicht erledigt ist. Vor 3 Uhr passiert nichts, weil
# WhatsApp seine Sicherung erst nachts gegen 2 Uhr schreibt. Protokoll: hermes_diag/tageslauf.log
# (nur Zahlen). Dieses Skript loescht nichts und beendet keine Prozesse.
set -u

JOB_ID=1902
PERIODE_MS=21600000
HIER="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
PROJEKT="$(dirname "$HIER")"

if [ "${1:-}" = "--einrichten" ]; then
    command -v termux-job-scheduler >/dev/null 2>&1 || { echo "Nachtlauf: termux-job-scheduler fehlt"; exit 3; }
    # Schon angemeldet: nicht neu anmelden, das wuerde die Wartezeit jedes Mal von vorn beginnen.
    if timeout 20 termux-job-scheduler --pending 2>/dev/null | grep -qw "$JOB_ID"; then
        echo "Nachtlauf: schon angemeldet"; exit 0
    fi
    chmod +x "$HIER/tageslauf-nacht.sh" 2>/dev/null      # Android startet das Skript direkt
    if timeout 20 termux-job-scheduler --job-id "$JOB_ID" --script "$HIER/tageslauf-nacht.sh" \
            --period-ms "$PERIODE_MS" --persisted true >/dev/null 2>&1; then
        echo "Nachtlauf: angemeldet"; exit 0
    fi
    echo "Nachtlauf: Anmeldung fehlgeschlagen"; exit 1
fi

[ "$(date +%H)" -lt 3 ] && exit 0
cd "$PROJEKT" || exit 3
exec python -B tools/handy/tageslauf.py --wenn-faellig

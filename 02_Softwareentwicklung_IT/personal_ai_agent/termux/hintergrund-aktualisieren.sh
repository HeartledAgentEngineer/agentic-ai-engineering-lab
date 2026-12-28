#!/data/data/com.termux/files/usr/bin/bash
#
# Hintergrund-Aktualisierung (21.11.2026) — entkoppelt Git-Pull, Übernahmen
# und ggf. TLS-Umstellung vom App-/Widget-Schnellstart.
#
# Aufruf:
#   bash termux/hintergrund-aktualisieren.sh [--abloesen] [--log DATEI] [Projektordner]
#
#   --abloesen     Startet sich selbst ohne --abloesen per setsid (Fallback nohup)
#                  abgekoppelt im Hintergrund und kehrt sofort mit Exit 0 zurück.
#   --log DATEI    Leitet stdout/stderr beim abgelösten Start an DATEI um.
#   Projektordner  Standard ist der Elternordner dieses Skripts.

set -u

_skript="$0"
[ -L "$_skript" ] && _skript="$(readlink "$_skript")"
HIER="$(cd "$(dirname "$_skript")" && pwd)"

ABLOESEN=0
IMMER_TLS_PRUEFEN=0
LOG=""
PROJEKT_ARG=""
while [ $# -gt 0 ]; do
    case "$1" in
        --abloesen) ABLOESEN=1 ;;
        --immer-tls-pruefen) IMMER_TLS_PRUEFEN=1 ;;
        --log)
            shift
            if [ $# -eq 0 ]; then
                echo "hintergrund-aktualisieren: --log braucht eine Datei" >&2
                exit 2
            fi
            LOG="$1"
            ;;
        "") ;;
        *) PROJEKT_ARG="$1" ;;
    esac
    shift
done

if [ -n "$PROJEKT_ARG" ]; then
    PROJEKT="$PROJEKT_ARG"
else
    PROJEKT="$(cd "$HIER/.." && pwd)"
fi

if [ ! -d "$PROJEKT/backend" ]; then
    echo "FEHLER: Projektordner ohne backend/ - PROJEKT='$PROJEKT'"
    exit 1
fi

if [ "$ABLOESEN" = "1" ]; then
    if command -v setsid >/dev/null 2>&1; then
        _loeser=(setsid)
    else
        _loeser=(nohup)
    fi
    _cmd=(bash "$HIER/hintergrund-aktualisieren.sh")
    [ "$IMMER_TLS_PRUEFEN" = "1" ] && _cmd+=(--immer-tls-pruefen)
    [ -n "$LOG" ] && _cmd+=(--log "$LOG")
    _cmd+=("$PROJEKT")
    "${_loeser[@]}" "${_cmd[@]}" >> "${LOG:-/dev/null}" 2>&1 < /dev/null &
    exit 0
fi

# ── Protokoll einrichten (sichtbar über GET /api/laeuft -> Quelle 3) ─────────
BASIS_DL="$HOME/storage/downloads"
[ -d "$BASIS_DL" ] || BASIS_DL="/sdcard/Download"
DIAG="$BASIS_DL/hermes_diag"
if mkdir -p "$DIAG" 2>/dev/null && : >> "$DIAG/hintergrund_update.log" 2>/dev/null; then
    STATUS_LOG="$DIAG/hintergrund_update.log"
else
    STATUS_LOG="$HOME/hintergrund_update.log"
    DIAG="$HOME"
fi

if [ -f "$STATUS_LOG" ] && [ "$(wc -c < "$STATUS_LOG" 2>/dev/null || echo 0)" -gt 204800 ]; then
    tail -n 500 "$STATUS_LOG" > "$STATUS_LOG.neu" 2>/dev/null && mv -f "$STATUS_LOG.neu" "$STATUS_LOG"
fi

protokoll() {
    printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*" >> "$STATUS_LOG" 2>/dev/null || true
}

# ── Selbstheilender Lock gegen doppelte Hintergrundläufe ──────────────────────
_LOCK="$PROJEKT/termux/.hintergrund-update.lock"
_HAELT_LOCK=0
_lock_loesen() {
    [ "$_HAELT_LOCK" = "1" ] && rm -rf "$_LOCK" 2>/dev/null
    _HAELT_LOCK=0
}
trap '_lock_loesen' EXIT INT TERM

_lock_nehmen() {
    if mkdir "$_LOCK" 2>/dev/null; then
        echo "$$" > "$_LOCK/pid" 2>/dev/null
        date +%s > "$_LOCK/zeit" 2>/dev/null
        _HAELT_LOCK=1
        return 0
    fi
    _pid="$(cat "$_LOCK/pid" 2>/dev/null || true)"
    _zeit="$(cat "$_LOCK/zeit" 2>/dev/null || true)"
    _alt=0
    [ -n "$_zeit" ] && _alt=$(( $(date +%s) - _zeit ))
    if [ -z "$_pid" ] || ! kill -0 "$_pid" 2>/dev/null || [ "$_alt" -gt 600 ]; then
        rm -rf "$_LOCK" 2>/dev/null
        if mkdir "$_LOCK" 2>/dev/null; then
            echo "$$" > "$_LOCK/pid" 2>/dev/null
            date +%s > "$_LOCK/zeit" 2>/dev/null
            _HAELT_LOCK=1
            protokoll "Verwaisten Lock übernommen (vorher PID=${_pid:-leer}, Alter=${_alt}s)."
            return 0
        fi
    fi
    return 1
}

if ! _lock_nehmen; then
    protokoll "Hintergrund-Aktualisierung läuft bereits — übersprungen."
    exit 0
fi

protokoll "Hintergrund-Aktualisierung gestartet (Projekt: $PROJEKT)."

HEAD_VORHER="$(git -C "$PROJEKT" rev-parse --short HEAD 2>/dev/null || true)"

_tls_vollstaendig() {
    _ordner="${AGENT_TLS_ORDNER:-$HOME/.agent_tls}"
    for _d in server.crt server.key ca.crt; do
        [ -s "$_ordner/$_d" ] || return 1
    done
    return 0
}
_tls_vorher=0
_tls_vollstaendig && _tls_vorher=1

# 1. Gemeinsame Start-Vorbereitung (Pull + Schlüssel + Dateien + memory.db + pCloud)
#    Bewusst mit --laufend, da der Server parallel bereits läuft oder startet.
if [ -f "$HIER/start-vorbereiten.sh" ]; then
    bash "$HIER/start-vorbereiten.sh" --laufend "$PROJEKT" >> "$STATUS_LOG" 2>&1 || true
else
    protokoll "WARNUNG: $HIER/start-vorbereiten.sh fehlt."
fi

# 1b. Ist-Zustand für die WhatsApp-Automatik ablegen (Issue #604): nur lesend, nur Zahlen und Alter.
#     Ein Fehler oder Hänger darf die Aktualisierung nie aufhalten.
if [ -f "$PROJEKT/tools/handy/whatsapp_bestand.py" ]; then
    if ( cd "$PROJEKT" && timeout 60 python -B tools/handy/whatsapp_bestand.py --diag-ordner "$DIAG" ) \
            > "$DIAG/whatsapp_bestand.txt.neu" 2>/dev/null < /dev/null; then
        mv -f "$DIAG/whatsapp_bestand.txt.neu" "$DIAG/whatsapp_bestand.txt" 2>/dev/null || true
    else
        protokoll "WhatsApp-Bestandsaufnahme nicht vollständig."
    fi
fi

# 2. TLS-Umstellung prüfen — genau dann, wenn start-vorbereiten.sh Zertifikate
#    frisch geholt hat (_tls_vorher=0 -> _tls_nachher=1) oder explizit angefordert.
_tls_nachher=0
_tls_vollstaendig && _tls_nachher=1
if [ -f "$HIER/tls-umstellung.sh" ] && { [ "$IMMER_TLS_PRUEFEN" = "1" ] || { [ "$_tls_vorher" = "0" ] && [ "$_tls_nachher" = "1" ]; }; }; then
    _tls_args=(--abloesen --reload)
    [ -n "$LOG" ] && _tls_args+=(--log "$LOG")
    bash "$HIER/tls-umstellung.sh" "${_tls_args[@]}" >> "$STATUS_LOG" 2>&1 || true
fi

HEAD_NACHHER="$(git -C "$PROJEKT" rev-parse --short HEAD 2>/dev/null || true)"
if [ -n "$HEAD_VORHER" ] && [ -n "$HEAD_NACHHER" ] && [ "$HEAD_VORHER" != "$HEAD_NACHHER" ]; then
    protokoll "Neuer Stand gezogen: $HEAD_VORHER -> $HEAD_NACHHER (Neustart über Update/Widget aktivieren)."
    {
        printf 'vorher=%s\n' "$HEAD_VORHER"
        printf 'nachher=%s\n' "$HEAD_NACHHER"
        printf 'zeit=%s\n' "$(date '+%Y-%m-%dT%H:%M:%S')"
    } > "$DIAG/update_bereit.txt" 2>/dev/null || true
else
    protokoll "Hintergrund-Aktualisierung abgeschlossen (Stand ${HEAD_NACHHER:-unbekannt})."
fi

exit 0

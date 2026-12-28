#!/data/data/com.termux/files/usr/bin/bash
# Nur Vorschläge aus dem expliziten Auftrag. Keine Werkzeuge im Arbeitsbaum.
set -e
umask 077
fehler() {
    printf '%s\n' 'Pi-Auftrag nicht ausführbar.' >&2
    exit 1
}
[[ "$PI_FIX_MODEL" =~ ^[[:alnum:]][[:alnum:]_./:-]*$ ]] || fehler
[[ -n "$OPENROUTER_API_KEY" ]] || fehler
pi_bin=$(type -P pi) || fehler
auftrag=$(head -c 32769)
[[ "$auftrag" =~ [^[:space:]] && $(printf '%s' "$auftrag" | wc -c) -le 32768 ]] || fehler

basis=$(mktemp -d) || fehler
trap 'rm -rf -- "$basis"' EXIT
(
    cd "$basis" || exit 1
    # Keine weiteren Provider, Shell-Startdateien oder lokalen Pi-Einstellungen erben.
    for name in $(compgen -e); do
        case "$name" in
            PATH|PREFIX|LANG|OPENROUTER_API_KEY|SYSTEMROOT|WINDIR) ;;
            *) export -n "$name" || exit 1 ;;
        esac
    done
    export HOME="$PWD" TMPDIR="$PWD" PI_CODING_AGENT_DIR="$PWD/.pi"
    export PI_SKIP_VERSION_CHECK=1
    "$pi_bin" --provider openrouter --model "$PI_FIX_MODEL" --print \
        --no-session --no-tools --no-extensions --no-skills --no-context-files \
        --no-mcp --no-prompt-templates --no-themes \
        --system-prompt 'Erstelle einen konkreten, knappen Patchvorschlag aus dem Auftrag. Bei fehlendem Code benenne die Lücke. Keine Ausführung oder Speicherung behaupten.' \
        <<< "$auftrag"
) > "$basis/antwort" 2>/dev/null || fehler
grep -q '[^[:space:]]' "$basis/antwort" || fehler
# UTF-8 am Kürzungspunkt nicht beschädigen.
python -I -c 'import sys; sys.stdout.buffer.write(sys.stdin.buffer.read(2400).decode("utf-8", "ignore").encode("utf-8"))' < "$basis/antwort" 2>/dev/null || fehler

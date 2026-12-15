#!/usr/bin/env bash
# ==============================================================================
# branch-projekt.sh — PROJEKT-SCHRANKE: passt der Commit zum Branch?
# ==============================================================================
# Regel: ein Issue = ein Branch = ein Projekt (AGENTS.md, „Branches und
# Worktree-Pflicht“). Aufgerufen von .githooks/pre-commit:
#
#     git diff --cached --name-only --no-renames -z | bash branch-projekt.sh <branch>
#
# Eingabe: Branchname als Argument (leer = kein Branch, z. B. detached HEAD),
# Dateiliste NUL-getrennt auf stdin. Zuordnung: branch-projekte.txt im selben
# Ordner wie dieses Skript (Aufbau und Regeln stehen dort).
#
# Exit 0 = passt oder nicht zu prüfen · 1 = Sperre · 2 = Zuordnung fehlt, ist
# unlesbar oder fehlerhaft (leer, unbekannte Steuerzeile, Zeile ohne Pfad oder
# Projektnamen, keine Projektzeile, kein @projektgebunden)
# Jeder andere Exit als 0 und 1 bricht den Commit in pre-commit ab (fail-closed).
#
# Voraussetzung: Bash >= 4.4 (Arrays mit ${var,,}, ${#arr[@]} und ${arr[@]:n}).
# Grenze: Ein Zeilenumbruch in einem Dateinamen wird nicht gesondert behandelt.
# Die Dateiliste kommt NUL-getrennt; Umlaute und Leerzeichen sind damit abgedeckt.
# ==============================================================================
set -u

BRANCH="${1-}"
HIER="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ZUORDNUNG="$HIER/branch-projekte.txt"
MAX_ANZEIGE=20

[[ -z "$BRANCH" ]] && exit 0   # kein Branch (detached HEAD): nichts zuzuordnen

if [[ ! -f "$ZUORDNUNG" || ! -r "$ZUORDNUNG" ]]; then
    echo "  ⚠ PROJEKT-SCHRANKE: Zuordnung fehlt oder ist nicht lesbar: $ZUORDNUNG"
    exit 2
fi

# --- Zuordnung lesen ------------------------------------------------------------
# Eine fehlerhafte Zeile bricht ab: Übergehen würde die Schranke unbemerkt lockern.
fehlerhaft() {  # $1 = Grund
    echo "  ⛔ PROJEKT-SCHRANKE: Zuordnung fehlerhaft: $1"
    echo "     Datei: $ZUORDNUNG"
    exit 2
}

PROJEKTGEBUNDEN=()
UEBERGREIFEND=()
IMMER=()
KUERZEL=()          # Kürzel (klein) ...
KUERZEL_PROJEKT=()  # ... und das Projekt dazu, gleicher Index
PFAD=()             # erlaubter Pfad ...
PFAD_PROJEKT=()     # ... und das Projekt dazu, gleicher Index

while IFS= read -r zeile || [[ -n "$zeile" ]]; do
    zeile="${zeile%%#*}"
    zeile="${zeile//$'\r'/}"
    read -r -a felder <<<"$zeile"
    (( ${#felder[@]} == 0 )) && continue
    case "${felder[0]}" in
        @projektgebunden) PROJEKTGEBUNDEN+=("${felder[@]:1}") ;;
        @uebergreifend)   UEBERGREIFEND+=("${felder[@]:1}") ;;
        @immer)           IMMER+=("${felder[@]:1}") ;;
        @*) fehlerhaft "unbekannte Steuerzeile '${felder[0]}'" ;;
        *)
            (( ${#felder[@]} >= 2 )) || fehlerhaft "Zeile '${felder[0]}' ohne Pfad"
            IFS='|' read -r -a namen <<<"${felder[0]}"
            projekt="${namen[0]-}"
            [[ -n "$projekt" ]] || fehlerhaft "Zeile '${felder[0]}' ohne Projektnamen"
            for k in "${namen[@]}"; do
                [[ -z "$k" ]] && continue
                KUERZEL+=("${k,,}")
                KUERZEL_PROJEKT+=("$projekt")
            done
            for p in "${felder[@]:1}"; do
                PFAD+=("$p")
                PFAD_PROJEKT+=("$projekt")
            done
            ;;
    esac
done < "$ZUORDNUNG"

(( ${#PROJEKTGEBUNDEN[@]} > 0 )) || fehlerhaft "keine Zeile @projektgebunden mit Branch-Typen"
(( ${#PFAD[@]} > 0 )) || fehlerhaft "keine Projektzeile"

# --- Dateiliste lesen (NUL-getrennt: Umlaute und Leerzeichen ohne Git-Quoting) ---
DATEIEN=()
while IFS= read -r -d '' datei || [[ -n "${datei-}" ]]; do
    [[ -n "$datei" ]] && DATEIEN+=("$datei")
done
(( ${#DATEIEN[@]} == 0 )) && exit 0

# --- Hilfsfunktionen --------------------------------------------------------------
enthaelt() {  # $1 = Wert, Rest = Liste
    local wert="$1" e
    shift
    for e in "$@"; do [[ "$e" == "$wert" ]] && return 0; done
    return 1
}

pfad_passt() {  # $1 = Datei, $2 = Muster (mit / am Ende: Ordner, sonst genau diese Datei)
    if [[ "$2" == */ ]]; then
        [[ "$1" == "$2"* ]]
    else
        [[ "$1" == "$2" ]]
    fi
}

ist_immer() {  # $1 = Datei
    local m
    for m in "${IMMER[@]}"; do pfad_passt "$1" "$m" && return 0; done
    return 1
}

projekt_von() {  # $1 = Datei -> setzt TREFFER auf das Projekt mit dem längsten passenden Pfad
    # (leer = keins). Ohne Unterprozess, damit große Commits unter Windows schnell bleiben.
    local i laenge=0
    TREFFER=""
    for i in "${!PFAD[@]}"; do
        if pfad_passt "$1" "${PFAD[$i]}" && (( ${#PFAD[$i]} > laenge )); then
            TREFFER="${PFAD_PROJEKT[$i]}"
            laenge=${#PFAD[$i]}
        fi
    done
}

liste_ausgeben() {  # Zeilen auf stdin, höchstens MAX_ANZEIGE, Rest gezählt
    local n=0 zeile
    while IFS= read -r zeile; do
        n=$((n + 1))
        (( n <= MAX_ANZEIGE )) && echo "       - $zeile"
    done
    (( n > MAX_ANZEIGE )) && echo "       … und $((n - MAX_ANZEIGE)) weitere"
    return 0
}

so_gehts() {
    echo "     So geht es richtig (ein Issue = ein Branch = ein Projekt):"
    echo "       1. Fremde Dateien aus diesem Commit nehmen:  git restore --staged -- <datei>"
    echo "       2. Für das andere Projekt einen eigenen Worktree mit passendem Branch anlegen:"
    echo "          git worktree add C:/Users/<user>/.cisim/wt-<thema> -b <typ>/<projekt>-<kurzname> origin/main"
    echo "       Übergreifende Änderungen (mehrere Projekte, Regeln, CI) laufen auf docs/…, chore/… oder ci/…."
    echo "       Zuordnung und Ausnahmen: .githooks/branch-projekte.txt"
    echo "     (Notfall-Bypass für ausdrückliche Ausnahmen: 'git commit --no-verify')"
}

# --- Branch einordnen ------------------------------------------------------------
TYP=""
REST=""
if [[ "$BRANCH" == */* ]]; then
    TYP="${BRANCH%%/*}"
    TYP="${TYP,,}"
    REST="${BRANCH#*/}"
    REST="${REST,,}"
fi

# R1: übergreifende Branch-Typen werden nicht geprüft
if [[ -n "$TYP" ]] && enthaelt "$TYP" "${UEBERGREIFEND[@]}"; then
    exit 0
fi

# R2: projektgebundener Typ mit bekanntem Kürzel -> nur die Pfade dieses Projekts
PROJEKT=""
if [[ -n "$TYP" ]] && enthaelt "$TYP" "${PROJEKTGEBUNDEN[@]}"; then
    laenge=0
    for i in "${!KUERZEL[@]}"; do
        k="${KUERZEL[$i]}"
        if [[ "$REST" == "$k" || "$REST" == "$k"[-_/]* ]] && (( ${#k} > laenge )); then
            PROJEKT="${KUERZEL_PROJEKT[$i]}"
            laenge=${#k}
        fi
    done
fi

if [[ -n "$PROJEKT" ]]; then
    ERLAUBT=()
    for i in "${!PFAD[@]}"; do
        [[ "${PFAD_PROJEKT[$i]}" == "$PROJEKT" ]] && ERLAUBT+=("${PFAD[$i]}")
    done
    AUSSERHALB=()
    for datei in "${DATEIEN[@]}"; do
        ist_immer "$datei" && continue
        passt=0
        for m in "${ERLAUBT[@]}"; do
            if pfad_passt "$datei" "$m"; then passt=1; break; fi
        done
        (( passt == 0 )) && AUSSERHALB+=("$datei")
    done
    (( ${#AUSSERHALB[@]} == 0 )) && exit 0

    echo "  ⛔ PROJEKT-SCHRANKE: Branch '$BRANCH' gehört zum Projekt '$PROJEKT'."
    echo "     Erlaubt sind nur: ${ERLAUBT[*]}"
    echo "     dazu in jedem Commit die Regeldateien: ${IMMER[*]}"
    echo "     Diese vorgemerkten Dateien liegen außerhalb (${#AUSSERHALB[@]}):"
    printf '%s\n' "${AUSSERHALB[@]}" | liste_ausgeben
    so_gehts
    exit 1
fi

# R3: main, unbekannter Typ oder unbekanntes Kürzel -> höchstens ein Projekt je Commit
GEFUNDEN=()   # Projekte in Reihenfolge des ersten Auftretens
ZEILEN=()     # "[projekt] datei"
for datei in "${DATEIEN[@]}"; do
    ist_immer "$datei" && continue
    projekt_von "$datei"
    p="$TREFFER"
    [[ -z "$p" ]] && continue
    enthaelt "$p" "${GEFUNDEN[@]}" || GEFUNDEN+=("$p")
    ZEILEN+=("[$p] $datei")
done
(( ${#GEFUNDEN[@]} <= 1 )) && exit 0

if [[ "$BRANCH" == "main" ]]; then
    echo "  ⛔ PROJEKT-SCHRANKE: Auf 'main' gilt höchstens ein Projekt je Commit."
else
    echo "  ⛔ PROJEKT-SCHRANKE: Branch '$BRANCH' nennt kein bekanntes Projekt — dann gilt höchstens ein Projekt je Commit."
fi
echo "     Dieser Commit ändert ${#GEFUNDEN[@]} Projekte: ${GEFUNDEN[*]}"
printf '%s\n' "${ZEILEN[@]}" | liste_ausgeben
so_gehts
exit 1

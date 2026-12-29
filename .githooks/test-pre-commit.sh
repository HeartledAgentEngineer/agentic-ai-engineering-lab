#!/usr/bin/env bash
# ==============================================================================
# test-pre-commit.sh — Selbsttest für .githooks/pre-commit (Worktree-/Branch-Gate)
# ==============================================================================
# Aufruf im Repo-Wurzelordner: bash .githooks/test-pre-commit.sh
# Legt ein frisches Temp-Repo samt verknüpften Worktrees an und prüft die Fälle
# F1–F9 (Worktree-/Branch-Schranke, Absender, Prüftor), F10–F27 (PROJEKT-SCHRANKE
# Ende zu Ende über echte Commits, F19/F19b/F22/F23: fehlender oder kaputter
# Prüfstand bricht ab; verschobene Prüfstand-Dateien stellt ein trap zurück),
# E1–E15 und G1–G6 (branch-projekt.sh direkt, ohne Commit),
# P1–P4 (Löschen/Verschieben lösen das Prüftor aus; git diff-/git var-Fehler
# brechen ab; Geschwisterordner zählt nicht mit),
# T1–T3 (fail-closed: mktemp, LF-Prüfung, Vorbereitung) und N2 (Notausgang
# --no-verify in F19b) sowie reine LF-Zeilenenden der Hook-Dateien.
# F28: geerbtes GIT_DIR erreicht die Prüfläufe nicht.
# W1–W7: WECHSEL-SCHRANKE, ein beim Limit abgelöster Chat committet nicht weiter.
# Exit 0 = alle ok (83 Einzelprüfungen).
# ==============================================================================
set -u

HOOKS="$(cd "$(dirname "$0")" && pwd)"
ORIG_PWD="$(pwd)"

# N2: verschobene oder überschriebene Prüfstand-Dateien robust zurückstellen. Wird
# auch aus cleanup aufgerufen, falls das Skript vorzeitig endet (etwa T2/T3-Abbruch).
V_QUELLE=(); V_ZIEL=(); V_ART=()
verschieben() {  # $1 = Datei, $2 = Sicherung; merkt die Rückstellung vor
    mv "$1" "$2"; V_QUELLE+=("$1"); V_ZIEL+=("$2"); V_ART+=(mv)
}
sichere() {  # $1 = Datei, $2 = Sicherung (Kopie); merkt die Rückstellung vor
    cp "$1" "$2"; V_QUELLE+=("$1"); V_ZIEL+=("$2"); V_ART+=(cp)
}
wiederherstellen() {
    local i n
    n=${#V_QUELLE[@]}
    for (( i=0; i<n; i++ )); do
        [[ -e "${V_ZIEL[$i]}" ]] || continue
        case "${V_ART[$i]}" in
            mv) [[ -f "${V_QUELLE[$i]}" ]] || mv "${V_ZIEL[$i]}" "${V_QUELLE[$i]}" ;;
            cp) cp "${V_ZIEL[$i]}" "${V_QUELLE[$i]}" ;;
        esac
    done
}

# T1: mktemp zuerst prüfen. Der trap wird erst nach erfolgreicher Prüfung gesetzt;
# sonst liefe cleanup mit leerem oder ungültigem $TMP und würde 'rm -rf "/main"'
# usw. ausführen.
if ! TMP="$(mktemp -d)"; then
    echo "FEHLER Testvorbereitung: mktemp -d fehlgeschlagen"
    exit 1
fi
if [[ -z "$TMP" || ! -d "$TMP" ]]; then
    echo "FEHLER Testvorbereitung: mktemp -d lieferte keinen Ordner ('$TMP')"
    exit 1
fi
MAIN="$TMP/main"
WT_MAIN="$TMP/wt-main"
WT="$TMP/wt-feat"
WT2="$TMP/wt-projekt"
FEHLER=0

cleanup() {
    cd "$ORIG_PWD" 2>/dev/null || cd /
    wiederherstellen
    git -C "$MAIN" worktree remove --force "$WT2" >/dev/null 2>&1 || true
    git -C "$MAIN" worktree remove --force "$WT" >/dev/null 2>&1 || true
    git -C "$MAIN" worktree remove --force "$WT_MAIN" >/dev/null 2>&1 || true
    rm -rf "$TMP" 2>/dev/null || true
}
trap cleanup EXIT

for skript in "$HOOKS/pre-commit" "$HOOKS/test-pre-commit.sh" "$HOOKS/branch-projekt.sh" "$HOOKS/branch-projekte.txt" "$HOOKS/commit-msg" "$HOOKS/hooks-testen.sh"; do
    if [[ ! -f "$skript" ]]; then
        echo "FEHLER LF-Pruefung: $skript fehlt"
        FEHLER=1
        continue
    fi
    # T2: Rückgabewerte beider Zählungen prüfen; für tr…|wc gilt pipefail, damit ein
    # Fehler in der Pipe nicht verdeckt wird. Verglichen wird nur, wenn beide Werte
    # nichtleere Dezimalzahlen sind — sonst FEHLER statt fälschlich „ok“.
    gesamt_bytes="$(wc -c < "$skript")"; g_rc=$?
    ohne_cr_bytes="$(set -o pipefail; tr -d '\r' < "$skript" | wc -c)"; o_rc=$?
    if [[ "$g_rc" -ne 0 || "$o_rc" -ne 0 ]]; then
        echo "FEHLER LF-Pruefung: $skript nicht lesbar (Exit wc=$g_rc, tr|wc=$o_rc)"
        FEHLER=1
        continue
    fi
    if [[ ! "$gesamt_bytes" =~ ^[0-9]+$ || ! "$ohne_cr_bytes" =~ ^[0-9]+$ ]]; then
        echo "FEHLER LF-Pruefung: $skript Groessen nicht numerisch (gesamt='$gesamt_bytes', ohne_cr='$ohne_cr_bytes')"
        FEHLER=1
        continue
    fi
    if [[ "$gesamt_bytes" -ne "$ohne_cr_bytes" ]]; then
        echo "FEHLER LF-Pruefung: $(basename "$skript") enthaelt CR-Bytes (CRLF statt LF)"
        FEHLER=1
    else
        echo "ok    LF-Pruefung: $(basename "$skript")"
    fi
done

# T3: jeder Vorbereitungsschritt bis einschließlich Init-Commit bricht bei einem
# Fehler mit klarer Meldung ab, statt Folgefehler zu erzeugen.
mkdir -p "$MAIN"                              || { echo "FEHLER Vorbereitung: mkdir $MAIN"; exit 1; }
git -C "$MAIN" init -q -b main                || { echo "FEHLER Vorbereitung: git init"; exit 1; }
git -C "$MAIN" config user.name "hooktest"    || { echo "FEHLER Vorbereitung: git config user.name"; exit 1; }
git -C "$MAIN" config user.email "hooktest@example.invalid" || { echo "FEHLER Vorbereitung: git config user.email"; exit 1; }
git -C "$MAIN" config core.autocrlf false     || { echo "FEHLER Vorbereitung: git config core.autocrlf"; exit 1; }
mkdir -p "$MAIN/.githooks"                    || { echo "FEHLER Vorbereitung: mkdir $MAIN/.githooks"; exit 1; }
for datei in pre-commit branch-projekt.sh branch-projekte.txt; do
    cp "$HOOKS/$datei" "$MAIN/.githooks/$datei" || { echo "FEHLER Vorbereitung: cp $datei"; exit 1; }
done
chmod +x "$MAIN/.githooks/pre-commit"         || { echo "FEHLER Vorbereitung: chmod pre-commit"; exit 1; }
# PII-Schranke: der Hook ruft werkzeuge/pii_schranke.py auf und bricht ohne sie ab (fail-closed).
mkdir -p "$MAIN/werkzeuge"                    || { echo "FEHLER Vorbereitung: mkdir $MAIN/werkzeuge"; exit 1; }
cp "$HOOKS/../werkzeuge/pii_schranke.py" "$MAIN/werkzeuge/pii_schranke.py" || { echo "FEHLER Vorbereitung: cp pii_schranke.py"; exit 1; }
git -C "$MAIN" config core.hooksPath .githooks || { echo "FEHLER Vorbereitung: git config core.hooksPath"; exit 1; }
echo "# init" > "$MAIN/README.md"             || { echo "FEHLER Vorbereitung: README.md schreiben"; exit 1; }
git -C "$MAIN" add README.md .githooks werkzeuge || { echo "FEHLER Vorbereitung: git add"; exit 1; }
git -C "$MAIN" commit -q --no-verify -m "init" || { echo "FEHLER Vorbereitung: git commit"; exit 1; }

LAST_OUT=""
LAST_EXIT=0

run_commit() {
    local repo="$1"
    shift
    LAST_OUT="$(git -C "$repo" commit "$@" 2>&1)"
    LAST_EXIT=$?
}

pruefe_fall() {
    local name="$1" erwartet_exit="$2" erwartet_text="$3"
    if [[ "$LAST_EXIT" -ne "$erwartet_exit" ]]; then
        echo "FEHLER $name: Exit $erwartet_exit erwartet, bekommen $LAST_EXIT"
        echo "       Ausgabe: $LAST_OUT"
        FEHLER=1
        return
    fi
    if [[ -n "$erwartet_text" && "$LAST_OUT" != *"$erwartet_text"* ]]; then
        echo "FEHLER $name: Text '$erwartet_text' fehlt in Ausgabe"
        echo "       Ausgabe: $LAST_OUT"
        FEHLER=1
        return
    fi
    echo "ok    $name (Exit $LAST_EXIT)"
}

# F1: Commit im Hauptordner auf main -> Exit 1 (WORKTREE-SCHRANKE)
echo "f1" >> "$MAIN/README.md"
git -C "$MAIN" add README.md
run_commit "$MAIN" -m "F1 im Hauptordner auf main"
pruefe_fall "F1-hauptordner-main" 1 "WORKTREE-SCHRANKE"
git -C "$MAIN" reset -q --hard HEAD

# F2: Commit im Hauptordner auf Feature-Branch -> Exit 1 (WORKTREE-SCHRANKE)
git -C "$MAIN" checkout -q -b feat/im-hauptordner
echo "f2" >> "$MAIN/README.md"
git -C "$MAIN" add README.md
run_commit "$MAIN" -m "F2 im Hauptordner auf Branch"
pruefe_fall "F2-hauptordner-branch" 1 "WORKTREE-SCHRANKE"
git -C "$MAIN" reset -q --hard HEAD

# F3: Linked Worktree auf main (Hauptordner steht auf feat/im-hauptordner) -> Exit 1 (BRANCH-SCHRANKE)
git -C "$MAIN" worktree add -q "$WT_MAIN" main
echo "f3" >> "$WT_MAIN/README.md"
git -C "$WT_MAIN" add README.md
run_commit "$WT_MAIN" -m "F3 Worktree auf main"
pruefe_fall "F3-worktree-main" 1 "BRANCH-SCHRANKE"
git -C "$MAIN" worktree remove --force "$WT_MAIN" >/dev/null 2>&1 || true

# F4: Linked Worktree auf Feature-Branch feat/sauber-42, reine Doku -> Exit 0
git -C "$MAIN" worktree add -q -b feat/sauber-42 "$WT" main
echo "f4" >> "$WT/README.md"
git -C "$WT" add README.md
run_commit "$WT" -m "F4 Doku im Worktree"
pruefe_fall "F4-worktree-doku" 0 ""

# W1–W7: Wechsel-Schranke (#827) mit erfundenen Kennungen und eigenem Datenordner
W_DATEN="$TMP/daten"; W_ID="11111111-2222-3333-4444-555555555555"
mkdir -p "$W_DATEN/abgeloest"
wechsel_fall() {  # $1 Name, $2 Exit, $3 Text, $4 Besitzer, $5 Arbeitsordner, $6 Claude-Kennung, $7 Codex-Kennung
    printf '%s 2026-12-28T21:50:30Z\n' "$4" > "$TMP/probe.master"
    printf 'claude\r\n%s\r\n%s\r\n' "$TMP/probe.master" "$5" > "$W_DATEN/abgeloest/$W_ID"
    echo "$1" >> "$WT/README.md"
    git -C "$WT" add README.md
    LAST_OUT="$(ORBITDESK_DATEN="$W_DATEN" CLAUDE_CODE_SESSION_ID="$6" CODEX_THREAD_ID="$7" git -C "$WT" commit -m "$1" 2>&1)"
    LAST_EXIT=$?
    pruefe_fall "$1" "$2" "$3"
}
wechsel_fall "W1-abgeloest"        1 "WECHSEL-SCHRANKE" codex      "$(basename "$WT")" "$W_ID" ""
if git -C "$WT" diff --cached --quiet; then echo "FEHLER W2-nichts-verworfen"; FEHLER=1; else echo "ok    W2-nichts-verworfen"; fi
wechsel_fall "W3-besitz-zurueck"   0 "" claude     "$(basename "$WT")" "$W_ID" ""
wechsel_fall "W4-anderer-ordner"   0 "" codex      "wt-anderes"        "$W_ID" ""
wechsel_fall "W5-anderer-chat"     0 "" codex      "$(basename "$WT")" "99999999-2222-3333-4444-555555555555" ""
wechsel_fall "W6-zwei-kennungen"   0 "" codex      "$(basename "$WT")" "$W_ID" "neu-1"
wechsel_fall "W7-reserviert"       0 "" reserviert "$(basename "$WT")" "$W_ID" ""

# F4a: neue unnummerierte Branches, auch mit Ziffern mitten im Namen, bleiben gesperrt.
git -C "$WT" branch -m feat/ohne-42-ende
echo "f4a" >> "$WT/README.md"
git -C "$WT" add README.md
run_commit "$WT" -m "F4a ohne Nummer"
pruefe_fall "F4a-issue-fehlt" 1 "ISSUE-SCHRANKE"
git -C "$WT" branch -m feat/ungültig-0
run_commit "$WT" -m "F4b Null"
pruefe_fall "F4b-null" 1 "ISSUE-SCHRANKE"
git -C "$WT" branch -m feat/alt
git -C "$WT" update-ref refs/remotes/origin/feat/alt HEAD
run_commit "$WT" -m "F4c Altzweig"
pruefe_fall "F4c-altzweig" 0 "HINWEIS"
git -C "$WT" branch -m feat/sauber-42

# F5: Linked Worktree auf feat/sauber-42, gesperrter Absender -> Exit 1 (ABSENDER GESPERRT)
echo "f5" >> "$WT/README.md"
git -C "$WT" add README.md
LAST_OUT="$(git -C "$WT" -c user.email=hermes@nousresearch.com commit -m "F5 gesperrter Absender" 2>&1)"
LAST_EXIT=$?
pruefe_fall "F5-gesperrter-absender" 1 "ABSENDER GESPERRT"
git -C "$WT" reset -q --hard HEAD

# F6: Linked Worktree auf feat/sauber-42, roter Projekt-Test -> Exit 1 (PRÜFBEFEHL ROT)
mkdir -p "$WT/02_Softwareentwicklung_IT/concertify/.venv/Scripts"
printf '#!/bin/sh\nexit 1\n' > "$WT/02_Softwareentwicklung_IT/concertify/.venv/Scripts/python.exe"
chmod +x "$WT/02_Softwareentwicklung_IT/concertify/.venv/Scripts/python.exe"
echo "x = 1" > "$WT/02_Softwareentwicklung_IT/concertify/app.py"
git -C "$WT" add 02_Softwareentwicklung_IT/concertify/app.py
run_commit "$WT" -m "F6 roter Test"
pruefe_fall "F6-roter-test" 1 "PRÜFBEFEHL ROT"
rm -rf "$WT/02_Softwareentwicklung_IT"
git -C "$WT" reset -q --hard HEAD

# F28: geerbtes GIT_DIR darf nicht in die Prüfläufe gelangen (sonst schreiben Test-Repos ins echte Repo)
mkdir -p "$WT/02_Softwareentwicklung_IT/concertify/.venv/Scripts"
printf '#!/bin/sh\n[ -z "${GIT_DIR-}${GIT_WORK_TREE-}" ] || { echo "GIT_DIR geerbt: $GIT_DIR"; exit 1; }\nexit 0\n' \
    > "$WT/02_Softwareentwicklung_IT/concertify/.venv/Scripts/python.exe"
chmod +x "$WT/02_Softwareentwicklung_IT/concertify/.venv/Scripts/python.exe"
echo "z = 3" > "$WT/02_Softwareentwicklung_IT/concertify/app.py"
git -C "$WT" add 02_Softwareentwicklung_IT/concertify/app.py
LAST_OUT="$(cd "$WT" && GIT_DIR="$(git rev-parse --absolute-git-dir)" GIT_WORK_TREE="$WT" git commit -m "F28 GIT_DIR" 2>&1)"
LAST_EXIT=$?
pruefe_fall "F28-git-umgebung-nicht-vererbt" 0 "Prüfbefehl grün"
git -C "$WT" reset -q --hard HEAD~1
rm -rf "$WT/02_Softwareentwicklung_IT"
git -C "$WT" reset -q --hard HEAD

# F7: Linked Worktree auf feat/sauber-42, git commit --only (ohne venv -> Warnung) -> Exit 0
mkdir -p "$WT/02_Softwareentwicklung_IT/concertify"
echo "y = 2" > "$WT/02_Softwareentwicklung_IT/concertify/ok.py"
git -C "$WT" add 02_Softwareentwicklung_IT/concertify/ok.py
run_commit "$WT" --only 02_Softwareentwicklung_IT/concertify/ok.py -m "F7 only ohne venv"
pruefe_fall "F7-only-ohne-venv" 0 "venv fehlt"

# F8: Hauptordner mit --no-verify -> Exit 0
echo "f8" >> "$MAIN/README.md"
git -C "$MAIN" add README.md
run_commit "$MAIN" --no-verify -m "F8 no-verify"
pruefe_fall "F8-no-verify" 0 ""

# F9: Linked Worktree mit detached HEAD -> Exit 0
git -C "$WT" checkout -q --detach HEAD
echo "f9" >> "$WT/README.md"
git -C "$WT" add README.md
run_commit "$WT" -m "F9 detached HEAD"
pruefe_fall "F9-detached-head" 0 ""

# ==============================================================================
# PROJEKT-SCHRANKE (branch-projekt.sh + branch-projekte.txt), Ende zu Ende
# ==============================================================================
P_MS="02_Softwareentwicklung_IT/OrbitDesk"
P_CO="02_Softwareentwicklung_IT/concertify"

pruefe_ohne_text() {  # $1 = Name, $2 = Text, der NICHT in der letzten Ausgabe stehen darf
    if [[ "$LAST_OUT" == *"$2"* ]]; then
        echo "FEHLER $1: Text '$2' darf nicht in der Ausgabe stehen"
        echo "       Ausgabe: $LAST_OUT"
        FEHLER=1
    fi
}

# Frischer Stand je Fall: Branch neu ab 'basis', Arbeitsbaum sauber (nur im Temp-Repo).
branch_frisch() {  # $1 = Branchname
    git -C "$WT2" merge --abort >/dev/null 2>&1 || true
    local name="$1-42"
    if [[ "$1" == main ]]; then name=main; fi
    git -C "$WT2" checkout -q -f -B "$name" basis
    git -C "$WT2" clean -q -f -d
}

datei_neu() {  # $1 = Pfad relativ zum Worktree; legt an und merkt vor
    mkdir -p "$WT2/$(dirname "$1")"
    echo "inhalt $1" > "$WT2/$1"
    git -C "$WT2" add -- "$1"
}

# Basis: je eine committete Datei in zwei Projekten (Commit ohne Hook, nur Vorbereitung).
git -C "$MAIN" worktree add -q -b basis "$WT2" main
mkdir -p "$WT2/$P_MS" "$WT2/$P_CO"
echo "alt" > "$WT2/$P_MS/alt.md"
echo "alt" > "$WT2/$P_CO/alt.md"
git -C "$WT2" add "$P_MS/alt.md" "$P_CO/alt.md"
git -C "$WT2" commit -q --no-verify -m "Basis fuer Projekt-Faelle"

# F10: Projekt-Branch orbitdesk, fremde Datei aus concertify -> Exit 1, Datei wird genannt
branch_frisch feat/orbitdesk-f10
datei_neu "$P_CO/neu.md"
run_commit "$WT2" -m "F10 fremdes Projekt"
pruefe_fall "F10-fremdes-projekt" 1 "PROJEKT-SCHRANKE"
pruefe_fall "F10-datei-genannt" 1 "$P_CO/neu.md"
pruefe_fall "F10-weg-genannt" 1 "auftrag.py start"

# F11: Projekt-Branch orbitdesk, eigene Datei + Regeldatei AGENTS.md -> Exit 0
branch_frisch feat/orbitdesk-f11
datei_neu "$P_MS/neu.md"
datei_neu "AGENTS.md"
run_commit "$WT2" -m "F11 eigenes Projekt und Regeldatei"
pruefe_fall "F11-eigenes-projekt" 0 ""
pruefe_ohne_text "F11-eigenes-projekt" "PROJEKT-SCHRANKE"

# F12: Projekt-Branch concertify, eigener Workflow + eigene Datei -> Exit 0
branch_frisch fix/concertify-f12
datei_neu ".github/workflows/concertify.yml"
datei_neu "$P_CO/neu.md"
run_commit "$WT2" -m "F12 eigener Workflow"
pruefe_fall "F12-eigener-workflow" 0 ""

# F13: uebergreifender Branch docs/, zwei Projekte -> Exit 0
branch_frisch docs/f13-uebergreifend
datei_neu "$P_MS/d.md"
datei_neu "$P_CO/d.md"
run_commit "$WT2" -m "F13 docs uebergreifend"
pruefe_fall "F13-docs-uebergreifend" 0 ""

# F14a: unbekannter Typ claude/, zwei Projekte in einem Commit -> Exit 1
branch_frisch claude/f14-sitzung
datei_neu "$P_MS/c.md"
datei_neu "$P_CO/c.md"
run_commit "$WT2" -m "F14a zwei Projekte"
pruefe_fall "F14a-zwei-projekte" 1 "höchstens ein Projekt"

# F14b: unbekannter Typ claude/, ein Projekt + Datei ohne Projekt -> Exit 0
branch_frisch claude/f14-sitzung
datei_neu "$P_MS/c.md"
datei_neu "docs/notiz.md"
run_commit "$WT2" -m "F14b ein Projekt"
pruefe_fall "F14b-ein-projekt" 0 ""

# F15: Projekt-Branch orbitdesk, reines Loeschen einer concertify-Datei -> Exit 1
branch_frisch feat/orbitdesk-f15
git -C "$WT2" rm -q -- "$P_CO/alt.md"
run_commit "$WT2" -m "F15 nur loeschen"
pruefe_fall "F15-nur-loeschen" 1 "$P_CO/alt.md"

# F16: git commit --only mit eigener Datei, fremde Datei bleibt nur vorgemerkt -> Exit 0
branch_frisch feat/orbitdesk-f16
datei_neu "$P_CO/v.md"
datei_neu "$P_MS/o.md"
run_commit "$WT2" --only "$P_MS/o.md" -m "F16 only eigene Datei"
pruefe_fall "F16-only-eigene-datei" 0 ""

# F17: Merge-Abschluss (MERGE_HEAD) bringt fremde Dateien mit -> Exit 0
branch_frisch chore/f17-fremd
datei_neu "$P_CO/m.md"
git -C "$WT2" commit -q -m "F17 Vorbereitung fremder Stand"
branch_frisch feat/orbitdesk-f17
git -C "$WT2" merge -q --no-ff --no-commit chore/f17-fremd-42 >/dev/null 2>&1
run_commit "$WT2" -m "F17 Merge-Abschluss"
pruefe_fall "F17-merge-abschluss" 0 ""

# F18: Umlaut im Dateinamen ausserhalb -> Exit 1, Name lesbar (kein Git-Quoting)
branch_frisch feat/orbitdesk-f18
datei_neu "$P_CO/Prüfung.md"
run_commit "$WT2" -m "F18 Umlaut"
pruefe_fall "F18-umlaut" 1 "$P_CO/Prüfung.md"

# F19: Zuordnungsdatei fehlt im Hook-Ordner -> Abbruch (fail-closed) mit Ursache, Behebung und
# Notausgang. Eigene Projektdatei, damit der Abbruch nur vom fehlenden Prüfstand kommen kann.
branch_frisch feat/orbitdesk-f19
verschieben "$WT2/.githooks/branch-projekte.txt" "$TMP/zuordnung.bak"
datei_neu "$P_MS/f19.md"
run_commit "$WT2" -m "F19 ohne Zuordnung"
pruefe_fall "F19-ohne-zuordnung" 1 "PROJEKT-SCHRANKE: Zuordnung branch-projekte.txt fehlt"
pruefe_fall "F19-behebung" 1 "git checkout origin/main -- .githooks/branch-projekte.txt"
pruefe_fall "F19-notausgang" 1 "git commit --no-verify"
wiederherstellen

# F19b: Prüfskript fehlt im Hook-Ordner -> Abbruch (auch hier muss der Notausgang
# 'git commit --no-verify' genannt werden: eigener Fall N2).
branch_frisch feat/orbitdesk-f19b
verschieben "$WT2/.githooks/branch-projekt.sh" "$TMP/skript.bak"
datei_neu "$P_MS/f19b.md"
run_commit "$WT2" -m "F19b ohne Pruefskript"
pruefe_fall "F19b-ohne-skript" 1 "PROJEKT-SCHRANKE: Prüfskript branch-projekt.sh fehlt"
pruefe_fall "F19b-behebung" 1 "git checkout origin/main -- .githooks/branch-projekt.sh"
pruefe_fall "F19b-notausgang" 1 "git commit --no-verify"
wiederherstellen

# F20: Kürzelgrenze — 'concertifyx' ist nicht 'concertify' (-> höchstens ein Projekt) -> Exit 0
branch_frisch feat/concertifyx-f20
datei_neu "$P_MS/z.md"
run_commit "$WT2" -m "F20 Kuerzelgrenze"
pruefe_fall "F20-kuerzelgrenze" 0 ""
pruefe_ohne_text "F20-kuerzelgrenze" "PROJEKT-SCHRANKE"

# F21: Groß/klein im Branchnamen egal -> Exit 1 (Typ 'Perf/', weil ein Ordner 'feat/' unter
# refs/heads auf Windows ohne Unterscheidung der Schreibweise schon belegt ist)
branch_frisch Perf/OrbitDesk-f21
datei_neu "$P_CO/g.md"
run_commit "$WT2" -m "F21 Grossschreibung"
pruefe_fall "F21-grossschreibung" 1 "PROJEKT-SCHRANKE"

# F22: Prüfskript endet unerwartet (Exit 3, etwa Absturz) -> Abbruch, Exit-Code steht in der Meldung
branch_frisch feat/orbitdesk-f22
sichere "$WT2/.githooks/branch-projekt.sh" "$TMP/skript.bak"
printf 'exit 3\n' > "$WT2/.githooks/branch-projekt.sh"
datei_neu "$P_MS/f22.md"
run_commit "$WT2" -m "F22 Pruefskript Exit 3"
pruefe_fall "F22-exit-unerwartet" 1 "PROJEKT-SCHRANKE: branch-projekt.sh endete mit Exit 3"
pruefe_fall "F22-vergleich" 1 "git diff origin/main -- .githooks/"
pruefe_fall "F22-notausgang" 1 "git commit --no-verify"
wiederherstellen

# F23: Zuordnung vorhanden, aber leer -> Abbruch über den Hook
branch_frisch feat/orbitdesk-f23
sichere "$WT2/.githooks/branch-projekte.txt" "$TMP/zuordnung.bak"
: > "$WT2/.githooks/branch-projekte.txt"
datei_neu "$P_CO/f23.md"
run_commit "$WT2" -m "F23 leere Zuordnung"
pruefe_fall "F23-leere-zuordnung" 1 "PROJEKT-SCHRANKE: Zuordnung fehlerhaft"
pruefe_fall "F23-abbruch" 1 "branch-projekt.sh endete mit Exit 2"
wiederherstellen

# F24: Detached HEAD wird nicht geprüft, auch wenn der Prüfstand fehlt -> Exit 0
git -C "$WT2" merge --abort >/dev/null 2>&1 || true
git -C "$WT2" checkout -q -f --detach basis
git -C "$WT2" clean -q -f -d
mv "$WT2/.githooks/branch-projekt.sh" "$TMP/skript.bak"
datei_neu "$P_CO/f24.md"
run_commit "$WT2" -m "F24 detached ohne Pruefskript"
pruefe_fall "F24-detached-ohne-pruefstand" 0 ""
mv "$TMP/skript.bak" "$WT2/.githooks/branch-projekt.sh"

# F25: Ein Tag mit dem Namen des Branches ändert die Zuordnung nicht -> Exit 1
branch_frisch feat/orbitdesk-f25
git -C "$WT2" tag feat/orbitdesk-f25-42
datei_neu "$P_CO/f25.md"
run_commit "$WT2" -m "F25 gleichnamiger Tag"
pruefe_fall "F25-gleichnamiger-tag" 1 "gehört zum Projekt 'orbitdesk'"
git -C "$WT2" tag -d feat/orbitdesk-f25-42 >/dev/null

# F26: Ein Tag 'main' hebt die Branch-Schranke nicht auf -> Exit 1
branch_frisch main
git -C "$WT2" tag main
datei_neu "$P_CO/f26.md"
run_commit "$WT2" -m "F26 Tag main"
pruefe_fall "F26-tag-main" 1 "BRANCH-SCHRANKE"
git -C "$WT2" tag -d main >/dev/null

# F27: Ein Tag 'MERGE_HEAD' ist kein laufender Merge -> Exit 1
branch_frisch feat/orbitdesk-f27
git -C "$WT2" tag MERGE_HEAD
datei_neu "$P_CO/f27.md"
run_commit "$WT2" -m "F27 Tag MERGE_HEAD"
pruefe_fall "F27-tag-merge-head" 1 "gehört zum Projekt 'orbitdesk'"
git -C "$WT2" tag -d MERGE_HEAD >/dev/null

# ==============================================================================
# branch-projekt.sh direkt (ohne Commit): Regeln der Zuordnung im Einzelnen
# ==============================================================================
pruefe_skript() {  # $1 = Name, $2 = Branch, $3 = erwarteter Exit, $4 = erwarteter Text, Rest = Dateien
    local name="$1" branch="$2" erwartet_exit="$3" erwartet_text="$4"
    shift 4
    if (( $# > 0 )); then
        LAST_OUT="$(printf '%s\0' "$@" | bash "$HOOKS/branch-projekt.sh" "$branch" 2>&1)"
    else
        LAST_OUT="$(bash "$HOOKS/branch-projekt.sh" "$branch" </dev/null 2>&1)"
    fi
    LAST_EXIT=$?
    pruefe_fall "$name" "$erwartet_exit" "$erwartet_text"
}

P_PA="02_Softwareentwicklung_IT/personal_ai_agent"
pruefe_skript "E1-kuerzel-orbitdesk" feat/orbitdesk-x 0 "" "$P_MS/a.py"
pruefe_skript "E2a-laengstes-kuerzel" feat/personal-ai-agent-x 0 "" "$P_PA/a.py"
pruefe_skript "E2b-kurzes-kuerzel" feat/personal-ai-x 0 "" "$P_PA/a.py"
pruefe_skript "E3a-main-zwei-projekte" main 1 "höchstens ein Projekt" "$P_MS/a.py" "$P_CO/a.py"
pruefe_skript "E3b-main-ein-projekt" main 0 "" "$P_MS/a.py" "AGENTS.md"
pruefe_skript "E4-ci-uebergreifend" ci/x 0 "" "$P_MS/a.py" "$P_CO/a.py"
pruefe_skript "E5-bereichsregel-immer" feat/orbitdesk-x 0 "" "02_Softwareentwicklung_IT/CLAUDE_EXTENDS.md" \
    "02_Softwareentwicklung_IT/CLAUDE.md"
pruefe_skript "E6-fremder-workflow" feat/orbitdesk-x 1 ".github/workflows/concertify.yml" \
    ".github/workflows/concertify.yml"
pruefe_skript "E7-ohne-branch" "" 0 "" "$P_CO/a.py"
viele=()
for i in $(seq 1 25); do viele+=("$P_CO/datei$i.md"); done
pruefe_skript "E8-liste-gekuerzt" feat/orbitdesk-x 1 "und 5 weitere" "${viele[@]}"
pruefe_skript "E9-kuerzel-ohne-rest" feat/orbitdesk 1 "PROJEKT-SCHRANKE" "$P_CO/a.py"
pruefe_skript "E10-ot-leerzeichen-im-pfad" feat/ot-sps "0" "" "01_IT-OT_Integration/TwinCAT Projekts/x.st"
pruefe_skript "E11-docs-ausserhalb-projekt" feat/orbitdesk-x 1 "docs/x.md" "docs/x.md"
pruefe_skript "E12-nur-neutrale-dateien" claude/x 0 "" "README.md" "docs/x.md"
pruefe_skript "E13-orbi-ist-kein-kuerzel" feat/orbi-leitwarte 0 "" "$P_PA/a.py"
pruefe_skript "E14-leere-liste" feat/orbitdesk-x 0 ""
pruefe_skript "E15-azure-free-core" feat/azure-free-core-x 1 "$P_CO/x.md" "$P_CO/x.md"

# G1–G6: fehlerhafte Zuordnung -> Exit 2 (pre-commit bricht dann ab). Eigene Kopie des Skripts
# neben einer absichtlich kaputten Zuordnung.
pruefe_zuordnung() {  # $1 = Name, $2 = erwarteter Text, $3 = Inhalt der Zuordnung
    local name="$1" erwartet_text="$2" ordner="$TMP/zuordnung-$1"
    mkdir -p "$ordner"
    cp "$HOOKS/branch-projekt.sh" "$ordner/"
    printf '%s' "$3" > "$ordner/branch-projekte.txt"
    LAST_OUT="$(printf '%s\0' "$P_CO/a.py" | bash "$ordner/branch-projekt.sh" feat/orbitdesk-x 2>&1)"
    LAST_EXIT=$?
    pruefe_fall "$name" 2 "$erwartet_text"
}

KOPF=$'@projektgebunden feat\n'
ZEILE="orbitdesk $P_MS/"$'\n'
pruefe_zuordnung "G1-leer" "keine Zeile @projektgebunden" ""
pruefe_zuordnung "G2-unbekannte-steuerzeile" "unbekannte Steuerzeile '@projektgebundn'" \
    $'@projektgebundn feat\n'"$ZEILE"
pruefe_zuordnung "G3-zeile-ohne-pfad" "Zeile 'concertify' ohne Pfad" "$KOPF$ZEILE"$'concertify\n'
pruefe_zuordnung "G4-keine-projektzeile" "keine Projektzeile" "$KOPF"
pruefe_zuordnung "G5-ohne-projektname" "ohne Projektnamen" "$KOPF$ZEILE|alias $P_CO/"$'\n'
mkdir -p "$TMP/zuordnung-G6/branch-projekte.txt"
cp "$HOOKS/branch-projekt.sh" "$TMP/zuordnung-G6/"
LAST_OUT="$(printf '%s\0' "$P_CO/a.py" | bash "$TMP/zuordnung-G6/branch-projekt.sh" feat/orbitdesk-x 2>&1)"
LAST_EXIT=$?
pruefe_fall "G6-zuordnung-ist-ordner" 2 "Zuordnung fehlt oder ist nicht lesbar"

# ==============================================================================
# PRÜFTOR-Punkte P1–P4 (#221): Löschen/Verschieben lösen aus, git diff/var-Fehler
# brechen ab (fail-closed), ein Geschwisterordner mit gleichem Namensanfang zählt
# nicht mehr mit.
# ==============================================================================
ECHT_GIT="$(command -v git)"   # vor jeder PATH-Änderung festgehalten (für die Attrappen)

pfad_fuer_path() {  # $1 = Ordner -> Eintrag fuer PATH
    # PATH trennt an ":". Ein Windows-Pfad mit Laufwerk (TMPDIR=C:/...) zerfiele dort, und
    # die Attrappe waere unsichtbar. Unter Git Bash deshalb nach /c/... umwandeln.
    if command -v cygpath >/dev/null 2>&1; then cygpath -u "$1"; else printf '%s
' "$1"; fi
}

run_commit_path() {  # $1 = PATH-Prefix (Attrappen-Ordner), $2 = Repo, Rest = git-Argumente
    local pfad="$1" repo="$2"; shift 2
    # Git stellt beim Hook-Aufruf seinen exec-path VOR den PATH. Damit die Attrappe
    # den Hook erreicht, wird derselbe Ordner zusätzlich als GIT_EXEC_PATH gesetzt
    # (gemessen mit Git 2.54.0/Git-Bash: PATH allein wird umgangen).
    LAST_OUT="$(PATH="$(pfad_fuer_path "$pfad"):$PATH" GIT_EXEC_PATH="$pfad" git -C "$repo" commit "$@" 2>&1)"
    LAST_EXIT=$?
}

attrappe_git() {  # $1 = Zielordner, $2 = Shell-Code ($1 = erste Argument, …; Exit !=0 = scheitern)
    local dir="$1" code="$2"
    mkdir -p "$dir"
    cat > "$dir/git" <<EOF
#!/usr/bin/env bash
$code
exec "$ECHT_GIT" "\$@"
EOF
    chmod +x "$dir/git"
}

# P1a: Commit löscht NUR eine .py-Datei eines Projekts (Schein-venv, roter Test) -> Abbruch.
# Vor der Änderung fehlte 'D' im --diff-filter: CHANGED blieb leer, der Hook lief still durch.
branch_frisch ci/p1a-kuerzel-egal
mkdir -p "$WT2/$P_CO/.venv/Scripts"
printf '#!/bin/sh\nexit 1\n' > "$WT2/$P_CO/.venv/Scripts/python.exe"
chmod +x "$WT2/$P_CO/.venv/Scripts/python.exe"
echo "x = 1" > "$WT2/$P_CO/p1.py"
git -C "$WT2" add "$P_CO/p1.py"
git -C "$WT2" commit -q --no-verify -m "P1a Vorbereitung"
git -C "$WT2" rm -q -- "$P_CO/p1.py"
run_commit "$WT2" -m "P1a nur loeschen"
pruefe_fall "P1a-nur-loeschen" 1 "PRÜFBEFEHL ROT"

# T1/T2 (#440): OrbitDesk prüft vor dem Commit nur passende Tests und bekommt die geänderten Pfade über die Standardeingabe.
# Kennt der ausgecheckte Stand --passend nicht oder ist ORBITDESK_ALLE_TESTS=1 gesetzt, läuft die volle Suite.
branch_frisch ci/t1-kuerzel-egal
mkdir -p "$WT2/$P_MS/.venv/Scripts" "$WT2/$P_MS/scripts"
printf '#!/bin/sh\necho "aufruf: $*"\ncase "$*" in *--passend*) sed "s/^/pfad: /";; esac\nexit 1\n' > "$WT2/$P_MS/.venv/Scripts/python.exe"
chmod +x "$WT2/$P_MS/.venv/Scripts/python.exe"
echo 'x = "--passend"' > "$WT2/$P_MS/scripts/testbereiche.py"
datei_neu "$P_MS/t1.py"
run_commit "$WT2" -m "T1 passende Tests"
pruefe_fall "T1-passend" 1 "pfad: $P_MS/t1.py"
pruefe_ohne_text "T1-passend" "aufruf: -m pytest"
# T3 (#605): Ein Umlaut im Dateinamen darf das Prüftor nicht umgehen.
git -C "$WT2" reset -q
datei_neu "$P_MS/prüfung.py"
run_commit "$WT2" -m "T3 Umlaut im Dateinamen"
pruefe_fall "T3-umlaut" 1 "pfad: $P_MS/prüfung.py"
export ORBITDESK_ALLE_TESTS=1
run_commit "$WT2" -m "T2 alle Tests"
unset ORBITDESK_ALLE_TESTS
pruefe_fall "T2-alle" 1 "aufruf: -m pytest -q"

# P1b: Commit verschiebt eine .py-Datei aus dem Projekt hinaus -> Abbruch.
# Ohne '--no-renames' erkennt Git die Verschiebung und nennt nur den neuen Pfad
# (außerhalb des Projekts); der alte Projektpfad entging so dem Prüftor.
branch_frisch ci/p1b-kuerzel-egal
mkdir -p "$WT2/$P_CO/.venv/Scripts"
printf '#!/bin/sh\nexit 1\n' > "$WT2/$P_CO/.venv/Scripts/python.exe"
chmod +x "$WT2/$P_CO/.venv/Scripts/python.exe"
echo "x = 1" > "$WT2/$P_CO/app.py"
git -C "$WT2" add "$P_CO/app.py"
git -C "$WT2" commit -q --no-verify -m "P1b Vorbereitung"
mkdir -p "$WT2/verschoben"
git -C "$WT2" mv "$P_CO/app.py" "verschoben/app.py"
run_commit "$WT2" -m "P1b verschoben"
pruefe_fall "P1b-verschoben" 1 "PRÜFBEFEHL ROT"

# P2: git diff --cached scheitert -> Abbruch mit Meldung (nur der neue ACMRD-Aufruf
# scheitert, damit die Projekt-Schranke nicht vorher abbricht).
branch_frisch ci/p2-kuerzel-egal
ATTRAK="$TMP/attrappe-p2"
attrappe_git "$ATTRAK" 'for a in "$@"; do [[ "$a" == "--diff-filter=ACMRD" ]] && { echo "attrappe-p2: diff scheitert" >&2; exit 128; }; done'
datei_neu "$P_CO/p2.md"
run_commit_path "$ATTRAK" "$WT2" -m "P2 diff Fehler"
pruefe_fall "P2-diff-fehler" 1 "vorgemerkte Dateien nicht lesbar"

# P3: Geschwisterordner personal_ai_agent_alt darf den Agent-Test nicht auslösen.
# Der Agent-venv ist vorhanden und rot: Vor der Änderung lief der Test und brach ab.
branch_frisch ci/p3-kuerzel-egal
mkdir -p "$WT2/$P_PA/backend/.venv/Scripts"
printf '#!/bin/sh\nexit 1\n' > "$WT2/$P_PA/backend/.venv/Scripts/python.exe"
chmod +x "$WT2/$P_PA/backend/.venv/Scripts/python.exe"
datei_neu "02_Softwareentwicklung_IT/personal_ai_agent_alt/x.py"
run_commit "$WT2" -m "P3 Geschwisterordner"
pruefe_fall "P3-geschwister" 0 ""
pruefe_ohne_text "P3-geschwister" "personal_ai_agent:"

# P4a: git var GIT_AUTHOR_IDENT scheitert -> Abbruch (Hook direkt aufgerufen, da ein
# echter Commit sonst schon an Git scheitern kann).
branch_frisch ci/p4a-kuerzel-egal
ATTRAK="$TMP/attrappe-p4a"
attrappe_git "$ATTRAK" 'if [[ "${1-}" == "var" && "${2-}" == "GIT_AUTHOR_IDENT" ]]; then echo "attrappe-p4a" >&2; exit 128; fi'
datei_neu "$P_MS/p4a.md"
LAST_OUT="$(cd "$WT2" && PATH="$(pfad_fuer_path "$ATTRAK"):$PATH" bash "$WT2/.githooks/pre-commit" 2>&1)"
LAST_EXIT=$?
pruefe_fall "P4a-author" 1 "GIT_AUTHOR_IDENT"
pruefe_fall "P4a-absenderpruefung" 1 "ABSENDERPRÜFUNG"

# P4b: git var GIT_COMMITTER_IDENT scheitert -> Abbruch
branch_frisch ci/p4b-kuerzel-egal
ATTRAK="$TMP/attrappe-p4b"
attrappe_git "$ATTRAK" 'if [[ "${1-}" == "var" && "${2-}" == "GIT_COMMITTER_IDENT" ]]; then echo "attrappe-p4b" >&2; exit 128; fi'
datei_neu "$P_MS/p4b.md"
LAST_OUT="$(cd "$WT2" && PATH="$(pfad_fuer_path "$ATTRAK"):$PATH" bash "$WT2/.githooks/pre-commit" 2>&1)"
LAST_EXIT=$?
pruefe_fall "P4b-committer" 1 "GIT_COMMITTER_IDENT"
pruefe_fall "P4b-absenderpruefung" 1 "ABSENDERPRÜFUNG"

exit "$FEHLER"

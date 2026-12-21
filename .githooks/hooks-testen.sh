#!/usr/bin/env bash
# ==============================================================================
# hooks-testen.sh — Fälle für .githooks/pre-commit und .githooks/commit-msg
# ==============================================================================
# Aufruf im Repo-Wurzelordner: bash .githooks/hooks-testen.sh
# Legt ein frisches Test-Repo samt verknüpftem Worktree in einem Temp-Ordner an (Pfade werden
# ausgegeben, bleiben liegen), kopiert die beiden Hooks hinein und spielt die Fälle im Worktree
# durch (die Worktree-Schranke sperrt Commits im Hauptarbeitsbaum). Exit 0 = alle ok.
# Fälle: Vermerk ohne venv, nur Doku, zwei Projekte, amend ohne Doppel, Editor, --only,
# roter Test bricht ab und hinterlässt keinen Vermerk, --no-verify, leere Nachricht,
# Kommentarzeichen '#' und ';' mit und ohne Editor, commit.cleanup strip/scissors/verbatim,
# Signed-off-by allein, git commit -v, eine von Hand getippte Scherenzeile, eine unveränderte
# commit.template-Vorlage (Abbruch ohne Trailer) samt geänderter Vorlage (Commit mit Trailer),
# core.commentString='//' für die Scherenzeile, eine Vorlage über `~` (HOME umgebogen) und der
# zuletzt gelesene Kommentar-Schlüssel in beiden Reihenfolgen (commentChar/commentString).
# Der rote Test im Fall F6 nutzt eine Schein-venv unter .venv/Scripts/python.exe (Windows-Layout).
# F33/F34: Schein-venv nur im Hauptordner des Test-Repos -> das Tor nimmt sie (Issue #58).
# ==============================================================================
set -u
HOOKS="$(cd "$(dirname "$0")" && pwd)"
REPO="$(mktemp -d)"
echo "Test-Repo: $REPO"
cd "$REPO" || exit 2
git init -q
git config user.name hooktest
git config user.email hooktest@example.invalid
git config core.autocrlf false
mkdir .githooks
# Seit #170 braucht pre-commit die Projekt-Schranke (branch-projekt.sh + Zuordnung); ohne sie
# bricht er fail-closed ab. Deshalb beide mitkopieren.
cp "$HOOKS/pre-commit" "$HOOKS/commit-msg" "$HOOKS/branch-projekt.sh" "$HOOKS/branch-projekte.txt" .githooks/
git config core.hooksPath .githooks
# PII-Schranke: pre-commit ruft werkzeuge/pii_schranke.py auf und bricht ohne sie ab (fail-closed).
mkdir werkzeuge
cp "$HOOKS/../werkzeuge/pii_schranke.py" werkzeuge/
echo "# leer" > README.md
git add README.md .githooks werkzeuge
git commit -q --no-verify -m init
# Seit #128 sperrt pre-commit Commits im Hauptarbeitsbaum und auf main. Die Fälle laufen deshalb
# wie echte Arbeit in einem verknüpften Worktree auf einem eigenen Branch.
# Branch-Typ ci/ ist in branch-projekte.txt „übergreifend“: Die Projekt-Schranke prüft ihn nicht,
# denn einige Fälle hier committen bewusst zwei Projekte auf einmal (Vermerk je Projekt).
git worktree add -q -b ci/hookfaelle-42 "$REPO-wt" || exit 2
cd "$REPO-wt" || exit 2
echo "Test-Worktree: $REPO-wt"
C=02_Softwareentwicklung_IT/concertify
A=02_Softwareentwicklung_IT/personal_ai_agent
mkdir -p "$C" "$A/backend"
FEHLER=0
START=$(git rev-list --count HEAD 2>/dev/null || echo 0)
trailer() { git log -1 --format=%B | grep '^Prueftor-uebersprungen:' | sed 's/Prueftor-uebersprungen: //' | tr '\n' ';'; }
trailer_in_datei() {  # Trailer-Zeilen in der zuletzt geschriebenen Nachrichtendatei (nach einem Abbruch)
    local datei
    datei="$(git rev-parse --absolute-git-dir)/COMMIT_EDITMSG"
    if [[ -r "$datei" ]]; then grep -c '^Prueftor-uebersprungen:' "$datei"; else echo 0; fi
    return 0
}
pruefe() {  # $1 Fall, $2 erwartet, $3 tatsächlich
    if [[ "$2" == "$3" ]]; then echo "ok    $1: $3"; else echo "FEHLER $1: erwartet [$2], bekommen [$3]"; FEHLER=1; fi
}
q() { git commit -q "$@" >/dev/null 2>&1; echo $?; }

echo x > "$C/x.py"; git add "$C/x.py"
pruefe F1-exit 0 "$(q -m 'F1 Code ohne venv')"; pruefe F1 "concertify (venv fehlt);" "$(trailer)"

echo d > doku.md; git add doku.md
pruefe F2-exit 0 "$(q -m 'F2 nur Doku')"; pruefe F2 "" "$(trailer)"

echo y > "$C/y.py"; echo z > "$A/z.py"; git add "$C/y.py" "$A/z.py"
pruefe F3-exit 0 "$(q -m 'F3 zwei Projekte')"
pruefe F3 "personal_ai_agent (venv fehlt);concertify (venv fehlt);" "$(trailer)"

echo w >> "$C/y.py"; git add "$C/y.py"
pruefe F4-exit 0 "$(q --amend --no-edit)"
pruefe F4-amend-kein-Doppel "personal_ai_agent (venv fehlt);concertify (venv fehlt);" "$(trailer)"

echo v > "$C/v.py"; git add "$C/v.py"
pruefe F5-exit 0 "$(GIT_EDITOR=true q -e -m 'F5 Editor')"; pruefe F5 "concertify (venv fehlt);" "$(trailer)"

echo o > "$C/o.py"; git add "$C/o.py"
pruefe F5b-exit 0 "$(q --only "$C/o.py" -m 'F5b --only')"; pruefe F5b "concertify (venv fehlt);" "$(trailer)"

mkdir -p "$C/.venv/Scripts"; printf '#!/bin/sh\nexit 1\n' > "$C/.venv/Scripts/python.exe"; chmod +x "$C/.venv/Scripts/python.exe"
echo u > "$A/u.py"; echo t > "$C/t.py"; git add "$A/u.py" "$C/t.py"
pruefe F6-rot-bricht-ab 1 "$(q -m 'F6 rot')"
pruefe F6-Vermerk-leer "" "$(cat "$(git rev-parse --absolute-git-dir)/prueftor-uebersprungen")"
pruefe F8-exit 0 "$(q --no-verify -m 'F8 no-verify nach Abbruch')"; pruefe F8 "" "$(trailer)"
mv "$C/.venv" venv-weg

echo s > "$A/s.py"; git add "$A/s.py"
pruefe F9-exit 0 "$(q -m 'F9 agent ohne venv')"; pruefe F9 "personal_ai_agent (venv fehlt);" "$(trailer)"

echo p > "$A/p.py"; git add "$A/p.py"
pruefe F11-leer-bricht-ab 1 "$(q -m '')"
pruefe F13-Raute-ohne-Editor 0 "$(q -m '#123')"; pruefe F13 "personal_ai_agent (venv fehlt);" "$(trailer)"

echo e > "$A/e.py"; git add "$A/e.py"
pruefe F14-Editor-nur-Vorlage-bricht-ab 1 "$(GIT_EDITOR=true q)"
git config core.commentChar ';'
pruefe F15-Semikolon-Editor-nur-Vorlage-bricht-ab 1 "$(GIT_EDITOR=true q)"
pruefe F16-Semikolon-ohne-Editor 0 "$(q -m '; F16')"; pruefe F16 "personal_ai_agent (venv fehlt);" "$(trailer)"
git config --unset core.commentChar

echo c > "$A/c.py"; git add "$A/c.py"
git config commit.cleanup strip
pruefe F17-cleanup-strip-nur-Kommentar-bricht-ab 1 "$(q -m '# nur Kommentar')"
git config --unset commit.cleanup

# Gits Leerregeln nachgemessen mit Git 2.54 (ohne Hooks): scissors lässt Kommentare stehen und
# schneidet nur mit Editor an der Scherenzeile ab; reine Signed-off-by-Zeilen gelten als leer;
# -v schneidet den Diff ab; verbatim ist nur bei null Zeichen leer.
# Jeder Fall bekommt eine eigene gestagte Datei, damit ein falscher Commit den nächsten Fall nicht verdeckt.
N=0
neu() { N=$((N+1)); echo "$N" > "$A/n$N.py"; git add "$A/n$N.py"; }
git config commit.cleanup scissors
neu; pruefe F18-scissors-Raute-ohne-Editor 0 "$(q -m '#123')"; pruefe F18 "personal_ai_agent (venv fehlt);" "$(trailer)"
neu; pruefe F19-scissors-Editor-nur-Vorlage-bricht-ab 1 "$(GIT_EDITOR=true q)"
git config --unset commit.cleanup
neu; pruefe F20-signoff-Editor-nur-Vorlage-bricht-ab 1 "$(GIT_EDITOR=true q -s)"
neu; pruefe F21-nur-Signed-off-by-bricht-ab 1 "$(q -m 'Signed-off-by: x <x@example.invalid>')"
neu; pruefe F22-v-Editor-nur-Vorlage-bricht-ab 1 "$(GIT_EDITOR=true q -v)"
git config commit.cleanup verbatim
neu; pruefe F23-verbatim-Leerzeichen 0 "$(q -m '   ')"; pruefe F23 "personal_ai_agent (venv fehlt);" "$(trailer)"
neu; pruefe F24-verbatim-leer-bricht-ab 1 "$(q -m '')"
git config --unset commit.cleanup
SCHERE='# ------------------------ >8 ------------------------'
neu; pruefe F25-Schere-von-Hand-ohne-v 0 "$(GIT_EDITOR="f(){ printf '\n$SCHERE\nunten\n' > \"\$1\"; }; f" q)"
pruefe F25 "personal_ai_agent (venv fehlt);" "$(trailer)"
neu; pruefe F26-v-mit-Text 0 "$(GIT_EDITOR='f(){ { echo "F26 Text"; cat "$1"; } > "$1.neu" && mv "$1.neu" "$1"; }; f' q -v)"
pruefe F26-Trailer-ueberlebt-Schere "personal_ai_agent (venv fehlt);" "$(trailer)"

# Runde-3-Befund 1: unveraenderte Nachrichtenvorlage (commit.template). Git bricht ab, sobald ein
# Editor lief und der Bereinigungsmodus nicht verbatim ist; der Hook darf dann keinen Trailer
# anhaengen, sonst zaehlt der Trailer als Bearbeitung und Git committet doch.
git config commit.template "$REPO/vorlage.txt"
printf 'Vorlagentext\nzweite Zeile\n' > "$REPO/vorlage.txt"
neu; pruefe F27-Vorlage-unveraendert-bricht-ab 1 "$(GIT_EDITOR=true q)"
pruefe F27-kein-Trailer 0 "$(trailer_in_datei)"
neu; pruefe F28-Vorlage-geaendert 0 "$(GIT_EDITOR='f(){ echo "Geaenderte Nachricht" > "$1"; }; f' q)"
pruefe F28-Trailer "personal_ai_agent (venv fehlt);" "$(trailer)"
git config --unset commit.template

# Runde-3-Befund 2: Kommentarzeichen aus core.commentString (statt nur core.commentChar). Die
# Scherenzeile wird daraus gebaut; `git stripspace --strip-comments` beachtet die Einstellung selbst.
# MSYS_NO_PATHCONV=1: Git Bash unter Windows macht aus dem Argument `//` sonst einen Pfad und
# speichert `/` (gemessen mit Git 2.54). Die Folgezeile prueft den gespeicherten Wert.
MSYS_NO_PATHCONV=1 git config core.commentString '//'
pruefe F29-commentString-gesetzt '//' "$(git config --get core.commentString)"
git config commit.cleanup scissors
neu; pruefe F29-commentString-Schere-bricht-ab 1 "$(GIT_EDITOR="f(){ printf '// ------------------------ >8 ------------------------\nRest unter der Schere\n' > \"\$1\"; }; f" q)"
pruefe F29-kein-Trailer 0 "$(trailer_in_datei)"
git config --unset core.commentString
git config --unset commit.cleanup

# Runde-4-Befund E1: commit.template mit `~` wird über `git config --path` aufgelöst. HOME zeigt
# für diesen Fall auf einen Temp-Ordner mit der Vorlage; Editor unverändert -> Abbruch ohne Trailer.
FAKEHOME="$REPO-home"; mkdir -p "$FAKEHOME"
printf 'Vorlagentext\nzweite Zeile\n' > "$FAKEHOME/vorlage.txt"
git config commit.template '~/vorlage.txt'
pruefe F30-Vorlage-gesetzt '~/vorlage.txt' "$(git config --get commit.template)"
neu; pruefe F30-Vorlage-tilde-bricht-ab 1 "$(HOME="$FAKEHOME" GIT_EDITOR=true q)"
pruefe F30-kein-Trailer 0 "$(trailer_in_datei)"
git config --unset commit.template

# Runde-4-Befund E3, Reihenfolge 1 (commentChar zuerst, commentString zuletzt): Git nutzt den
# zuletzt gelesenen Wert, hier '//'. Die Nachricht besteht nur aus der gültigen Schere und Text
# darunter; mit commit.cleanup=scissors und unverändertem Editor schneidet Git alles ab -> Abbruch.
git config core.commentChar ';'
MSYS_NO_PATHCONV=1 git config core.commentString '//'
pruefe F31-Kommentar-zuletzt '//' "$(git config --get-regexp '^core\.comment(char|string)$' | tail -n 1 | sed 's/^[^ ]* //')"
git config commit.cleanup scissors
neu; pruefe F31-Reihenfolge1-Schere-bricht-ab 1 "$(GIT_EDITOR="f(){ printf '// ------------------------ >8 ------------------------\nRest unter der Schere\n' > \"\$1\"; }; f" q)"
pruefe F31-kein-Trailer 0 "$(trailer_in_datei)"
git config --unset commit.cleanup; git config --unset core.commentChar; git config --unset core.commentString

# Runde-4-Befund E3, Reihenfolge 2 (commentString zuerst, commentChar zuletzt): Git nutzt ';'.
MSYS_NO_PATHCONV=1 git config core.commentString '//'
git config core.commentChar ';'
pruefe F32-Kommentar-zuletzt ';' "$(git config --get-regexp '^core\.comment(char|string)$' | tail -n 1 | sed 's/^[^ ]* //')"
git config commit.cleanup scissors
neu; pruefe F32-Reihenfolge2-Schere-bricht-ab 1 "$(GIT_EDITOR="f(){ printf '; ------------------------ >8 ------------------------\nRest unter der Schere\n' > \"\$1\"; }; f" q)"
pruefe F32-kein-Trailer 0 "$(trailer_in_datei)"
git config --unset commit.cleanup; git config --unset core.commentString; git config --unset core.commentChar

# Issue #58: Im Worktree fehlt das venv, im Hauptordner ($REPO) liegt es -> das Tor prüft mit dem
# venv des Hauptordners statt nur den Trailer zu vermerken. --only hält ältere, noch gestagte
# Agent-Dateien (ohne venv) aus diesen Commits heraus.
mkdir -p "$REPO/$C/.venv/Scripts"
printf '#!/bin/sh\nexit 1\n' > "$REPO/$C/.venv/Scripts/python.exe"; chmod +x "$REPO/$C/.venv/Scripts/python.exe"
echo h > "$C/h.py"; git add "$C/h.py"
pruefe F33-Hauptordner-venv-rot-bricht-ab 1 "$(q --only "$C/h.py" -m 'F33 Hauptordner-venv rot')"
printf '#!/bin/sh\nexit 0\n' > "$REPO/$C/.venv/Scripts/python.exe"
pruefe F34-Hauptordner-venv-gruen 0 "$(q --only "$C/h.py" -m 'F34 Hauptordner-venv gruen')"
pruefe F34-kein-Trailer "" "$(trailer)"
mv "$REPO/$C/.venv" "$REPO/venv-haupt-weg"

pruefe Commits-neu 15 "$(( $(git rev-list --count HEAD) - START ))"
exit $FEHLER

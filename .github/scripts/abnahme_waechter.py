"""PR-Waechter fuer geschuetzte Abnahmetests (`tests/abnahme/`) und Waechterdateien."""

from __future__ import annotations

from dataclasses import dataclass
import html
import os
from pathlib import Path
import re
import subprocess
import sys

ABNAHME_RE = re.compile(r"(?:^|/)tests/abnahme(?:/|$)", re.IGNORECASE)
SELF_GUARD_RE = re.compile(
    r"^\.github/(?:workflows/abnahme-waechter\.yml|scripts/(?:abnahme_waechter|test_abnahme_waechter)\.py)$",
    re.IGNORECASE,
)
REASON_RE = re.compile(r"^\s*(?:[-*]\s+)?Abnahmetest-(?:Ae|Ä)nderung\s*:\s*(.+)$")
MIN_REASON_NON_WS = 10

_WARNING_TEXT = (
    "Geschuetzte Abnahme-/Waechter-Datei geaendert — "
    "pruefen, ob Thinker/Master oder Mensch diese Aenderung freigegeben hat."
)
_ERROR_NO_REASON = (
    "Geschuetzte Dateien (tests/abnahme/ oder Waechter-Skript) geaendert ohne "
    "'Abnahmetest-Aenderung: <Begruendung>' (mind. 10 Zeichen) in der PR-Beschreibung."
)
_HELP_TEXT = (
    "Verwendung:\n"
    "  abnahme_waechter.py --base <SHA> --head <SHA> [--pr-body-file <Pfad>] [--summary-file <Pfad>]\n"
    "  abnahme_waechter.py --files-nul <Pfad> [--pr-body-file <Pfad>] [--summary-file <Pfad>]\n"
)


@dataclass(frozen=True)
class CliConfig:
    """Aufgeloeste CLI-Parameter fuer den Abnahme-Waechter."""

    base: str | None = None
    head: str | None = None
    files_nul: str | None = None
    pr_body_file: str | None = None
    summary_file: str | None = None
    show_help: bool = False


class GuardError(Exception):
    """Fail-closed Fehler mit expliziter Ursache fuer ::error::-Ausgabe."""


def _emit_line(text: str) -> None:
    try:
        print(text)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "utf-8"
        safe = text.encode(enc, errors="replace").decode(enc, errors="replace")
        print(safe)


def _escape_cmd_data(value: str) -> str:
    return value.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _escape_cmd_prop(value: str) -> str:
    return (
        _escape_cmd_data(value)
        .replace(":", "%3A")
        .replace(",", "%2C")
    )


def _escape_summary_text(value: str) -> str:
    normalized = value.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    escaped = html.escape(normalized, quote=True)
    return escaped.replace("|", "&#124;").replace("`", "&#96;")


def _parse_args(argv: list[str] | None) -> CliConfig:
    tokens = list(sys.argv[1:] if argv is None else argv)
    values: dict[str, str] = {}
    value_flags = {
        "--base": "base",
        "--head": "head",
        "--files-nul": "files_nul",
        "--pr-body-file": "pr_body_file",
        "--summary-file": "summary_file",
    }

    idx = 0
    while idx < len(tokens):
        token = tokens[idx]
        if token in ("-h", "--help"):
            return CliConfig(show_help=True)
        matched = False
        for flag, key in value_flags.items():
            if token == flag:
                if idx + 1 >= len(tokens):
                    raise GuardError(f"Fehlender Wert fuer Option {flag}.")
                values[key] = tokens[idx + 1]
                idx += 2
                matched = True
                break
            if token.startswith(f"{flag}="):
                values[key] = token.split("=", 1)[1]
                idx += 1
                matched = True
                break
        if not matched:
            raise GuardError(f"Unbekannte Option: {token}")

    has_git = "base" in values or "head" in values
    has_nul = "files_nul" in values
    if has_git and has_nul:
        raise GuardError("--files-nul darf nicht mit --base/--head kombiniert werden.")
    if has_git and ("base" not in values or "head" not in values):
        raise GuardError("--base und --head muessen gemeinsam angegeben werden.")
    if not has_git and not has_nul:
        raise GuardError("Entweder --base/--head oder --files-nul angeben.")

    return CliConfig(
        base=values.get("base"),
        head=values.get("head"),
        files_nul=values.get("files_nul"),
        pr_body_file=values.get("pr_body_file"),
        summary_file=values.get("summary_file"),
    )


def _validate_git_ref(ref: str, label: str) -> None:
    if not ref or ref.startswith("-") or "\x00" in ref or "\n" in ref or "\r" in ref:
        raise GuardError(f"Ungueltige Git-Referenz fuer {label}: {ref!r}")
    if any(ch.isspace() for ch in ref):
        raise GuardError(f"Leerzeichen in Git-Referenz fuer {label} unzulaessig.")


def _decode_nul_paths(raw: bytes) -> list[str]:
    return [chunk.decode("utf-8", errors="replace") for chunk in raw.split(b"\x00") if chunk]


def _load_changed_paths(cfg: CliConfig) -> list[str]:
    if cfg.files_nul is not None:
        try:
            raw = Path(cfg.files_nul).read_bytes()
        except OSError as exc:
            raise GuardError(f"Dateiliste konnte nicht gelesen werden: {exc}") from exc
        return _decode_nul_paths(raw)

    assert cfg.base is not None and cfg.head is not None
    _validate_git_ref(cfg.base, "--base")
    _validate_git_ref(cfg.head, "--head")
    try:
        proc = subprocess.run(
            ["git", "diff", "--name-only", "--no-renames", "-z", f"{cfg.base}...{cfg.head}", "--"],
            capture_output=True,
            check=False,
        )
    except OSError as exc:
        raise GuardError(f"git diff fehlgeschlagen: {exc}") from exc

    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        detail = f": {err}" if err else ""
        raise GuardError(f"git diff beendet mit Exit {proc.returncode}{detail}")

    return _decode_nul_paths(proc.stdout)


def _classify_paths(paths: list[str]) -> list[tuple[str, str]]:
    hits: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw_path in paths:
        norm = raw_path.replace("\\", "/")
        if norm in seen:
            continue
        if ABNAHME_RE.search(norm):
            hits.append(("Abnahmetest", norm))
            seen.add(norm)
        elif SELF_GUARD_RE.match(norm):
            hits.append(("Waechter", norm))
            seen.add(norm)
    return hits


def _extract_valid_reason(pr_body_file: str | None) -> str | None:
    if pr_body_file is None:
        return None
    try:
        body_text = Path(pr_body_file).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise GuardError(f"PR-Beschreibung konnte nicht gelesen werden: {exc}") from exc

    for line in body_text.splitlines():
        match = REASON_RE.match(line)
        if not match:
            continue
        reason = match.group(1).strip()
        if len(re.sub(r"\s+", "", reason)) >= MIN_REASON_NON_WS:
            return reason
    return None


def _write_summary(summary_target: str | None, content: str) -> None:
    target_path = summary_target if summary_target is not None else os.environ.get("GITHUB_STEP_SUMMARY")
    if not target_path:
        return
    path = Path(target_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def _format_hits_summary(hits: list[tuple[str, str]], reason: str | None) -> str:
    lines = [
        "### Abnahme-Waechter",
        "",
        "| Kategorie | Datei |",
        "|---|---|",
    ]
    for kategorie, pfad in hits:
        lines.append(f"| {_escape_summary_text(kategorie)} | <code>{_escape_summary_text(pfad)}</code> |")
    lines.append("")
    if reason is not None:
        lines.append(f"Freigabe-Begruendung: {_escape_summary_text(reason)}")
    else:
        lines.append("Status: **Blockiert** — gueltige Begruendung in PR-Beschreibung fehlt.")
    lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Prueft geaenderte Dateien auf geschuetzte Abnahmetests oder Waechterdateien."""
    try:
        cfg = _parse_args(argv)
        if cfg.show_help:
            _emit_line(_HELP_TEXT.rstrip("\n"))
            return 0
        paths = _load_changed_paths(cfg)
        hits = _classify_paths(paths)
        if not hits:
            _write_summary(
                cfg.summary_file,
                "Abnahme-Waechter: keine Dateien unter tests/abnahme/ oder am Waechter geaendert.\n",
            )
            return 0

        for _, pfad in hits:
            _emit_line(f"::warning file={_escape_cmd_prop(pfad)}::{_escape_cmd_data(_WARNING_TEXT)}")

        reason = _extract_valid_reason(cfg.pr_body_file)
        _write_summary(cfg.summary_file, _format_hits_summary(hits, reason))
        if reason is None:
            _emit_line(f"::error::{_escape_cmd_data(_ERROR_NO_REASON)}")
            return 1
        return 0
    except GuardError as exc:
        _emit_line(f"::error::{_escape_cmd_data(str(exc))}")
        return 1


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())

"""
services/co_headliner_service.py
================================
Reine Logik fuer Co-Headliner / Doppel-Headliner eines Konzerts.

Speicherformat in concert_data.json (analog zu support_acts):
    concert_data["co_headliners"][artist][date] = ["Co-Headliner A", ...]

Ein Act ist entweder Support-Act ODER Co-Headliner desselben Konzerts,
niemals doppelt in beiden Listen. Kein Datei-IO -- 100% unit-testbar.
"""


def _contains_ci(names: list[str], target: str) -> bool:
    needle = target.casefold()
    return any(n.casefold() == needle for n in names)


def _remove_ci(names: list[str], target: str) -> tuple[list[str], bool]:
    needle = target.casefold()
    filtered = [n for n in names if n.casefold() != needle]
    return filtered, len(filtered) != len(names)


def _cleanup_empty_nested(root: dict, artist: str, date: str) -> None:
    dates = root.get(artist)
    if not isinstance(dates, dict):
        return
    if not dates.get(date):
        dates.pop(date, None)
    if not dates:
        root.pop(artist, None)


def get_co_headliners(concert_data: dict, artist: str, date: str) -> list[str]:
    """Liefert eine Kopie der gespeicherten Co-Headliner fuer Artist + Datum."""
    acts = (
        concert_data.get("co_headliners", {})
        .get(artist, {})
        .get(date, [])
    )
    return list(acts) if isinstance(acts, list) else []


def set_co_headliner(
    concert_data: dict,
    artist: str,
    date: str,
    act: str,
    enabled: bool = True,
) -> tuple[bool, str | None]:
    """Stuft einen Act zwischen Support Act und Co-Headliner um.

    Returns:
        (ok, error). Fehler-Codes: "missing fields", "same as headliner".
    """
    artist = (artist or "").strip()
    date = (date or "").strip()
    act = (act or "").strip()
    if not all([artist, date, act]):
        return False, "missing fields"
    if act.casefold() == artist.casefold():
        return False, "same as headliner"

    support_root = concert_data.setdefault("support_acts", {})
    co_root = concert_data.setdefault("co_headliners", {})

    if enabled:
        # Aus support_acts entfernen (falls dort gefuehrt)
        if isinstance(support_root.get(artist, {}).get(date), list):
            new_supports, _ = _remove_ci(support_root[artist][date], act)
            support_root[artist][date] = new_supports
            _cleanup_empty_nested(support_root, artist, date)
        co_list = co_root.setdefault(artist, {}).setdefault(date, [])
        if not _contains_ci(co_list, act):
            co_list.append(act)
    else:
        # Zurueck nach support_acts verschieben
        if isinstance(co_root.get(artist, {}).get(date), list):
            new_cos, _ = _remove_ci(co_root[artist][date], act)
            co_root[artist][date] = new_cos
            _cleanup_empty_nested(co_root, artist, date)
        sup_list = support_root.setdefault(artist, {}).setdefault(date, [])
        if not _contains_ci(sup_list, act):
            sup_list.append(act)

    return True, None


def remove_co_headliner(concert_data: dict, artist: str, date: str, act: str) -> bool:
    """Entfernt einen Act aus co_headliners (case-insensitiv).

    Returns:
        True wenn mindestens ein Eintrag entfernt wurde.
    """
    co_root = concert_data.get("co_headliners", {})
    current = co_root.get(artist, {}).get(date)
    if not isinstance(current, list):
        return False
    filtered, changed = _remove_ci(current, (act or "").strip())
    if changed:
        co_root[artist][date] = filtered
        _cleanup_empty_nested(co_root, artist, date)
    return changed

"""Namen der Angehoerigen kommen aus einer lokalen, nicht versionierten Datei.

Issue #220: Echte Namen von Angehoerigen stehen weder im versionierten Code
noch im Prompt. Jede Stelle, die solche Namen braucht (Prompt-Beispiele, der
Faehigkeiten-Block, die Zwillings-Erkennung, das Trainings-Skript), holt sie
ueber dieses Modul.

Quelle ist ``backend/personen.local.json`` (per ``.gitignore`` draussen - sie
enthaelt die echten Namen des Nutzers). Fehlt sie, liest das Modul
``backend/personen.example.json`` mit synthetischen Beispielnamen und schreibt
**einmal je Prozess und Pfad** einen Hinweis ins Log. Ein Pfad aus der
Umgebungsvariablen ``PERSONEN_DATEI`` gewinnt immer - so laufen die Tests
reproduzierbar mit Beispielnamen, egal ob auf dem Rechner eine lokale Datei liegt.

Die lokale Datei muss nicht vollstaendig sein: Fehlende Schluessel ergaenzt das
Modul aus der Beispieldatei (die lokalen Namen haben Vorrang), und es nennt die
fehlenden Schluessel **ohne Namen** einmal im Log.

Sebastians eigener Name bleibt bewusst im Code: er ist oeffentlich (Portfolio,
GitHub). Nur die Namen der Angehoerigen wandern in die lokale Datei.

Schluessel (Reihenfolge = Reihenfolge in Beispielen):

    zwillingsbruder   der Zwillingsbruder
    vater             der Vater ("Mein Papa <Name>")
    oma               die Grossmutter
    bruder            der Bruder
    bekannter         ein bekannter Mensch (Kosename)
    person            ein generischer Beispielname (Statuszeilen, Schema)
"""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Dict, List, Tuple

logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[2]

#: Datei mit den echten Namen - nicht versioniert.
STANDARD_PFAD = BACKEND_DIR / "personen.local.json"
#: Vorlage mit synthetischen Beispielnamen - versioniert.
BEISPIEL_PFAD = BACKEND_DIR / "personen.example.json"
#: Umgebungsvariable, die die Quelle ueberschreibt (Tests, andere Rechner).
UMGEBUNG_VARIABLE = "PERSONEN_DATEI"

#: Schluessel, die dieses Modul kennt.
SCHLUESSEL = ("zwillingsbruder", "vater", "oma", "bruder", "bekannter", "person")

_ZWISCHEN = ("zwillingsbruder", "oma", "vater")

#: Lesepuffer je Pfad: {pfad: (merkmale, daten)}. Eine unveraenderte Datei wird
#: nicht erneut gelesen, eine geaenderte schon (Befund 4). Als Merkmale zaehlen
#: Aenderungszeit, Groesse **und** Dateikennung (``st_ino``/``st_dev``), damit
#: ein Umschreiben mit gleicher Zeit aber anderer Groesse erkannt wird, ein
#: Wegloeschen den alten Eintrag nicht wiederbelebt (R2-1) und ein Neuanlegen
#: mit gleicher Zeit und Groesse die neue Datei von der alten unterscheidet
#: (R3-1). Die Merkmale bildet :func:`_merkmale`.
_puffer: Dict[str, Tuple[Tuple[int, int, int, int], Dict[str, str]]] = {}
#: Gemeldete Warnungen als Paar ``(pfad, art)``, damit die Warnung **einmal je
#: Prozess, Pfad und Meldungsart** kommt (Befund 1 + 3, R2-3). Meldungsarten:
#: ``rueckfall`` (keine lokale Datei), ``fehlende_schluessel`` (unvollstaendige
#: lokale Datei), ``unlesbar`` (kaputte/unlesbare Datei).
_gemeldet: set = set()
#: Schuetzt Pruefen und Merken in :data:`_gemeldet`, den Pufferzugriff in
#: :func:`_lesen_gepuffert` und das Leeren in :func:`zuruecksetzen` gegen
#: gleichzeitige Aufrufe (R2-2, R3-2).
_sperre = threading.Lock()
#: Generationszaehler. :func:`zuruecksetzen` erhoeht ihn zusammen mit dem Leeren
#: von :data:`_puffer` und :data:`_gemeldet`. Ein Leselauf merkt sich vor dem
#: Lesen die Generation und puffert nur, wenn sie sich waehrend des Lesens nicht
#: geaendert hat - so kann ein Lauf, der waehrend eines Zuruecksetzens liest, den
#: Puffer nicht direkt nach dem Leeren wieder fuellen (R3-2 Rest).
_generation: int = 0


def zuruecksetzen() -> None:
    """Leert Lesepuffer und Warnungsgedaechtnis und erhoeht die Generation.

    Laeuft unter :data:`_sperre`, damit kein gleichzeitiger Aufruf waehrend des
    Leerens etwas merkt oder ein gerade gemerkter Eintrag verloren geht (R3-2).
    Der Generationszaehler :data:`_generation` wird im selben geschuetzten
    Abschnitt erhoeht, damit ein laufender Lesevorgang erkennt, dass er seinen
    Puffereintrag nicht mehr schreiben darf (R3-2 Rest).
    """
    global _generation
    with _sperre:
        _puffer.clear()
        _gemeldet.clear()
        _generation += 1


def _pfad() -> Path:
    """Die zu lesende Namensdatei: Umgebungsvariable > lokale Datei > Beispiel."""
    gewuenscht = os.environ.get(UMGEBUNG_VARIABLE)
    if gewuenscht and gewuenscht.strip():
        return Path(gewuenscht.strip())
    if STANDARD_PFAD.exists():
        return STANDARD_PFAD
    return BEISPIEL_PFAD


def _lokaler_pfad() -> Path:
    """Der *gewuenschte* lokale Pfad (ohne Rueckfall auf die Beispieldatei)."""
    gewuenscht = os.environ.get(UMGEBUNG_VARIABLE)
    if gewuenscht and gewuenscht.strip():
        return Path(gewuenscht.strip())
    return STANDARD_PFAD


def _lesen(pfad: Path) -> Dict[str, str]:
    """Liest ``{schluessel: name}`` aus einer JSON-Datei.

    Nur Schluessel aus :data:`SCHLUESSEL` werden uebernommen; Zusatzfelder wie
    ``_hinweis`` in der Beispieldatei fallen weg (Befund 2). ``{}`` bei jedem
    Fehler - eine kaputte Datei darf nie den Prompt brechen.
    """
    try:
        with open(pfad, "r", encoding="utf-8") as f:
            daten = json.load(f)
    except FileNotFoundError:
        return {}
    except Exception as exc:  # kaputte Datei darf nie den Prompt brechen
        _warnung_einmal(
            "unlesbar", pfad, "Namensdatei %s nicht lesbar (%s)", pfad, type(exc).__name__
        )
        return {}
    if not isinstance(daten, dict):
        _warnung_einmal("unlesbar", pfad, "Namensdatei %s enthaelt kein Objekt", pfad)
        return {}
    return {
        k: v.strip()
        for k, v in daten.items()
        if k in SCHLUESSEL and isinstance(v, str) and v.strip()
    }


def _merkmale(pfad: Path) -> Tuple[int, int, int, int] | None:
    """Aenderungsmerkmale einer Datei - oder ``None``, wenn sie fehlt.

    Vier Merkmale: Aenderungszeit, Groesse, Dateikennung (``st_ino``) und
    Geraet (``st_dev``). Zeit und Groesse allein genuegen nicht, weil ein
    Loeschen mit anschliessendem Neuanlegen beide gleich lassen kann; die
    Dateikennung unterscheidet dann die neue Datei von der alten (R3-1). Auf
    diesem System ist ``st_ino`` nie 0 (Windows fuellt es seit Python 3.5 aus
    dem Dateiindex), deshalb traegt es hier wirklich zur Unterscheidung bei.
    """
    try:
        stat = pfad.stat()
    except OSError:
        return None
    return (stat.st_mtime_ns, stat.st_size, stat.st_ino, stat.st_dev)


def _lesen_gepuffert(pfad: Path) -> Dict[str, str]:
    """Wie :func:`_lesen`, liest eine unveraenderte Datei aber nicht erneut.

    Aenderungsmerkmale sind Zeit, Groesse und Dateikennung (:func:`_merkmale`,
    R2-1 + R3-1). Fehlt die Datei, wird ein alter Puffereintrag entfernt -
    sonst koennte ein spaeteres Wiederanlegen den alten Inhalt wiederbeleben.
    Gepuffert wird nur, wenn die Merkmale **vor und nach** dem Lesen gleich
    sind; hat sich die Datei zwischen den beiden Messungen geaendert, bleibt
    das Ergebnis ungepuffert (R3-1), damit Inhalt und Merkmale nie
    auseinanderlaufen.

    Alle Zugriffe auf :data:`_puffer` laufen unter :data:`_sperre` (R3-2 Rest):
    vor dem Lesen wird die aktuelle :data:`_generation` gemerkt, nach dem Lesen
    wird nur gepuffert, wenn sie unveraendert ist. Hat :func:`zuruecksetzen`
    waehrend des Lesens geleert und die Generation erhoeht, gibt es die
    gelesenen Daten zurueck, ohne den Puffer zu fuellen. Die Sperre wird **nicht**
    um :func:`_lesen` gehalten - ``_lesen`` ruft :func:`_warnung_einmal` auf, das
    dieselbe, nicht wiedereintrittsfaehige Sperre nimmt; die Sperre wird also nur
    kurz fuer den Pufferzugriff genommen (keine Verklemmung).
    """
    schluessel = str(pfad)
    vorher = _merkmale(pfad)
    if vorher is None:
        with _sperre:
            _puffer.pop(schluessel, None)
        return _lesen(pfad)
    with _sperre:
        generation = _generation
        zwischen = _puffer.get(schluessel)
        if zwischen is not None and zwischen[0] == vorher:
            return zwischen[1]
    daten = _lesen(pfad)
    nachher = _merkmale(pfad)
    with _sperre:
        if _generation != generation:
            # Zuruecksetzen lief waehrend des Lesens - nicht puffern.
            return daten
        if nachher is not None and nachher == vorher:
            _puffer[schluessel] = (vorher, daten)
        else:
            _puffer.pop(schluessel, None)
    return daten


def _warnung_einmal(art: str, pfad: Path, nachricht: str, *args) -> None:
    """Schreibt eine WARNUNG genau einmal je ``pfad`` und Meldungsart ``art``.

    Der Schluessel im Gedaechtnis ist das Paar ``(str(pfad), art)``, damit eine
    Rueckfall-Warnung nicht spaeter einen Hinweis auf fehlende Schluessel
    unterdrueckt (R2-3). Pruefen und Merken laufen unter einem
    Modul-:data:`threading.Lock`, damit gleichzeitige Aufrufe nicht doppelt
    melden (R2-2).
    """
    schluessel = (str(pfad), art)
    with _sperre:
        if schluessel in _gemeldet:
            return
        _gemeldet.add(schluessel)
    logger.warning(nachricht, *args)


def namen() -> Dict[str, str]:
    """Alle Namen als ``{Schluessel: Name}``.

    Fehlt die lokale Datei, kommen die Beispielnamen aus
    ``personen.example.json`` - dazu ein einmaliger Hinweis ins Log. Fehlen in
    der lokalen Datei einzelne Schluessel, ergaenzt das Modul sie aus der
    Beispieldatei (lokale Namen haben Vorrang) und nennt die fehlenden
    Schluessel einmal im Log.
    """
    lokal_pfad = _lokaler_pfad()
    daten = _lesen_gepuffert(lokal_pfad)
    beispiel = _lesen_gepuffert(BEISPIEL_PFAD)

    if not daten:
        _warnung_einmal(
            "rueckfall",
            lokal_pfad,
            "Keine lokale Namensdatei unter %s - es gelten die Beispielnamen aus %s",
            lokal_pfad,
            BEISPIEL_PFAD,
        )
        return dict(beispiel)

    fehlend = [k for k in SCHLUESSEL if k not in daten]
    if fehlend:
        _warnung_einmal(
            "fehlende_schluessel",
            lokal_pfad,
            "Lokale Namensdatei %s nennt diese Schluessel nicht: %s - "
            "dafuer gelten die Beispielnamen",
            lokal_pfad,
            ", ".join(fehlend),
        )

    zusammen = dict(beispiel)
    zusammen.update(daten)  # lokale Namen haben Vorrang (Befund 3)
    return zusammen


def name(schluessel: str, standard: str = "") -> str:
    """Der Name zu einem Schluessel; Beispielname, dann ``standard`` als Rueckfall."""
    return namen().get(schluessel) or standard or schluessel


def alle() -> List[str]:
    """Alle konfigurierten Namen in Schluessel-Reihenfolge (ohne Doppelte).

    Die erste Haelfte bildet die Beispiel-Gruppe fuer Prompt-Texte
    (Zwillingsbruder, Oma, Vater).
    """
    daten = namen()
    gesehen: List[str] = []
    for k in SCHLUESSEL:
        wert = daten.get(k)
        if wert and wert not in gesehen:
            gesehen.append(wert)
    return gesehen


def beispiele(*schluessel: str) -> str:
    """Kommagetrennte Namen der genannten Schluessel (Standard: Zwischen-Gruppe)."""
    daten = namen()
    reihe = schluessel or _ZWISCHEN
    return ", ".join(daten.get(k) or name(k) for k in reihe)


def ersetze(text: str) -> str:
    """Ersetzt ``{{schluessel}}`` in einem Text durch die konfigurierten Namen."""
    daten = namen()
    for k in SCHLUESSEL:
        platzhalter = "{{" + k + "}}"
        if platzhalter in text:
            text = text.replace(platzhalter, daten.get(k) or name(k))
    return text


def quelle() -> str:
    """Der Pfad der gerade gelesenen Datei (fuer Log und Doku)."""
    return str(_pfad())

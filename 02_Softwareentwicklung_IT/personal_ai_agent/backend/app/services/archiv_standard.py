"""
Der Standard-Wissensspeicher: erst der volle Index, dann der alte.

Was das hier ist
================

Der Agent hat zwei Wege in die alten Gespraeche:

  **Der volle Index** (``app.services.archiv_suche``) liest den Index des
  Schwesternprojekts *mit* dem WhatsApp-Vollbestand (52.679 Chunks, 241.402
  WhatsApp-Nachrichten); die Vektoren liegen direkt in der Datenbank.

  **Der alte Dienst** (``app.services.archiv_service``) sucht im selben oder
  im alten Heimindex und holt die Vektoren aus der externen Datei
  (``archiv_vektor_path``, 30.891 x 1024 = Stand *vor* dem WhatsApp-Import).
  Er findet Wortlaut, aber aus den WhatsApp-Daten keine Bedeutung mehr.

Die Standard-Suche des Chats (``router.chat._archiv_treffer``), das
Modell-Werkzeug ``archiv_suchen`` und die Nachschau-Endpunkte
(``router.archiv``: ``/api/archiv/status`` und ``/api/archiv/suche``) nutzten
bisher den **alten** Dienst. Genau deshalb kam aus den WhatsApp-Daten nie ein
Zusammenhang an (Sebastians Befund vom 10.10.2026) — die Daten waren da, der Weg
dorthin fehlte. Bei den Nachschau-Endpunkten wog es doppelt: eine Fehlersuche,
die den alten Stand zeigt, verdeckt genau den Fehler, den sie finden soll.

Diese eine Stelle entscheidet
=============================

:class:`StandardArchiv` kapselt die Wahl: **erst der volle Index, dann der
alte.** Faellt der volle aus (Index auf dem Geraet nicht gefunden, Fehler),
traegt der alte allein; findet der volle nichts, bekommt der alte eine zweite
Chance. Ist keiner erreichbar, ist ``is_available`` ehrlich False und
``hybrid`` liefert eine leere Liste statt zu werfen — kein Chat wird
lahmgelegt, nichts wird still verschluckt.

Beide Dienste bleiben unveraendert. Welcher gerade traegt, sagt ``quelle``
(„voll", „alt" oder None) — nur zum Nachweis, nie eine Behauptung.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

GRUPPEN_HINWEIS = ("Fundstellen mit „WhatsApp-Gruppe“ im Titel stammen aus gemeinsamen Gruppen, dort schreiben "
                   "mehrere. Wer schrieb, steht in eckigen Klammern vor der Nachricht. Fehlt die Angabe, die "
                   "Aussage niemandem zuschreiben.")


def _voll() -> Any:
    """Der volle Index (``archiv_suche``) — frisch geholt, damit Tests ihn ersetzen."""
    from app.services.archiv_suche import archiv_suche
    return archiv_suche


def _alt() -> Any:
    """Der alte Dienst (``archiv_service``) — frisch geholt, damit Tests ihn ersetzen."""
    from app.services.archiv_service import archiv_service
    return archiv_service


def _als_liste(ergebnis: Any) -> List[Dict[str, Any]]:
    """Beide Rueckgabeformen auf eine Trefferliste bringen.

    Der alte Dienst gibt eine Liste zurueck, der volle ein Ergebnis-Dict mit
    ``treffer`` (samt ``sicher``/``grund``/``hinweis``). Die Form darf nicht
    nach aussen lecken — sonst prueft der Aufrufer das Falsche.
    """
    if isinstance(ergebnis, dict):
        treffer = ergebnis.get("treffer")
        return list(treffer) if isinstance(treffer, list) else []
    return list(ergebnis or [])


class StandardArchiv:
    """Ein Wissensspeicher nach aussen, zwei dahinter.

    ``voll``/``alt`` sind injizierbar (Tests); ohne Angabe werden die echten
    Dienste bei jedem Zugriff geholt.
    """

    def __init__(self, voll: Optional[Any] = None, alt: Optional[Any] = None):
        self._voll = voll
        self._alt = alt

    @property
    def voll(self) -> Any:
        return self._voll if self._voll is not None else _voll()

    @property
    def alt(self) -> Any:
        return self._alt if self._alt is not None else _alt()

    @property
    def quelle(self) -> Optional[str]:
        """„voll", „alt" oder None — wer gerade traegt (Nachweis, kein Versprechen)."""
        if getattr(self.voll, "is_available", False):
            return "voll"
        if getattr(self.alt, "is_available", False):
            return "alt"
        return None

    @property
    def is_available(self) -> bool:
        return self.quelle is not None

    def _ueber_weg(self, frage: str, top_k: Optional[int],
                   methode_voll: str, methode_alt: str) -> List[Dict[str, Any]]:
        """Einen Suchweg ueber beide Dienste fahren: erst voll, dann alt.

        ``methode_voll``/``methode_alt`` sind die **Methodennamen** der beiden
        Dienste — sie heissen unterschiedlich (der volle Index kennt
        ``volltext_suche``, der alte ``suche``; ``semantische_suche`` und
        ``hybrid`` heissen gleich). Fehlt einem Dienst die Methode, wird er
        uebergangen statt zu werfen. Beide Rueckgabeformen bringt
        :func:`_als_liste` auf eine Liste.
        """
        k = top_k or 5

        if getattr(self.voll, "is_available", False):
            fn = getattr(self.voll, methode_voll, None)
            if callable(fn):
                try:
                    treffer = _als_liste(fn(frage, top_k=k))
                except Exception as e:  # nie gegen eine Ausnahme anlaufen
                    logger.warning("Voller Index scheiterte (%s) — alter Dienst uebernimmt", e)
                    treffer = []
                if treffer:
                    return treffer

        if getattr(self.alt, "is_available", False):
            fn = getattr(self.alt, methode_alt, None)
            if callable(fn):
                try:
                    return _als_liste(fn(frage, top_k=k))
                except Exception as e:
                    logger.warning("Alter Archivdienst scheiterte ebenfalls: %s", e)
        return []

    def hybrid(self, frage: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """Treffer aus dem vollen Index; faellt der aus oder leer aus, aus dem alten."""
        return self._ueber_weg(frage, top_k, "hybrid", "hybrid")

    def kontakt(self, name: str) -> Dict[str, Any]:
        """Gespraeche mit einem Kontakt. Nur der volle Index kennt die Chattitel verlaesslich."""
        if not getattr(self.voll, "is_available", False):
            return {"status": "fehler", "namen": [], "gespraeche": [], "gruppe": False}
        return self.voll.gespraeche_zu_kontakt(name)

    def gruppen(self, name: str, fund: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """WhatsApp-Gruppen, in denen eine Person vorkommt."""
        fn = getattr(self.voll, "gruppen_zu_kontakt", None)
        if not callable(fn) or not getattr(self.voll, "is_available", False):
            return {"status": "fehler", "namen": [], "gruppen": []}
        return fn(name, fund)

    def gruppen_mitglieder(self, kennung: str) -> Optional[Dict[str, Any]]:
        return self.voll.gruppen_mitglieder(kennung)

    def quellen_zu(self, name: str) -> Tuple[List[str], List[str]]:
        fn = getattr(self.voll, "quellen_zu", None)
        return fn(name) if callable(fn) and getattr(self.voll, "is_available", False) else ([], [])

    def eingegrenzt(self, frage: str, top_k: int, **grenzen: Any) -> List[Dict[str, Any]]:
        """Suche in Zeitraum oder Quelle, ohne Rueckfall: Der alte Dienst kennt beides nicht."""
        if not getattr(self.voll, "is_available", False):
            return []
        return _als_liste(self.voll.hybrid(frage, top_k=top_k, **grenzen))

    def mit_gruppen(self, name: str, fund: Dict[str, Any], thema: str,
                    top_k: Optional[int] = None, **grenzen: Any) -> Tuple[List[Dict[str, Any]], str]:
        """(Treffer, Hinweis): erst der eigene Chat, dazu einzelne Stellen aus gemeinsamen Gruppen.

        Ohne Thema nur der eigene Chat: Das Neueste einer Gruppe hat mit der
        gefragten Person meist nichts zu tun.
        """
        k = top_k or 5
        eigene = self.in_gespraechen(thema, fund["gespraeche"], k, **grenzen) if fund["gespraeche"] else []
        if fund.get("gruppe") or not thema.strip():
            return eigene, ""
        kennungen = [g["kennung"] for g in self.gruppen(name, fund)["gruppen"]]
        aus_gruppen = self.in_gespraechen(thema, kennungen, k, **grenzen) if kennungen else []
        if not aus_gruppen:
            return eigene, ""
        platz = k if not eigene else min(max(1, k // 3), k - 1)      # der eigene Chat geht vor
        aus_gruppen = aus_gruppen[:platz]
        return eigene[:k - len(aus_gruppen)] + aus_gruppen, GRUPPEN_HINWEIS if aus_gruppen else ""

    def stelle(self, treffer: Dict[str, Any]) -> Optional[str]:
        """Stelle eines Treffers zum Weiterlesen; nur der volle Index kennt sie."""
        zeiger, fn = treffer.get("zeiger"), getattr(self.voll, "stelle", None)
        if not callable(fn) or not isinstance(zeiger, dict) or "ordinal" not in zeiger:
            return None
        return fn(zeiger.get("chat_kennung"), zeiger["ordinal"])

    def weiterlesen(self, stelle: str, richtung: str, anzahl: int) -> Dict[str, Any]:
        """Im Gespraech ab einer Stelle weiterlesen, ohne Rueckfall auf den alten Dienst."""
        if not getattr(self.voll, "is_available", False):
            return {"status": "fehler"}
        return self.voll.weiterlesen(stelle, richtung, anzahl)

    def kontakt_in_frage(self, frage: str) -> Optional[Dict[str, Any]]:
        """Kontakt und Thema aus einer Frage nach einem Austausch, sonst None."""
        fn = getattr(self.voll, "kontakt_in_frage", None)
        return fn(frage) if callable(fn) else None

    def vorabsuche(self, frage: str) -> List[Dict[str, Any]]:
        """Fundstellen fuer den Chat, bei „mit X geschrieben" nur aus den Chats mit X.

        Laesst sich der Kontakt nicht eindeutig zuordnen, steht statt fremder
        Stellen ein Eintrag ``{"hinweis": …}`` in der Liste, den das Modell liest.
        """
        fund = self.kontakt_in_frage(frage)
        if not fund:
            return self.hybrid(frage)
        name = fund["gesucht"]
        if fund["status"] == "fehler":
            return [{"hinweis": f"Der Chat-Index ist nicht erreichbar. Ob es einen Chat mit „{name}“ gibt, "
                                "ist gerade unbekannt. Sage das so und erfinde keine Fundstellen."}]
        if fund["status"] == "unsicher":
            return [{"hinweis": f"Einen Chat mit „{name}“ gibt es nicht, ähnlich heißen: "
                                f"{', '.join(fund['namen'][:5])}. Frage nach, ob das gemeint ist, und rate nicht."}]
        if fund["status"] == "mehrdeutig":
            namen = ", ".join(fund["namen"][:5]) + (" und weitere" if len(fund["namen"]) > 5 else "")
            return [{"hinweis": f"Zu „{name}“ passen mehrere Chats: {namen}. Frage nach, wer gemeint ist, "
                                "und rate nicht."}]
        if fund["status"] == "unbekannt":
            from app.services.archiv_suche import _woerter
            wort = _woerter(name)
            erwaehnt = [t for t in self.hybrid(frage, 20)
                        if set(wort) <= set(_woerter(f"{t.get('title') or ''} {t.get('text') or ''}"))][:5]
            return erwaehnt + [{"hinweis": f"Es wurde kein eigener Chat mit „{name}“ gefunden, er kann unter "
                                           "anderem Namen gespeichert sein. Sage das so. Fundstellen oben "
                                           "erwähnen den Namen nur und stammen aus anderen Gesprächen."}]
        treffer, gruppen_hinweis = self.mit_gruppen(name, fund, fund["thema"])
        hinweise = " ".join(h for h in (fund.get("hinweis"), gruppen_hinweis) if h)
        if treffer and hinweise:
            return treffer + [{"hinweis": hinweise}]
        return treffer or [{"hinweis": f"Den Chat mit „{fund['namen'][0]}“ gibt es, zum gefragten Thema wurde "
                                       "darin nichts gefunden. Sage das so."}]

    def in_gespraechen(self, thema: str, gespraeche: List[str],
                       top_k: Optional[int] = None, **grenzen: Any) -> List[Dict[str, Any]]:
        """Nur in diesen Gespraechen suchen, ohne Thema deren neueste Abschnitte.

        Bewusst ohne Rueckfall auf den alten Dienst: Der kennt den Filter nicht
        und wuerde Stellen aus fremden Chats als Antwort ausgeben.
        """
        k = top_k or 5
        if not thema.strip():
            return self.voll.juengste(gespraeche, k, **grenzen)
        return _als_liste(self.voll.hybrid(thema, top_k=k, gespraeche=gespraeche, **grenzen))

    def suche(self, frage: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """Volltextsuche ueber den Standardweg (voll: ``volltext_suche``, alt: ``suche``)."""
        return self._ueber_weg(frage, top_k, "volltext_suche", "suche")

    def semantische_suche(self, frage: str, top_k: Optional[int] = None) -> List[Dict[str, Any]]:
        """Bedeutungssuche ueber den Standardweg (beide Dienste: ``semantische_suche``)."""
        return self._ueber_weg(frage, top_k, "semantische_suche", "semantische_suche")

    def status(self) -> Dict[str, Any]:
        """Stand des **tragenden** Dienstes, plus ``quelle`` („voll"/„alt"/None).

        Der Endpunkt ``/api/archiv/status`` soll zeigen, was der Chat
        tatsaelich benutzt — sonst meldet die Fehlersuche den alten Stand
        (ohne WhatsApp) und verdeckt den Fehler, den sie finden soll. Der
        tragende Dienst liefert seinen eigenen Stand (``status`` beim alten,
        ``statistik`` beim vollen Index); fehlt beides, bleibt es ehrlich bei
        ``verfuegbar: True`` ohne weitere Felder.
        """
        quelle = self.quelle
        if quelle is None:
            return {"verfuegbar": False, "quelle": None}

        dienst = self.voll if quelle == "voll" else self.alt
        roh: Any = {}
        for name in ("status", "statistik"):
            fn = getattr(dienst, name, None)
            if callable(fn):
                try:
                    roh = fn() or {}
                except Exception as e:
                    logger.warning("Archiv-Status des tragenden Dienstes nicht lesbar: %s", e)
                    roh = {}
                break
        ergebnis: Dict[str, Any] = dict(roh) if isinstance(roh, dict) else {}
        ergebnis.setdefault("verfuegbar", True)
        ergebnis["quelle"] = quelle
        return ergebnis


# Einzige Instanz fuer den Standardweg (die Dienste darin werden trotzdem
# bei jedem Zugriff frisch geholt, siehe oben).
standard_archiv = StandardArchiv()

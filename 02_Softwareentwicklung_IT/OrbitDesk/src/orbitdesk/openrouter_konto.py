"""#841: Schlüssel, Budgets und Guthaben direkt bei OpenRouter lesen, unabhängig von Hermes.

Der Management Key liegt nur in den Windows-Anmeldeinformationen. Er wird allein an openrouter.ai geschickt, nie
angezeigt, protokolliert oder in eine Datei geschrieben. Gelesen wird ausschließlich, ändern kann OrbitDesk dort nichts.
"""
from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from . import signale

BASIS = "https://openrouter.ai/api/v1"
DIENST, NAME = "OrbitDesk", "openrouter-management-key"
SEITE, SEITEN_MAX = 100, 20
ALTER_S = 540.0            # der Dienst fragt alle zehn Minuten
VERALTET_S = 3600.0
_FORM = re.compile(r"sk-or-[A-Za-z0-9_-]{20,200}")
_RESET = {"daily": "tag", "weekly": "woche", "monthly": "monat"}


class KontoFehler(Exception):
    """Trägt nur einen eigenen Satz, nie Teile des Schlüssels oder der fremden Antwort."""


class _KeineUmleitung(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_a: Any, **_k: Any) -> None:      # der Schlüssel geht nie an eine andere Adresse
        return None


def _holen(pfad: str, schluessel: str) -> dict[str, Any]:
    anfrage = urllib.request.Request(BASIS + pfad, headers={"Accept": "application/json", "Authorization": "Bearer " + schluessel})
    with urllib.request.build_opener(_KeineUmleitung).open(anfrage, timeout=20) as antwort:
        return json.load(antwort)


class Tresor:
    """Windows-Anmeldeinformationen, fest gewählt: ohne sie wird nichts gespeichert statt unverschlüsselt."""

    @staticmethod
    def _ablage() -> Any:
        try:
            from keyring.backends.Windows import WinVaultKeyring
            ablage = WinVaultKeyring()
            ablage.persist = "local machine"      # bleibt auf diesem Rechner
            ablage.priority                       # noqa: B018 - wirft, wenn Windows die Ablage nicht anbietet
        except Exception:
            raise KontoFehler("Die Windows-Anmeldeinformationen sind hier nicht erreichbar.") from None
        return ablage

    def lesen(self) -> str:
        return self._ablage().get_password(DIENST, NAME) or ""

    def schreiben(self, wert: str) -> None:
        self._ablage().set_password(DIENST, NAME, wert)

    def loeschen(self) -> None:
        ablage = self._ablage()
        if ablage.get_password(DIENST, NAME):
            ablage.delete_password(DIENST, NAME)


def _betrag(wert: Any) -> float | None:
    return float(wert) if isinstance(wert, (int, float)) and not isinstance(wert, bool) and 0 <= wert < 1e6 else None


class Konto:
    def __init__(self, datei: Path, *, tresor: Any = None, holen: Callable[[str, str], dict[str, Any]] = _holen,
                 uhr: Callable[[], datetime] = lambda: datetime.now().astimezone()) -> None:
        self.datei, self.tresor, self.holen, self.uhr = datei, tresor or Tresor(), holen, uhr
        self._sperre, self._fehler = threading.Lock(), ""

    def _abrufen(self, schluessel: str) -> dict[str, Any]:
        try:
            zeilen: list[dict[str, Any]] = []
            for seite in range(SEITEN_MAX):
                teil = self.holen(f"/keys?include_disabled=true&offset={seite * SEITE}", schluessel)["data"]
                zeilen += teil
                if len(teil) < SEITE:
                    break
            konto = self.holen("/credits", schluessel)["data"]
            liste = [{"name": str(z.get("name") or "")[:120], "aus": bool(z.get("disabled")),
                      "tag": _betrag(z.get("usage_daily")), "woche": _betrag(z.get("usage_weekly")), "monat": _betrag(z.get("usage_monthly")),
                      "usd": _betrag(z.get("usage")), "budget": _betrag(z.get("limit")), "rest": _betrag(z.get("limit_remaining")),
                      "je": _RESET.get(str(z.get("limit_reset")), "")} for z in zeilen]
            gekauft, genutzt = _betrag(konto.get("total_credits")), _betrag(konto.get("total_usage"))
        except urllib.error.HTTPError as fehler:
            fehler.close()
            raise KontoFehler({401: "OpenRouter kennt diesen Schlüssel nicht oder er ist abgelaufen.",
                               403: "Das ist kein Management Key, oder ihm fehlt das Leserecht.",
                               429: "OpenRouter bittet um eine Pause."}.get(fehler.code, f"OpenRouter antwortet mit Fehler {fehler.code}.")) from None
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            raise KontoFehler("OpenRouter ist gerade nicht erreichbar oder antwortet anders als erwartet.") from None
        return {"zeit": self.uhr().timestamp(), "liste": liste,
                "guthaben": None if gekauft is None or genutzt is None else round(gekauft - genutzt, 6)}

    def _ablegen(self, stand: dict[str, Any]) -> None:
        self.datei.parent.mkdir(parents=True, exist_ok=True)
        signale._atomar_schreiben(self.datei, json.dumps(stand, ensure_ascii=False))

    def eintragen(self, schluessel: str) -> None:
        """Erst bei OpenRouter prüfen, dann ablegen. Ein falscher Schlüssel ersetzt den bisherigen nicht."""
        wert = schluessel.strip()
        if not _FORM.fullmatch(wert):
            raise KontoFehler("Das sieht nicht nach einem OpenRouter-Schlüssel aus.")
        with self._sperre:
            stand = self._abrufen(wert)
            self._alten_stand_weg()      # vor dem Schlüssel: nie steht der Stand des alten unter dem neuen
            try:
                self.tresor.schreiben(wert)
            except KontoFehler:
                raise
            except Exception:
                raise KontoFehler("Windows hat den Schlüssel nicht gespeichert.") from None
            try:
                self._ablegen(stand)
            except OSError:
                self._fehler = "Der neue Schlüssel ist gespeichert, sein Stand ließ sich aber nicht ablegen."
                raise KontoFehler(self._fehler) from None
            self._fehler = ""

    def _alten_stand_weg(self) -> None:
        try:
            self.datei.unlink(missing_ok=True)
        except OSError:
            raise KontoFehler("Der gespeicherte Stand ist gerade gesperrt. Es ist nichts geändert, versuch es gleich noch einmal.") from None

    def entfernen(self) -> None:
        """Zuerst der Stand, dann der Schlüssel: Scheitert der erste Schritt, ist nichts geändert."""
        with self._sperre:
            self._alten_stand_weg()
            try:
                self.tresor.loeschen()
            except KontoFehler:
                raise
            except Exception:
                raise KontoFehler("Windows hat den Schlüssel nicht gelöscht.") from None
            self._fehler = ""

    def auffrischen(self) -> bool:
        """Für den Hintergrunddienst. Ohne Schlüssel passiert nichts, bei einem Fehler bleibt der letzte Stand stehen."""
        with self._sperre:
            alt = self._datei_lesen()
            if alt and self.uhr().timestamp() - alt["zeit"] < ALTER_S:
                return False
            try:
                schluessel = self.tresor.lesen()
                if not schluessel:
                    self._fehler = ""
                    return False
                self._ablegen(self._abrufen(schluessel))
            except KontoFehler as fehler:
                self._fehler = str(fehler)
                return False
            except Exception:  # noqa: BLE001 - der Dienst läuft weiter, der Grund bleibt ohne Inhalt
                self._fehler = "Der Stand von OpenRouter ließ sich nicht lesen."
                return False
            self._fehler = ""
            return True

    def _datei_lesen(self) -> dict[str, Any] | None:
        try:
            d = json.loads(self.datei.read_text(encoding="utf-8"))
            if not isinstance(d["zeit"], (int, float)) or not all(isinstance(z, dict) and isinstance(z["name"], str) for z in d["liste"]):
                return None
        except (OSError, ValueError, TypeError, KeyError):
            return None
        return d

    def stand(self) -> dict[str, Any] | None:
        d = self._datei_lesen()
        return None if d is None else dict(d, fehler=self._fehler, veraltet=self.uhr().timestamp() - d["zeit"] > VERALTET_S)

    def lage(self) -> dict[str, Any]:
        """Für die Einstellungen: verbunden oder nicht, ohne den Tresor zu öffnen."""
        d = self.stand()
        return {"verbunden": d is not None, "fehler": self._fehler, "zeit": d["zeit"] if d else None, "anzahl": len(d["liste"]) if d else 0}


_standard: Konto | None = None


def standard() -> Konto:
    global _standard
    if _standard is None:
        _standard = Konto(signale.daten_ordner() / "openrouter_konto.json")
    return _standard

"""Tests für den E-Mail-Zugriff (15.11.2026) — alles synthetisch, kein Netz.

Die Verbindung und das Modell sind einspielbar: Attrappen liefern erfundene
Mails; geprüft wird, dass nur gelesen wird (BODY.PEEK), dass nichts als
gelesen markiert wird (kein STORE), dass Kopfzeilen lesbar entschlüsselt
werden und dass Fehler ehrliche deutsche Sätze ergeben.
"""
from __future__ import annotations

import base64
import json

import pytest

from app.services import mail_service


# ── Attrappen ──────────────────────────────────────────────────────────────

class FakeIMAP:
    """Minimaler IMAP-Ersatz: zeichnet jeden Befehl auf, liefert feste Mails."""

    def __init__(self, kopfzeilen=None, anzahl_ungelesen=None, fehler=None):
        self.kopfzeilen = kopfzeilen or [b"From: Lena <lena@example.org>\r\nSubject: Test\r\nDate: Mon, 17 Nov 2026 09:00:00 +0100\r\n\r\n"]
        self.anzahl_ungelesen = anzahl_ungelesen
        self.befehle = []
        self.fehler = fehler

    def login(self, adresse, passwort):
        self.befehle.append(("login", adresse, bool(passwort)))
        if self.fehler == "login":
            raise RuntimeError("auth")
        return "OK", [b""]

    def select(self, ordner):
        self.befehle.append(("select", ordner))
        return "OK", [b"1"]

    def search(self, charset, *kriterien):
        self.befehle.append(("search",) + tuple(kriterien))
        if self.fehler == "search":
            raise RuntimeError("kaputt")
        anzahl = len(self.kopfzeilen) if getattr(self, "anzahl_ungelesen", None) is None else self.anzahl_ungelesen
        kennungen = b" ".join(str(i + 1).encode() for i in range(min(anzahl, len(self.kopfzeilen))))
        return "OK", [kennungen]

    def fetch(self, kennung, was):
        self.befehle.append(("fetch", was))
        i = int(kennung) - 1
        if i < 0 or i >= len(self.kopfzeilen):
            return "OK", [None]
        rohdaten = self.kopfzeilen[i]
        if "HEADER" in was:
            return "OK", [(b'1 (BODY[HEADER] {1}', rohdaten), b")"]
        return "OK", [(b'1 (BODY[TEXT] {1}', b"Kurzer Text der Mail. " * 40), b")"]

    def logout(self):
        self.befehle.append(("logout",))
        return "BYE", [b""]


def verbinder_mit(fake: FakeIMAP):
    def bauen(host, port, timeout):
        return fake
    return bauen


def test_konten_laden_liest_lokale_datei(tmp_path, monkeypatch):
    p = tmp_path / "mail.json"
    p.write_text(json.dumps({"konten": [
        {"name": "gmail", "adresse": "a@gmx", "host": "imap.gmail.com", "passwort": "geheim"},
        {"name": "kaputt"},
    ]}), encoding="utf-8")
    monkeypatch.setenv("HEYAGENT_MAIL_JSON", str(p))
    konten = mail_service.konten_laden()
    assert len(konten) == 1
    assert konten[0]["name"] == "gmail" and konten[0]["port"] == 993


def test_ohne_datei_kommt_eine_ehrliche_meldung(tmp_path, monkeypatch):
    monkeypatch.setenv("HEYAGENT_MAIL_JSON", str(tmp_path / "fehlt.json"))
    ergebnis = mail_service.ungelesen()
    assert ergebnis["ok"] is True and ergebnis["gesamt"] == 0
    assert "noch nicht eingerichtet" in ergebnis["hinweis"]


def test_ungelesen_liefert_kopfzeilen_und_zaehlt(monkeypatch):
    fake = FakeIMAP(kopfzeilen=[
        b"From: Lena <lena@example.org>\r\nSubject: Erste\r\nDate: Mo\r\n\r\n",
        b"From: Bank <info@bank.de>\r\nSubject: Zweite\r\nDate: Di\r\n\r\n",  # pii-schranke: erlaubt
    ])
    konten = [{"name": "probe", "adresse": "a@b", "host": "h", "port": 993, "passwort": "x"}]
    ergebnis = mail_service.ungelesen(konten, verbinder=verbinder_mit(fake))
    assert ergebnis["gesamt"] == 2
    konto = ergebnis["konten"][0]
    assert konto["ok"] is True and konto["anzahl"] == 2
    assert konto["mails"][0]["absender"] == "Lena"
    assert konto["mails"][0]["betreff"] == "Erste"


def test_nur_peek_und_nie_store(monkeypatch):
    """Kern-Regel: nichts als gelesen markieren."""
    fake = FakeIMAP()
    konten = [{"name": "probe", "adresse": "a@b", "host": "h", "port": 993, "passwort": "x"}]
    mail_service.ungelesen(konten, verbinder=verbinder_mit(fake))
    fetches = [b for b in fake.befehle if b[0] == "fetch"]
    assert fetches and all("BODY.PEEK" in b[1] for b in fetches)
    assert not any("STORE" in str(b).upper() or "\\Seen" in str(b) for b in fake.befehle)


def test_betreff_wird_entschluesselt(monkeypatch):
    betreff = base64.b64encode("Grüße aus Hamburg".encode("utf-8")).decode()
    fake = FakeIMAP(kopfzeilen=[
        f"From: Lena <a@b>\r\nSubject: =?UTF-8?B?{betreff}?=\r\nDate: Mo\r\n\r\n".encode(),
    ])
    konten = [{"name": "probe", "adresse": "a@b", "host": "h", "port": 993, "passwort": "x"}]
    ergebnis = mail_service.ungelesen(konten, verbinder=verbinder_mit(fake))
    assert ergebnis["konten"][0]["mails"][0]["betreff"] == "Grüße aus Hamburg"


def test_nicht_erreichbares_konto_wird_ehrlich_gemeldet(monkeypatch):
    fake = FakeIMAP(fehler="login")
    konten = [{"name": "outlook", "adresse": "a@b", "host": "h", "port": 993, "passwort": "x"}]
    ergebnis = mail_service.ungelesen(konten, verbinder=verbinder_mit(fake))
    assert ergebnis["ok"] is True
    assert ergebnis["konten"][0]["ok"] is False
    assert "nicht erreichbar" in ergebnis["konten"][0]["fehler"]
    assert "x" not in json.dumps(ergebnis, ensure_ascii=False)  # Passwort taucht nirgends auf


class FakeModell:
    def __init__(self, inhalt="Wichtig: Bank (Frist am Freitag). Sonst nur Werbung."):
        self.aufrufe = []
        self.inhalt = inhalt

    def chat_completion(self, nachrichten, **kwargs):
        self.aufrufe.append((nachrichten, kwargs))
        return {"choices": [{"message": {"content": self.inhalt}}],
                "usage": {"cost": 0.000123}}


def test_zusammenfassung_ruft_das_modell_einmal(monkeypatch):
    fake = FakeIMAP(kopfzeilen=[
        b"From: Bank <info@bank.de>\r\nSubject: Frist\r\nDate: Di\r\n\r\n",  # pii-schranke: erlaubt
    ])
    konten = [{"name": "probe", "adresse": "a@b", "host": "h", "port": 993, "passwort": "x"}]
    modell = FakeModell()
    ergebnis = mail_service.zusammenfassung(24, konten, verbinder=verbinder_mit(fake), client=modell)
    assert ergebnis["ok"] is True
    assert "Bank" in ergebnis["text"]
    assert len(modell.aufrufe) == 1
    nachrichten, kwargs = modell.aufrufe[0]
    assert kwargs["extra_payload"]["provider"]["data_collection"] == "deny"
    assert "Bank" in nachrichten[1]["content"]


def test_zusammenfassung_ohne_mails_ohne_modellaufruf(monkeypatch):
    fake = FakeIMAP(kopfzeilen=[], anzahl_ungelesen=0)
    konten = [{"name": "probe", "adresse": "a@b", "host": "h", "port": 993, "passwort": "x"}]
    modell = FakeModell()
    ergebnis = mail_service.zusammenfassung(24, konten, verbinder=verbinder_mit(fake), client=modell)
    assert ergebnis["ok"] is True and ergebnis["text"] == ""
    assert "Keine Mails" in ergebnis["hinweis"]
    assert not modell.aufrufe


# ── Diagnose (12.12.2026): woran haengt die Anmeldung? ─────────────────────

def test_diagnose_meldet_anmeldung_abgelehnt():
    """Login abgelehnt → grund 'anmeldung' + App-Passwort-Hinweis; Passwort nie in der Ausgabe."""
    konto = {"name": "gmail", "adresse": "probe@example.com", "host": "imap.gmail.com",
             "port": 993, "passwort": "streng-geheim"}
    ergebnis = mail_service.diagnose(konten=[konto],
                                     verbinder=lambda host, port, timeout: FakeIMAP(fehler="login"))
    assert ergebnis["ok"] is True and ergebnis["alle_ok"] is False
    eintrag = ergebnis["konten"][0]
    assert eintrag["ok"] is False and eintrag["grund"] == "anmeldung"
    assert "App-Passwort" in eintrag["hinweis"]
    assert "streng-geheim" not in json.dumps(ergebnis, ensure_ascii=False)


def test_diagnose_meldet_verbindungsfehler():
    """Server nicht erreichbar → grund 'verbindung' + Host-Hinweis."""
    konto = {"name": "outlook", "adresse": "probe@example.com", "host": "outlook.office365.com",
             "port": 993, "passwort": "x"}

    def kein_netz(host, port, timeout):
        raise OSError("kein Netz")

    ergebnis = mail_service.diagnose(konten=[konto], verbinder=kein_netz)
    eintrag = ergebnis["konten"][0]
    assert eintrag["ok"] is False and eintrag["grund"] == "verbindung"
    assert "nicht erreichbar" in eintrag["hinweis"]


def test_diagnose_ok_und_ohne_konten():
    """Erfolgsfall meldet ok; ohne Konten kommt eine ehrliche Meldung."""
    konto = {"name": "freenet", "adresse": "probe@example.com", "host": "mx.freenet.de",
             "port": 993, "passwort": "x"}
    ergebnis = mail_service.diagnose(konten=[konto], verbinder=verbinder_mit(FakeIMAP()))
    assert ergebnis["alle_ok"] is True
    assert ergebnis["konten"][0]["grund"] == "ok"
    assert ergebnis["konten"][0]["hinweis"] == "Anmeldung ok."
    leer = mail_service.diagnose(konten=[])
    assert leer["konten"] == [] and "noch nicht eingerichtet" in leer["hinweis"]

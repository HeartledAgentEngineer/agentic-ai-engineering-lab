"""Tests für mail_lesen — E-Mail-Volltext (11.12.2026, Befund Sebastian).

Alles synthetisch: ein Fake-Postfach liefert vollständige MIME-Mails; das Modell
und das Netz sind nie beteiligt. Geprüft wird das Versprechen des Dienstes:
NUR lesen (BODY.PEEK, nie STORE), vollständige Texte (plain bevorzugt, HTML
sauber), Anhänge nur als Namen, ehrliche deutsche Fehlersätze.
"""
from __future__ import annotations

import base64

from app.services import mail_service


# ── Attrappen ──────────────────────────────────────────────────────────────

class FakePostfach:
    """Minimaler IMAP-Ersatz: zeichnet jeden Befehl auf, liefert volle Mails."""

    def __init__(self, mails, fehler=None):
        self.mails = list(mails)          # vollständige MIME-Bytes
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
        kennungen = b" ".join(str(i + 1).encode() for i in range(len(self.mails)))
        return "OK", [kennungen]

    def fetch(self, kennung, was):
        self.befehle.append(("fetch", was))
        i = int(kennung) - 1
        if i < 0 or i >= len(self.mails):
            return "OK", [None]
        roh = self.mails[i]
        if "HEADER" in was:
            kopf = roh.split(b"\r\n\r\n", 1)[0] + b"\r\n\r\n"
            return "OK", [(b"1 (BODY[HEADER] {1}", kopf), b")"]
        if was == "(BODY.PEEK[])":
            return "OK", [(b"1 (BODY[] {1}", roh), b")"]
        return "OK", [(b"1 (BODY[TEXT] {1}", b"Textanfang"), b")"]

    def logout(self):
        self.befehle.append(("logout",))
        return "BYE", [b""]


def verbinder_mit(fake):
    def bauen(host, port, timeout):
        return fake
    return bauen


def konto(name="Privat"):
    return {"name": name, "adresse": "ich@example.org", "host": "imap.example.org",
            "port": 993, "passwort": "geheim"}


def _mail(betreff, text_koerper, *, art="text/plain", datum="Thu, 11 Dec 2026 08:30:00 +0100",
          absender="Stadt Hamburg <service@hamburg.de>", extra=""):  # pii-schranke: erlaubt
    kopf = (f"From: {absender}\r\nTo: ich@example.org\r\nSubject: {betreff}\r\n"
            f"Date: {datum}\r\nMIME-Version: 1.0\r\n")
    if art == "html":
        inhalt = f"Content-Type: text/html; charset=utf-8\r\n\r\n{text_koerper}"
    else:
        inhalt = f"Content-Type: text/plain; charset=utf-8\r\n\r\n{text_koerper}"
    return (kopf + inhalt + extra).encode("utf-8")


ANHANG_B64 = base64.b64encode(b"%PDF-1.4 fake").decode("ascii")


def _multipart_mail(betreff, text, anhang_name, datum="Thu, 11 Dec 2026 10:15:00 +0100"):
    """Korrekt gebaute multipart/mixed-Mail: Text- UND Anhangsteil in der Boundary."""
    grenze = "BOUNDARY"
    kopf = ("From: Stadt Hamburg <service@hamburg.de>\r\nTo: ich@example.org\r\n"  # pii-schranke: erlaubt
            f"Subject: {betreff}\r\nDate: {datum}\r\nMIME-Version: 1.0\r\n"
            f"Content-Type: multipart/mixed; boundary={grenze}\r\n\r\n")
    teile = (
        f"--{grenze}\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{text}\r\n"
        f"--{grenze}\r\nContent-Type: application/pdf; name=\"{anhang_name}\"\r\n"
        f"Content-Disposition: attachment; filename=\"{anhang_name}\"\r\n"
        f"Content-Transfer-Encoding: base64\r\n\r\n{ANHANG_B64}\r\n"
        f"--{grenze}--\r\n"
    )
    return (kopf + teile).encode("utf-8")


MAIL_MIT_ANHANG = _multipart_mail("Ihr Antrag vom 01.12.",
                                  "Guten Tag,\r\n\r\nIhr Antrag ist eingegangen.\r\n\r\nMit freundlichen Gruessen",
                                  anhang_name="Antrag-2026.pdf")


def test_volltext_plain_wird_gelesen_und_gekuerzt_flag_nein():
    fake = FakePostfach([_mail("Kontoauszug", "Zeile eins.\nZeile zwei.\nZeile drei.")])
    daten = mail_service.mail_lesen(konten=[konto()], verbinder=verbinder_mit(fake))
    assert daten["ok"] is True
    m = daten["mail"]
    assert m["betreff"] == "Kontoauszug"
    assert "Stadt Hamburg" in m["absender"]
    assert "Zeile zwei." in m["text"] and m["gekuerzt"] is False
    assert m["anhaenge"] == []


def test_html_wird_sauber_zu_text_script_weg():
    html = ("<html><head><style>p{color:red}</style><script>alert('x')</script></head>"
            "<body><p>Erster Absatz</p><p>Zweiter&nbsp;Absatz</p></body></html>")
    fake = FakePostfach([_mail("Newsletter", html, art="html")])
    daten = mail_service.mail_lesen(konten=[konto()], verbinder=verbinder_mit(fake))
    text = daten["mail"]["text"]
    assert "Erster Absatz" in text and "Zweiter" in text
    assert "alert" not in text and "color:red" not in text and "<p>" not in text


def test_anhang_nur_als_name_gelistet():
    fake = FakePostfach([MAIL_MIT_ANHANG])
    daten = mail_service.mail_lesen(konten=[konto()], verbinder=verbinder_mit(fake))
    assert daten["mail"]["anhaenge"] == ["Antrag-2026.pdf"]
    assert "%PDF" not in daten["mail"]["text"]  # nichts vom Anhang im Text


def test_juengste_zuerst_und_nr_auswahl():
    alt = _mail("Alt", "alte Mail", datum="Mon, 1 Dec 2026 08:00:00 +0100")
    neu = _mail("Neu", "neue Mail", datum="Thu, 11 Dec 2026 09:00:00 +0100")
    fake = FakePostfach([alt, neu])  # IMAP liefert aufsteigend
    d1 = mail_service.mail_lesen(konten=[konto()], verbinder=verbinder_mit(fake))
    assert d1["mail"]["betreff"] == "Neu" and d1["mail"]["position"] == 1
    d2 = mail_service.mail_lesen(nr=2, konten=[konto()], verbinder=verbinder_mit(fake))
    assert d2["mail"]["betreff"] == "Alt"


def test_stichwort_filtert_ueber_absender_und_betreff():
    fake = FakePostfach([
        _mail("Rechnung", "x", absender="Firma <rechnung@firma.de>"),  # pii-schranke: erlaubt
        _mail("Ihr Antrag", "y", absender="Stadt Hamburg <service@hamburg.de>"),  # pii-schranke: erlaubt
    ])
    daten = mail_service.mail_lesen(stichwort="hamburg", konten=[konto()],
                                    verbinder=verbinder_mit(fake))
    assert daten["ok"] is True and daten["mail"]["betreff"] == "Ihr Antrag"
    leer = mail_service.mail_lesen(stichwort="gibtesnicht", konten=[konto()],
                                   verbinder=verbinder_mit(fake))
    assert leer["ok"] is False and "Keine passende Mail gefunden" in leer["fehler"]


def test_konto_filter_und_unbekanntes_konto():
    fake = FakePostfach([_mail("A", "a")])
    gut = mail_service.mail_lesen(konto_name="PRIVAT", konten=[konto("Privat")],
                                  verbinder=verbinder_mit(fake))  # ohne Groß/Klein
    assert gut["ok"] is True
    schlecht = mail_service.mail_lesen(konto_name="Beruflich", konten=[konto("Privat")],
                                       verbinder=verbinder_mit(fake))
    assert schlecht["ok"] is False and "Beruflich" in schlecht["fehler"]


def test_nur_peek_und_nie_store():
    fake = FakePostfach([_mail("Test", "inhalt")])
    mail_service.mail_lesen(konten=[konto()], verbinder=verbinder_mit(fake))
    fetches = [b[1] for b in fake.befehle if b[0] == "fetch"]
    assert fetches and all("BODY.PEEK" in f for f in fetches)
    assert not any(b[0] == "store" for b in fake.befehle)


def test_kuerzung_bei_kleiner_grenze_mit_hinweis():
    langer_text = "A" * 5000
    fake = FakePostfach([_mail("Lang", langer_text)])
    daten = mail_service.mail_lesen(max_zeichen=500, konten=[konto()],
                                    verbinder=verbinder_mit(fake))
    assert daten["mail"]["gekuerzt"] is True
    assert len(daten["mail"]["text"]) == 500
    assert "gekürzt" in mail_service.mail_lesen_text(daten)


def test_nicht_erreichbar_und_nr_zu_gross():
    def kaputt(host, port, timeout):
        raise RuntimeError("down")
    daten = mail_service.mail_lesen(konten=[konto()], verbinder=kaputt)
    assert daten["ok"] is False and "nicht erreichbar" in daten["fehler"]
    fake = FakePostfach([_mail("NurEine", "x")])
    gross = mail_service.mail_lesen(nr=5, konten=[konto()], verbinder=verbinder_mit(fake))
    assert gross["ok"] is False and "Nummer 5" in gross["fehler"]


def test_ohne_konten_ehrliche_meldung(tmp_path, monkeypatch):
    monkeypatch.setenv("HEYAGENT_MAIL_JSON", str(tmp_path / "fehlt.json"))
    daten = mail_service.mail_lesen()
    assert daten["ok"] is False and "noch nicht eingerichtet" in daten["fehler"]


def test_text_ausgabe_hat_kopf_und_inhalt():
    fake = FakePostfach([MAIL_MIT_ANHANG])
    daten = mail_service.mail_lesen(konten=[konto()], verbinder=verbinder_mit(fake))
    text = mail_service.mail_lesen_text(daten)
    assert "📧 Ihr Antrag vom 01.12." in text
    assert "Von: Stadt Hamburg" in text and "(Privat)" in text
    assert "Anhänge: Antrag-2026.pdf" in text
    assert "Ihr Antrag ist eingegangen." in text

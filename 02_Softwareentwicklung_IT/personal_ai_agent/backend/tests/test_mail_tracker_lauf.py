"""Bewerbungstracker (#284): Zuordnung, Lauf, Sperre und Mitteilungen.

Alle Firmen, Stellen und Mails sind erfunden. Gearbeitet wird mit dem
Attrappen-Adapter, ohne Netz und ohne echtes Postfach.
"""
from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from app.services.mail import lauf as lauf_mod
from app.services.mail import mitteilung, tracker_db, zuordnung
from app.services.mail.attrappe import AttrappenAdapter
from app.services.mail.modelle import AdapterErgebnis, MailKopf, Ordner

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
POST = Ordner("Posteingang")
BEW = Ordner("Bewerbungen", ist_bewerbungsordner=True)


def mail(schluessel, *, konto="outlook", ordner="Posteingang", datum=T0, mid=None, irt="", refs=None,
         absender="Personal <jobs@nordlicht-software.example>", betreff="Ihre Bewerbung", text="",
         weitergeleitet_kopf=False):
    return MailKopf(mail_schluessel=schluessel, konto=konto, ordner=ordner, datum=datum,
                    message_id=mid if mid is not None else f"<{schluessel}@test.example>",
                    in_reply_to=irt, references=refs or [], absender=absender, betreff=betreff,
                    textanfang=text, weitergeleitet_kopf=weitergeleitet_kopf)


@pytest.fixture
def con(tmp_path):
    c = tracker_db.oeffnen(tmp_path / "tracker.sqlite")
    yield c
    c.close()


@pytest.fixture
def sperre(tmp_path):
    return tmp_path / "tracker.sperre"


class Postbote:
    def __init__(self):
        self.gesendet = []
        self.hinweise = []

    def senden(self, kennung, text):
        self.gesendet.append((kennung, text))

    def hinweis(self, text):
        self.hinweise.append(text)


def laufen(con, sperre, *adapter, modell=None, post=None, jetzt=None):
    post = post or Postbote()
    return lauf_mod.lauf_ausfuehren(
        con, list(adapter), sperrpfad=sperre, modell=modell,
        sender=post.senden, hinweis=post.hinweis,
        uhr=(lambda: jetzt or T0 + timedelta(days=1))), post


def status_von(con, bid):
    return tracker_db.bewerbung(con, bid)["status"]


# ── Datenschutz im Speicher ───────────────────────────────────────────────

def test_kein_betreff_kein_text_keine_adresse_in_sqlite(con, sperre, tmp_path):
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [mail(
        "m1", betreff="Eingangsbestätigung Bewerbung Geheimwort",
        text="Wir haben Ihre Bewerbung erhalten. Zeichen-Geheimtext")], "marke-1")]})
    laufen(con, sperre, a)
    con.close()
    roh = (tmp_path / "tracker.sqlite").read_bytes()
    for verboten in (b"Geheimwort", b"Geheimtext", b"jobs@nordlicht", b"Eingangsbest"):
        assert verboten not in roh
    con2 = tracker_db.oeffnen(tmp_path / "tracker.sqlite")
    assert status_von(con2, bid) == "eingegangen"
    con2.close()


# ── Zuordnung ─────────────────────────────────────────────────────────────

def test_firma_mit_genau_einer_bewerbung(con, sperre):
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    tracker_db.bewerbung_anlegen(con, "Hafenkontor AG", "Datenanalyst", T0.date())
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [mail(
        "m1", betreff="Einladung zum Vorstellungsgespräch", text="Ihre Bewerbung hat uns gefallen.")], "1")]})
    bericht, post = laufen(con, sperre, a)
    assert status_von(con, bid) == "einladung"
    assert bericht.aenderungen == 1
    assert post.gesendet and post.gesendet[0][0].startswith("bewerbung-")


def test_firma_mit_zwei_bewerbungen_braucht_stelle(con, sperre):
    b1 = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    b2 = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Testingenieur", T0.date())
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [
        mail("m1", betreff="Ihre Bewerbung", text="Leider haben wir uns für andere Kandidaten entschieden."),
        mail("m2", betreff="Ihre Bewerbung als Testingenieur (m/w/d)",
             text="Leider haben wir uns für andere Kandidaten entschieden."),
    ], "1")]})
    bericht, _ = laufen(con, sperre, a)
    assert status_von(con, b1) == "abgeschickt"
    assert status_von(con, b2) == "abgelehnt"
    assert bericht.pruefliste == 1
    offen = tracker_db.pruefliste_offen(con)
    assert [z["mail_schluessel"] for z in offen] == ["m1"]


def test_unbekannte_firma_auf_pruefliste(con, sperre):
    tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    a = AttrappenAdapter("outlook", {BEW: [AdapterErgebnis(True, [mail(
        "m1", absender="Recruiting <hr@sonnenhof.example>", betreff="Ihre Bewerbung",
        text="Vielen Dank, Ihre Bewerbung ist eingegangen.")], "1")]})
    bericht, _ = laufen(con, sperre, a)
    assert bericht.pruefliste == 1 and bericht.aenderungen == 0


def test_verlauf_ordnet_zu_auch_ohne_firma(con, sperre):
    b1 = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Testingenieur", T0.date())
    erste = mail("m1", betreff="Eingangsbestätigung Backend-Entwickler",
                 text="Ihre Bewerbung ist eingegangen.", mid="<a1@n.example>")
    antwort = mail("m2", datum=T0 + timedelta(days=3), absender="Erika <erika@extern.example>",
                   betreff="Termin", text="Wir laden Sie zum Vorstellungsgespräch ein. Ihre Bewerbung",
                   irt="<a1@n.example>")
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [erste], "1"),
                                            AdapterErgebnis(True, [antwort], "2")]})
    laufen(con, sperre, a)
    laufen(con, sperre, a)
    assert status_von(con, b1) == "einladung"


def test_antwort_im_selben_abruf_ist_relevant(con, sperre):
    """Prüfung 09.12.2026, Einwand 2: Neue Bewerbungsmail und ihre Antwort kommen
    im GLEICHEN Abruf — die Antwort (ohne eigenes Schlüsselwort) darf nicht
    verworfen werden, ihr Verweis ist eindeutig (noch nichts war gespeichert)."""
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    erste = mail("m1", betreff="Eingangsbestätigung Backend-Entwickler",
                 text="Ihre Bewerbung ist eingegangen.", mid="<a9@n.example>")
    antwort = mail("m2", datum=T0 + timedelta(minutes=5), absender="Erika <erika@firma.example>",
                   betreff="Unterlagen", text="Bitte senden Sie uns Ihre Zeugnisse.",
                   irt="<a9@n.example>")
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [erste, antwort], "1")]})
    bericht, _ = laufen(con, sperre, a)
    assert bericht.ignoriert == 0, bericht
    assert status_von(con, bid) == "rueckfrage"
    assert con.execute("SELECT COUNT(*) FROM nachricht").fetchone()[0] == 2


def test_antwort_auf_fremde_mail_im_selben_abruf_bleibt_ignoriert(con, sperre):
    """Issue #391, Lücke 2: Nur RELEVANTE Mails des Abrufs machen ihre Antworten
    relevant. Eine Antwort auf einen Newsletter aus demselben Abruf geht weder in
    die Datenbank noch ans Modell (Plan §4)."""
    tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    news = mail("w1", absender="Shop <news@laden.example>", betreff="Wochenangebote",
                text="Jetzt sparen", mid="<n1@laden.example>")
    antwort = mail("w2", datum=T0 + timedelta(minutes=5), absender="Nachbar <nb@privat.example>",
                   betreff="AW: Wochenangebote", text="Kommst du mit?", irt="<n1@laden.example>")
    a = AttrappenAdapter("gmail", {POST: [AdapterErgebnis(True, [news, antwort], "1")]})
    aufrufe = []
    bericht, _ = laufen(con, sperre, a, modell=lambda e: aufrufe.append(e) or "unklar")
    assert bericht.ignoriert == 2 and bericht.pruefliste == 0, bericht
    assert aufrufe == []
    assert con.execute("SELECT COUNT(*) FROM nachricht").fetchone()[0] == 0


def test_nichts_mit_bewerbung_wird_ignoriert_und_nicht_gespeichert(con, sperre):
    tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    werbung = mail("w1", absender="Shop <news@laden.example>", betreff="Einladung zum Webinar",
                   text="Jetzt anmelden")
    a = AttrappenAdapter("gmail", {POST: [AdapterErgebnis(True, [werbung], "1")]})
    aufrufe = []
    bericht, _ = laufen(con, sperre, a, modell=lambda e: aufrufe.append(e) or "unklar")
    assert bericht.ignoriert == 1 and bericht.pruefliste == 0
    assert aufrufe == []  # fremde Mails gehen nie ans Modell
    assert con.execute("SELECT COUNT(*) FROM nachricht").fetchone()[0] == 0


# ── Dubletten und Weiterleitungen ─────────────────────────────────────────

def test_gleiche_mail_in_zwei_postfaechern_meldet_einmal(con, sperre):
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    original = mail("graph-1", konto="outlook", mid="<x1@n.example>", betreff="Rückfrage zu Ihrer Bewerbung",
                    text="Bitte senden Sie uns Ihre Zeugnisse.")
    kopie = mail("imap-1", konto="freenet", mid="<x1@n.example>", betreff="Rückfrage zu Ihrer Bewerbung",
                 text="Bitte senden Sie uns Ihre Zeugnisse.")
    a1 = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [original], "1")]})
    a2 = AttrappenAdapter("freenet", {POST: [AdapterErgebnis(True, [kopie], "1")]})
    bericht, post = laufen(con, sperre, a1, a2)
    assert status_von(con, bid) == "rueckfrage"
    assert bericht.aenderungen == 1 and bericht.belege == 1
    assert len(post.gesendet) == 1


def test_weiterleitung_mit_bekanntem_original_ist_nur_beleg(con, sperre):
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    original = mail("m1", mid="<o1@n.example>", betreff="Eingangsbestätigung", text="Ihre Bewerbung ist eingegangen.")
    weiter = mail("m2", konto="gmail", datum=T0 + timedelta(hours=2), mid="<w1@ich.example>",
                  absender="Ich <ich@privat.example>", betreff="WG: Einladung Vorstellungsgespräch Bewerbung",
                  text="Einladung zum Vorstellungsgespräch", refs=["<o1@n.example>"])
    a1 = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [original], "1")]})
    a2 = AttrappenAdapter("gmail", {POST: [AdapterErgebnis(True, [weiter], "1")]})
    laufen(con, sperre, a1, a2)
    assert status_von(con, bid) == "eingegangen"


def test_weiterleitung_ohne_original_nur_ueber_stelle(con, sperre):
    # Firma hat genau eine Bewerbung, aber Regel 2 gilt für Weiterleitungen nicht.
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    ohne_stelle = mail("m1", betreff="Fwd: Nordlicht Software – Ihre Bewerbung",
                       text="Einladung zum Vorstellungsgespräch")
    mit_stelle = mail("m2", datum=T0 + timedelta(hours=1), betreff="FW: Ihre Bewerbung als Backend-Entwickler",
                      text="Einladung zum Vorstellungsgespräch", weitergeleitet_kopf=True)
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [ohne_stelle], "1"),
                                            AdapterErgebnis(True, [mit_stelle], "2")]})
    bericht, _ = laufen(con, sperre, a)
    assert status_von(con, bid) == "abgeschickt" and bericht.pruefliste == 1
    laufen(con, sperre, a)
    assert status_von(con, bid) == "einladung"


def test_selbe_mail_zweimal_geliefert_wirkt_einmal(con, sperre):
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    m = mail("m1", betreff="Eingangsbestätigung", text="Ihre Bewerbung ist eingegangen.")
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [m], "1"), AdapterErgebnis(True, [m], "2")]})
    _, post1 = laufen(con, sperre, a)
    bericht, post2 = laufen(con, sperre, a)
    assert status_von(con, bid) == "eingegangen"
    assert bericht.neu == 0 and post2.gesendet == []


def test_verspaetete_rueckfrage_verdraengt_neuere_einladung_nicht(con, sperre):
    # Codex Runde 16: Einladung 01.12. setzt den Status, Einladung 05.12. ist nur
    # Beleg, eine erst später abgeholte Rückfrage vom 03.12. darf nicht gewinnen.
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    e1 = mail("e1", datum=T0, betreff="Einladung Vorstellungsgespräch", text="Ihre Bewerbung")
    e2 = mail("e2", datum=T0 + timedelta(days=4), betreff="Einladung Vorstellungsgespräch, neuer Termin",
              text="Ihre Bewerbung")
    r = mail("r1", konto="freenet", datum=T0 + timedelta(days=2), betreff="Rückfrage zu Ihrer Bewerbung",
             text="Bitte senden Sie uns Ihre Zeugnisse.")
    a1 = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [e1, e2], "1")]})
    a2 = AttrappenAdapter("freenet", {POST: [AdapterErgebnis(True, [r], "1")]})
    _, post = laufen(con, sperre, a1, a2)
    assert status_von(con, bid) == "einladung"
    assert tracker_db.zeit_lesen(tracker_db.bewerbung(con, bid)["status_seit_mail_datum"]) == T0 + timedelta(days=4)
    assert len(post.gesendet) == 1


def test_endzustand_neuere_mail_auf_pruefliste(con, sperre):
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    absage = mail("m1", betreff="Ihre Bewerbung", text="Leider haben wir uns für andere Kandidaten entschieden.")
    einladung = mail("m2", datum=T0 + timedelta(days=5), betreff="Einladung Vorstellungsgespräch",
                     text="Ihre Bewerbung")
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [absage, einladung], "1")]})
    bericht, _ = laufen(con, sperre, a)
    assert status_von(con, bid) == "abgelehnt"
    assert bericht.pruefliste == 1
    assert tracker_db.bewerbung(con, bid)["offen"] == 0


# ── Marke, Fehler, Transaktion ────────────────────────────────────────────

def test_fehler_ist_keine_leere_liste_und_marke_bleibt(con, sperre):
    a = AttrappenAdapter("freenet", {POST: [AdapterErgebnis(True, [], "m-1"),
                                            AdapterErgebnis(False, grund="Freenet nicht erreichbar")]})
    laufen(con, sperre, a)
    laufen(con, sperre, a)
    stand = tracker_db.pruefstand(con, "freenet", "Posteingang")
    assert stand["marke"] == "m-1" and stand["fehler_in_folge"] == 1
    assert a.gesehene_marken[POST] == [None, "m-1"]


def test_ab_drei_fehlern_eine_meldung(con, sperre):
    fehler = AdapterErgebnis(False, grund="Outlook neu anmelden")
    a = AttrappenAdapter("outlook", {POST: [fehler] * 5}, anzeigename="Outlook")
    meldungen = []
    for _ in range(5):
        _, post = laufen(con, sperre, a)
        meldungen += post.gesendet
    assert len(meldungen) == 1
    assert "Outlook neu anmelden" in meldungen[0][1]


def test_abbruch_mitten_im_speichern_schreibt_nichts_halb(con, sperre, monkeypatch):
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    m1 = mail("m1", betreff="Eingangsbestätigung", text="Ihre Bewerbung ist eingegangen.")
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [m1], "neu")]})
    echt = tracker_db.marke_setzen

    def kaputt(*args, **kw):
        raise sqlite3.OperationalError("Platte voll")

    monkeypatch.setattr(tracker_db, "marke_setzen", kaputt)
    bericht, post = laufen(con, sperre, a)
    assert bericht.fehler and status_von(con, bid) == "abgeschickt"
    assert con.execute("SELECT COUNT(*) FROM aenderung").fetchone()[0] == 0
    assert post.gesendet == []
    monkeypatch.setattr(tracker_db, "marke_setzen", echt)


def test_pruefliste_vom_adapter_wird_uebernommen(con, sperre):
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [], "d2",
                                                            pruefliste=[("graph-9", "nicht mehr erreichbar")])]})
    bericht, _ = laufen(con, sperre, a)
    assert bericht.pruefliste == 1
    assert tracker_db.pruefliste_offen(con)[0]["grund"] == "nicht mehr erreichbar"


# ── Lauf-Sperre ───────────────────────────────────────────────────────────

def test_zweiter_lauf_endet_mit_laeuft_schon(sperre):
    with lauf_mod.LaufSperre(sperre, uhr=lambda: T0):
        with pytest.raises(lauf_mod.LaeuftSchon):
            with lauf_mod.LaufSperre(sperre, uhr=lambda: T0):
                pass
    assert not sperre.exists()


def test_alte_sperre_toten_prozesses_wird_uebernommen(sperre):
    sperre.write_text(f"999999 {(T0 - timedelta(minutes=31)).isoformat()}", encoding="utf-8")
    with lauf_mod.LaufSperre(sperre, uhr=lambda: T0, prozess_lebt=lambda pid: False):
        assert sperre.read_text(encoding="utf-8").startswith(str(os.getpid()))


def test_junge_oder_lebende_sperre_bleibt(sperre):
    sperre.write_text(f"999999 {(T0 - timedelta(minutes=5)).isoformat()}", encoding="utf-8")
    with pytest.raises(lauf_mod.LaeuftSchon):
        with lauf_mod.LaufSperre(sperre, uhr=lambda: T0, prozess_lebt=lambda pid: False):
            pass
    sperre.write_text(f"999999 {(T0 - timedelta(hours=2)).isoformat()}", encoding="utf-8")
    with pytest.raises(lauf_mod.LaeuftSchon):
        with lauf_mod.LaufSperre(sperre, uhr=lambda: T0, prozess_lebt=lambda pid: True):
            pass


def test_uebernahme_rueckt_fremde_neue_sperre_unversehrt_zurueck(sperre, monkeypatch):
    """Prüfung 09.12.2026, Einwand 1: Erwischt die Übernahme zwischen Prüfung und
    Zugriff eine frisch angelegte Sperre eines anderen Prozesses, wird sie
    unverändert zurückgelegt und „läuft schon“ gemeldet — nichts wird zerstört.
    (Die Atomarität selbst liefert der rename-Syscall; das Mikro-Fenster zweier
    gleichzeitiger renames ist in-process nicht deterministisch simulierbar.)"""
    alt = f"999999 {(T0 - timedelta(hours=2)).isoformat()}"
    neu = f"4242 {T0.isoformat()}"
    sperre.write_text(alt, encoding="utf-8")

    original = lauf_mod.LaufSperre._verwaist

    def angegriffen(self):
        wert = original(self)
        if wert is not None:  # die Prüfung sagt „übernehmbar“ —
            self.pfad.write_text(neu, encoding="utf-8")  # der andere war schneller
        return wert

    monkeypatch.setattr(lauf_mod.LaufSperre, "_verwaist", angegriffen)
    with pytest.raises(lauf_mod.LaeuftSchon):
        with lauf_mod.LaufSperre(sperre, uhr=lambda: T0, prozess_lebt=lambda pid: False):
            pass
    assert sperre.read_text(encoding="utf-8") == neu  # unversehrt


def test_uebernahme_laesst_keine_beute_datei_zurueck(sperre):
    """Nach einer regulären Übernahme existiert genau die neue Sperre — die
    Beute-Datei des atomaren renames bleibt nicht liegen."""
    import glob
    sperre.write_text(f"999999 {(T0 - timedelta(minutes=31)).isoformat()}", encoding="utf-8")
    with lauf_mod.LaufSperre(sperre, uhr=lambda: T0, prozess_lebt=lambda pid: False):
        assert sperre.read_text(encoding="utf-8").startswith(str(os.getpid()))
    assert glob.glob(str(sperre) + ".beute*") == []


def test_lauf_waehrend_sperre_tut_nichts(con, sperre):
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [], "1")]})
    with lauf_mod.LaufSperre(sperre, uhr=lambda: T0):
        bericht, _ = laufen(con, sperre, a)
    assert bericht.laeuft_schon and a.gesehene_marken == {}


# ── Mitteilungen ohne Doppelsendung ───────────────────────────────────────

def _eine_aenderung(con, sperre):
    tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [mail(
        "m1", betreff="Eingangsbestätigung", text="Ihre Bewerbung ist eingegangen.")], "1")]})
    lauf_mod.lauf_ausfuehren(con, [a], sperrpfad=sperre, sender=None, uhr=lambda: T0)
    return con.execute("SELECT id FROM mitteilung").fetchone()[0]


def test_mitteilung_normal_einmal(con, sperre):
    mid = _eine_aenderung(con, sperre)
    post = Postbote()
    assert mitteilung.zustellen(con, post.senden, post.hinweis) == 1
    assert mitteilung.zustellen(con, post.senden, post.hinweis) == 0
    assert len(post.gesendet) == 1
    assert con.execute("SELECT zustand FROM mitteilung WHERE id=?", (mid,)).fetchone()[0] == "zugestellt"
    assert "Nordlicht" in post.gesendet[0][1] and "eingegangen" in post.gesendet[0][1]


def test_absturz_beim_senden_hoechstens_zwei_anzeigen(con, sperre):
    _eine_aenderung(con, sperre)
    anzeigen = []

    def stirbt(kennung, text):
        anzeigen.append(kennung)
        raise RuntimeError("Prozess beendet")

    with pytest.raises(RuntimeError):
        mitteilung.zustellen(con, stirbt, None)
    post = Postbote()
    assert mitteilung.zustellen(con, post.senden, post.hinweis) == 1   # Nachsendung
    assert anzeigen[0] == post.gesendet[0][0]                             # gleiche Kennung ersetzt
    # Stirbt auch die Nachsendung, wird nie ein drittes Mal gesendet.
    con.execute("UPDATE mitteilung SET zustand='nachsendung'")
    post2 = Postbote()
    assert mitteilung.zustellen(con, post2.senden, post2.hinweis) == 0
    assert post2.gesendet == [] and post2.hinweise


def test_ohne_sender_bleibt_mitteilung_offen(con, sperre):
    mid = _eine_aenderung(con, sperre)
    assert con.execute("SELECT zustand FROM mitteilung WHERE id=?", (mid,)).fetchone()[0] == "offen"


def test_zweiter_zusteller_sendet_nicht_doppelt(con, sperre, tmp_path):
    _eine_aenderung(con, sperre)
    con2 = tracker_db.oeffnen(tmp_path / "tracker.sqlite")
    post = Postbote()

    def senden_und_parallel(kennung, text):
        post.senden(kennung, text)
        # Während der erste sendet, versucht ein zweiter Zusteller sein Glück:
        # Er findet 'wird_gesendet' und darf nachsenden — das ist die zweite
        # und letzte Anzeige, danach ist Schluss.
        assert mitteilung.zustellen(con2, post.senden, post.hinweis) == 1

    mitteilung.zustellen(con, senden_und_parallel, post.hinweis)
    assert len(post.gesendet) == 2
    assert mitteilung.zustellen(con2, post.senden, post.hinweis) == 0
    con2.close()


def test_antwort_vor_ihrem_original_einsortiert_bleibt_relevant(con, sperre):
    """Issue #391, Fremdprüfung: Ist die Antwort zeitlich VOR ihrem Original
    einsortiert (Uhrzeitfehler beim Absender), darf sie nicht verloren gehen. Sie
    wird nicht gespeichert und die Marke rückt vor, also käme sie nie wieder."""
    bid = tracker_db.bewerbung_anlegen(con, "Nordlicht Software GmbH", "Backend-Entwickler", T0.date())
    erste = mail("m1", datum=T0 + timedelta(minutes=5), betreff="Eingangsbestätigung Backend-Entwickler",
                 text="Ihre Bewerbung ist eingegangen.", mid="<a7@n.example>")
    antwort = mail("m2", datum=T0, absender="Erika <erika@firma.example>",
                   betreff="Unterlagen", text="Bitte senden Sie uns Ihre Zeugnisse.",
                   irt="<a7@n.example>")
    a = AttrappenAdapter("outlook", {POST: [AdapterErgebnis(True, [antwort, erste], "1")]})
    bericht, _ = laufen(con, sperre, a)
    assert bericht.ignoriert == 0, bericht
    assert con.execute("SELECT COUNT(*) FROM nachricht").fetchone()[0] == 2

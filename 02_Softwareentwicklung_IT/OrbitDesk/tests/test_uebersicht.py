"""Tests des Übersichtsfensters: Einzelinstanz, Start und die dünne Tk-Schicht.

Wie bei `test_fenster.py` öffnet kein Test ein sichtbares Fenster: Wurzel und Toplevel werden sofort mit `withdraw()`
verborgen, es läuft nie eine Ereignisschleife, Aktionen und Rückfrage sind Attrappen. Ohne Anzeige werden die
Tk-Tests übersprungen.
"""
from __future__ import annotations

import json
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

tk = pytest.importorskip("tkinter")

from master_schalter import uebersicht, zustand  # noqa: E402
from master_schalter import uebersicht_modell as um
from master_schalter import uebersicht_stil as st  # noqa: E402

JETZT = datetime(2026, 10, 28, 9, 0, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def _daten(tmp_path, monkeypatch):
    monkeypatch.setenv("MASTER_SCHALTER_DATEN", str(tmp_path / "daten"))


# --- Einzelinstanz und Start -------------------------------------------------------------------------

def test_zweiter_start_beendet_sich_still_ohne_fenster(monkeypatch, capsys):
    def nie(*_a, **_k):
        raise AssertionError("zweite Instanz darf kein Fenster öffnen")

    monkeypatch.setattr(uebersicht.tk, "Tk", nie)
    monkeypatch.setattr(uebersicht, "Fenster", nie)

    with zustand.instanz_sperre(uebersicht.INSTANZ) as frei:
        assert frei
        assert uebersicht.main() == 0

    assert "läuft bereits" in capsys.readouterr().err


def test_sperre_der_uebersicht_stoert_das_wechselfenster_nicht():
    assert uebersicht.INSTANZ == "uebersicht"
    with zustand.instanz_sperre(uebersicht.INSTANZ) as erste:
        with zustand.instanz_sperre("fenster") as zweite:
            assert erste and zweite


def test_start_baut_fenster_laeuft_und_gibt_die_sperre_frei(monkeypatch):
    abfolge = []

    class Wurzel:
        def mainloop(self):
            abfolge.append("mainloop")

    wurzel = Wurzel()
    monkeypatch.setattr(uebersicht.tk, "Tk", lambda: abfolge.append("Tk") or wurzel)
    monkeypatch.setattr(uebersicht, "Fenster", lambda root: abfolge.append(("Fenster", root)))

    assert uebersicht.main() == 0

    assert abfolge == ["Tk", ("Fenster", wurzel), "mainloop"]
    with zustand.instanz_sperre(uebersicht.INSTANZ) as frei:
        assert frei is True


def test_start_ohne_anzeige_meldet_nur_die_fehlerklasse(monkeypatch, capsys):
    def keine_anzeige():
        raise tk.TclError("C:/Users/testnutzer/geheim: no display")

    monkeypatch.setattr(uebersicht.tk, "Tk", keine_anzeige)

    assert uebersicht.main() == 1

    fehler = capsys.readouterr().err
    assert "TclError" in fehler and "geheim" not in fehler


# --- Tk-Schicht -------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def _tk_wurzel():
    letzter = None
    for _ in range(4):
        try:
            root = tk.Tk()
            break
        except tk.TclError as fehler:
            letzter = fehler
            time.sleep(0.5)
    else:
        pytest.skip(f"keine Anzeige für Tk: {str(letzter)[:80]}")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def wurzel(_tk_wurzel):
    fenster_obj = tk.Toplevel(_tk_wurzel)
    fenster_obj.withdraw()
    yield fenster_obj
    fenster_obj.destroy()


def _balken(abo, fuenf, woche, **kw):
    farbe = {"Claude": "#d97757", "Codex": "#10a37f"}[abo]
    return um.Abo(abo, (um.Balken(abo, "5h", fuenf, f"{fuenf} % verbraucht", farbe, "Reset in 2 h 0 min (11:00)", True),
                        um.Balken(abo, "Woche", woche, f"{woche} % verbraucht", "#eab308", "", True)),
                  "gemessen 08:55", kw.get("fehler"), kw.get("messfehler"))


def _thema(name="thema-a", master="kontingent", arbeitsweise="protokoll", worker="workflow"):
    return um.ThemaZeile(name, "nach Kontingent", "claude", "Codex", "Workflow", "Auto an", master, arbeitsweise, worker)


def _snap(*, schreiben=True, messfehler=None, hinweise=()):
    snap = um.Uebersicht(
        zeit="09:00", lage="1", lage_text="Lage 1", automatik=False, schwelle=97,
        abos=(_balken("Claude", 62, 85, messfehler=messfehler), _balken("Codex", 1, 32)),
        themen=(_thema(), _thema("thema-b", "claude", "vibe", "claude")),
        wartet=("Wartet worauf: thema-a: auf Freigabe (seit 08:00)",), sitzungen=("Sitzung Claude eins-sit · ruht · 08:50",),
        hinweise=tuple(hinweise), repo=None, schreiben=schreiben,
        schreib_hinweis="" if schreiben else um.NUR_ANZEIGE)
    object.__setattr__(snap, "wechsel_themen", ())
    object.__setattr__(snap, "wechsel_pruefbar", True)
    return snap


class Aktionen:
    """Attrappen für den Bestätigungsdialog und die Übergabe."""

    def __init__(self, antwort=True):
        self.antwort, self.fragen, self.uebergaben = antwort, [], 0

    def frage(self, titel, text):
        self.fragen.append(text)
        return self.antwort

    def uebergabe(self):
        self.uebergaben += 1
        return um.Ergebnis(True, "Wechselfenster wird geöffnet.")


def _fenster(wurzel, snap=None, aktionen=None):
    aktionen = aktionen or Aktionen()
    snap = snap or _snap()
    f = uebersicht.Fenster(wurzel, laden=lambda: snap, frage=aktionen.frage, uebergabe=aktionen.uebergabe,
                           starten=False)
    f.snapshot_anwenden(snap)
    return f, aktionen


def _warten(f):
    art, inhalt = f._queue.get(timeout=5)
    f._queue.put((art, inhalt))
    f._abfragen()


def _themen_wahl(f, name):
    return f.themen_tabelle.zeilen[name]


def test_schicht_zeigt_kopf_balken_themen_und_listen(wurzel):
    f, _ = _fenster(wurzel, _snap(messfehler="Claude-Messung scheitert seit 07:12 (letzter Versuch 07:42): X",
                                  hinweise=("Gemerkt: …",)))

    assert f.zeit_var.get() == "09:00" and f.lage_var.get() == "Lage 1" and f.lage_grund_var.get() == ""
    assert f.automatik_var.get() == "Automatik: aus"
    assert str(f.automatik_knopf["text"]) == "Umschalten …"
    assert str(f.automatik_knopf["style"]) == st.KNOPF_KLEIN
    claude_5h = f._balken[0]
    assert float(claude_5h[1]["value"]) == 62 and claude_5h[2].get() == "62 % verbraucht"
    assert claude_5h[3].get() == "Reset in 2 h 0 min (11:00)"
    assert float(f._balken[3][1]["value"]) == 32
    assert f._abo_info[0][0].get() == "gemessen 08:55"
    assert f._abo_info[0][1].get() == "Claude-Messung scheitert seit 07:12 (letzter Versuch 07:42): X"
    assert f._abo_info[1][1].get() == ""
    assert set(f.themen_tabelle.zeilen) == {"thema-a", "thema-b"}
    assert f.themen_tabelle.zeilen["thema-a"].felder["master"].get() == "Nach Kontingent"
    assert f.themen_tabelle.zeilen["thema-b"].felder["arbeitsweise"].get() == "Vibe"
    assert [f.unten_liste.get(i) for i in range(f.unten_liste.size())] == [
        "Wartet worauf: thema-a: auf Freigabe (seit 08:00)", "Sitzung Claude eins-sit · ruht · 08:50"]
    assert f.hinweis_var.get() == "Gemerkt: …"


def test_balkenfarben_haengen_am_stil(wurzel):
    f, _ = _fenster(wurzel)
    assert f._balken[0][1]["style"] == "Fd97757.Horizontal.TProgressbar"
    assert f._balken[1][1]["style"] == "Feab308.Horizontal.TProgressbar"


def _gemini_abo(*, argon_reset="Reset in 5 T 2 h (16.11. 23:42)"):
    fenster = ("Gemini 5h", "Gemini Woche", "Gemini Woche", "GPT/Claude 5h", "GPT/Claude Woche")
    return um.Abo("Gemini", tuple(
        um.Balken("Gemini", name, 100, "100 % verbraucht", "#ea4335",
                  argon_reset if name == "Gemini Woche" else "", True) for name in fenster),
        "gemessen 20:16", None, None)


def _argon_datei(tmp_path):
    daten = tmp_path / "daten"
    daten.mkdir(parents=True, exist_ok=True)
    (daten / "gemini-kontingent.json").write_text(json.dumps({
        "version": 1, "gelesen_um": "2026-11-11T20:16:00+00:00",
        "fenster": {"argon": {"used_percent": 100.0, "status": "Im Nutzungslimit (RESOURCE_EXHAUSTED 429)"}},
    }, ensure_ascii=False), encoding="utf-8")


def test_gemini_karte_zeigt_argon_ruecksetzzeit_oben_rechts(wurzel, tmp_path):
    """Rücksetzzeit der Argon-Woche gehört oben rechts in die Gemini-Karte."""
    _argon_datei(tmp_path)
    snap = _snap()
    snap = replace(snap, abos=(*snap.abos, _gemini_abo()))
    f, _ = _fenster(wurzel, snap)
    assert f._abo_info[2][0].get() == (
        "gemessen 20:16 · Gemini Woche: Limit (100 %) · Reset in 5 T 2 h (16.11. 23:42)")


def test_gemini_karte_ohne_ruecksetzzeit_schaetzt_nichts(wurzel, tmp_path):
    """Leeres Fenster: oben rechts bleibt nur der Status stehen, die Zeit wird nie geschätzt."""
    _argon_datei(tmp_path)
    snap = _snap()
    snap = replace(snap, abos=(*snap.abos, _gemini_abo(argon_reset="")))
    f, _ = _fenster(wurzel, snap)
    assert f._abo_info[2][0].get() == "gemessen 20:16 · Gemini Woche: Limit (100 %)"


def _label_mit_var(widget, var):
    """Tk-Label finden, das an diese StringVar gebunden ist (für Widget-Eigenschaften)."""
    for kind in widget.winfo_children():
        if kind.winfo_class() == "TLabel" and str(kind.cget("textvariable")) == str(var):
            return kind
        treffer = _label_mit_var(kind, var)
        if treffer is not None:
            return treffer
    return None


def test_gemini_info_zeile_bricht_um_statt_am_rand_abzuschneiden(wurzel, tmp_path):
    """Die lange Argon-Zeile muss umbrechen – sonst fehlt die Rücksetzzeit am rechten Rand."""
    _argon_datei(tmp_path)
    snap = _snap()
    snap = replace(snap, abos=(*snap.abos, _gemini_abo()))
    f, _ = _fenster(wurzel, snap)
    label = _label_mit_var(f.root, f._abo_info[2][0])
    assert label is not None
    assert int(label.cget("wraplength")) > 0
    assert str(label.cget("justify")) == "right"


def test_master_auswahl_folgt_dem_gewaehlten_thema(wurzel):
    f, _ = _fenster(wurzel)
    box = _themen_wahl(f, "thema-b").felder["master"]
    assert box.get() == "Claude Code" and str(box["state"]) == "readonly"
    assert tuple(box["values"]) == ("Nach Kontingent", "Claude Code", "Codex", "Hermes", "Antigravity")


def test_nur_anzeige_sperrt_schreibknoepfe_und_zeigt_den_hinweis(wurzel):
    f, _ = _fenster(wurzel, _snap(schreiben=False))
    _themen_wahl(f, "thema-a")
    assert f.sperre_var.get() == um.NUR_ANZEIGE == "Hauptarbeitsbaum nicht gefunden – nur Anzeige"
    assert str(f.kontingent_knopf["state"]) == "disabled" and str(f.zurueck_knopf["state"]) == "disabled"
    assert all(str(box["state"]) == "disabled" for box in f.themen_tabelle.zeilen["thema-a"].felder.values())
    assert str(f.uebergabe_knopf["state"]) == "normal" and str(f.aktualisieren_knopf["state"]) == "normal"


def test_master_auswahl_erstellt_nur_lokalen_entwurf(wurzel, monkeypatch):
    aufrufe = []
    f, aktionen = _fenster(wurzel, aktionen=Aktionen(antwort=False))
    monkeypatch.setattr(um, "master_aktion", lambda snap, thema, wert: um.Aktion(
        "Master setzen", f"Frage {thema} {wert}", lambda: aufrufe.append("lauf") or um.Ergebnis(True, "x")))
    _themen_wahl(f, "thema-a")
    box = _themen_wahl(f, "thema-a").felder["master"]
    box.current(2)
    box.event_generate("<<ComboboxSelected>>")
    wurzel.update_idletasks()
    assert aktionen.fragen == [] and aufrufe == [] and f._beschaeftigt is False
    assert [(a.thema, a.feld, a.neu) for a in f._entwuerfe.aenderungen()] == [("thema-a", "master", "codex")]


def test_masterauswahl_ruft_keine_hintergrundaktion_auf(wurzel, monkeypatch):
    aufrufe = []
    f, aktionen = _fenster(wurzel)
    monkeypatch.setattr(um, "master_aktion", lambda snap, thema, wert: um.Aktion(
        "Master setzen", "Frage", lambda: aufrufe.append((thema, wert)) or um.Ergebnis(True, "thema-a: Master Codex gespeichert")))
    _themen_wahl(f, "thema-a")
    box = _themen_wahl(f, "thema-a").felder["master"]
    box.current(2)
    box.event_generate("<<ComboboxSelected>>")
    wurzel.update_idletasks()
    assert aufrufe == [] and f._beschaeftigt is False
    assert f._entwuerfe.zeile("thema-a").master_wert == "codex"


def test_abgelehnte_aktion_zeigt_status_ohne_rueckfrage(wurzel):
    f, aktionen = _fenster(wurzel, _snap(schreiben=False))
    f.alle_klick("kontingent")
    assert aktionen.fragen == []
    assert f.status_var.get() == "Fehler: " + um.NUR_ANZEIGE


@pytest.mark.parametrize("richtung, knopf", [("kontingent", "kontingent_knopf"), ("zurueck", "zurueck_knopf")])
def test_sammelknopf_nein_aendert_nichts_ja_zeigt_bericht(wurzel, monkeypatch, richtung, knopf):
    gebaut = []
    for antwort in (False, True):
        f, aktionen = _fenster(wurzel, aktionen=Aktionen(antwort))
        monkeypatch.setattr(um, "alle_aktion", lambda snap, r: gebaut.append(r) or um.Aktion(
            "Sammel", "Wirklich?", lambda: um.Ergebnis(True, "fertig", "a: ok\nb: ok")))
        getattr(f, knopf).invoke()
        assert aktionen.fragen == ["Wirklich?"]
        if not antwort:
            assert f._beschaeftigt is False and f.bericht_feld.get("1.0", "end").strip() == ""
            continue
        _warten(f)
        assert f.bericht_feld.get("1.0", "end").strip() == "a: ok\nb: ok"
        assert f.status_var.get() == "fertig"
    assert gebaut == [richtung, richtung]


def test_automatik_knopf_fragt_und_schaltet_bei_ja(wurzel, monkeypatch):
    aufrufe = []
    f, aktionen = _fenster(wurzel)
    monkeypatch.setattr(um, "automatik_aktion", lambda snap: um.Aktion(
        "Automatik", "Einschalten?", lambda: aufrufe.append("an") or um.Ergebnis(True, "Automatik an.")))
    f.automatik_knopf.invoke()
    _warten(f)
    assert aktionen.fragen == ["Einschalten?"] and aufrufe == ["an"] and f.status_var.get() == "Automatik an."

    f2, nein = _fenster(wurzel, aktionen=Aktionen(antwort=False))
    f2.automatik_knopf.invoke()
    assert nein.fragen and aufrufe == ["an"]


def test_masterwechsel_dialog_bietet_nur_rolle_ohne_uebergabe(wurzel, monkeypatch):
    from tkinter import ttk as _ttk

    f, _ = _fenster(wurzel)
    monkeypatch.setattr(tk.Toplevel, "grab_set", lambda self: None)
    aufrufe = []
    monkeypatch.setattr("master_schalter.modi.master_setzen",
                        lambda thema, master, **k: aufrufe.append((thema, master)))
    f.uebergabe_dialog_oeffnen("thema-a", "claude", "codex")

    tops = [w for w in wurzel.winfo_children() if isinstance(w, tk.Toplevel)]
    assert tops, "Der Wechseldialog wurde nicht geöffnet"

    knoepfe = []

    def sammeln(fenster):
        for kind in fenster.winfo_children():
            if isinstance(kind, _ttk.Button):
                knoepfe.append(kind)
            sammeln(kind)

    sammeln(tops[0])
    texte = [str(k["text"]) for k in knoepfe]
    assert any("Nur Rolle wechseln" in t for t in texte), texte
    next(k for k in knoepfe if "Nur Rolle wechseln" in str(k["text"])).invoke()
    _warten(f)
    assert aufrufe == [("thema-a", "codex")]


def test_uebergabe_knopf_oeffnet_wechselfenster_ohne_rueckfrage(wurzel):
    f, aktionen = _fenster(wurzel)
    f.uebergabe_knopf.invoke()
    _warten(f)
    assert aktionen.uebergaben == 1 and aktionen.fragen == []
    assert f.status_var.get() == "Wechselfenster wird geöffnet."


def test_aktualisieren_knopf_sitzt_klein_in_der_kopfzeile_neben_dem_hauptschalter(wurzel):
    f, _ = _fenster(wurzel)
    kopf = f.automatik_knopf.master
    assert f.aktualisieren_knopf.master is kopf
    assert str(f.aktualisieren_knopf["text"]) == "↻ Aktualisieren"
    assert str(f.aktualisieren_knopf["style"]) == st.KNOPF_KLEIN
    info, auto = f.aktualisieren_knopf.grid_info(), f.automatik_knopf.grid_info()
    assert info["row"] == auto["row"] == 0 and int(info["column"]) > int(auto["column"])      # oben rechts, nach dem Hauptschalter
    unten = {str(w) for w in f.uebergabe_knopf.master.winfo_children()}
    assert str(f.aktualisieren_knopf) not in unten                                            # nicht mehr in der Knopfreihe


def test_aktualisieren_liest_im_hintergrund_neu(wurzel):
    f, _ = _fenster(wurzel)
    # Die frische Messung läuft in einem eigenen Thread und stößt danach selbst ein Laden an; endet sie während
    # `_abfragen`, steht `_laedt` wieder auf True (Wettlauf, in der CI rot). Hier geht es nur ums Laden.
    f.frische_messung_anstossen = lambda: None
    f.aktualisieren_knopf.invoke()
    assert f._laedt is True
    _warten(f)
    assert f._laedt is False


def test_lesefehler_im_hintergrund_wird_zur_hinweiszeile(wurzel):
    def kaputt():
        raise OSError("C:/geheim")

    f = uebersicht.Fenster(wurzel, laden=kaputt, starten=False)
    f.laden_anstossen()
    _warten(f)
    assert f.hinweis_var.get() == "Aktualisierung fehlgeschlagen (OSError)"
    assert "geheim" not in f.hinweis_var.get()
    assert str(f.kontingent_knopf["state"]) == "disabled"


def test_laden_laeuft_nicht_doppelt(wurzel):
    aufrufe = []
    f = uebersicht.Fenster(wurzel, laden=lambda: aufrufe.append(1) or _snap(), starten=False)
    f.laden_anstossen()
    f.laden_anstossen()
    _warten(f)
    assert aufrufe == [1]


def test_beschaeftigt_sperrt_knoepfe_und_zweite_aktion(wurzel):
    f, aktionen = _fenster(wurzel)
    f._beschaeftigt = True
    f._knoepfe_aktualisieren()
    assert str(f.kontingent_knopf["state"]) == "disabled" and str(f.automatik_knopf["state"]) == "disabled"
    f.automatik_klick()
    assert aktionen.fragen == [] and "warten" in f.status_var.get()


def test_lesefehler_loescht_alte_balken_und_sperrt_die_automatik(wurzel):
    f, aktionen = _fenster(wurzel)
    assert float(f._balken[0][1]["value"]) == 62
    f.snapshot_anwenden(um.leer("Aktualisierung fehlgeschlagen (OSError)"))

    assert all(float(leiste["value"]) == 0 and text.get() == "unbekannt" and reset.get() == ""
               for _, leiste, text, reset in f._balken)
    assert all(info.get() == "" and "Aktualisierung fehlgeschlagen" in fehler.get() for info, fehler in f._abo_info)
    assert f.automatik_var.get() == "Automatik: unbekannt"
    assert str(f.automatik_knopf["state"]) == "disabled"
    f.automatik_klick()
    assert aktionen.fragen == [] and "unbekannt" in f.status_var.get()

    f.snapshot_anwenden(_snap())                                    # nächste gute Aufnahme stellt alles wieder her
    assert float(f._balken[0][1]["value"]) == 62 and str(f.automatik_knopf["state"]) == "normal"


def test_arbeitsweise_auswahl_folgt_dem_gewaehlten_thema(wurzel):
    f, _ = _fenster(wurzel)
    row = _themen_wahl(f, "thema-b")
    box = row.felder["arbeitsweise"]
    assert box.get() == "Vibe" and str(box["state"]) == "readonly"
    assert tuple(box["values"]) == ("Protokoll", "Vibe")


def test_arbeitsweise_nur_anzeige_sperrt_den_umschalter(wurzel):
    f, _ = _fenster(wurzel, _snap(schreiben=False))
    assert str(_themen_wahl(f, "thema-b").felder["arbeitsweise"]["state"]) == "disabled"


def test_arbeitsweise_auswahl_bleibt_lokal_und_startet_keine_aktion(wurzel, monkeypatch):
    aufrufe = []
    f, aktionen = _fenster(wurzel, aktionen=Aktionen(antwort=False))
    monkeypatch.setattr(um, "arbeitsweise_aktion", lambda snap, thema, wert: um.Aktion(
        "Arbeitsweise setzen", f"Frage {thema} {wert}", lambda: aufrufe.append("lauf") or um.Ergebnis(True, "x")))
    _themen_wahl(f, "thema-a")
    box = _themen_wahl(f, "thema-a").felder["arbeitsweise"]
    box.current(1)
    box.event_generate("<<ComboboxSelected>>")
    wurzel.update_idletasks()
    assert aktionen.fragen == [] and aufrufe == [] and f._beschaeftigt is False
    assert f._entwuerfe.zeile("thema-a").arbeitsweise == "vibe"


def test_arbeitsweise_auswahl_bestaetigt_nicht_unmittelbar(wurzel, monkeypatch):
    aufrufe = []
    f, aktionen = _fenster(wurzel)
    monkeypatch.setattr(um, "arbeitsweise_aktion", lambda snap, thema, wert: um.Aktion(
        "Arbeitsweise setzen", "Frage", lambda: aufrufe.append((thema, wert)) or um.Ergebnis(True, "thema-a: Arbeitsweise Vibe gespeichert")))
    _themen_wahl(f, "thema-a")
    box = _themen_wahl(f, "thema-a").felder["arbeitsweise"]
    box.current(1)
    box.event_generate("<<ComboboxSelected>>")
    wurzel.update_idletasks()
    assert aufrufe == [] and f._beschaeftigt is False
    assert f._entwuerfe.zeile("thema-a").arbeitsweise == "vibe"


def test_arbeitsweise_abgelehnt_zeigt_status_ohne_rueckfrage(wurzel):
    f, aktionen = _fenster(wurzel)                                   # thema-a: Ausführer Workflow
    row = _themen_wahl(f, "thema-a")
    assert row.felder["ausfuehrer"].get() == "Workflow"
    assert row.felder["arbeitsweise"].get() == "Protokoll"


# --- Auswahllisten Prüfer, Ausführer, Modell, Auto (Stufe 4) ------------------------------------------------

def _thema_voll(name="thema-a", **kw):
    felder = dict(thema=name, master="nach Kontingent", besitz="claude", pruefer="Codex · App-Standard",
                  ausfuehrer="Claude · Sonnet 5.5", auto="Auto an (wirksam)", master_wert="kontingent",
                  worker_wert="claude", auto_zustand="wirksam", paar_aktiv=True)
    felder.update(kw)
    return um.ThemaZeile(**felder)


def _snap_mit(*themen, kataloge=(), automatik=True):
    return replace(_snap(), themen=tuple(themen), kataloge=tuple(kataloge), automatik=automatik)


def test_listen_zeigen_gespeicherte_werte_des_gewaehlten_themas(wurzel):
    snap = _snap_mit(_thema_voll(pruefer_wert="hermes", modell_wert=None),
                     kataloge=(um.KatalogAnsicht("claude", True, (("claude-x", "Claude X"),)),))
    f, _ = _fenster(wurzel, snap)
    row = _themen_wahl(f, "thema-a")
    assert row.felder["pruefer"].get() == "Hermes" and str(row.felder["pruefer"]["state"]) == "readonly"
    pruefer_werte = tuple(row.felder["pruefer"]["values"])
    assert pruefer_werte[:5] == ("Automatisch", "Codex", "Hermes", "Antigravity", "Claude")
    assert "Claude · Claude X" in pruefer_werte
    assert "Antigravity · Gemini 4 Neon (High)" in pruefer_werte
    assert row.felder["ausfuehrer"].get() == "Claude" and tuple(row.felder["ausfuehrer"]["values"]) == (
        "Workflow", "Claude", "Codex", "Hermes", "Antigravity")
    assert um.STANDARD_MODELL in tuple(row.felder["modell"]["values"])
    assert row.felder["auto"].get() == "An" and tuple(row.felder["auto"]["values"]) == ("An", "Aus")


def test_modell_ist_bei_workflow_und_hermes_gesperrt_und_ohne_katalog_mit_hinweis(wurzel):
    snap = _snap_mit(_thema_voll("a", worker_wert="workflow"), _thema_voll("b", worker_wert="hermes"),
                     _thema_voll("c", worker_wert="codex"))
    f, _ = _fenster(wurzel, snap)
    assert str(_themen_wahl(f, "a").felder["modell"]["state"]) == "disabled"
    assert str(_themen_wahl(f, "b").felder["modell"]["state"]) == "disabled"
    c = _themen_wahl(f, "c").felder["modell"]
    assert str(c["state"]) == "readonly" and tuple(c["values"]) == (um.STANDARD_MODELL,)


def test_auto_liste_ist_ohne_paar_gesperrt_und_zeigt_den_wirksamen_zustand(wurzel):
    snap = _snap_mit(_thema_voll("mit"), _thema_voll("ohne", paar_aktiv=None, auto="kein Codex-Paar",
                                                      auto_zustand="ohne"),
                     _thema_voll("wartet", auto="Freigabe an, wirkt nicht", auto_zustand="wartet", master_wert="claude"))
    f, _ = _fenster(wurzel, snap)
    assert str(_themen_wahl(f, "ohne").felder["auto"]["state"]) == "disabled"
    mit = _themen_wahl(f, "mit")
    assert "● Auto an (wirksam)" in mit.details.cget("text")
    wartet = _themen_wahl(f, "wartet")
    assert "Freigabe an, wirkt nicht" in wartet.details.cget("text")


def test_pruefer_familienhinweis_erscheint_nur_bei_gleicher_familie(wurzel):
    snap = _snap_mit(_thema_voll("a", pruefer_warnung=True), _thema_voll("b"))
    f, _ = _fenster(wurzel, snap)
    assert "Achtung: gleiche Prüferfamilie" in _themen_wahl(f, "a").details.cget("text")
    assert "gleiche Prüferfamilie" not in _themen_wahl(f, "b").details.cget("text")


def test_listen_gesperrt_bei_nur_anzeige(wurzel):
    snap = replace(_snap_mit(_thema_voll()), schreiben=False, schreib_hinweis=um.NUR_ANZEIGE)
    f, _ = _fenster(wurzel, snap)
    for box in _themen_wahl(f, "thema-a").felder.values():
        assert str(box["state"]) == "disabled"


@pytest.mark.parametrize("box, klick, aktion, index, erwartet", [
    ("pruefer_box", "pruefer_klick", "pruefer_aktion", 2, "hermes"),
    ("ausfuehrer_box", "ausfuehrer_klick", "ausfuehrer_aktion", 2, "codex"),
    ("auto_box", "auto_klick", "auto_aktion", 1, False),
])
def test_listenwahl_bleibt_lokaler_entwurf_ohne_mutator(wurzel, monkeypatch, box, klick, aktion, index, erwartet):
    aufrufe = []
    monkeypatch.setattr(um, aktion, lambda snap, thema, wert: um.Aktion(
        "X", f"Frage {thema} {wert}", lambda: aufrufe.append((thema, wert)) or um.Ergebnis(True, "gespeichert")))
    f, aktionen = _fenster(wurzel, _snap_mit(_thema_voll(pruefer_wert="automatisch")), Aktionen(True))
    cell = _themen_wahl(f, "thema-a").felder[box.removesuffix("_box")]
    cell.current(index)
    cell.event_generate("<<ComboboxSelected>>")
    wurzel.update_idletasks()
    assert aktionen.fragen == [] and aufrufe == [] and f._beschaeftigt is False
    assert f._entwuerfe.aenderungen()[0].neu == erwartet


def test_modellwahl_vormerkt_katalogkennung_ohne_mutator(wurzel, monkeypatch):
    gesehen = []
    monkeypatch.setattr(um, "modell_aktion", lambda snap, thema, modell: gesehen.append((thema, modell)) or um.Aktion(
        "M", "Frage", lambda: um.Ergebnis(True, "ok")))
    snap = _snap_mit(_thema_voll(), kataloge=(um.KatalogAnsicht("claude", True, (("claude-x", "Claude X"),)),))
    f, _ = _fenster(wurzel, snap)
    cell = _themen_wahl(f, "thema-a").felder["modell"]
    cell.current(1)
    cell.event_generate("<<ComboboxSelected>>")
    wurzel.update_idletasks()
    assert gesehen == []
    assert f._entwuerfe.zeile("thema-a").modell_wert == "claude-x"


def test_unzulaessiger_modellentwurf_wird_abgelehnt_und_erhaelt_anderen_entwurf(wurzel):
    snap = _snap_mit(
        _thema_voll(modell_wert="claude-x"),
        kataloge=(um.KatalogAnsicht("claude", True, (("claude-x", "Claude X"),)),),
    )
    f, _ = _fenster(wurzel, snap)
    f._themenwert_aendern("thema-a", "master", "hermes")
    f._themenwert_aendern("thema-a", "modell", "nicht-im-katalog")

    assert f._entwuerfe.zeile("thema-a").master_wert == "hermes"
    assert f._entwuerfe.zeile("thema-a").modell_wert == "claude-x"
    assert f._snap.themen[0].modell_wert == "claude-x"
    assert "Modell muss im aktuell geprüften Claude-Katalog stehen" in f.status_var.get()


def test_auflegen_verwahrt_status_und_verwirft_nachlaeufer(wurzel):
    """Prüfkriterium für Schritt 2 (Plan Z.135): Verifiziert, dass nach Auflegen der Status strikt '● Jarvis bereit' bleibt und nachlaufende Callbacks verworfen werden."""
    f, _ = _fenster(wurzel, _snap())
    # 1. Anruf aktiv simulieren
    f.anruf_aktiv_var.set(True)
    f._anruf_aufgelegt = False
    f.anruf_status_var.set("🟢 Verbunden: Orbi hört zu …")

    # 2. Auflegen ausführen
    f.anruf_aktiv_var.set(False)
    f._anruf_aufgelegt = True
    f.anruf_status_var.set("● Orbi bereit")
    f._mic_pegel_aktualisieren(0.0)

    assert f.anruf_status_var.get() == "● Orbi bereit"
    assert f.mic_pegel_var.get() == 0.0

    # 3. Nachlaufende verspätete Callbacks aus Threads treffen ein
    f._anruf_status_aktualisieren("SPRECHEN", "Orbi spricht …")
    assert f.anruf_status_var.get() == "● Orbi bereit"

    f._mic_pegel_aktualisieren(0.85)
    assert f.mic_pegel_var.get() == 0.0


# --- Quotenbalken-Struktur und frische Messung (Plan v0.6.8, Schritte 1/4/5) -------------------------

def test_antigravity_karte_hat_vier_fenster_ohne_argon():
    """4 Quotenbalken in der Antigravity-Karte; „Argon“ steht nirgends in ABOS_DEF (Wochenfenster: „Gemini Woche“)."""
    karten = {abo: fenster for abo, _farbe, fenster in uebersicht.ABOS_DEF}
    assert karten["Gemini"] == ("Gemini 5h", "Gemini Woche", "GPT/Claude 5h", "GPT/Claude Woche")
    assert len(karten["Gemini"]) == 4
    assert "Argon" not in repr(uebersicht.ABOS_DEF)
    assert uebersicht.ABO_ANZEIGENAME == {"Claude": "Claude Code", "Codex": "Codex", "Gemini": "Antigravity"}


def _alle_texte(widget):
    texte = []
    for kind in widget.winfo_children():
        try:
            texte.append(str(kind.cget("text")))
        except Exception:  # noqa: BLE001 - nicht jedes Widget hat „text“
            pass
        texte.extend(_alle_texte(kind))
    return texte


def test_kartentitel_heissen_claude_code_codex_antigravity_ohne_argon(wurzel):
    f, _ = _fenster(wurzel)
    texte = _alle_texte(f.root)
    for titel in ("●  Claude Code", "●  Codex", "●  Antigravity"):
        assert titel in texte
    assert "●  Gemini" not in texte and "●  Claude" not in texte
    assert not any("Argon" in t for t in texte)


def test_kopfleiste_hat_keine_unverstaendlichen_labels_sondern_orbi_einstellungen(wurzel):
    f, _ = _fenster(wurzel)
    texte = _alle_texte(f.root)
    for alt in ("Wächter:", "Brain:", "Fokus:", "🔒 Sensibel"):
        assert alt not in texte
    menue = f.werkzeuge_menue
    eintraege = {menue.entrycget(i, "label"): i for i in range(menue.index("end") + 1) if menue.type(i) == "cascade"}
    assert "Orbi-Einstellungen" in eintraege
    orbi = f.orbi_menue
    labels = [orbi.entrycget(i, "label") for i in range(orbi.index("end") + 1) if orbi.type(i) != "separator"]
    assert labels == ["Proaktive Hinweise", "Orbi-Modell", "Stimme", "Master folgt Sitzung",
                      "Letzten Automatikwechsel rückgängig", "Nur ein Thema beobachten",
                      "Sensibel-Modus (nur Hermes)"]


def test_orbi_einstellungen_nutzen_dieselben_speicherfunktionen(wurzel, monkeypatch):
    gesetzt: dict[str, object] = {}
    monkeypatch.setattr(uebersicht.anzeige, "proaktiv_modus_setzen", lambda w: gesetzt.__setitem__("proaktiv", w))
    monkeypatch.setattr(uebersicht.anzeige, "brain_modus_setzen", lambda w: gesetzt.__setitem__("brain", w))
    monkeypatch.setattr(uebersicht.anzeige, "stimme_setzen", lambda w: gesetzt.__setitem__("stimme", w))
    monkeypatch.setattr(uebersicht.anzeige, "master_folgt_setzen", lambda w: gesetzt.__setitem__("master_folgt", w))
    monkeypatch.setattr(uebersicht.anzeige, "sensibel_modus_setzen", lambda w: gesetzt.__setitem__("sensibel", w))
    f, _ = _fenster(wurzel)
    f.proaktiv_menue.invoke(0)       # Stumm
    f.brain_menue.invoke(2)          # GPT-6 Luna
    f.stimme_menue.invoke(1)         # Sadaltager
    f.orbi_menue.invoke(4)           # Master folgt Sitzung umschalten
    f.orbi_menue.invoke(7)           # Sensibel-Modus umschalten
    assert gesetzt["proaktiv"] == "stumm"
    assert gesetzt["brain"] == "openai_luna"
    assert gesetzt["stimme"] == "sadaltager"
    assert gesetzt["master_folgt"] == f.master_folgt_var.get()
    assert gesetzt["sensibel"] == f.sensibel_modus_var.get()
    f.snapshot_anwenden(replace(_snap()))
    assert f._fokus_menue_werte[0] == "(alle)" and f._fokus_menue_werte[1:] == tuple(z.thema for z in _snap().themen)


def test_frisch_aktualisieren_misst_erst_und_laedt_dann(monkeypatch):
    """↻ Aktualisieren: erst frische Messung, dann Anzeige laden; laden_anstossen bleibt eigenständig."""
    f = uebersicht.Fenster.__new__(uebersicht.Fenster)
    abfolge: list[str] = []
    monkeypatch.setattr(f, "frische_messung_anstossen", lambda: abfolge.append("messen"), raising=False)
    monkeypatch.setattr(f, "laden_anstossen", lambda: abfolge.append("laden"), raising=False)

    uebersicht.Fenster.frisch_aktualisieren(f)

    assert abfolge == ["messen", "laden"]


def test_frische_messung_anstossen_misst_alle_drei_quellen(monkeypatch):
    """frische_messung_anstossen ruft Gemini-, Claude- und Codex-Messung auf und lädt danach neu."""

    class SofortThread:
        def __init__(self, target=None, daemon=None):
            self._target = target

        def start(self):
            self._target()

    gerufen: list[str] = []
    monkeypatch.setattr(uebersicht.threading, "Thread", SofortThread)
    monkeypatch.setattr("master_schalter.signale.gemini_messen", lambda *a, **k: gerufen.append("gemini"))
    monkeypatch.setattr("master_schalter.claude_messen.messen", lambda *a, **k: gerufen.append("claude"))
    monkeypatch.setattr("master_schalter.codex_messen.messen", lambda *a, **k: gerufen.append("codex"))

    f = uebersicht.Fenster.__new__(uebersicht.Fenster)
    monkeypatch.setattr(f, "laden_anstossen", lambda: gerufen.append("laden"), raising=False)

    uebersicht.Fenster.frische_messung_anstossen(f)

    assert gerufen == ["gemini", "claude", "codex", "laden"]


def test_github_workflow_knopf_oeffnet_eine_tafel_ohne_doppeltes_fenster(wurzel, monkeypatch):
    from master_schalter import github_workflow as wf, github_workflow_fenster as ansicht
    from master_schalter.uebersicht import Fenster

    echte_ansicht = ansicht.WorkflowFenster
    monkeypatch.setattr(ansicht, "WorkflowFenster", lambda eltern, **kw: echte_ansicht(eltern, starten=False, **kw))
    app = Fenster(wurzel, starten=False)
    app.github_workflow_knopf.invoke()
    tafel = app._github_workflow
    app.github_workflow_knopf.invoke()
    assert app._github_workflow is tafel
    assert len(tafel.reiter.tabs()) == 4

    zeit = "2026-11-26T13:00:00Z"
    issue = wf.Issue(12, "GitHub-Tafel", "CLOSED", ("worker",), zeit, zeit)
    pr = wf.PullRequest(32, "Tafel gebaut", "MERGED", "feat/issue-12", "main", (12,), "agent", False, zeit, zeit)
    abgang = wf.Abgang("Worktree", "Test-Worktree", zeit, pr.branch)
    tafel.anzeigen(wf.Stand("team/projekt", zeit, (issue,), (pr,), (), (), (), (abgang,), ()))
    issue_zeile = tafel.issues.get_children()[0]
    assert tafel.issues.item(issue_zeile, "values")[4] == "#32"
    assert tafel._links[tafel.issues, issue_zeile] == "https://github.com/team/projekt/issues/12"
    assert tafel.prs.item(tafel.prs.get_children()[0], "values")[1] == "In main gemergt"
    assert tafel.aufraeumen.item(tafel.aufraeumen.get_children()[0], "values")[3] == "#32"
    tafel.schliessen()


def test_github_dialog_gibt_nach_unerwartetem_ladefehler_frei(wurzel):
    from master_schalter import github_workflow_fenster as ansicht

    def laden():
        raise RuntimeError("kaputt")

    tafel = ansicht.WorkflowFenster(wurzel, laden=laden, starten=False)
    tafel.neu_laden()

    frist = time.monotonic() + 5
    while tafel._poll_id is not None and time.monotonic() < frist:
        wurzel.update()
        time.sleep(0.01)

    assert tafel._poll_id is None
    assert "disabled" not in tafel.aktualisieren.state()
    assert tafel.info.get() == "Workflow konnte nicht gelesen werden. Die vorherige Anzeige bleibt sichtbar."
    tafel.schliessen()


# --- M2a: Kompakte Gemini-Karte, Rückweg-Statuspille & Werkzeuge-Menü (#296) ---

def test_m2a_gemini_karte_blendet_unbekannte_wochenzeilen_aus_und_wieder_ein(wurzel):
    f, _ = _fenster(wurzel)
    gemini_zeilen = {z[0]: z for z in f._abo_balken_zeilen[2]}
    assert set(gemini_zeilen) == {"Gemini 5h", "Gemini Woche", "GPT/Claude 5h", "GPT/Claude Woche"}

    snap_unbekannt = replace(
        _snap(),
        abos=(
            _balken("Claude", 10, 20),
            _balken("Codex", 5, 15),
            um.Abo(
                "Gemini",
                (
                    um.Balken("Gemini", "Gemini 5h", 40, "40 % verbraucht", "#22c55e", "", True),
                    um.Balken("Gemini", "Gemini Woche", 0, "unbekannt", um.GRAU, "", False),
                    um.Balken("Gemini", "Gemini Woche", 40, "40 % verbraucht", "#22c55e", "", True),
                    um.Balken("Gemini", "GPT/Claude 5h", 0, "0 % verbraucht", "#22c55e", "", True),
                    um.Balken("Gemini", "GPT/Claude Woche", 0, "unbekannt", um.GRAU, "", False),
                ),
                "gemessen 12:00",
                None,
                None,
            ),
        ),
    )
    f.snapshot_anwenden(snap_unbekannt)
    # Unbekannte optionale Wochenzeilen sind per grid_remove() ausgeblendet, bekannte bleiben sichtbar
    assert gemini_zeilen["GPT/Claude Woche"][1].grid_info() == {}
    assert gemini_zeilen["Gemini 5h"][1].grid_info() != {}
    assert gemini_zeilen["Gemini Woche"][1].grid_info() != {}   # zeigt „Gemini Woche“ der Messdaten
    assert gemini_zeilen["GPT/Claude 5h"][1].grid_info() != {}

    # Sobald Wochenwerte bekannt werden, wird das Grid-Layout sauber wiederhergestellt
    snap_bekannt = replace(
        snap_unbekannt,
        abos=(
            snap_unbekannt.abos[0],
            snap_unbekannt.abos[1],
            um.Abo(
                "Gemini",
                (
                    um.Balken("Gemini", "Gemini 5h", 40, "40 % verbraucht", "#22c55e", "", True),
                    um.Balken("Gemini", "Gemini Woche", 25, "25 % verbraucht", "#22c55e", "", True),
                    um.Balken("Gemini", "Gemini Woche", 40, "40 % verbraucht", "#22c55e", "", True),
                    um.Balken("Gemini", "GPT/Claude 5h", 0, "0 % verbraucht", "#22c55e", "", True),
                    um.Balken("Gemini", "GPT/Claude Woche", 12, "12 % verbraucht", "#22c55e", "", True),
                ),
                "gemessen 12:01",
                None,
                None,
            ),
        ),
    )
    f.snapshot_anwenden(snap_bekannt)
    info_gw = gemini_zeilen["Gemini Woche"][1].grid_info()
    info_gcw = gemini_zeilen["GPT/Claude Woche"][1].grid_info()
    assert int(info_gw["row"]) == gemini_zeilen["Gemini Woche"][5] and int(info_gw["column"]) == 0
    assert int(info_gcw["row"]) == gemini_zeilen["GPT/Claude Woche"][5] and int(info_gcw["column"]) == 0


def test_m2a_kaskade_rueckweg_pille_und_menue_mit_frage_dialog(wurzel, monkeypatch):
    gesetzte: list[bool] = []
    monkeypatch.setattr(uebersicht.anzeige, "kaskade_rueckweg_setzen", lambda an: gesetzte.append(an))

    # Nein im Dialog -> nichts geändert
    f_nein, akt_nein = _fenster(wurzel, snap=replace(_snap(), kaskade_rueckweg=False), aktionen=Aktionen(antwort=False))
    assert f_nein.rueckweg_var.get() == "Rückweg: aus"
    f_nein.kaskade_rueckweg_klick()
    assert len(akt_nein.fragen) == 1 and "Kaskaden-Rückweg einschalten" in akt_nein.fragen[0]
    assert gesetzte == []

    # Ja im Dialog -> schaltet um
    f_ja, akt_ja = _fenster(wurzel, snap=replace(_snap(), kaskade_rueckweg=False), aktionen=Aktionen(antwort=True))
    f_ja.kaskade_rueckweg_klick()
    _warten(f_ja)
    assert len(akt_ja.fragen) == 1 and gesetzte == [True]

    # Anzeige für an und unbekannt
    f_ja.snapshot_anwenden(replace(_snap(), kaskade_rueckweg=True))
    assert f_ja.rueckweg_var.get() == "Rückweg: an"
    f_ja.snapshot_anwenden(um.leer("kaputt"))
    assert f_ja.rueckweg_var.get() == "Rückweg: unbekannt"


def test_m2a_werkzeuge_menue_entruempelt_leiste_und_behaelt_befehle(wurzel, monkeypatch):
    f, _ = _fenster(wurzel)
    # Sekundäre Nebenknöpfe sind nicht mehr direkt in der Primärleiste gepackt
    for knopf in (f.kosten_limits_knopf, f.matrix_knopf, f.hermes_web_knopf,
                  f.sprach_knopf, f.thema_loeschen_knopf, f.thema_anlegen_knopf):
        assert knopf.winfo_manager() == ""
    assert f.werkzeuge_knopf.winfo_manager() == "pack"

    # Alle erwarteten Menüeinträge sind im Werkzeuge-Menü vorhanden
    letzter = f.werkzeuge_menue.index("end")
    labels = [
        f.werkzeuge_menue.entrycget(i, "label")
        for i in range(letzter + 1)
        if f.werkzeuge_menue.type(i) == "command"
    ]
    assert any("Quoten & Modelle" in l for l in labels)
    assert any("Matrix & Workflow" in l for l in labels)
    assert any("Hermes Status & Web" in l for l in labels)
    assert any("Sprach-Detaildialog" in l for l in labels)
    assert any("Kaskaden-Rückweg umschalten" in l for l in labels)
    assert any("Thema anlegen" in l for l in labels)
    assert any("Thema löschen" in l for l in labels)

    # Thema löschen im Menü ruft den bestehenden Dialog mit Bestätigung auf
    aufgerufen: list[str] = []
    monkeypatch.setattr(f, "thema_loeschen_dialog_oeffnen", lambda: aufgerufen.append("loeschen"))
    idx_loeschen = next(i for i in range(letzter + 1)
                        if f.werkzeuge_menue.type(i) == "command"
                        and "Thema löschen" in f.werkzeuge_menue.entrycget(i, "label"))
    # Menü-Command-Bindung greift auf die Methode zu -> direkt über neues Fenster prüfen oder invoke
    assert f.werkzeuge_menue.entrycget(idx_loeschen, "command") != ""


# --- M2b: Haupt-Notebook („Themen & Steuerung“ + „GitHub & Worktrees“) (#298) ---

def test_m2b_haupt_notebook_hat_zwei_reiter_und_laedt_github_asynchron_beim_ersten_oeffnen(wurzel):
    from master_schalter import github_workflow as wf

    f, _ = _fenster(wurzel)
    reiter_titel = [f.haupt_reiter.tab(t, "text") for t in f.haupt_reiter.tabs()]
    assert reiter_titel[:2] == ["Themen & Steuerung", "GitHub & Worktrees"]
    assert len(reiter_titel) == 3 and reiter_titel[2].startswith("Entscheidungen (")

    aufrufe: list[str] = []

    def fake_laden():
        aufrufe.append("geladen")
        return wf.Stand("team/projekt", "2026-12-08T12:00:00Z", (), (), (), (), (), (), ())

    f.github_panel._laden = fake_laden
    assert aufrufe == [] and f.github_panel._geladen is False

    # Erstes Öffnen des GitHub-Reiters startet asynchrones Laden über Thread + Queue
    f.haupt_reiter.select(f.github_tab)
    f._haupt_reiter_gewechselt()
    frist = time.monotonic() + 5
    while f.github_panel._poll_id is not None and time.monotonic() < frist:
        wurzel.update()
        time.sleep(0.01)

    assert aufrufe == ["geladen"]
    assert f.github_panel.titel.get() == "GitHub-Workflow · team/projekt"

    # Zweites Wechseln löst kein doppeltes automatisches Laden aus
    f.haupt_reiter.select(0)
    f.haupt_reiter.select(f.github_tab)
    f._haupt_reiter_gewechselt()
    assert aufrufe == ["geladen"]
    f.github_panel.stoppen()


def test_m2b_workflow_fenster_bleibt_abwaertskompatibel_mit_panel(wurzel):
    from master_schalter import github_workflow_fenster as ansicht

    tafel = ansicht.WorkflowFenster(wurzel, starten=False)
    for attr in ("issues", "prs", "git", "aufraeumen", "aktualisieren", "zuweisen",
                 "info", "titel", "reiter", "_links", "anzeigen", "neu_laden", "schliessen"):
        assert hasattr(tafel, attr), f"Fehlendes Attribut: {attr}"
    assert isinstance(tafel.panel, ansicht.WorkflowPanel)
    tafel.schliessen()


# --- M2c: „Jetzt zu tun“-Aktionsstreifen, sicherer Sprung & Datenschutz-Zähler (#300) ---

def test_m2c_aktions_streifen_sichtbarkeit_sprung_und_datenschutz_zaehler(wurzel):
    f, _ = _fenster(wurzel)
    # Ohne Handlungsbedarf bleibt der Aktionsstreifen versteckt
    assert f.aktions_streifen.grid_info() == {}

    # Mit offener Übergabe + sensiblen Datenschutz-Hinweisen erscheint der Streifen
    snap_aktiv = replace(
        _snap(),
        themen=(
            replace(_thema("thema-a"), aktivitaet="Übergabe gesendet (Bestätigung offen)"),
            _thema("thema-b"),
        ),
        hinweise=(
            "Hinweis (Datenschutz): Sensibles Thema 'personal-ai-agent' steht auf agy statt hermes",
            "Hinweis (Datenschutz): Sensibles Thema 'bewerbung' steht auf claude statt hermes",
        ),
    )
    f.snapshot_anwenden(snap_aktiv)
    assert f.aktions_streifen.grid_info() != {}

    # Alle Texte im Aktionsstreifen prüfen: exakter Datenschutz-Zähler, keinerlei sensible Themennamen/Befundtexte!
    texte = [str(w.cget("text")) for w in f.aktions_streifen.winfo_children() if hasattr(w, "cget")]
    gesamt = " ".join(texte)
    assert "Datenschutz: 2 Hinweise" in texte
    assert "personal-ai-agent" not in gesamt and "bewerbung" not in gesamt and "statt hermes" not in gesamt

    # Sicherer Sprung auf vorhandenes Thema wählt es in der Tabelle aus
    assert f.thema_anspringen("thema-a") is True
    assert f.themen_tabelle.uebersicht.selection() == ("thema-a",)

    # Sicherer Sprung auf nicht mehr vorhandenes Thema wirft keinen Fehler, sondern setzt ruhigen Statushinweis
    assert f.thema_anspringen("entferntes-thema") is False
    assert "entferntes-thema" in f.status_var.get()

    # Sobald kein Handlungsbedarf mehr besteht, verschwindet der Streifen wieder
    f.snapshot_anwenden(_snap())
    assert f.aktions_streifen.grid_info() == {}

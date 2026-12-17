"""Übersichtsfenster von OrbitDesk mit lokaler Themenvorauswahl.

Start: `python -m master_schalter.uebersicht` (ohne Konsole: `pythonw.exe -m master_schalter.uebersicht`); die Leiste
öffnet es per Linksklick auf das Taskleistensymbol als eigenen Prozess.

* **Nur eine Instanz:** eine nicht blockierende Sperre `uebersicht.lock` im Datenordner
  (`zustand.instanz_sperre`). Läuft schon ein Fenster, beendet sich der zweite Start still (Hinweis auf stderr,
  Exit 0).
* **Aktualisierung alle 5 s:** `uebersicht_modell.aufnehmen()` läuft im Hintergrund-Thread, das Ergebnis geht über
  eine Warteschlange an den Tk-Thread. Dasselbe gilt für alle Aktionen: nie Dateizugriff oder Wartezeit im
  Tk-Thread, nie Tk-Aufruf aus einem anderen Thread.
* **Themenvorauswahl:** Die Tabelle zeigt den zuletzt gelesenen Status. Die gewählte Zeile öffnet ihre Einstellungen.
  Änderungen bleiben bis zum Speichern oder bis zur bestätigten Übergabe in der Themenvorauswahl.
* **Hintergrundaktionen:** Sammelwechsel und der Hauptschalter Automatik verwenden weiterhin geprüfte Aktionen aus
  `uebersicht_modell.py`; vor diesen tatsächlichen Aktionen fragt `dialog.frage` mit Standard **Nein**.
* **Nur Anzeige:** Findet die Aufnahme keinen echten Hauptarbeitsbaum, sind die Schreibknöpfe gesperrt.
* **Aussehen:** dunkel, flach, Farben und Stile an einer Stelle (`uebersicht_stil.py`, nur Bordmittel).
"""
from __future__ import annotations

import json
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk
from typing import Any, Callable

from . import __version__, anzeige, dialog, kurz, master_folgt, proaktiv_waechter, zustand
from . import uebersicht_modell as um
from . import uebersicht_stil as st
from .uebersicht_entwurf import EntwurfsVerwaltung, EntwurfFehler
from .uebersicht_tabelle import ThemenTabelle

_PROAKTIV_LABEL_ZU_WERT = {"Stumm": "stumm", "Banner": "banner", "Voice": "voice"}
_PROAKTIV_WERT_ZU_LABEL = {v: k for k, v in _PROAKTIV_LABEL_ZU_WERT.items()}
_BRAIN_LABEL_ZU_WERT = {
    "Auto": "auto",
    "Gemini Fast": "gemini_fast",
    "GPT-6 Luna": "openai_luna",
    "DeepSeek": "openrouter_deepseek",
}
_BRAIN_WERT_ZU_LABEL = {v: k for k, v in _BRAIN_LABEL_ZU_WERT.items()}

INSTANZ = "uebersicht"
TAKT_MS = 5000            # alle 5 s frisch lesen
ABFRAGE_MS = 150          # Warteschlange des Hintergrund-Threads leeren
TITEL = f"OrbitDesk {__version__} – Steuerzentrale"
SPRACHMODUS_TITEL = f"OrbitDesk {__version__} – Sprachmodus & Telefonagent"
# Kontingent-Karten: je Abo die angezeigten Fenster (Antigravity-Karte: 4 Quotenbalken). Der Schlüssel
# („Claude“/„Codex“/„Gemini“) ist der interne Name der Messdaten; angezeigt wird ABO_ANZEIGENAME.
ABOS_DEF = (
    ("Claude", st.AKZENT_CLAUDE, ("5h", "Woche")),
    ("Codex", st.AKZENT_CODEX, ("5h", "Woche")),
    ("Gemini", st.AKZENT_GEMINI, ("Gemini 5h", "Gemini Woche", "GPT/Claude 5h", "GPT/Claude Woche")),
)
ABO_ANZEIGENAME = {"Claude": "Claude Code", "Codex": "Codex", "Gemini": "Antigravity"}
# Angezeigter Fenstername -> Fenstername in den Messdaten (die Datenschlüssel bleiben unverändert)
_FENSTER_MESSNAME = {"Gemini Woche": "Argon Woche"}
_OPTIONALE_WOCHEN_FENSTER = frozenset({"GPT/Claude Woche"})
# Messdaten-Texte, die für die Anzeige umbenannt werden („Argon“ ist kein Anzeigename)
_ANZEIGE_ERSETZUNGEN = (
    ("Argon Woche", "Gemini Woche"),
    ("Argon-Limit", "Gemini-Wochenlimit"),
    ("Argon-Kontingent", "Gemini-Wochenkontingent"),
    ("Argon-Status", "Gemini-Wochenstatus"),
    ("Argon (Antigravity)", "Gemini (Antigravity)"),
    ("Argon", "Gemini Woche"),
)


def anzeige_text(text: str) -> str:
    """Ersetzt in einem Messdaten-Text die Bezeichnung „Argon“ durch den Anzeigenamen (nur für die Anzeige)."""
    for alt, neu in _ANZEIGE_ERSETZUNGEN:
        text = text.replace(alt, neu)
    return text


class Fenster:
    def __init__(self, root: tk.Tk, *, laden: Callable[[], um.Uebersicht] = um.aufnehmen,
                 frage: Callable[[str, str], bool] = dialog.frage,
                 uebergabe: Callable[[], um.Ergebnis] = um.uebergabe_starten,
                 takt_ms: int = TAKT_MS, starten: bool = True) -> None:
        self.root = root
        self._laden, self._frage, self._uebergabe = laden, frage, uebergabe
        self._takt_ms = takt_ms
        self._queue: queue.Queue = queue.Queue()
        self._snap: um.Uebersicht | None = None
        self._entwuerfe = EntwurfsVerwaltung()
        self._proaktiv_waechter = proaktiv_waechter.ProaktivWaechter()
        self._laedt = False
        self._github_naechste_abfrage = 0.0
        self._github_workflow_offen = False
        self._proaktiv_laedt = False
        self._beschaeftigt = False
        self._staende: dict[str, object] = {}
        self._stile: dict[str, str] = {}
        self._bauen()
        if starten:
            self.root.after(ABFRAGE_MS, self._abfragen)
            self.laden_anstossen()
            self.frische_messung_anstossen()
            self.root.after(self._takt_ms, self._takt)

    # --- Aufbau -------------------------------------------------------------------

    def _karte(self, eltern: tk.Misc, titel: str | None = None) -> ttk.Frame:
        """Eine Karte (hellere Fläche). Mit Titel steht dieser in Zeile 0, der Inhalt beginnt in Zeile 1."""
        karte = ttk.Frame(eltern, style=st.KARTE, padding=st.ABSTAND)
        karte.columnconfigure(0, weight=1)
        if titel:
            ttk.Label(karte, text=titel, style=st.KARTE_TITEL).grid(row=0, column=0, sticky="w", pady=(0, 6))
        return karte

    def _bauen(self) -> None:
        wurzel = self.root
        wurzel.title(TITEL)
        wurzel.geometry("1240x900")
        wurzel.minsize(1000, 700)
        self._stil, self._schrift = st.anwenden(wurzel)
        feld = dict(background=st.FLAECHE, foreground=st.TEXT, relief="flat", highlightthickness=0,
                    font=(self._schrift, 10))
        wurzel.columnconfigure(0, weight=1)
        rand = st.ABSTAND_GROSS
        wurzel.rowconfigure(3, weight=1)

        # 1. Kopf: Titel · Uhrzeit · Lage-Pille · Rückweg-Pille · … · Hauptschalter Automatik · Aktualisieren
        kopf = ttk.Frame(wurzel, style=st.KOPF, padding=(st.ABSTAND, 10))
        kopf.grid(row=0, column=0, sticky="ew", padx=rand, pady=(rand, 6))
        kopf.columnconfigure(4, weight=1)
        ttk.Label(kopf, text=TITEL, style=st.TITEL).grid(row=0, column=0, sticky="w")
        self.zeit_var, self.lage_var, self.lage_grund_var = tk.StringVar(), tk.StringVar(value="Lage ?"), tk.StringVar()
        ttk.Label(kopf, textvariable=self.zeit_var, style=st.KARTE_GEDAEMPFT).grid(row=0, column=1, padx=(12, 8))
        self.lage_pille = ttk.Label(kopf, textvariable=self.lage_var, style=st.PILLE_UNBEKANNT)
        self.lage_pille.grid(row=0, column=2, padx=(0, 8))
        self.rueckweg_var = tk.StringVar(value="Rückweg: …")
        self.rueckweg_pille = ttk.Label(kopf, textvariable=self.rueckweg_var, style=st.PILLE_UNBEKANNT)
        self.rueckweg_pille.grid(row=0, column=3, padx=(0, 8))
        self.automatik_var = tk.StringVar(value="Automatik: …")
        ttk.Label(kopf, textvariable=self.automatik_var, style=st.KARTE_LABEL).grid(row=0, column=5, padx=(8, 8))
        self.automatik_knopf = ttk.Button(kopf, text="Umschalten …", style=st.KNOPF_KLEIN,
                                         command=self.automatik_klick)
        self.automatik_knopf.grid(row=0, column=6, padx=(0, 8))
        self.aktualisieren_knopf = ttk.Button(kopf, text="↻ Aktualisieren", style=st.KNOPF_KLEIN,
                                              command=self.frisch_aktualisieren)
        self.aktualisieren_knopf.grid(row=0, column=7, padx=(0, 8))
        self.github_workflow_knopf = ttk.Button(
            kopf, text="GitHub-Workflow", style=st.KNOPF_KLEIN, command=self.github_workflow_oeffnen,
        )
        self.github_workflow_knopf.grid(row=0, column=8)
        ttk.Label(kopf, textvariable=self.lage_grund_var, style=st.KARTE_GEDAEMPFT, wraplength=1100,
                  justify="left").grid(row=1, column=0, columnspan=9, sticky="w")

        # 2. Kontingent: je Abo eine Karte
        kont = ttk.Frame(wurzel)
        kont.grid(row=1, column=0, sticky="ew", padx=rand, pady=6)
        self._balken: list[tuple[ttk.Label, ttk.Progressbar, tk.StringVar, tk.StringVar]] = []
        self._abo_balken: list[list[tuple[ttk.Label, ttk.Progressbar, tk.StringVar, tk.StringVar]]] = []
        self._abo_balken_zeilen: list[list[tuple[str, ttk.Label, ttk.Progressbar, ttk.Label, ttk.Label, int, int]]] = []
        self._abo_info: list[tuple[tk.StringVar, tk.StringVar]] = []   # (gemessen-Zeile, Fehlertext) je Abo
        for spalte, (abo, farbe, fenster_liste) in enumerate(ABOS_DEF):
            kont.columnconfigure(spalte, weight=1, uniform="abo")
            karte = self._karte(kont)
            karte.grid(row=0, column=spalte, sticky="nsew", padx=(0, 6) if spalte == 0 else (6, 0))
            karte.columnconfigure(0, weight=0)
            karte.columnconfigure(1, weight=1)
            ttk.Label(karte, text=f"●  {ABO_ANZEIGENAME.get(abo, abo)}", style=st.KARTE_TITEL, foreground=farbe).grid(row=0, column=0, sticky="w")
            info = tk.StringVar()
            info_label = ttk.Label(karte, textvariable=info, style=st.KARTE_GEDAEMPFT,
                                   justify="right", wraplength=330)
            info_label.grid(row=0, column=1, columnspan=2, sticky="e")

            def _info_umbrechen(_ereignis=None, beschriftung=info_label, flaeche=karte):
                """Info-Zeile an genau der Breite umbrechen, die die Karte für sie übrig hat.

                Feste 330 px waren breiter als die Zelle (gemessen: 256 px bei 1240 px Fenster) — der
                Kartenrand schnitt die Rücksetzzeit wieder ab. Die Umbruchbreite folgt jetzt der
                tatsächlichen Breite, also auch jeder Fenstergröße.
                """
                platz = flaeche.winfo_width() - beschriftung.winfo_x() - st.ABSTAND
                if platz >= 120 and abs(platz - int(beschriftung.cget("wraplength"))) > 2:
                    beschriftung.configure(wraplength=platz)

            karte.bind("<Configure>", _info_umbrechen, add="+")
            info_label.bind("<Configure>", _info_umbrechen, add="+")
            zeile = 1
            aktuelle_abo_balken = []
            aktuelle_abo_zeilen = []
            pady_oben = 2 if len(fenster_liste) > 2 else 8
            for fenster in fenster_liste:
                breite = max(6, max(len(f) for f in fenster_liste))
                name = ttk.Label(karte, text=fenster, width=breite, style=st.KARTE_LABEL)
                balken = ttk.Progressbar(karte, orient="horizontal", mode="determinate", maximum=100, length=200,
                                         style=self._stil_fuer(st.GRAU))
                text, reset = tk.StringVar(), tk.StringVar()
                text_label = ttk.Label(karte, textvariable=text, width=19, style=st.KARTE_LABEL)
                reset_label = ttk.Label(karte, textvariable=reset, style=st.KARTE_GEDAEMPFT)
                zeilen_eintrag = (fenster, name, balken, text_label, reset_label, zeile, pady_oben)
                self._balken_zeile_sichtbar(zeilen_eintrag, True)
                tupel = (name, balken, text, reset)
                self._balken.append(tupel)
                aktuelle_abo_balken.append(tupel)
                aktuelle_abo_zeilen.append(zeilen_eintrag)
                zeile += 2
            self._abo_balken.append(aktuelle_abo_balken)
            self._abo_balken_zeilen.append(aktuelle_abo_zeilen)
            fehler = tk.StringVar()
            ttk.Label(karte, textvariable=fehler, style=st.KARTE_FEHLER, wraplength=480, justify="left").grid(
                row=zeile, column=0, columnspan=3, sticky="w", pady=(6, 0))
            self._abo_info.append((info, fehler))

        # 2b. Kompakter „Jetzt zu tun“-Aktionsstreifen (nur sichtbar bei Handlungsbedarf, M2c)
        self.aktions_streifen = ttk.Frame(wurzel, style=st.KARTE, padding=(st.ABSTAND, 6))
        self.aktions_streifen.grid(row=2, column=0, sticky="ew", padx=rand, pady=(0, 4))
        self.aktions_streifen.grid_remove()
        self._aktions_streifen_stand: tuple[tuple[str, str, str | None], ...] = ()

        # 3. Haupt-Notebook: „Themen & Steuerung“ + eingebetteter „GitHub & Worktrees“-Reiter (M2b)
        self.haupt_reiter = ttk.Notebook(wurzel)
        self.haupt_reiter.grid(row=3, column=0, sticky="nsew", padx=rand, pady=6)

        themen = self._karte(self.haupt_reiter, "Themen · Status und Rollen")
        self.themen_tab = themen
        self.haupt_reiter.add(themen, text="Themen & Steuerung")
        themen.rowconfigure(2, weight=1)
        themen.columnconfigure(0, weight=1)
        # 1. Ebene: Prominenter Orbi Live-Anruf & Sprachsteuerung mit Klaus
        jarvis_leiste = ttk.Frame(themen)
        jarvis_leiste.grid(row=1, column=0, sticky="ew", pady=(0, 6))

        self.anruf_aktiv_var = tk.BooleanVar(value=False)
        self.anruf_knopf = ttk.Button(jarvis_leiste, text="📞 Live-Anruf mit Orbi", style=st.KNOPF_AKZENT, command=self.live_anruf_toggle)
        self.anruf_knopf.pack(side="left", padx=(0, 8))

        self.anruf_status_var = tk.StringVar(value="● Orbi bereit")
        self.mic_pegel_var = tk.DoubleVar(master=self.root, value=0.0)
        self.mic_pegel_text_var = tk.StringVar(master=self.root, value="🎙️ 0 %")
        self.mic_pegel_balken = ttk.Progressbar(jarvis_leiste, variable=self.mic_pegel_var, maximum=100.0, length=80, mode="determinate")
        self.mic_pegel_balken.pack(side="left", padx=(0, 4))
        ttk.Label(jarvis_leiste, textvariable=self.mic_pegel_text_var, style=st.KARTE_TITEL, foreground=st.AKZENT_PRIMAR).pack(side="left", padx=(0, 10))
        ttk.Label(jarvis_leiste, textvariable=self.anruf_status_var, style=st.KARTE_TITEL, foreground=st.AKZENT_PRIMAR).pack(side="left", padx=(0, 10))

        self.proaktiv_banner_var = tk.StringVar(master=self.root, value="")
        ttk.Label(jarvis_leiste, textvariable=self.proaktiv_banner_var, style=st.KARTE_LABEL).pack(side="left", padx=(0, 8))

        self.proaktiv_modus_var = tk.StringVar(
            master=self.root,
            value=_PROAKTIV_WERT_ZU_LABEL.get(anzeige.proaktiv_modus_lesen(), "Banner"),
        )
        self.brain_modus_var = tk.StringVar(
            master=self.root,
            value=_BRAIN_WERT_ZU_LABEL.get(anzeige.brain_modus_lesen(), "Auto"),
        )
        self.stimme_var = tk.StringVar(
            master=self.root,
            value=anzeige.STIMMEN_ANZEIGE.get(anzeige.stimme_lesen(), "Klaus"),
        )
        self.master_folgt_var = tk.BooleanVar(
            master=self.root,
            value=anzeige.master_folgt_lesen(),
        )
        self.sensibel_modus_var = tk.BooleanVar(
            master=self.root,
            value=anzeige.sensibel_modus_lesen(),
        )
        self.fokus_thema_var = tk.StringVar(master=self.root, value="(alle)")

        self.limit_timer_var = tk.StringVar(value="")
        ttk.Label(jarvis_leiste, textvariable=self.limit_timer_var, style=st.KARTE_TITEL, foreground=st.WARNUNG).pack(side="right", padx=(8, 0))

        self.sprach_eingabe_var = tk.StringVar()
        self.sprach_entry = ttk.Entry(jarvis_leiste, textvariable=self.sprach_eingabe_var, width=32)

        self.sprach_entry.bind("<Return>", lambda _e: self.live_sprachbefehl_senden())

        self.sprach_senden_knopf = ttk.Button(jarvis_leiste, text="🎙️ Reden / Senden", style=st.KNOPF, command=self.live_sprachbefehl_senden)


        self.stopp_knopf = ttk.Button(jarvis_leiste, text="⏹ Stopp", style=st.KNOPF, command=self.live_sprachausgabe_stoppen)


        # OrbitDesk Leitwarten-Leiste (Ebene 2): kompakte Primäraktionen + gruppiertes Werkzeuge-Menü
        zentrale_leiste = ttk.Frame(themen)
        zentrale_leiste.grid(row=2, column=0, sticky="ew", pady=(0, 6))

        self.neue_chats_var = tk.StringVar(value="🔍 Neue Chats (0)")
        self.chats_knopf = ttk.Button(zentrale_leiste, textvariable=self.neue_chats_var, style=st.KNOPF_AKZENT,
                                      command=self.neue_chats_dialog_oeffnen)
        self.chats_knopf.pack(side="left", padx=(0, 6))

        self.goals_knopf = ttk.Button(zentrale_leiste, text="🎯 Goals (vCAS) …", style=st.KNOPF,
                                      command=self.goals_dialog_oeffnen)
        self.goals_knopf.pack(side="left", padx=(0, 6))

        self.sync_knopf = ttk.Button(zentrale_leiste, text="🔄 Stände synchronisieren", style=st.KNOPF_AKZENT,
                                     command=self.staende_synchronisieren_klick)
        self.sync_knopf.pack(side="left", padx=(0, 6))

        self.web_knopf = ttk.Button(zentrale_leiste, text="🌐 OrbitDesk Web", style=st.KNOPF_AKZENT,
                                    command=self.web_oeffnen_klick)
        self.web_knopf.pack(side="left", padx=(0, 6))

        # Entwurfs-Steuerung sichtbar in der Leiste (Änderungen direkt übernehmbar oder zurücksetzbar)
        self.entwurf_anzahl_var = tk.StringVar(value="Keine offenen Entwürfe")
        self.entwurf_pruefen_knopf = ttk.Button(zentrale_leiste, text="Änderungen prüfen …", command=self.entwurf_pruefen)
        self.entwurf_uebernehmen_knopf = ttk.Button(zentrale_leiste, text="✓ Übernehmen …", style=st.KNOPF, command=self.entwurf_uebernehmen)
        self.entwurf_uebernehmen_knopf.pack(side="left", padx=(0, 6))
        self.entwurf_zuruecksetzen_knopf = ttk.Button(zentrale_leiste, text="↺ Zurücksetzen", style=st.KNOPF, command=self.entwurf_zuruecksetzen)
        self.entwurf_zuruecksetzen_knopf.pack(side="left", padx=(0, 6))

        # Sekundäre Werkzeuge gebündelt im Aufklappmenü (entschlackt die Grundansicht)
        self.werkzeuge_knopf = ttk.Menubutton(zentrale_leiste, text="⚙ Werkzeuge ▾", style=st.KNOPF)
        self.werkzeuge_menue = tk.Menu(self.werkzeuge_knopf, tearoff=False)
        self.werkzeuge_menue.add_command(label="📊 Quoten & Modelle …", command=self.kosten_und_limits_dialog_oeffnen)
        self.werkzeuge_menue.add_command(label="⚙ Matrix & Workflow …", command=self.matrix_konfigurieren_dialog)
        self.werkzeuge_menue.add_command(label="🌐 Hermes Status & Web", command=self.hermes_web_oeffnen)
        self.werkzeuge_menue.add_command(label="🎙 Sprach-Detaildialog", command=self.sprachmodus_dialog_oeffnen)
        self.werkzeuge_menue.add_command(label="↩ Kaskaden-Rückweg umschalten …", command=self.kaskade_rueckweg_klick)
        self.werkzeuge_menue.add_separator()
        # Orbi-Einstellungen (früher Kopfleiste: Wächter / Brain / Fokus / Sensibel) – gleiche Variablen und Handler
        self.orbi_menue = tk.Menu(self.werkzeuge_menue, tearoff=False)
        self.proaktiv_menue = tk.Menu(self.orbi_menue, tearoff=False)
        for label in _PROAKTIV_LABEL_ZU_WERT:
            self.proaktiv_menue.add_radiobutton(label=label, value=label, variable=self.proaktiv_modus_var,
                                                command=self._proaktiv_modus_gewaehlt)
        self.orbi_menue.add_cascade(label="Proaktive Hinweise", menu=self.proaktiv_menue)
        self.brain_menue = tk.Menu(self.orbi_menue, tearoff=False)
        for label in _BRAIN_LABEL_ZU_WERT:
            self.brain_menue.add_radiobutton(label=label, value=label, variable=self.brain_modus_var,
                                             command=self._brain_modus_gewaehlt)
        self.orbi_menue.add_cascade(label="Orbi-Modell", menu=self.brain_menue)
        self.stimme_menue = tk.Menu(self.orbi_menue, tearoff=False)
        for label in anzeige.STIMMEN_ANZEIGE.values():
            self.stimme_menue.add_radiobutton(label=label, value=label, variable=self.stimme_var,
                                              command=self._stimme_gewaehlt)
        self.orbi_menue.add_cascade(label="Stimme", menu=self.stimme_menue)
        self.orbi_menue.add_separator()
        self.orbi_menue.add_checkbutton(label="Master folgt Sitzung", variable=self.master_folgt_var,
                                        command=self._master_folgt_gewaehlt)
        self.orbi_menue.add_command(label="Letzten Automatikwechsel rückgängig",
                                    command=self._master_folgt_rueckgaengig)
        self.fokus_menue = tk.Menu(self.orbi_menue, tearoff=False)
        self.orbi_menue.add_cascade(label="Nur ein Thema beobachten", menu=self.fokus_menue)
        self._fokus_menue_werte: tuple[str, ...] = ()
        self._fokus_menue_aktualisieren(("(alle)",))
        self.orbi_menue.add_checkbutton(label="Sensibel-Modus (nur Hermes)", variable=self.sensibel_modus_var,
                                        command=self._sensibel_gewaehlt)
        self.werkzeuge_menue.add_cascade(label="Orbi-Einstellungen", menu=self.orbi_menue)
        self.werkzeuge_menue.add_separator()
        self.werkzeuge_menue.add_command(label="+ Thema anlegen …", command=self.thema_anlegen_dialog)
        self.werkzeuge_menue.add_command(label="🗑 Thema löschen …", command=self.thema_loeschen_dialog_oeffnen)
        self.werkzeuge_knopf.configure(menu=self.werkzeuge_menue)
        self.werkzeuge_knopf.pack(side="left", padx=(0, 6))

        # Kompatibilitäts-Referenzen (nicht gepackt; rufen dieselben Dialoge auf)
        self.kosten_limits_knopf = ttk.Button(zentrale_leiste, text="📊 Quoten & Modelle …", style=st.KNOPF,
                                              command=self.kosten_und_limits_dialog_oeffnen)
        self.kosten_knopf = self.kosten_limits_knopf
        self.limits_knopf = self.kosten_limits_knopf
        self.matrix_knopf = ttk.Button(zentrale_leiste, text="⚙ Matrix & Workflow …", style=st.KNOPF,
                                       command=self.matrix_konfigurieren_dialog)
        self.thema_loeschen_knopf = ttk.Button(zentrale_leiste, text="🗑 Thema löschen …", style=st.KNOPF,
                                               command=self.thema_loeschen_dialog_oeffnen)
        self.hermes_web_knopf = ttk.Button(zentrale_leiste, text="🌐 Hermes Status & Web", style=st.KNOPF,
                                           command=self.hermes_web_oeffnen)
        self.sprach_knopf = ttk.Button(zentrale_leiste, text="🎙 Sprach-Detaildialog", style=st.KNOPF,
                                       command=self.sprachmodus_dialog_oeffnen)
        self.thema_anlegen_knopf = ttk.Button(zentrale_leiste, text="+ Thema anlegen …", command=self.thema_anlegen_dialog)

        themen.rowconfigure(3, weight=1)
        self.themen_tabelle = ThemenTabelle(themen, aendern=self._themenwert_aendern,
                                           uebergabe_anfordern=self.uebergabe_dialog_oeffnen,
                                           goal_oeffnen=self.goals_dialog_oeffnen,
                                           entwurf_speichern=self.entwurf_uebernehmen,
                                           workflow_oeffnen=self.github_workflow_oeffnen)
        self.themen_tabelle.grid(row=3, column=0, sticky="nsew")

        # Reiter 2: GitHub & Worktrees (eingebettetes WorkflowPanel, lädt asynchron erst beim ersten Öffnen)
        from .github_workflow_fenster import WorkflowPanel
        self.github_tab = ttk.Frame(self.haupt_reiter, style=st.KARTE)
        self.github_tab.rowconfigure(0, weight=1)
        self.github_tab.columnconfigure(0, weight=1)
        self.github_panel = WorkflowPanel(
            self.github_tab, themen_laden=self._workflow_themen, starten=False,
        )
        self.github_panel.grid(row=0, column=0, sticky="nsew")
        self.haupt_reiter.add(self.github_tab, text="GitHub & Worktrees")

        # Reiter 3: Decision Deck („Entscheidungen (N)“, M3c)
        from .entscheidungs_deck import EntscheidungsDeckPanel
        self.entscheidungen_tab = ttk.Frame(self.haupt_reiter, style=st.KARTE)
        self.entscheidungen_tab.rowconfigure(0, weight=1)
        self.entscheidungen_tab.columnconfigure(0, weight=1)
        self.entscheidungen_panel = EntscheidungsDeckPanel(
            self.entscheidungen_tab,
            on_anzahl_geaendert=self._entscheidungen_reiter_aktualisieren,
            on_status=self._status,
        )
        self.entscheidungen_panel.grid(row=0, column=0, sticky="nsew")
        self.haupt_reiter.add(
            self.entscheidungen_tab,
            text=f"Entscheidungen ({self.entscheidungen_panel.anzahl_offen()})",
        )
        self.haupt_reiter.bind("<<NotebookTabChanged>>", self._haupt_reiter_gewechselt)
        self.root.bind("<Key>", self._entscheidungen_taste, add="+")
        unten_pane = ttk.Frame(wurzel)
        unten_pane.columnconfigure(0, weight=1)
        unten_pane.rowconfigure(1, weight=1)

        # 4. Knöpfe
        knoepfe = ttk.Frame(unten_pane)
        knoepfe.grid(row=0, column=0, sticky="ew", pady=(4, 6))
        self.kontingent_knopf = ttk.Button(knoepfe, text="Alle nach Kontingent", style=st.KNOPF_AKZENT,
                                           command=lambda: self.alle_klick("kontingent"))
        self.zurueck_knopf = ttk.Button(knoepfe, text="Alle wie vorher", style=st.KNOPF,
                                        command=lambda: self.alle_klick("zurueck"))
        self.uebergabe_knopf = ttk.Button(knoepfe, text="Übergabe starten …", style=st.KNOPF, command=self.uebergabe_klick)
        for knopf in (self.kontingent_knopf, self.zurueck_knopf, self.uebergabe_knopf):
            knopf.pack(side="left", padx=(0, 8))
        self.sperre_var = tk.StringVar()
        ttk.Label(knoepfe, textvariable=self.sperre_var, style=st.LABEL_FEHLER).pack(side="left", padx=8)

        # 5. Bericht
        bericht = self._karte(unten_pane, "Bericht der letzten Sammelaktion")
        bericht.grid(row=1, column=0, sticky="nsew", pady=(0, 4))
        bericht.rowconfigure(1, weight=1)
        self.bericht_feld = tk.Text(bericht, height=4, wrap="word", state="disabled", **feld)
        self.bericht_feld.grid(row=1, column=0, sticky="nsew")

        # 6. Wartet worauf + Sitzungen
        unten = self._karte(unten_pane, "Wartet worauf · Sitzungen")
        unten.grid(row=2, column=0, sticky="nsew", pady=(4, 0))
        unten.rowconfigure(1, weight=1)
        self.unten_liste = tk.Listbox(unten, height=4, activestyle="none", selectbackground=st.FLAECHE2,
                                      selectforeground=st.TEXT, **feld)
        self.unten_liste.grid(row=1, column=0, sticky="nsew")

        # Fuß
        self.status_var, self.hinweis_var = tk.StringVar(), tk.StringVar()
        ttk.Label(wurzel, textvariable=self.status_var, wraplength=1180, justify="left", style=st.LABEL).grid(
            row=7, column=0, sticky="ew", padx=rand + 2, pady=(4, 0))
        ttk.Label(wurzel, textvariable=self.hinweis_var, wraplength=1180, justify="left",
                  style=st.LABEL_GEDAEMPFT).grid(row=8, column=0, sticky="ew", padx=rand + 2, pady=(0, rand))
        self._knoepfe_aktualisieren()

    def _haupt_reiter_gewechselt(self, _event=None) -> None:
        """Lädt den eingebetteten GitHub-Reiter beim ersten Öffnen asynchron (nie synchron im Tk-Thread)."""
        try:
            aktuell = self.haupt_reiter.select()
        except tk.TclError:
            return
        if aktuell == str(self.github_tab):
            self.github_panel.bei_erstem_oeffnen_laden()
        elif aktuell == str(self.entscheidungen_tab):
            self.entscheidungen_panel.aktualisieren()

    def _entscheidungen_reiter_aktualisieren(self, anzahl: int) -> None:
        """Aktualisiert den Live-Zähler im Reiter-Titel `Entscheidungen (N)`."""
        try:
            self.haupt_reiter.tab(self.entscheidungen_tab, text=f"Entscheidungen ({anzahl})")
        except tk.TclError:
            pass

    def _entscheidungen_taste(self, event) -> None:
        """Leitet Tastenkürzel J/N/A/S nur dann ans Decision Deck weiter, wenn der Reiter aktiv und kein Eingabefeld fokussiert ist."""
        try:
            if self.haupt_reiter.select() != str(self.entscheidungen_tab):
                return
            fokus = self.root.focus_get()
            if fokus is not None and fokus.winfo_class() in ("Entry", "TEntry", "Text", "TCombobox", "Combobox"):
                return
        except tk.TclError:
            return
        taste = getattr(event, "keysym", "") or getattr(event, "char", "")
        if len(taste) == 1 and taste.lower() in ("j", "n", "a", "s"):
            self.entscheidungen_panel.tastenkuerzel_verarbeiten(taste)

    def github_workflow_oeffnen(self) -> None:
        from .github_workflow_fenster import WorkflowFenster

        ansicht = getattr(self, "_github_workflow", None)
        if ansicht is not None and ansicht.fenster.winfo_exists():
            ansicht.fenster.deiconify()
            ansicht.fenster.lift()
            return
        self._github_workflow = WorkflowFenster(self.root, themen_laden=self._workflow_themen)
        fenster = self._github_workflow.fenster
        self._github_workflow_offen = True

        def geschlossen(event) -> None:
            if event.widget is fenster:
                self._github_workflow_offen = False

        fenster.bind("<Destroy>", geschlossen, add="+")

    def _workflow_themen(self) -> tuple[str, ...]:
        return tuple(t.thema for t in self._snap.themen) if self._snap else ()

    # --- Hintergrund-Lesen -------------------------------------------------------------

    def laden_anstossen(self) -> None:
        """Eine Aufnahme im Hintergrund-Thread starten; läuft schon eine, passiert nichts."""
        if self._laedt:
            return
        self._laedt = True
        github_faellig = (not self._github_workflow_offen
                          and time.monotonic() >= self._github_naechste_abfrage)

        def lauf() -> None:
            try:
                snap = self._laden()
            except Exception as fehler:  # noqa: BLE001 - das Fenster darf nie wegen eines Lesefehlers enden
                snap = um.leer(f"Aktualisierung fehlgeschlagen ({type(fehler).__name__})")
            from . import github_workflow

            self._queue.put(("snap", snap))
            try:
                issue_bezuege = github_workflow.issue_zuordnungen_lesen()
            except (OSError, ValueError, github_workflow.QuelleFehler):
                issue_bezuege = {}
            self._queue.put(("issue-bezuege", issue_bezuege))
            if github_faellig and snap.repo is not None and issue_bezuege:
                try:
                    github_workflow.aufnahme(snap.repo)
                    self._queue.put(("issue-bezuege", github_workflow.issue_zuordnungen_lesen()))
                except (OSError, ValueError, github_workflow.QuelleFehler):
                    pass

        if github_faellig:
            self._github_naechste_abfrage = time.monotonic() + 120
        threading.Thread(target=lauf, daemon=True).start()

    def frische_messung_anstossen(self) -> None:
        """Alle Quoten im Hintergrund frisch messen (Gemini, Claude, Codex) und danach die Anzeige erneuern."""
        from . import claude_messen, codex_messen, signale

        def lauf() -> None:
            for messen in (signale.gemini_messen, claude_messen.messen, codex_messen.messen):
                try:
                    messen()
                except Exception:  # noqa: BLE001 - eine fehlgeschlagene Messung darf die Anzeige nicht verhindern
                    continue
            self.laden_anstossen()

        threading.Thread(target=lauf, daemon=True).start()

    def frisch_aktualisieren(self) -> None:
        """Eine frische Quotenmessung und die nächste Statusabfrage anstoßen."""
        self._github_naechste_abfrage = 0.0
        self.frische_messung_anstossen()
        self.laden_anstossen()

    def _takt(self) -> None:
        self.laden_anstossen()
        self._proaktiv_anstossen()
        self.root.after(self._takt_ms, self._takt)

    def _proaktiv_modus_gewaehlt(self) -> None:
        wert = _PROAKTIV_LABEL_ZU_WERT.get(self.proaktiv_modus_var.get(), anzeige.STANDARD_PROAKTIV_MODUS)
        try:
            anzeige.proaktiv_modus_setzen(wert)
            self._status(f"Proaktiver Wächter auf „{self.proaktiv_modus_var.get()}“ gesetzt.")
        except Exception as fehler:  # noqa: BLE001
            self._status(f"Proaktiv-Modus nicht gespeichert ({type(fehler).__name__})", fehler=True)

    def _brain_modus_gewaehlt(self) -> None:
        wert = _BRAIN_LABEL_ZU_WERT.get(self.brain_modus_var.get(), anzeige.STANDARD_BRAIN_MODUS)
        try:
            anzeige.brain_modus_setzen(wert)
            self._status(f"Orbi Brain auf „{self.brain_modus_var.get()}“ gesetzt.")
        except Exception as fehler:  # noqa: BLE001
            self._status(f"Brain-Modus nicht gespeichert ({type(fehler).__name__})", fehler=True)

    def _stimme_gewaehlt(self) -> None:
        label = self.stimme_var.get()
        wert = next((w for w, l in anzeige.STIMMEN_ANZEIGE.items() if l == label), anzeige.STANDARD_STIMME)
        try:
            anzeige.stimme_setzen(wert)
            self._status(f"Orbi-Stimme auf „{label}“ gesetzt.")
        except Exception as fehler:  # noqa: BLE001
            self._status(f"Stimme nicht gespeichert ({type(fehler).__name__})", fehler=True)

    def _master_folgt_gewaehlt(self) -> None:
        aktiv = bool(self.master_folgt_var.get())
        try:
            anzeige.master_folgt_setzen(aktiv)
            self._status("Master folgt Sitzung " + ("an." if aktiv else "aus."))
        except Exception as fehler:  # noqa: BLE001
            self._status(f"Einstellung nicht gespeichert ({type(fehler).__name__})", fehler=True)

    def _master_folgt_rueckgaengig(self) -> None:
        try:
            ergebnis = master_folgt.rueckgaengig()
        except Exception as fehler:  # noqa: BLE001
            ergebnis = f"nicht möglich ({type(fehler).__name__})"
        ok = ergebnis == "ok"
        self._status("Automatikwechsel zurückgesetzt." if ok else f"Automatikwechsel: {ergebnis}", fehler=not ok)

    def _sensibel_gewaehlt(self) -> None:
        aktiv = bool(self.sensibel_modus_var.get())
        try:
            anzeige.sensibel_modus_setzen(aktiv)
            self._status("Sensibel-Schutz aktiv (nur Hermes Zero-Retention)." if aktiv else "Sensibel-Schutz deaktiviert.")
        except Exception as fehler:  # noqa: BLE001
            self._status(f"Sensibel-Schutz nicht gespeichert ({type(fehler).__name__})", fehler=True)

    def _aktuelles_fokus_thema(self, *, fuer_audio: bool = False) -> str | None:
        roh = self.fokus_thema_var.get() if hasattr(self, "fokus_thema_var") else ""
        wert = roh.strip() if isinstance(roh, str) else ""
        if not wert or wert == "(alle)":
            return "(alle)" if fuer_audio else None
        return wert

    def _fokus_menue_aktualisieren(self, werte: tuple[str, ...]) -> None:
        """Themenliste im Menü „Nur ein Thema beobachten“ neu aufbauen (nur bei geänderter Liste)."""
        if tuple(werte) == self._fokus_menue_werte:
            return
        self._fokus_menue_werte = tuple(werte)
        self.fokus_menue.delete(0, "end")
        for wert in werte:
            self.fokus_menue.add_radiobutton(label=wert, value=wert, variable=self.fokus_thema_var,
                                             command=self._fokus_gewaehlt)

    def _fokus_gewaehlt(self) -> None:
        fokus = self._aktuelles_fokus_thema()
        audio_fokus = self._aktuelles_fokus_thema(fuer_audio=True)
        session = getattr(self, "_live_session", None)
        if session is not None and hasattr(session, "setze_fokus_thema"):
            session.setze_fokus_thema(audio_fokus)
        if fokus:
            self._status(f"Orbi Fokus-Thema auf „{fokus}“ gesetzt.")
        else:
            self._status("Orbi Fokus-Thema auf „(alle)“ zurückgesetzt.")

    def _proaktiv_anstossen(self) -> None:
        if self._proaktiv_laedt:
            return
        try:
            modus = anzeige.proaktiv_modus_lesen()
        except Exception:
            modus = anzeige.STANDARD_PROAKTIV_MODUS
        if modus == "stumm":
            return
        self._proaktiv_laedt = True

        def lauf() -> None:
            from . import orbi_trace
            ereignisse = []
            try:
                ereignisse = self._proaktiv_waechter.pruefen()
                for ev in ereignisse:
                    orbi_trace.schreiben(
                        quelle="proaktiv",
                        brain_provider="local",
                        brain_modell="proaktiv_waechter",
                        erkanntes_werkzeug="proaktiv_meldung",
                        ergebnis="sensibel_status" if ev.sensibel else ("rueckfrage" if ev.hat_rueckfrage else "bereit"),
                        zeichen_ausgabe=len(ev.meldung),
                    )
            except Exception:  # noqa: BLE001
                ereignisse = []
            self._queue.put(("proaktiv", (modus, ereignisse)))

        threading.Thread(target=lauf, daemon=True).start()

    def _abfragen(self) -> None:
        """Im Tk-Thread: Ergebnisse der Hintergrund-Threads übernehmen."""
        try:
            while True:
                art, inhalt = self._queue.get_nowait()
                if art == "snap":
                    self._laedt = False
                    self.snapshot_anwenden(inhalt)
                elif art == "issue-bezuege":
                    self.themen_tabelle.issue_zuordnungen_anwenden(inhalt)
                elif art == "proaktiv":
                    self._proaktiv_laedt = False
                    modus, ereignisse = inhalt
                    if ereignisse:
                        letztes = ereignisse[-1]
                        self.proaktiv_banner_var.set(f"🔵 {letztes.meldung[:90]}")
                        if modus in ("banner", "voice"):
                            self._status(f"🔵 {letztes.meldung}")
                        from . import sprach_agent
                        if proaktiv_waechter.soll_sprechen(
                            modus,
                            mikro_aktiv=bool(self.anruf_aktiv_var.get()),
                            spricht_gerade=sprach_agent.klaus_engine.ist_am_sprechen(),
                        ):
                            meldung = " ".join(ev.meldung for ev in ereignisse)
                            threading.Thread(
                                target=lambda txt=meldung: sprach_agent.klaus_engine.sprechen(txt, async_play=False),
                                daemon=True,
                            ).start()
                else:
                    self._beschaeftigt = False
                    self._status(inhalt.text, fehler=not inhalt.ok)
                    if inhalt.bericht:
                        self._bericht_setzen(inhalt.bericht)
                    self._knoepfe_aktualisieren()
                    self.laden_anstossen()
        except queue.Empty:
            pass
        except Exception as fehler:  # noqa: BLE001 - UI-Schleife darf durch Einzelfehler nie absterben
            self._status(f"Anzeige-Aktualisierung fehlgeschlagen ({type(fehler).__name__})", fehler=True)
        finally:
            self.root.after(ABFRAGE_MS, self._abfragen)

    # --- Anzeige -----------------------------------------------------------------------------

    def _status(self, text: str, *, fehler: bool = False) -> None:
        self.status_var.set(("Fehler: " if fehler else "") + text)

    def _stil_fuer(self, farbe: str) -> str:
        """Ein ttk-Stil je Balkenfarbe (nur nach Bedarf angelegt): schmal, flach, ohne 3D-Rand."""
        name = self._stile.get(farbe)
        if name is None:
            name = st.balken_stil(self._stil, farbe)
            self._stile[farbe] = name
        return name

    @staticmethod
    def _balken_zeile_sichtbar(
        zeilen_eintrag: tuple[str, ttk.Label, ttk.Progressbar, ttk.Label, ttk.Label, int, int],
        sichtbar: bool,
    ) -> None:
        """Blendet eine Kontingent-Balkenzeile sauber aus (`.grid_remove()`) oder mit festen Grid-Optionen ein."""
        _fenster, name, balken, text_label, reset_label, zeile, pady_oben = zeilen_eintrag
        if sichtbar:
            name.grid(row=zeile, column=0, sticky="w", pady=(pady_oben, 0))
            balken.grid(row=zeile, column=1, sticky="ew", padx=8, pady=(pady_oben, 0))
            text_label.grid(row=zeile, column=2, sticky="w", pady=(pady_oben, 0))
            reset_label.grid(row=zeile + 1, column=1, columnspan=2, sticky="w", padx=8)
        else:
            name.grid_remove()
            balken.grid_remove()
            text_label.grid_remove()
            reset_label.grid_remove()

    @staticmethod
    def _balken_fuer(abo: um.Abo | None, abo_index: int, k: int):
        """Balken der k-ten Kartenzeile: nach (Mess-)Fenstername, sonst nach Position."""
        if abo is None:
            return None
        zeilen = ABOS_DEF[abo_index][2] if abo_index < len(ABOS_DEF) else ()
        if k < len(zeilen):
            messname = _FENSTER_MESSNAME.get(zeilen[k], zeilen[k])
            for b in abo.balken:
                if b.fenster == messname:
                    return b
            if abo.name == "Gemini":
                return None
        return abo.balken[k] if k < len(abo.balken) else None

    def snapshot_anwenden(self, snap: um.Uebersicht) -> None:
        self._snap = snap
        self.zeit_var.set(snap.zeit)
        lage_kurz, _, grund = snap.lage_text.partition(" – ")
        self.lage_var.set(lage_kurz)
        self.lage_grund_var.set(grund)
        self.lage_pille.configure(style=st.PILLE if snap.lage else st.PILLE_UNBEKANNT)
        if snap.kaskade_rueckweg is None:
            self.rueckweg_var.set("Rückweg: unbekannt")
            self.rueckweg_pille.configure(style=st.PILLE_UNBEKANNT)
        elif snap.kaskade_rueckweg:
            self.rueckweg_var.set("Rückweg: an")
            self.rueckweg_pille.configure(style=st.PILLE)
        else:
            self.rueckweg_var.set("Rückweg: aus")
            self.rueckweg_pille.configure(style=st.PILLE_UNBEKANNT)
        if snap.automatik is None:
            self.automatik_var.set("Automatik: unbekannt")
        else:
            self.automatik_var.set(f"Automatik: {'an' if snap.automatik else 'aus'}")
        for index, (info, fehler) in enumerate(self._abo_info):
            abo = snap.abos[index] if index < len(snap.abos) else None
            if abo is None:
                # Lesen gescheitert: alte Werte nicht stehen lassen, sondern ausdrücklich „unbekannt“ zeigen
                info.set("")
                fehler.set("keine aktuellen Messdaten (Aktualisierung fehlgeschlagen)")
            else:
                info_text = abo.gemessen
                if abo.name == "Gemini" and abo.gemessen and "Gemini Woche:" not in info_text:
                    # Kartenkopf direkt aus dem aufgelösten Wochen-Balken (Messdaten: „Argon Woche“) ableiten
                    # (nie Rohdatei-Widerspruch bei 429-Probe, R127).
                    argon_balken = next((b for b in abo.balken if b.fenster == "Argon Woche"), None)
                    if argon_balken is None or not argon_balken.bekannt:
                        info_text = f"{abo.gemessen} · Gemini Woche: unbekannt"
                    elif argon_balken.text.startswith("neu"):
                        info_text = f"{abo.gemessen} · Gemini Woche: neu, nicht gemessen"
                    elif argon_balken.prozent >= 100:
                        info_text = f"{abo.gemessen} · Gemini Woche: Limit (100 %)"
                    else:
                        info_text = f"{abo.gemessen} · Gemini Woche: OK"
                    # Rücksetzzeit der Gemini-Woche gehört oben rechts in die Karte (Sebastians Wunsch).
                    if argon_balken is not None and argon_balken.reset:
                        info_text += f" · {argon_balken.reset}"
                info.set(info_text)
                fehler.set("\n".join(um.abo_meldungen(abo)))
            abo_balken_liste = self._abo_balken[index] if index < len(self._abo_balken) else []
            abo_zeilen_liste = self._abo_balken_zeilen[index] if index < len(self._abo_balken_zeilen) else []
            for k, (_, leiste, text, reset) in enumerate(abo_balken_liste):
                balken = self._balken_fuer(abo, index, k)
                if balken is None:
                    leiste.configure(value=0, style=self._stil_fuer(um.GRAU))
                    text.set("unbekannt")
                    reset.set("")
                else:
                    leiste.configure(value=balken.prozent, style=self._stil_fuer(balken.farbe))
                    text.set(balken.text)
                    reset.set(balken.reset)
                if k < len(abo_zeilen_liste):
                    zeilen_eintrag = abo_zeilen_liste[k]
                    if zeilen_eintrag[0] in _OPTIONALE_WOCHEN_FENSTER:
                        self._balken_zeile_sichtbar(zeilen_eintrag, bool(balken is not None and balken.bekannt))
        try:
            from . import limit_waechter
            nxt = limit_waechter.naechster_limit_reset()
            if nxt and nxt[2] is not None:
                min_left = max(1, int(nxt[2] // 60))
                self.limit_timer_var.set(f"⏳ {nxt[0]}: Reset in {min_left}m")
            else:
                wt = limit_waechter.wartende_tasks_lesen()
                cnt = sum(1 for t in wt if t.get("status") == "wartet")
                if cnt > 0:
                    self.limit_timer_var.set(f"⏳ {cnt} Task{'s' if cnt > 1 else ''} pausiert")
                else:
                    self.limit_timer_var.set("")
        except Exception:
            pass
        self._entwuerfe.aktualisieren(snap)
        self.themen_tabelle.aktualisieren(snap, entwuerfe=self._entwuerfe, beschaeftigt=self._beschaeftigt)
        self._aktions_streifen_aktualisieren(snap)
        if hasattr(self, "entscheidungen_panel"):
            self.entscheidungen_panel.aktualisieren()
        if hasattr(self, "fokus_menue"):
            werte = ("(alle)", *(z.thema for z in snap.themen))
            self._fokus_menue_aktualisieren(werte)
            if self.fokus_thema_var.get() not in werte:
                self.fokus_thema_var.set("(alle)")
        zeilen = list(snap.wartet) or [kurz.WARTET]
        zeilen += list(snap.sitzungen) or ["Sitzungen: keine gemeldet"]
        if self._staende.get("unten") != zeilen:
            self._staende["unten"] = zeilen
            self.unten_liste.delete(0, "end")
            for z in zeilen:
                self.unten_liste.insert("end", z)
        self.sperre_var.set(snap.schreib_hinweis)
        self.hinweis_var.set(" · ".join(snap.hinweise))
        self._entwurf_anzahl_aktualisieren()
        self._knoepfe_aktualisieren()

    def _aktions_streifen_aktualisieren(self, snap: um.Uebersicht) -> None:
        """Zeigt den „Jetzt zu tun“-Streifen nur bei Handlungsbedarf an (Datenschutz strikt aggregiert)."""
        eintraege = um.jetzt_zu_tun_eintraege(snap)
        if eintraege == self._aktions_streifen_stand:
            return
        self._aktions_streifen_stand = eintraege
        for kind in self.aktions_streifen.winfo_children():
            kind.destroy()
        if not eintraege:
            self.aktions_streifen.grid_remove()
            return
        ttk.Label(self.aktions_streifen, text="Jetzt zu tun:", style=st.KARTE_TITEL).pack(side="left", padx=(0, 8))
        for art, text, thema in eintraege:
            if thema is not None:
                ttk.Button(
                    self.aktions_streifen,
                    text=text,
                    style=st.KNOPF_KLEIN,
                    command=lambda t=thema: self.thema_anspringen(t),
                ).pack(side="left", padx=(0, 6))
            elif art == "neue_chats":
                ttk.Button(
                    self.aktions_streifen,
                    text=text,
                    style=st.KNOPF_KLEIN,
                    command=self.neue_chats_dialog_oeffnen,
                ).pack(side="left", padx=(0, 6))
            elif art == "datenschutz":
                ttk.Label(self.aktions_streifen, text=text, style=st.KARTE_FEHLER).pack(side="left", padx=(0, 8))
            else:
                ttk.Label(self.aktions_streifen, text=text, style=st.KARTE_LABEL).pack(side="left", padx=(0, 8))
        self.aktions_streifen.grid(row=2, column=0, sticky="ew", padx=st.ABSTAND_GROSS, pady=(0, 4))

    def thema_anspringen(self, thema: str) -> bool:
        """Wählt ein Thema sicher in der Tabelle aus; fehlendes Thema meldet einen ruhigen Hinweis statt Fehler."""
        if thema not in self.themen_tabelle.zeilen or not self.themen_tabelle.uebersicht.exists(thema):
            self._status(f"Thema „{thema}“ ist aktuell nicht mehr in der Liste.")
            return False
        try:
            self.haupt_reiter.select(self.themen_tab)
            self.themen_tabelle.uebersicht.selection_set(thema)
            self.themen_tabelle.uebersicht.focus(thema)
            self.themen_tabelle.uebersicht.see(thema)
            self.themen_tabelle._thema_gewaehlt()
        except tk.TclError:
            self._status(f"Thema „{thema}“ konnte aktuell nicht ausgewählt werden.")
            return False
        return True

    def _bericht_setzen(self, text: str) -> None:
        self.bericht_feld.configure(state="normal")
        self.bericht_feld.delete("1.0", "end")
        self.bericht_feld.insert("1.0", text)
        self.bericht_feld.configure(state="disabled")

    # --- Themenauswahl und Auswahllisten ------------------------------------------------------------

    def _themenwert_aendern(self, thema: str, feld: str, wert: str | bool | None) -> None:
        if self._snap is None or self._beschaeftigt:
            return
        try:
            self._entwuerfe.waehlen(thema, feld, wert)
        except EntwurfFehler as fehler:
            self._status(str(fehler), fehler=True)
            erfolgreich = False
        else:
            erfolgreich = True
        self.themen_tabelle.aktualisieren(self._snap, entwuerfe=self._entwuerfe,
                                          beschaeftigt=self._beschaeftigt)
        self._entwurf_anzahl_aktualisieren()
        if erfolgreich:
            self._status(f"Entwurf für {thema} ({feld}) vorgemerkt – noch nicht übernommen.")

    def _entwurf_anzahl_aktualisieren(self) -> None:
        aenderungen = self._entwuerfe.aenderungen()
        anzahl = len(aenderungen)
        self.entwurf_anzahl_var.set("Keine offenen Entwürfe" if anzahl == 0
                                    else f"{anzahl} offene Änderung{'en' if anzahl != 1 else ''}")
        zustand = "normal" if anzahl and not self._beschaeftigt else "disabled"
        self.entwurf_pruefen_knopf.configure(state=zustand)
        self.entwurf_zuruecksetzen_knopf.configure(state=zustand)
        uebernehmbar = (
            anzahl > 0
            and not self._beschaeftigt
            and self._snap is not None
            and self._snap.schreiben
            and self._snap.repo is not None
            and getattr(self._snap, "wechsel_pruefbar", False)
            and not any(a.konflikt or a.hinweis or a.thema in getattr(self._snap, "wechsel_themen", ())
                        for a in aenderungen)
        )
        self.entwurf_uebernehmen_knopf.configure(
            state="normal" if uebernehmbar else "disabled",
            style=st.KNOPF_AKZENT if uebernehmbar else st.KNOPF,
        )

    def entwurf_uebernehmen(self) -> None:
        if self._snap is None:
            return
        try:
            aktion = um.entwurf_uebernehmen_aktion(
                self._snap, self._entwuerfe.aenderungen(),
                nach_thema=self._entwuerfe.zuruecksetzen,
            )
        except um.AktionAbgelehnt as fehler:
            self._status(str(fehler), fehler=True)
            return
        self._ausfuehren(aktion)

    def entwurf_zuruecksetzen(self) -> None:
        self._entwuerfe.zuruecksetzen()
        if self._snap is not None:
            self.themen_tabelle.aktualisieren(self._snap, entwuerfe=self._entwuerfe,
                                              beschaeftigt=self._beschaeftigt)
        self._entwurf_anzahl_aktualisieren()
        self._status("Lokale Entwürfe zurückgesetzt – gespeicherte Einstellungen unverändert.")

    def entwurf_pruefen(self) -> None:
        """Änderungen zeigen. Es gibt absichtlich noch keinen produktiven Übernahmeweg."""
        aenderungen = self._entwuerfe.aenderungen()
        if not aenderungen:
            self._status("Keine offenen Entwürfe.")
            return
        fenster = tk.Toplevel(self.root)
        fenster.title("Änderungen prüfen")
        fenster.transient(self.root)
        fenster.minsize(600, 360)
        rahmen = ttk.Frame(fenster, padding=12)
        rahmen.pack(fill="both", expand=True)
        ttk.Label(rahmen, text="Vorgemerkte Änderungen – noch nichts gespeichert",
                  style=st.KARTE_TITEL).pack(anchor="w", pady=(0, 8))
        textfeld = tk.Text(rahmen, wrap="word", state="normal", height=14)
        textfeld.pack(fill="both", expand=True)
        for a in aenderungen:
            zeile = f"{a.thema} · {a.feld}: {a.alt!r} → {a.neu!r}"
            if a.konflikt:
                zeile += "\n  Konflikt: " + (a.hinweis or "Thema geändert oder entfernt")
            elif a.hinweis:
                zeile += "\n  Hinweis: " + a.hinweis
            textfeld.insert("end", zeile + "\n\n")
        textfeld.configure(state="disabled")
        unten = ttk.Frame(rahmen)
        unten.pack(fill="x", pady=(8, 0))
        ttk.Button(unten, text="Schließen", style=st.KNOPF, command=fenster.destroy).pack(side="right")
        ttk.Label(unten, text="Sichere Übernahme noch nicht angebunden", style=st.KARTE_GEDAEMPFT).pack(side="left")
        self.root.wait_window(fenster)

    # --- Aktionen -----------------------------------------------------------------------------------

    def _im_hintergrund(self, funktion: Callable[[], um.Ergebnis]) -> None:
        self._beschaeftigt = True
        self._knoepfe_aktualisieren()

        def lauf() -> None:
            try:
                ergebnis = funktion()
            except Exception as fehler:  # noqa: BLE001
                ergebnis = um.Ergebnis(False, f"Aktion fehlgeschlagen ({type(fehler).__name__})")
            self._queue.put(("ergebnis", ergebnis))

        threading.Thread(target=lauf, daemon=True).start()

    def _ausfuehren(self, aktion: um.Aktion) -> None:
        """Rückfrage im Tk-Thread; nur bei „Ja“ läuft die Aktion im Hintergrund."""
        if self._beschaeftigt:
            self._status("Bitte kurz warten – eine Aktion läuft noch.")
            return
        if not self._frage("OrbitDesk", aktion.frage):
            self._status("Nicht geändert – nichts verändert.")
            return
        self._status(f"{aktion.titel} läuft …")
        self._im_hintergrund(aktion.ausfuehren)

    def alle_klick(self, richtung: str) -> None:
        if self._snap is None:
            return
        try:
            aktion = um.alle_aktion(self._snap, richtung)
        except um.AktionAbgelehnt as fehler:
            self._status(str(fehler), fehler=True)
            return
        self._ausfuehren(aktion)

    def automatik_klick(self) -> None:
        if self._snap is None:
            return
        try:
            aktion = um.automatik_aktion(self._snap)
        except um.AktionAbgelehnt as fehler:
            self._status(str(fehler), fehler=True)
            return
        self._ausfuehren(aktion)

    def kaskade_rueckweg_klick(self) -> None:
        if self._snap is None:
            return
        try:
            aktion = um.kaskade_rueckweg_aktion(self._snap)
        except um.AktionAbgelehnt as fehler:
            self._status(str(fehler), fehler=True)
            return
        self._ausfuehren(aktion)

    def uebergabe_klick(self) -> None:
        if self._beschaeftigt:
            self._status("Bitte kurz warten – eine Aktion läuft noch.")
            return
        self._status("Wechselfenster wird geöffnet …")
        self._im_hintergrund(self._uebergabe)



    def thema_anlegen_dialog(self) -> None:
        """Dialog zum Anlegen eines neuen Themas mit automatischen Workflow-Vorgaben und Master-Rotation."""
        top = tk.Toplevel(self.root)
        top.title("Neues Thema anlegen")
        top.configure(background=st.GRUND)
        top.transient(self.root)
        top.resizable(False, False)
        top.grab_set()

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Neues Thema anlegen", style=st.TITEL).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))

        # Automatische Chat-Erkennung (Antigravity, Codex etc.)
        try:
            from . import chat_discovery
            bestehend = {t.thema for t in getattr(self._snap, "themen", ())} if hasattr(self, "_snap") and self._snap else set()
            vorschlaege = chat_discovery.neue_themen_vorschlaege(bestehend)
        except Exception:
            vorschlaege = []

        zeile_nr = 1
        name_var = tk.StringVar(value="")
        master_var = tk.StringVar(value="Antigravity")

        if vorschlaege:
            ttk.Label(frame, text="Erkannte neue Chats:", style=st.KARTE_TITEL).grid(row=zeile_nr, column=0, sticky="w", pady=4)
            chat_labels = [f"[{v.quelle}] {v.titel}" for v in vorschlaege]
            chat_var = tk.StringVar(value=chat_labels[0])
            chat_box = ttk.Combobox(frame, textvariable=chat_var, style=st.KOMBI, state="readonly", values=chat_labels, width=32)
            chat_box.grid(row=zeile_nr, column=1, sticky="ew", pady=4, padx=(8, 0))

            def _chat_auswaehlen(event=None):
                idx = chat_box.current()
                if 0 <= idx < len(vorschlaege):
                    v = vorschlaege[idx]
                    name_var.set(v.thema)
                    master_var.set(v.quelle)

            chat_box.bind("<<ComboboxSelected>>", _chat_auswaehlen)
            _chat_auswaehlen()
            zeile_nr += 1

        ttk.Label(frame, text="Themaname:", style=st.KARTE_TITEL).grid(row=zeile_nr, column=0, sticky="w", pady=4)
        name_entry = ttk.Entry(frame, textvariable=name_var, width=30)
        name_entry.grid(row=zeile_nr, column=1, sticky="ew", pady=4, padx=(8, 0))
        name_entry.focus()
        zeile_nr += 1

        # Erst-Master (Standard dort wo das Thema entsteht: Antigravity)
        ttk.Label(frame, text="Erst-Master:", style=st.KARTE_TITEL).grid(row=zeile_nr, column=0, sticky="w", pady=4)
        master_box = ttk.Combobox(frame, textvariable=master_var, style=st.KOMBI, state="readonly",
                                  values=("Antigravity", "Codex", "Hermes", "Claude Code", "Nach Kontingent"))
        master_box.grid(row=zeile_nr, column=1, sticky="ew", pady=4, padx=(8, 0))
        zeile_nr += 1

        # Master-Rotation
        from . import matrix_konfiguration as mk
        ttk.Label(frame, text="Master-Rotation:", style=st.KARTE_TITEL).grid(row=zeile_nr, column=0, sticky="w", pady=4)
        rotation_var = tk.StringVar(value="Antigravity ➔ Hermes ➔ Codex")
        rot_box = ttk.Combobox(frame, textvariable=rotation_var, style=st.KOMBI, state="readonly",
                               values=mk.VERFUEGBARE_ROTATIONEN)
        rot_box.grid(row=zeile_nr, column=1, sticky="ew", pady=4, padx=(8, 0))
        zeile_nr += 1

        # Prüfer
        ttk.Label(frame, text="Prüfer:", style=st.KARTE_TITEL).grid(row=zeile_nr, column=0, sticky="w", pady=4)
        pruefer_var = tk.StringVar(value="Automatisch")
        pruefer_box = ttk.Combobox(frame, textvariable=pruefer_var, style=st.KOMBI, state="readonly",
                                   values=("Automatisch", "Codex", "Hermes"))
        pruefer_box.grid(row=zeile_nr, column=1, sticky="ew", pady=4, padx=(8, 0))
        zeile_nr += 1

        # Ausführer
        ttk.Label(frame, text="Ausführer:", style=st.KARTE_TITEL).grid(row=zeile_nr, column=0, sticky="w", pady=4)
        ausf_var = tk.StringVar(value="Workflow")
        ausf_box = ttk.Combobox(frame, textvariable=ausf_var, style=st.KOMBI, state="readonly",
                                values=("Workflow", "Antigravity", "Codex", "Hermes", "Claude Code"))
        ausf_box.grid(row=zeile_nr, column=1, sticky="ew", pady=4, padx=(8, 0))
        zeile_nr += 1

        def _master_angepasst(event=None):
            m = master_var.get()
            if m == "Antigravity":
                rotation_var.set("Antigravity ➔ Hermes ➔ Codex")
                pruefer_var.set("Automatisch")
                ausf_var.set("Workflow")
            elif m == "Codex":
                rotation_var.set("Codex ➔ Antigravity ➔ Hermes")
                pruefer_var.set("Automatisch")
                ausf_var.set("Workflow")
            elif m == "Claude Code":
                rotation_var.set("Claude ➔ Codex ➔ Antigravity")
                pruefer_var.set("Automatisch")
                ausf_var.set("Workflow")
            elif m == "Hermes":
                rotation_var.set("Hermes ➔ Antigravity ➔ Codex")
                pruefer_var.set("Codex")
                ausf_var.set("Workflow")

        master_box.bind("<<ComboboxSelected>>", _master_angepasst)

        # Arbeitsweise
        ttk.Label(frame, text="Arbeitsweise:", style=st.KARTE_TITEL).grid(row=zeile_nr, column=0, sticky="w", pady=4)
        arb_var = tk.StringVar(value="Protokoll")
        arb_box = ttk.Combobox(frame, textvariable=arb_var, style=st.KOMBI, state="readonly",
                               values=("Protokoll", "Direkt", "Vibe"))
        arb_box.grid(row=zeile_nr, column=1, sticky="ew", pady=4, padx=(8, 0))
        zeile_nr += 1

        fehler_var = tk.StringVar(value="")
        ttk.Label(frame, textvariable=fehler_var, style=st.KARTE_FEHLER).grid(row=zeile_nr, column=0, columnspan=2, sticky="w", pady=(6, 4))
        zeile_nr += 1

        knopfreihe = ttk.Frame(frame, style=st.KARTE)
        knopfreihe.grid(row=zeile_nr, column=0, columnspan=2, sticky="ew", pady=(8, 0))

        def anlegen() -> None:
            thema = name_var.get().strip()
            if not thema:
                fehler_var.set("Bitte einen Themanamen eingeben.")
                return
            try:
                from . import paare, modi, pruefer_wahl
                paare.thema_pruefen(thema)
            except Exception as e:
                fehler_var.set(f"Themaname unzulässig ({type(e).__name__})")
                return

            # Fachliche Werte
            master_map = {"Antigravity": "agy", "Codex": "codex", "Hermes": "hermes", "Claude Code": "claude", "Nach Kontingent": "kontingent"}
            m_wert = master_map.get(master_var.get(), "kontingent")
            p_wert = "automatisch" if pruefer_var.get() == "Automatisch" else pruefer_var.get().lower()
            w_wert = "workflow" if ausf_var.get() == "Workflow" else ("claude" if ausf_var.get() == "Claude Code" else ausf_var.get().lower())
            vibe_wert = arb_var.get() == "Vibe"

            try:
                um.thema_anlegen(thema, master=m_wert, pruefer=p_wert, worker=w_wert, vibe=vibe_wert)
                from . import matrix_konfiguration as mk
                mk.themen_einstellungen_schreiben(thema, {
                    "rotation": rotation_var.get(),
                    "erst_master": master_var.get(),
                })
            except Exception as e:
                fehler_var.set(f"Fehler beim Anlegen ({type(e).__name__})")
                return

            top.destroy()
            self._status(f"Thema {thema} erfolgreich angelegt.")
            self.laden_anstossen()

        ttk.Button(knopfreihe, text="Thema anlegen", style=st.KNOPF_AKZENT, command=anlegen).pack(side="left", padx=(0, 8))
        ttk.Button(knopfreihe, text="Abbrechen", style=st.KNOPF, command=top.destroy).pack(side="right")



    def limits_dialog_oeffnen(self) -> None:
        """Modaler Dialog zur Anzeige aller Limits, Zeitfenster und Verbräuche (Antigravity, ChatGPT, Claude, OpenRouter)."""
        from . import signale
        limits = signale.alle_limits_lesen()

        top = tk.Toplevel(self.root)
        top.title("Multi-Plattform Limits & Verbräuche")
        top.configure(background=st.GRUND)
        top.transient(self.root)
        top.resizable(True, True)
        top.geometry("740x600")
        top.grab_set()

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Kontingente & Nutzungslimits aller KI-Plattformen", style=st.TITEL).pack(anchor="w", pady=(0, 10))

        tabs_frame = ttk.Frame(frame, style=st.KARTE)
        tabs_frame.pack(fill="both", expand=True, pady=(0, 10))

        farben = {
            "Claude": st.AKZENT_CLAUDE,
            "Codex": st.AKZENT_CODEX,
            "Gemini": st.AKZENT_GEMINI,
            "OpenRouter": st.AKZENT_PRIMAR,
        }

        for platt in limits:
            karte = ttk.Frame(tabs_frame, style=st.KARTE, padding=st.ABSTAND)
            karte.pack(fill="x", pady=4)
            farbe = farben.get(platt.anbieter, st.TEXT)
            ttk.Label(karte, text=f"●  {platt.titel}", style=st.KARTE_TITEL, foreground=farbe).pack(anchor="w")

            grid_f = ttk.Frame(karte, style=st.KARTE)
            grid_f.pack(fill="x", padx=12, pady=4)
            for i, (k, v) in enumerate(platt.details.items()):
                ttk.Label(grid_f, text=f"{anzeige_text(str(k))}:", style=st.KARTE_LABEL, width=20).grid(row=i, column=0, sticky="w", pady=1)
                ttk.Label(grid_f, text=anzeige_text(str(v)), style=st.KARTE_GEDAEMPFT).grid(row=i, column=1, sticky="w", pady=1)

            if platt.fehler:
                ttk.Label(karte, text=f"Hinweis: {anzeige_text(platt.fehler)}", style=st.KARTE_FEHLER).pack(anchor="w", padx=12, pady=(2, 0))

        knopfreihe = ttk.Frame(frame, style=st.KARTE)
        knopfreihe.pack(fill="x", pady=(8, 0))
        ttk.Button(knopfreihe, text="Schließen", style=st.KNOPF_AKZENT, command=top.destroy).pack(side="right")

    def matrix_konfigurieren_dialog(self) -> None:
        """Konfigurationsdialog fuer die Workflow- und Kaskaden-Matrix (Nach Kontingent)."""
        from . import matrix_konfiguration as mk
        cfg = mk.matrix_lesen()

        top = tk.Toplevel(self.root)
        top.title("Workflow- & Kaskaden-Matrix (Nach Kontingent)")
        top.configure(background=st.GRUND)
        top.transient(self.root)
        top.resizable(True, True)
        top.geometry("860x720")
        top.grab_set()

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="Kaskaden-Matrix & Workflow-Profile (AGENTS.md)", style=st.TITEL).grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 10))

        # 1. Preset-Auswahl oben
        ttk.Label(frame, text="Matrix-Vorlage / Preset:", style=st.KARTE_TITEL).grid(row=1, column=0, sticky="w", padx=4, pady=6)
        preset_namen = list(mk.PRESETS.keys()) + ["Benutzerdefiniert"]
        aktuelles_preset = cfg.get("preset", mk.DEFAULT_PRESET_NAME)
        if aktuelles_preset not in preset_namen:
            aktuelles_preset = "Benutzerdefiniert"
        preset_var = tk.StringVar(value=aktuelles_preset)
        preset_box = ttk.Combobox(frame, textvariable=preset_var, style=st.KOMBI, state="readonly",
                                  values=preset_namen, width=32)
        preset_box.grid(row=1, column=1, columnspan=2, sticky="w", padx=4, pady=6)

        # Tabellen-Ueberschriften
        ttk.Label(frame, text="Lage", style=st.KARTE_TITEL).grid(row=2, column=0, sticky="w", padx=4, pady=6)
        ttk.Label(frame, text="Thinker (Master)", style=st.KARTE_TITEL).grid(row=2, column=1, sticky="w", padx=4, pady=6)
        ttk.Label(frame, text="Reviewer (Pruefer)", style=st.KARTE_TITEL).grid(row=2, column=2, sticky="w", padx=4, pady=6)
        ttk.Label(frame, text="Worker (Ausfuehrer)", style=st.KARTE_TITEL).grid(row=2, column=3, sticky="w", padx=4, pady=6)

        lagen_keys = [("lage_1", "Lage 1 (Beide Abos frei)"),
                      ("lage_2a", "Lage 2A (Claude im Limit)"),
                      ("lage_2b", "Lage 2B (ChatGPT im Limit)"),
                      ("lage_3", "Lage 3 (Beide im Limit)")]

        widgets = {}
        for r, (lkey, lname) in enumerate(lagen_keys, start=3):
            l_cfg = cfg.get(lkey, {})
            ttk.Label(frame, text=lname, style=st.KARTE_LABEL).grid(row=r, column=0, sticky="w", padx=4, pady=4)

            # Master Combobox
            m_var = tk.StringVar(value=l_cfg.get("master", "Claude Opus 5.5"))
            m_box = ttk.Combobox(frame, textvariable=m_var, style=st.KOMBI, state="readonly",
                                 values=mk.VERFUEGBARE_MASTER, width=22)
            m_box.grid(row=r, column=1, sticky="ew", padx=4, pady=4)

            # Pruefer Combobox
            p_var = tk.StringVar(value=l_cfg.get("pruefer", "GPT-6 Sol"))
            p_box = ttk.Combobox(frame, textvariable=p_var, style=st.KOMBI, state="readonly",
                                 values=mk.VERFUEGBARE_PRUEFER, width=22)
            p_box.grid(row=r, column=2, sticky="ew", padx=4, pady=4)

            # Worker Combobox
            w_var = tk.StringVar(value=l_cfg.get("worker", "GPT-6 Luna"))
            w_box = ttk.Combobox(frame, textvariable=w_var, style=st.KOMBI, state="readonly",
                                 values=mk.VERFUEGBARE_WORKER, width=22)
            w_box.grid(row=r, column=3, sticky="ew", padx=4, pady=4)

            def _markiere_benutzerdefiniert(*_):
                preset_var.set("Benutzerdefiniert")

            m_box.bind("<<ComboboxSelected>>", _markiere_benutzerdefiniert)
            p_box.bind("<<ComboboxSelected>>", _markiere_benutzerdefiniert)
            w_box.bind("<<ComboboxSelected>>", _markiere_benutzerdefiniert)

            widgets[lkey] = (m_var, p_var, w_var)

        def _preset_gewaehlt(event=None):
            gewaehlt = preset_var.get()
            if gewaehlt in mk.PRESETS:
                p_data = mk.PRESETS[gewaehlt]
                for lkey in ("lage_1", "lage_2a", "lage_2b", "lage_3"):
                    if lkey in p_data and lkey in widgets:
                        m_v, p_v, w_v = widgets[lkey]
                        m_v.set(p_data[lkey].get("master", m_v.get()))
                        p_v.set(p_data[lkey].get("pruefer", p_v.get()))
                        w_v.set(p_data[lkey].get("worker", w_v.get()))
                if "antigravity" in p_data:
                    agy_var.set(p_data["antigravity"].get("rolle", agy_var.get()))
                    agy_mod_var.set(p_data["antigravity"].get("modell", agy_mod_var.get()))

        preset_box.bind("<<ComboboxSelected>>", _preset_gewaehlt)

        # Gemini / Antigravity Einstellungen
        ttk.Label(frame, text="Antigravity-Rolle:", style=st.KARTE_TITEL).grid(
            row=8, column=0, sticky="w", padx=4, pady=(16, 4))
        agy_var = tk.StringVar(value=cfg.get("antigravity", {}).get("rolle", "Master / Thinker"))
        agy_box = ttk.Combobox(frame, textvariable=agy_var, style=st.KOMBI, state="readonly",
                               values=("Master / Thinker", "Reviewer / Pruefer", "Worker / Ausfuehrer"), width=22)
        agy_box.grid(row=8, column=1, sticky="w", padx=4, pady=(16, 4))

        ttk.Label(frame, text="Bevorzugtes Antigravity-Modell:", style=st.KARTE_TITEL).grid(
            row=8, column=2, sticky="w", padx=4, pady=(16, 4))
        agy_mod_var = tk.StringVar(value=cfg.get("antigravity", {}).get("bevorzugtes_modell", "Claude Opus 5.5"))
        agy_mod_box = ttk.Combobox(frame, textvariable=agy_mod_var, style=st.KOMBI, state="readonly",
                                   values=("Claude Opus 5.5", "Argon (Antigravity)", "Gemini 3.8 Flash", "DeepSeek V4.1 Flash"), width=22)
        agy_mod_box.grid(row=8, column=3, sticky="w", padx=4, pady=(16, 4))

        # Themen-Workflow & Master-Rotation
        ttk.Label(frame, text="Themen-Workflow & Master-Rotation:", style=st.KARTE_TITEL).grid(
            row=9, column=0, sticky="w", padx=4, pady=(16, 4))

        themen_namen = [t.thema for t in getattr(self._snap, "themen", ())] if hasattr(self, "_snap") and self._snap else []
        if not themen_namen:
            themen_namen = ["master-schalter", "personal-ai-agent", "typefree"]
        th_sel_var = tk.StringVar(value=themen_namen[0])
        th_sel_box = ttk.Combobox(frame, textvariable=th_sel_var, style=st.KOMBI, state="readonly",
                                  values=themen_namen, width=22)
        th_sel_box.grid(row=9, column=1, sticky="w", padx=4, pady=(16, 4))

        th_rot_var = tk.StringVar(value="Antigravity ➔ Hermes ➔ Codex")
        th_rot_box = ttk.Combobox(frame, textvariable=th_rot_var, style=st.KOMBI, state="readonly",
                                  values=mk.VERFUEGBARE_ROTATIONEN, width=28)
        th_rot_box.grid(row=9, column=2, sticky="ew", padx=4, pady=(16, 4))

        def _thema_rot_laden(event=None):
            th = th_sel_var.get()
            th_cfg = mk.themen_einstellungen_lesen(th)
            th_rot_var.set(th_cfg.get("rotation", "Antigravity ➔ Hermes ➔ Codex"))

        th_sel_box.bind("<<ComboboxSelected>>", _thema_rot_laden)
        _thema_rot_laden()

        def _thema_rot_speichern():
            th = th_sel_var.get()
            mk.themen_einstellungen_schreiben(th, {"rotation": th_rot_var.get()})
            self._status(f"Master-Rotation für {th} gespeichert: {th_rot_var.get()}")

        ttk.Button(frame, text="Für Thema setzen", style=st.KNOPF_KLEIN, command=_thema_rot_speichern).grid(
            row=9, column=3, sticky="w", padx=4, pady=(16, 4))

        knopfreihe = ttk.Frame(frame, style=st.KARTE)
        knopfreihe.grid(row=10, column=0, columnspan=4, sticky="ew", pady=(20, 0))

        def speichern():
            for lkey, (m_v, p_v, w_v) in widgets.items():
                if lkey not in cfg:
                    cfg[lkey] = {}
                cfg[lkey]["master"] = m_v.get().strip()
                cfg[lkey]["pruefer"] = p_v.get().strip()
                cfg[lkey]["worker"] = w_v.get().strip()
            if "antigravity" not in cfg:
                cfg["antigravity"] = {}
            cfg["antigravity"]["rolle"] = agy_var.get()
            cfg["antigravity"]["bevorzugtes_modell"] = agy_mod_var.get()
            cfg["preset"] = preset_var.get()
            mk.matrix_schreiben(cfg)
            top.destroy()
            self._status("Matrix-Konfiguration erfolgreich gespeichert.")

        def standard():
            cfg.clear()
            cfg.update(json.loads(json.dumps(mk.DEFAULT_MATRIX)))
            mk.matrix_schreiben(cfg)
            preset_var.set(mk.DEFAULT_PRESET_NAME)
            _preset_gewaehlt()
            self._status("Matrix-Konfiguration auf Standard zurueckgesetzt.")

        ttk.Button(knopfreihe, text="Speichern & Anwenden", style=st.KNOPF_AKZENT, command=speichern).pack(side="left", padx=(0, 8))
        ttk.Button(knopfreihe, text="Standard (AGENTS.md)", style=st.KNOPF, command=standard).pack(side="left", padx=(0, 8))
        ttk.Button(knopfreihe, text="Abbrechen", style=st.KNOPF, command=top.destroy).pack(side="right")

    def uebergabe_dialog_oeffnen(self, thema: str, alt_master: str, neu_master: str) -> None:
        """Modales Dialogfenster für gezielten Masterwechsel: Sofort unterbrechen oder in Warteschlange einreihen."""
        top = tk.Toplevel(self.root)
        top.title(f"Masterwechsel – {thema}")
        top.configure(background=st.GRUND)
        top.transient(self.root)
        top.resizable(False, False)
        top.grab_set()

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text=f"Masterwechsel für Thema: {thema}", style=st.TITEL).pack(anchor="w", pady=(0, 6))

        alt_text = um.MASTER_TEXTE.get(alt_master, alt_master)
        neu_text = um.MASTER_TEXTE.get(neu_master, neu_master)
        ttk.Label(frame, text=f"Aktueller Master:  {alt_text}   ➔   Neuer Master:  {neu_text}",
                  style=st.KARTE_TITEL, foreground=st.AKZENT_PRIMAR).pack(anchor="w", pady=(0, 12))

        ttk.Label(frame, text="Wie soll die Übergabe erfolgen?", style=st.KARTE_LABEL).pack(anchor="w", pady=(0, 16))

        # Transparenz: wenn beim Ziel schon ein registrierter Chat arbeitet, ist die Übergabe meist unnötig
        try:
            from . import sprach_zentrale
            hinweis = sprach_zentrale.ziel_arbeitet_bereits(neu_master, thema)
        except Exception:
            hinweis = ""
        if hinweis:
            ttk.Label(frame, text=hinweis, style=st.KARTE_LABEL, foreground=st.AKZENT_PRIMAR).pack(anchor="w", pady=(0, 10))

        knopfreihe = ttk.Frame(frame, style=st.KARTE)
        knopfreihe.pack(fill="x", pady=(4, 0))

        def ausfuehren(modus: str) -> None:
            top.destroy()
            self._uebergabe_direkt_starten(thema, neu_master, modus=modus)

        # 1. Jetzt aktuellen Master unterbrechen (sofort)
        ttk.Button(knopfreihe, text="Jetzt aktuellen Master unterbrechen", style=st.KNOPF_AKZENT,
                   command=lambda: ausfuehren("sofort")).pack(side="left", padx=(0, 8))

        # 2. In Warteschlange geben (geordnet mit Warten auf Abgabe)
        ttk.Button(knopfreihe, text="In Warteschlange geben", style=st.KNOPF,
                   command=lambda: ausfuehren("warten")).pack(side="left", padx=(0, 8))

        # 3. Nur die Rolle wechseln – ohne Übergabe-Vorgang (für Ziele, die bereits arbeiten)
        ttk.Button(knopfreihe, text="Nur Rolle wechseln (ohne Übergabe)", style=st.KNOPF,
                   command=lambda: ausfuehren("nur-rolle")).pack(side="left", padx=(0, 8))

        # 4. Abbrechen
        ttk.Button(knopfreihe, text="Abbrechen", style=st.KNOPF_KLEIN,
                   command=top.destroy).pack(side="right")

    def _nur_rolle_wechseln(self, thema: str, ziel: str) -> None:
        """Setzt nur die Masterrolle – ohne Übergabe-Vorgang (sinnvoll, wenn das Ziel bereits arbeitet)."""
        if self._beschaeftigt:
            self._status("Aktion läuft noch – bitte warten.")
            return

        def aktion() -> um.Ergebnis:
            try:
                from . import modi
                modi.master_setzen(thema, ziel)
                return um.Ergebnis(ok=True, text=f"Rolle für {thema} auf {ziel} gesetzt – ohne Übergabe.", bericht="")
            except Exception as fehler:
                return um.Ergebnis(ok=False, text=f"Rollenwechsel fehlgeschlagen ({type(fehler).__name__})", bericht=str(fehler))

        self._im_hintergrund(aktion)

    def _uebergabe_direkt_starten(self, thema: str, ziel: str, modus: str) -> None:
        """Führt den Masterwechsel im Hintergrund aus (sofort oder mit geordnetem Warten)."""
        if modus == "nur-rolle":
            self._nur_rolle_wechseln(thema, ziel)
            return
        if self._beschaeftigt:
            self._status("Aktion läuft noch – bitte warten.")
            return

        def aktion() -> um.Ergebnis:
            try:
                from . import assistent
                abgabe_modus = "warten" if modus == "warten" else "frist"
                vorgang = assistent.uebergeben(thema, ziel, abgabe_modus=abgabe_modus)
                return um.Ergebnis(
                    ok=True,
                    text=f"Übergabe für {thema} an {ziel} gestartet ({vorgang.id}, Modus: {modus}).",
                    bericht=""
                )
            except Exception as fehler:
                return um.Ergebnis(ok=False, text=f"Übergabe fehlgeschlagen ({type(fehler).__name__})", bericht=str(fehler))

        self._im_hintergrund(aktion)

    def _knoepfe_aktualisieren(self) -> None:
        frei = not self._beschaeftigt
        schreiben = self._snap is not None and self._snap.schreiben

        def zustand_von(an: bool) -> str:
            return "normal" if an else "disabled"

        self.kontingent_knopf.configure(state=zustand_von(frei and schreiben))
        self.zurueck_knopf.configure(state=zustand_von(frei and schreiben))
        self.uebergabe_knopf.configure(state=zustand_von(frei))
        self.automatik_knopf.configure(state=zustand_von(frei and self._snap is not None
                                                         and self._snap.automatik is not None))
        if self._snap is not None:
            self.themen_tabelle.aktualisieren(self._snap, entwuerfe=self._entwuerfe,
                                              beschaeftigt=not frei or not schreiben)
            self._entwurf_anzahl_aktualisieren()
            anzahl_neue = len(getattr(self._snap, "neue_chats", ()))
            if hasattr(self, "neue_chats_var"):
                if anzahl_neue > 0:
                    self.neue_chats_var.set(f"🔍 Neue Chats ({anzahl_neue})")
                    self.chats_knopf.configure(style=st.KNOPF_AKZENT)
                else:
                    self.neue_chats_var.set("🔍 Keine neuen Chats")
                    self.chats_knopf.configure(style=st.KNOPF)



    def sprachmodus_dialog_oeffnen(self) -> None:
        """Telefon- / Sprachzentrale: Anzeige von 'Was läuft wo?', 'Offene Prüfungen' und 'Fragen an mich' mit Vorlesefunktion (TTS)."""
        top = tk.Toplevel(self.root)
        top.title(SPRACHMODUS_TITEL)
        top.geometry("720x640")
        top.configure(background=st.GRUND)
        top.transient(self.root)

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="🎙 Sprachmodus & Telefonagent", style=st.TITEL).pack(anchor="w", pady=(0, 6))
        ttk.Label(frame, text="Hier kannst du per Sprache oder Klick abfragen, was gerade läuft, wo Prüfungen offen sind oder Fragen an dich warten.",
                  style=st.KARTE_GEDAEMPFT, wraplength=680).pack(anchor="w", pady=(0, 10))

        from . import sprach_zentrale
        snap = self._snap
        txt_was = sprach_zentrale.was_laeuft_wo()
        txt_pruef = sprach_zentrale.offene_pruefungen_und_blocker()
        txt_fragen = sprach_zentrale.fragen_an_sebastian()

        notebook = ttk.Notebook(frame)
        notebook.pack(fill="both", expand=True, pady=(0, 10))

        def tab_erstellen(nb, titel, inhalt):
            tab = ttk.Frame(nb, style=st.KARTE, padding=10)
            nb.add(tab, text=titel)
            text_feld = tk.Text(tab, height=12, wrap="word", relief="flat", background=st.FLAECHE, foreground=st.TEXT, font=(self._schrift, 10))
            text_feld.insert("1.0", inhalt)
            text_feld.configure(state="disabled")
            text_feld.pack(fill="both", expand=True)
            return text_feld

        tab_erstellen(notebook, "1. Was läuft wo?", txt_was)
        tab_erstellen(notebook, "2. Offene Prüfungen", txt_pruef)
        tab_erstellen(notebook, "3. Fragen an Sebastian", txt_fragen)

        gesamt_text = f"{txt_was}\n\n{txt_pruef}\n\n{txt_fragen}"

        btn_bar = ttk.Frame(frame, style=st.KARTE)
        btn_bar.pack(fill="x", pady=(0, 10))

        def _tts_vorlesen():
            import subprocess
            escaped = gesamt_text.replace('"', '""').replace("`", "``").replace("$", "`$")
            cmd = f'Add-Type -AssemblyName System.Speech; $synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; $synth.Speak("{escaped}")'
            subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd])

        def _in_zwischenablage():
            top.clipboard_clear()
            top.clipboard_append(gesamt_text)
            self._status("Sprachansage in Zwischenablage kopiert.")

        ttk.Button(btn_bar, text="🔊 Laut vorlesen (TTS)", style=st.KNOPF_AKZENT, command=_tts_vorlesen).pack(side="left", padx=(0, 8))
        ttk.Button(btn_bar, text="📋 Ansage kopieren", style=st.KNOPF, command=_in_zwischenablage).pack(side="left", padx=(0, 8))
        ttk.Button(btn_bar, text="Schließen", style=st.KNOPF, command=top.destroy).pack(side="right")

    def goals_dialog_oeffnen(self, thema_vorauswahl: str | None = None) -> None:
        """Versionierter Goal-Editor mit CAS, Abnahmekriterien und Entscheidungsjournal."""
        top = tk.Toplevel(self.root)
        top.title("OrbitDesk – Goals & Cockpit-Steuerung")
        top.geometry("780x720")
        top.configure(background=st.GRUND)
        top.transient(self.root)

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="🎯 Versionierte Projekt-Goals", style=st.TITEL).pack(anchor="w", pady=(0, 4))
        ttk.Label(frame, text="Jedes Coding-Projekt besitzt ein versioniertes Goal mit Abnahmekriterien, Entscheidungen und Fortschritt.",
                  style=st.KARTE_GEDAEMPFT, wraplength=740).pack(anchor="w", pady=(0, 10))

        from . import ziele
        alle_themen = [t.thema for t in getattr(self._snap, "themen", ())] if self._snap else []
        if not alle_themen:
            alle_themen = list(ziele.alle_goals().keys()) or ["master-schalter"]

        kopf_bar = ttk.Frame(frame, style=st.KARTE)
        kopf_bar.pack(fill="x", pady=(0, 8))

        ttk.Label(kopf_bar, text="Projekt / Thema:", style=st.KARTE_LABEL).pack(side="left", padx=(0, 8))
        thema_var = tk.StringVar(value=thema_vorauswahl if (thema_vorauswahl and thema_vorauswahl in alle_themen) else alle_themen[0])
        thema_combo = ttk.Combobox(kopf_bar, textvariable=thema_var, values=alle_themen, state="readonly", width=25)
        thema_combo.pack(side="left", padx=(0, 16))

        ver_var = tk.StringVar(value="v1 (Rev 1)")
        ttk.Label(kopf_bar, textvariable=ver_var, style=st.PILLE).pack(side="left")

        # Eingabefelder
        form = ttk.Frame(frame, style=st.KARTE)
        form.pack(fill="both", expand=True, pady=(0, 10))

        ttk.Label(form, text="Goal Titel:", style=st.KARTE_LABEL).grid(row=0, column=0, sticky="w", pady=(4, 2))
        titel_entry = ttk.Entry(form, width=60)
        titel_entry.grid(row=0, column=1, sticky="ew", pady=(4, 2), padx=(8, 0))

        ttk.Label(form, text="Zieltext / Vision:", style=st.KARTE_LABEL).grid(row=1, column=0, sticky="nw", pady=(4, 2))
        ziel_text = tk.Text(form, height=4, wrap="word", relief="flat", background=st.FLAECHE, foreground=st.TEXT, font=(self._schrift, 9))
        ziel_text.grid(row=1, column=1, sticky="ew", pady=(4, 2), padx=(8, 0))

        ttk.Label(form, text="Abnahmekriterien:", style=st.KARTE_LABEL).grid(row=2, column=0, sticky="nw", pady=(4, 2))
        kriterien_text = tk.Text(form, height=4, wrap="word", relief="flat", background=st.FLAECHE, foreground=st.TEXT, font=(self._schrift, 9))
        kriterien_text.grid(row=2, column=1, sticky="ew", pady=(4, 2), padx=(8, 0))

        ttk.Label(form, text="Entscheidungen & Grenzen:", style=st.KARTE_LABEL).grid(row=3, column=0, sticky="nw", pady=(4, 2))
        entscheidungen_text = tk.Text(form, height=3, wrap="word", relief="flat", background=st.FLAECHE, foreground=st.TEXT, font=(self._schrift, 9))
        entscheidungen_text.grid(row=3, column=1, sticky="ew", pady=(4, 2), padx=(8, 0))

        ttk.Label(form, text="Nächster Schritt:", style=st.KARTE_LABEL).grid(row=4, column=0, sticky="w", pady=(4, 2))
        schritt_entry = ttk.Entry(form, width=60)
        schritt_entry.grid(row=4, column=1, sticky="ew", pady=(4, 2), padx=(8, 0))

        status_lbl = ttk.Label(frame, text="", style=st.LABEL_GEDAEMPFT)
        status_lbl.pack(anchor="w", pady=(0, 6))

        aktuelles_goal = [None]

        def _laden_thema(event=None):
            th = thema_var.get()
            g = ziele.goal_lesen(th)
            aktuelles_goal[0] = g
            titel_entry.delete(0, "end")
            ziel_text.delete("1.0", "end")
            kriterien_text.delete("1.0", "end")
            entscheidungen_text.delete("1.0", "end")
            schritt_entry.delete(0, "end")
            if g:
                ver_var.set(f"v{g.version} (Rev {g.revision})")
                titel_entry.insert(0, g.titel)
                ziel_text.insert("1.0", g.zieltext)
                kriterien_text.insert("1.0", "\n".join(f"- {k}" for k in g.abnahmekriterien))
                entscheidungen_text.insert("1.0", "\n".join(f"- {e}" for e in g.entscheidungen))
                schritt_entry.insert(0, g.naechster_schritt)
            else:
                ver_var.set("v1 (Neu)")
                titel_entry.insert(0, f"Projektziel {th}")
                schritt_entry.insert(0, "Initialen Plan und Architektur abstimmen")

        thema_combo.bind("<<ComboboxSelected>>", _laden_thema)
        _laden_thema()

        btn_bar = ttk.Frame(frame, style=st.KARTE)
        btn_bar.pack(fill="x")

        def _speichern():
            th = thema_var.get()
            g = aktuelles_goal[0]
            krit = [line.strip().lstrip("-* ").strip() for line in kriterien_text.get("1.0", "end").splitlines() if line.strip()]
            entsch = [line.strip().lstrip("-* ").strip() for line in entscheidungen_text.get("1.0", "end").splitlines() if line.strip()]
            try:
                ziele.goal_anlegen_oder_aktualisieren(
                    thema=th,
                    titel=titel_entry.get().strip() or f"Goal {th}",
                    zieltext=ziel_text.get("1.0", "end").strip(),
                    abnahmekriterien=krit,
                    entscheidungen=entsch,
                    naechster_schritt=schritt_entry.get().strip(),
                    erwartete_revision=g.revision if g else None
                )
                status_lbl.configure(text=f"✓ Goal für '{th}' erfolgreich versioniert gespeichert!", style=st.LABEL)
                _laden_thema()
                self.laden_anstossen()
            except ziele.ZieleFehler as err:
                status_lbl.configure(text=f"Fehler: {err}", style=st.LABEL_FEHLER)

        def _loeschen():
            th = thema_var.get()
            from tkinter import messagebox
            if messagebox.askyesno("Goal löschen", f"Möchtest du das Goal für Thema '{th}' wirklich löschen?", parent=top):
                if ziele.goal_loeschen(th):
                    status_lbl.configure(text=f"✓ Goal für '{th}' wurde gelöscht.", style=st.LABEL)
                    _laden_thema()
                    self.laden_anstossen()
                else:
                    status_lbl.configure(text=f"Kein Goal für '{th}' vorhanden.", style=st.LABEL_FEHLER)

        ttk.Button(btn_bar, text="💾 Goal versioniert speichern", style=st.KNOPF_AKZENT, command=_speichern).pack(side="left", padx=(0, 8))
        ttk.Button(btn_bar, text="🗑 Goal löschen", style=st.KNOPF, command=_loeschen).pack(side="left", padx=(0, 8))
        ttk.Button(btn_bar, text="Schließen", style=st.KNOPF, command=top.destroy).pack(side="right")

    def neue_chats_dialog_oeffnen(self) -> None:
        """Zeigt gefundene Chats aus allen 4 Harnesses (Antigravity, Codex, Claude, Hermes) und erlaubt Übernahme."""
        top = tk.Toplevel(self.root)
        top.title("OrbitDesk – Erkannte Chats & Themen")
        top.geometry("740x520")
        top.configure(background=st.GRUND)
        top.transient(self.root)

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="🔍 Erkannte neue Chats aus allen 4 Harnesses", style=st.TITEL).pack(anchor="w", pady=(0, 4))
        ttk.Label(frame, text="OrbitDesk durchsucht automatisch Antigravity, Codex, Claude Code und Hermes nach neu begonnenen Sitzungen.",
                  style=st.KARTE_GEDAEMPFT, wraplength=700).pack(anchor="w", pady=(0, 10))

        from . import chat_discovery
        bestehend = {t.thema for t in getattr(self._snap, "themen", ())} if self._snap else set()
        vorschlaege = chat_discovery.neue_themen_vorschlaege(bestehend)

        listbox = tk.Listbox(frame, height=12, activestyle="none", selectbackground=st.FLAECHE2, selectforeground=st.TEXT,
                             relief="flat", background=st.FLAECHE, foreground=st.TEXT, font=(self._schrift, 10))
        listbox.pack(fill="both", expand=True, pady=(0, 10))

        if not vorschlaege:
            listbox.insert("end", "Keine neuen unregistrierten Chats gefunden. Alle aktiven Themen sind bereits in OrbitDesk eingebunden.")
        else:
            for v in vorschlaege:
                listbox.insert("end", f"[{v.quelle.upper()}]  {v.titel}  ➔  Thema-ID: {v.thema} ({v.zeit})")

        status_lbl = ttk.Label(frame, text="", style=st.LABEL_GEDAEMPFT)
        status_lbl.pack(anchor="w", pady=(0, 6))

        btn_bar = ttk.Frame(frame, style=st.KARTE)
        btn_bar.pack(fill="x")

        def _uebernehmen():
            sel = listbox.curselection()
            if not sel or not vorschlaege or sel[0] >= len(vorschlaege):
                status_lbl.configure(text="Bitte zuerst einen Chat aus der Liste auswählen.", style=st.LABEL_FEHLER)
                return
            v = vorschlaege[sel[0]]
            try:
                from . import sprach_agent
                ok, msg = sprach_agent.chat_in_orbitdesk_uebernehmen(v.thema, v.titel, v.quelle)
                if ok:
                    status_lbl.configure(text=f"✓ {msg}", style=st.LABEL)
                    self.laden_anstossen()
                else:
                    status_lbl.configure(text=f"Fehler: {msg}", style=st.LABEL_FEHLER)
            except Exception as err:
                status_lbl.configure(text=f"Fehler bei Übernahme: {err}", style=st.LABEL_FEHLER)

        if vorschlaege:
            ttk.Button(btn_bar, text="➕ Als Thema in OrbitDesk übernehmen", style=st.KNOPF_AKZENT, command=_uebernehmen).pack(side="left", padx=(0, 8))
        ttk.Button(btn_bar, text="Schließen", style=st.KNOPF, command=top.destroy).pack(side="right")

    def kosten_dialog_oeffnen(self) -> None:
        """Kosten- und Budgetzentrale: Azure Foundry & OpenRouter Kosten nachverfolgen."""
        top = tk.Toplevel(self.root)
        top.title("OrbitDesk – Kostenmanagement & Budgets")
        top.geometry("760x520")
        top.configure(background=st.GRUND)
        top.transient(self.root)

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="💰 Kostenmanagement & Budget-Schutz", style=st.TITEL).pack(anchor="w", pady=(0, 4))
        ttk.Label(frame, text="Budgetgrenzen für Azure Foundry (GPT-6 Luna) und OpenRouter (DeepSeek Flash) je Auftrag und Projekt.",
                  style=st.KARTE_GEDAEMPFT, wraplength=720).pack(anchor="w", pady=(0, 10))

        from . import kosten_budget
        uebersicht = kosten_budget.kosten_uebersicht()

        text_feld = tk.Text(frame, height=12, wrap="word", relief="flat", background=st.FLAECHE, foreground=st.TEXT, font=(self._schrift, 10))
        text_feld.pack(fill="both", expand=True, pady=(0, 10))
        text_feld.insert("1.0", uebersicht)
        text_feld.configure(state="disabled")

        info_box = ttk.Label(frame, text="🛡 Delegationsschutz aktiv: Aufträge mit > 15.000 Tokens (Dokumente/Scans) werden an Luna/Flash delegiert, um GPT-6 Sol Budget zu schützen.",
                             style=st.KARTE_WARNUNG, wraplength=720)
        info_box.pack(fill="x", pady=(0, 10))

        btn_bar = ttk.Frame(frame, style=st.KARTE)
        btn_bar.pack(fill="x")
        ttk.Button(btn_bar, text="Schließen", style=st.KNOPF, command=top.destroy).pack(side="right")

    def hermes_web_oeffnen(self) -> None:
        """Hermes Status & Web Frontend Integration."""
        import webbrowser
        top = tk.Toplevel(self.root)
        top.title("OrbitDesk – Hermes Status & Context")
        top.geometry("640x380")
        top.configure(background=st.GRUND)
        top.transient(self.root)

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="🌐 Hermes Web-Frontend & Context-Tank", style=st.TITEL).pack(anchor="w", pady=(0, 4))
        ttk.Label(frame, text="Hermes stellt das Status-Frontend und den Context-Tank bereit. Es kann lokal aufgerufen oder im Browser geöffnet werden.",
                  style=st.KARTE_GEDAEMPFT, wraplength=600).pack(anchor="w", pady=(0, 12))

        import urllib.request
        status_text = "Hermes Server Status: Wird geprüft …"
        try:
            with urllib.request.urlopen("http://127.0.0.1:8080/hermes_status.html", timeout=1.0) as resp:
                status_text = "✓ Hermes Live-Webserver läuft auf http://127.0.0.1:8080"
        except Exception:
            status_text = "ℹ Hermes Webserver auf 127.0.0.1:8080 derzeit offline (kann über 'python -m http.server 8080' im Frontend gestartet werden)."

        lbl = ttk.Label(frame, text=status_text, style=st.KARTE_LABEL)
        lbl.pack(anchor="w", pady=(0, 16))

        def _browser_oeffnen():
            webbrowser.open("http://127.0.0.1:8080/hermes_status.html")

        ttk.Button(frame, text="🌐 Im Browser öffnen (http://127.0.0.1:8080)", style=st.KNOPF_AKZENT, command=_browser_oeffnen).pack(anchor="w", pady=(0, 10))
        ttk.Button(frame, text="Schließen", style=st.KNOPF, command=top.destroy).pack(side="right")


# ── Jarvis Live-Voice & Duplex-Methoden ───────────────────────────────────────

    def live_anruf_toggle(self) -> None:
        from . import sprach_agent
        if not hasattr(self, "_live_session") or self._live_session is None:
            def _on_state(zustand: str, info: str):
                if self.anruf_aktiv_var.get():
                    self.root.after(0, lambda: self._anruf_status_aktualisieren(zustand, info) if self.anruf_aktiv_var.get() else None)
            def _on_pegel(pegel: float):
                if self.anruf_aktiv_var.get():
                    self.root.after(0, lambda p=pegel: self._mic_pegel_aktualisieren(p) if self.anruf_aktiv_var.get() else None)
            def _on_transkript(sprecher: str, text: str):
                def _ui_update():
                    if not self.anruf_aktiv_var.get():
                        return
                    if sprecher == "Nutzer":
                        self.sprach_eingabe_var.set(text)
                        self.anruf_status_var.set(f"🎙️ Du: „{text[:50]}“")
                    else:
                        self.anruf_status_var.set(f"🔊 Orbi: „{text[:55]}“")
                        self.root.after(4000, lambda: self._anruf_status_aktualisieren(
                            sprach_agent.LiveAnrufZustand.HOEREN, "Orbi hört zu …") if self.anruf_aktiv_var.get() else None)
                        self.laden_anstossen()
                self.root.after(0, _ui_update)
            self._live_session = sprach_agent.JarvisLiveSession(
                callback_zustand=_on_state,
                callback_pegel=_on_pegel,
                callback_transkript=_on_transkript,
                fokus_thema=self._aktuelles_fokus_thema(fuer_audio=True),
                fokus_provider=lambda: self._aktuelles_fokus_thema(fuer_audio=True),
            )

        if not self.anruf_aktiv_var.get():
            self._live_session.setze_fokus_thema(self._aktuelles_fokus_thema(fuer_audio=True))
            self.anruf_aktiv_var.set(True)
            self._anruf_aufgelegt = False
            self.anruf_knopf.configure(text="🔴 Auflegen", style=st.KNOPF)
            self.anruf_status_var.set("🟢 Verbunden: Orbi hört zu …")
            threading.Thread(target=self._live_session.anruf_starten, daemon=True).start()
        else:
            self.anruf_aktiv_var.set(False)
            self._anruf_aufgelegt = True
            self.anruf_knopf.configure(text="📞 Live-Anruf mit Orbi", style=st.KNOPF_AKZENT)
            self.anruf_status_var.set("● Orbi bereit")
            self._live_session.anruf_beenden()
            self._mic_pegel_aktualisieren(0.0)

    def _anruf_status_aktualisieren(self, zustand: str, info: str) -> None:
        if getattr(self, "_anruf_aufgelegt", False) and not self.anruf_aktiv_var.get():
            self.anruf_status_var.set("● Orbi bereit")
            return
        standard_infos = {
            "",
            "Orbi hört zu …",
            "Orbi denkt nach …",
            "Orbi spricht …",
            "⚡ Unterbrochen – Orbi hört zu …",
            "Anruf beendet.",
        }
        if info and info.strip() not in standard_infos:
            self.anruf_status_var.set(info)
            return
        from . import sprach_agent
        texte = {
            sprach_agent.LiveAnrufZustand.HOEREN: "🟢 Orbi hört zu …",
            sprach_agent.LiveAnrufZustand.DENKEN: "🧠 Orbi denkt nach …",
            sprach_agent.LiveAnrufZustand.SPRECHEN: "🔊 Orbi spricht …",
            sprach_agent.LiveAnrufZustand.UNTERBROCHEN: "⚡ Unterbrochen – Orbi hört zu …",
            sprach_agent.LiveAnrufZustand.AUFGELEGT: "● Orbi bereit",
        }
        self.anruf_status_var.set(texte.get(zustand, info or f"● {zustand}"))

    def _mic_pegel_aktualisieren(self, pegel: float) -> None:
        if getattr(self, "_anruf_aufgelegt", False) and not self.anruf_aktiv_var.get():
            self.mic_pegel_var.set(0.0)
            self.mic_pegel_text_var.set("🎙️ 0 %")
            return
        prozent = min(100.0, max(0.0, pegel * 100.0))
        self.mic_pegel_var.set(prozent)
        self.mic_pegel_text_var.set(f"🎙️ {int(prozent)} %")

    def live_sprachausgabe_stoppen(self) -> None:
        from . import sprach_agent
        sprach_agent.klaus_engine.stoppen()
        self.anruf_status_var.set("🟢 Orbi hört zu (unterbrochen) …")

    def live_sprachbefehl_senden(self) -> None:
        text = self.sprach_eingabe_var.get().strip()
        if not text:
            return
        fokus_roh = self._aktuelles_fokus_thema() if hasattr(self, "_aktuelles_fokus_thema") else None
        fokus = fokus_roh if isinstance(fokus_roh, str) and fokus_roh != "(alle)" else None
        self.sprach_eingabe_var.set("")
        from . import sprach_agent
        self.anruf_status_var.set("🧠 Orbi verarbeitet Befehl …")

        def _arbeit():
            import inspect
            from . import orbi_sitzung   # der eine Eingang: Bestätigung, Planer, Gedächtnis

            def _sprechen(satz: str) -> None:
                self.root.after(0, lambda: self._anruf_status_aktualisieren(sprach_agent.LiveAnrufZustand.SPRECHEN, "Orbi spricht …"))
                sprach_agent.klaus_engine.sprechen(satz, async_play=False)

            try:
                params = inspect.signature(orbi_sitzung.antworten).parameters
            except (TypeError, ValueError):
                params = {}
            kw: dict[str, Any] = {}
            if "lauf" in params:
                kw["lauf"] = orbi_sitzung.neuer_lauf(fokus_thema=fokus, stt_ms=0)
            if "fokus_thema" in params:
                kw["fokus_thema"] = fokus
            orbi_sitzung.antworten(text, _sprechen, **kw)
            self.root.after(0, lambda: self._anruf_status_aktualisieren(sprach_agent.LiveAnrufZustand.HOEREN, "Orbi hört zu …"))
            self.root.after(0, self.laden_anstossen)

        threading.Thread(target=_arbeit, daemon=True).start()

    def live_schnellabfrage(self, kategorie: str) -> None:
        befehle = {
            "was_laeuft_wo": "Was läuft wo?",
            "blocker": "Welche Prüfungen und Blocker gibt es?",
            "quoten": "Wie stehen die Quoten und Antigravity?",
            "budgets": "Wie sind die Budgets?",
        }
        befehl = befehle.get(kategorie, "Was läuft wo?")
        self.sprach_eingabe_var.set(befehl)
        self.live_sprachbefehl_senden()

    def kosten_und_limits_dialog_oeffnen(self) -> None:
        """Kombinierter Dialog fuer Quoten, Limits, Antigravity & Projekt-Budgets."""
        top = tk.Toplevel(self.root)
        top.title("OrbitDesk – Quoten, Limits & Budgets")
        top.geometry("820x640")
        top.configure(background=st.GRUND)
        top.transient(self.root)

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="📊 Quoten, Limits & Multi-Modell Budgetverwaltung", style=st.TITEL).pack(anchor="w", pady=(0, 4))
        ttk.Label(frame, text="Zentrale Überwachung aller 4 Harnesses (Claude, Codex, Antigravity, Hermes) und Pay-per-Token Budgets.",
                  style=st.KARTE_GEDAEMPFT, wraplength=780).pack(anchor="w", pady=(0, 10))

        nb = ttk.Notebook(frame)
        nb.pack(fill="both", expand=True, pady=(0, 10))

        # Tab 1: Quoten & Limits
        tab1 = ttk.Frame(nb, padding=st.ABSTAND, style=st.KARTE)
        nb.add(tab1, text="Quoten & Multi-Modelle")

        from . import signale
        limits = signale.alle_limits_lesen()

        canvas1 = tk.Canvas(tab1, background=st.FLAECHE, highlightthickness=0, borderwidth=0)
        scroll1 = ttk.Scrollbar(tab1, orient="vertical", command=canvas1.yview)
        scrollable1 = ttk.Frame(canvas1, style=st.KARTE)
        scrollable1.bind("<Configure>", lambda e: canvas1.configure(scrollregion=canvas1.bbox("all")))
        canvas1.create_window((0, 0), window=scrollable1, anchor="nw")
        canvas1.configure(yscrollcommand=scroll1.set)
        canvas1.pack(side="left", fill="both", expand=True)
        scroll1.pack(side="right", fill="y")

        for lim in limits:
            k = ttk.LabelFrame(scrollable1, text=f" {lim.titel} ", padding=8)
            k.pack(fill="x", padx=6, pady=4)
            if lim.fehler:
                ttk.Label(k, text=f"Hinweis: {anzeige_text(lim.fehler)}", style=st.KARTE_GEDAEMPFT).pack(anchor="w", pady=(0, 4))
            else:
                fenster_namen = {f.name for f in lim.fenster}
                for f in lim.fenster:
                    # Das frühere „Gemini Woche“ entfällt, wenn die Wochenquote als „Argon Woche“ gemeldet wird
                    if f.name == "Gemini Woche" and "Argon Woche" in fenster_namen:
                        continue
                    b_row = ttk.Frame(k)
                    b_row.pack(fill="x", pady=2)
                    ttk.Label(b_row, text=anzeige_text(f.name), width=16, style=st.KARTE_LABEL).pack(side="left")
                    pb = ttk.Progressbar(b_row, orient="horizontal", mode="determinate", maximum=100, length=180)
                    pb.pack(side="left", padx=8)
                    if f.prozent is None:
                        pb.configure(value=0)
                        prozent_text = "unbekannt"
                    elif f.zurueckgesetzt:
                        pb.configure(value=0)
                        prozent_text = "neu, nicht gemessen"
                    else:
                        pb.configure(value=f.prozent)
                        prozent_text = f"{round(f.prozent)} %"
                    ttk.Label(b_row, text=prozent_text, width=18, style=st.KARTE_LABEL).pack(side="left")
            for dk, dv in lim.details.items():
                d_row = ttk.Frame(k)
                d_row.pack(fill="x", pady=1)
                ttk.Label(d_row, text=f"• {anzeige_text(str(dk))}:", width=22, style=st.KARTE_GEDAEMPFT).pack(side="left")
                ttk.Label(d_row, text=anzeige_text(str(dv)), style=st.KARTE_LABEL).pack(side="left")

        # Tab 2: Budgets & Kosten
        tab2 = ttk.Frame(nb, padding=st.ABSTAND, style=st.KARTE)
        nb.add(tab2, text="Budgets & Kosten")

        from . import kosten_budget
        kb_daten = kosten_budget.kosten_uebersicht()

        listbox2 = tk.Listbox(tab2, height=14, activestyle="none", relief="flat",
                              background=st.FLAECHE, foreground=st.TEXT, font=(self._schrift, 10))
        listbox2.pack(fill="both", expand=True, pady=(0, 10))
        if isinstance(kb_daten, dict):
            for th, b in kb_daten.items():
                warn = " ⚠️ BUDGET ERREICHT!" if b["kosten_usd"] >= b["budget_usd"] else ""
                listbox2.insert("end", f"Projekt: {th:<20} Verbraucht: ${b['kosten_usd']:.2f} von ${b['budget_usd']:.2f} Limit{warn}")
        else:
            for zeile in str(kb_daten).splitlines():
                listbox2.insert("end", zeile)

        btn_bar = ttk.Frame(frame, style=st.KARTE)
        btn_bar.pack(fill="x")
        ttk.Button(btn_bar, text="Schließen", style=st.KNOPF, command=top.destroy).pack(side="right")



    def staende_synchronisieren_klick(self) -> None:
        """Führt den Multi-Harness-Sync für alle Stände aus."""
        def aktion() -> um.Ergebnis:
            try:
                from . import alle
                bericht = alle.staende_synchronisieren()
                return um.Ergebnis(ok=True, text="Multi-Harness-Sync erfolgreich abgeschlossen.", bericht="\n".join(bericht.zeilen))
            except Exception as err:
                return um.Ergebnis(ok=False, text=f"Sync fehlgeschlagen ({type(err).__name__})", bericht=str(err))

        self._im_hintergrund(aktion)

    def web_oeffnen_klick(self) -> None:
        """#440: Webserver bei Bedarf starten und OrbitDesk Web (Leitwarte) angemeldet im Browser öffnen."""
        def aktion() -> um.Ergebnis:
            from . import leitwarte_start
            erg = leitwarte_start.oeffnen()
            return um.Ergebnis(ok=erg.ok, text=erg.text)

        self._im_hintergrund(aktion)

    def thema_loeschen_dialog_oeffnen(self) -> None:
        """Modaler Dialog zum vollständigen Entfernen eines Themas."""
        from tkinter import messagebox
        from . import assistent, modi, paare

        top = tk.Toplevel(self.root)
        top.title("OrbitDesk – Thema löschen")
        top.geometry("520x240")
        top.configure(background=st.GRUND)
        top.transient(self.root)
        top.resizable(False, False)
        top.grab_set()

        frame = ttk.Frame(top, padding=st.ABSTAND_GROSS, style=st.KARTE)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text="🗑 Thema vollständig entfernen", style=st.TITEL).pack(anchor="w", pady=(0, 6))
        ttk.Label(frame, text="Entfernt das Thema aus Paaren, Profil, Besitzdatei und Goals.", style=st.KARTE_GEDAEMPFT).pack(anchor="w", pady=(0, 10))

        themen_liste = sorted(set([p.thema for p in paare.lesen()] + list(modi.lesen().keys()))) or ["master-schalter-test"]
        w_var = tk.StringVar(value=themen_liste[0])

        box = ttk.Combobox(frame, textvariable=w_var, values=themen_liste, state="readonly", width=30)
        box.pack(anchor="w", pady=(0, 16))

        btn_bar = ttk.Frame(frame, style=st.KARTE)
        btn_bar.pack(fill="x")

        def _do_del():
            th = w_var.get()
            if messagebox.askyesno("Thema löschen", f"Möchtest du das Thema '{th}' wirklich vollständig entfernen?", parent=top):
                top.destroy()
                ok, msg = assistent.thema_vollstaendig_loeschen(th)
                self._status(msg, fehler=not ok)
                self.laden_anstossen()

        ttk.Button(btn_bar, text="🗑 Endgültig löschen", style=st.KNOPF_AKZENT, command=_do_del).pack(side="left", padx=(0, 8))
        ttk.Button(btn_bar, text="Abbrechen", style=st.KNOPF, command=top.destroy).pack(side="right")


def main() -> int:
    """Genau ein Fenster: eine zweite Instanz beendet sich still (Exit 0)."""
    with zustand.instanz_sperre(INSTANZ) as frei:
        if not frei:
            print("Die Übersicht läuft bereits – nichts neu gestartet.", file=sys.stderr)
            return 0
        try:
            root = tk.Tk()
        except tk.TclError as fehler:
            print(f"Fenster konnte nicht geöffnet werden ({type(fehler).__name__}).", file=sys.stderr)
            return 1
        app = Fenster(root)
        if "--live-anruf" in sys.argv:
            root.after(300, app.live_anruf_toggle)
        root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())


"""Desktop Decision Deck („Tinder-Prinzip“ für Agenten-Entscheidungen, Meilenstein M3c).

Zeigt offene Entscheidungskarten (`entscheidungen.offene_lesen(inkl_sensibel=False)`) nacheinander
in der OrbitDesk-Oberfläche an. Jede Karte stellt strukturiert `Was`, `Warum`, `Unverändert`,
`Risiko` und `Vorschlag` dar und lässt sich per Klick oder Tastenkürzel (`J`, `N`, `A`, `S`)
entscheiden oder nach hinten schieben.

Sicherheitsgrenzen:
- Sensible Themen bleiben in diesem Panel strikt ausgeblendet (`inkl_sensibel=False`).
- `kontext_ref` wird ausschließlich dann als klickbarer Link gerendert, wenn
  `entscheidungen.kontext_ref_ist_sicherer_link(ref)` `True` liefert (`https://github.com/...`).
- Die Best-Effort-Rückmeldung an den Absender-Chat (`entscheidungen.antwort_zustellen`) läuft
  im Hintergrund-Thread mit `try/except`, damit der Tk-Thread niemals blockiert oder abstürzt.
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import simpledialog, ttk
import webbrowser
from typing import Callable

from . import entscheidungen, uebersicht_stil as st

_RISIKO_FARBEN: dict[str, str] = {
    "Keins": "#2ea043",
    "Gering": "#3fb950",
    "Mittel": "#d29922",
    "Hoch": "#f85149",
}

_KATEGORIE_NAMEN: dict[str, str] = {
    "frage": "Frage",
    "vorschlag": "Vorschlag",
    "pr_bereit": "PR bereit",
    "uebergabe": "Übergabe",
    "goal_vorschlag": "Goal-Vorschlag",
}


class EntscheidungsDeckPanel(ttk.Frame):
    """Wiederverwendbares Decision-Deck-Panel für den Reiter `Entscheidungen (N)`."""

    def __init__(
        self,
        parent: tk.Misc,
        *,
        on_anzahl_geaendert: Callable[[int], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        feedback_abfragen: Callable[[entscheidungen.Entscheidungskarte], str | None] | None = None,
        link_oeffnen: Callable[[str], object] | None = None,
        zustellen_async: bool = True,
        pfad=None,
    ) -> None:
        super().__init__(parent, style=st.KARTE, padding=12)
        self._on_anzahl_geaendert = on_anzahl_geaendert
        self._on_status = on_status
        self._feedback_abfragen = feedback_abfragen
        self._link_oeffnen = link_oeffnen or webbrowser.open
        self._zustellen_async = zustellen_async
        self._pfad = pfad

        self._karten: list[entscheidungen.Entscheidungskarte] = []
        self._aktuell: entscheidungen.Entscheidungskarte | None = None
        self._aktueller_link: str | None = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)

        # Kopfleiste
        kopf = ttk.Frame(self, style=st.KARTE)
        kopf.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        kopf.columnconfigure(0, weight=1)

        self.kopf_titel = ttk.Label(kopf, text="Decision Deck · Offene Entscheidungen (0)", style=st.KARTE_TITEL)
        self.kopf_titel.grid(row=0, column=0, sticky="w")

        self.aktualisieren_knopf = ttk.Button(kopf, text="Aktualisieren", command=self.aktualisieren)
        self.aktualisieren_knopf.grid(row=0, column=1, sticky="e")

        # Kartenfläche
        self.karte_rahmen = ttk.Frame(self, style=st.KARTE, padding=14)
        self.karte_rahmen.grid(row=1, column=0, sticky="nsew")
        self.karte_rahmen.columnconfigure(0, weight=1)

        meta = ttk.Frame(self.karte_rahmen, style=st.KARTE)
        meta.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        meta.columnconfigure(0, weight=1)

        self.meta_label = ttk.Label(meta, text="", style=st.KARTE_TITEL)
        self.meta_label.grid(row=0, column=0, sticky="w")

        self.risiko_label = tk.Label(
            meta,
            text="",
            fg="#ffffff",
            bg="#30363d",
            padx=8,
            pady=2,
            font=("Segoe UI", 9, "bold"),
        )
        self.risiko_label.grid(row=0, column=1, sticky="e")

        self._feld_labels: dict[str, ttk.Label] = {}
        zeile = 1
        for schluessel, titel in (
            ("was", "Was"),
            ("warum", "Warum"),
            ("unveraendert", "Was bleibt unverändert"),
            ("vorschlag", "Vorschlag des Agenten"),
        ):
            ttk.Label(self.karte_rahmen, text=f"{titel}:", style=st.KARTE_TITEL).grid(
                row=zeile, column=0, sticky="w", pady=(6, 0)
            )
            zeile += 1
            wert_lbl = ttk.Label(self.karte_rahmen, text="", wraplength=760, justify="left", style=st.KARTE_LABEL)
            wert_lbl.grid(row=zeile, column=0, sticky="w", pady=(2, 4))
            self._feld_labels[schluessel] = wert_lbl
            zeile += 1

        self.kontext_label = tk.Label(
            self.karte_rahmen,
            text="",
            fg="#8b949e",
            bg=self._hintergrundfarbe(),
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.kontext_label.grid(row=zeile, column=0, sticky="w", pady=(8, 4))
        self.kontext_label.bind("<Button-1>", self._kontext_klick)

        # Leerzustand
        self.leer_label = ttk.Label(
            self,
            text="Alles entschieden — aktuell keine offenen Agenten-Fragen.",
            justify="center",
            style=st.KARTE_GEDAEMPFT,
        )

        # Aktionsleiste (Tinder-Knöpfe + Tastenkürzel)
        self.aktion_leiste = ttk.Frame(self, style=st.KARTE)
        self.aktion_leiste.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        for sp in range(4):
            self.aktion_leiste.columnconfigure(sp, weight=1)

        self.ja_knopf = ttk.Button(self.aktion_leiste, text="✓ Ja [J]", command=lambda: self.entscheiden("ja"))
        self.ja_knopf.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.nein_knopf = ttk.Button(self.aktion_leiste, text="✗ Nein [N]", command=lambda: self.entscheiden("nein"))
        self.nein_knopf.grid(row=0, column=1, sticky="ew", padx=6)

        self.anders_knopf = ttk.Button(
            self.aktion_leiste, text="✎ Anders … [A]", command=self.anders_entscheiden
        )
        self.anders_knopf.grid(row=0, column=2, sticky="ew", padx=6)

        self.spaeter_knopf = ttk.Button(
            self.aktion_leiste, text="⏭ Später [S]", command=self.spaeter_schieben
        )
        self.spaeter_knopf.grid(row=0, column=3, sticky="ew", padx=(6, 0))

        self.status_label = ttk.Label(self, text="", style=st.KARTE_GEDAEMPFT)
        self.status_label.grid(row=3, column=0, sticky="w", pady=(8, 0))

        self.aktualisieren()

    def _hintergrundfarbe(self) -> str:
        try:
            farbe = ttk.Style(self).lookup(st.KARTE, "background")
            if farbe:
                return str(farbe)
        except tk.TclError:
            pass
        return st.FLAECHE

    def _meldung(self, text: str) -> None:
        self.status_label.configure(text=text)
        if self._on_status is not None:
            self._on_status(text)

    def anzahl_offen(self) -> int:
        return len(self._karten)

    def aktuelle_karte(self) -> entscheidungen.Entscheidungskarte | None:
        return self._aktuell

    def aktualisieren(self) -> int:
        """Lädt offene nicht-sensible Karten frisch und aktualisiert die Ansicht."""
        try:
            self._karten = entscheidungen.offene_lesen(inkl_sensibel=False, pfad=self._pfad)
        except Exception as fehler:  # noqa: BLE001 - UI bleibt stabil
            self._karten = []
            self._meldung(f"Entscheidungen konnten nicht geladen werden ({type(fehler).__name__}).")
        anzahl = len(self._karten)
        try:
            self.kopf_titel.configure(text=f"Decision Deck · Offene Entscheidungen ({anzahl})")
            self._karte_anzeigen(self._karten[0] if self._karten else None)
        except Exception as fehler:  # noqa: BLE001 - UI bleibt stabil
            self._meldung(f"Karte konnte nicht gerendert werden ({type(fehler).__name__}).")
        if self._on_anzahl_geaendert is not None:
            try:
                self._on_anzahl_geaendert(anzahl)
            except Exception as fehler:  # noqa: BLE001 - Callback-Fehler fangen
                self._meldung(f"Zähler-Update fehlgeschlagen ({type(fehler).__name__}).")
        return anzahl

    def _karte_anzeigen(self, karte: entscheidungen.Entscheidungskarte | None) -> None:
        self._aktuell = karte
        self._aktueller_link = None
        if karte is None:
            self.karte_rahmen.grid_remove()
            self.leer_label.grid(row=1, column=0, sticky="nsew", pady=24)
            self._knoepfe_zustand(False)
            return

        self.leer_label.grid_remove()
        self.karte_rahmen.grid(row=1, column=0, sticky="nsew")
        self._knoepfe_zustand(True)

        kat_name = _KATEGORIE_NAMEN.get(karte.kategorie, karte.kategorie)
        absender = f" · von {karte.absender_werkzeug}" if karte.absender_werkzeug else ""
        self.meta_label.configure(text=f"{karte.thema} · {kat_name}{absender}")

        risiko_farbe = _RISIKO_FARBEN.get(karte.risiko, "#30363d")
        self.risiko_label.configure(text=f"Risiko: {karte.risiko}", bg=risiko_farbe)

        self._feld_labels["was"].configure(text=karte.was)
        self._feld_labels["warum"].configure(text=karte.warum)
        self._feld_labels["unveraendert"].configure(text=karte.unveraendert)
        self._feld_labels["vorschlag"].configure(text=karte.vorschlag)

        ref = (karte.kontext_ref or "").strip() if isinstance(karte.kontext_ref, str) else ""
        if not ref:
            self.kontext_label.configure(text="", fg="#8b949e", cursor="", font=("Segoe UI", 9))
        elif entscheidungen.kontext_ref_ist_sicherer_link(ref):
            self._aktueller_link = ref
            self.kontext_label.configure(
                text=f"GitHub-Kontext öffnen: {ref}",
                fg="#58a6ff",
                cursor="hand2",
                font=("Segoe UI", 9, "underline"),
            )
        else:
            # Nicht-whitelisted Kontext-Ref strikt als reinen Text darstellen (niemals klickbar!)
            self.kontext_label.configure(
                text=f"Kontext: {ref}",
                fg="#8b949e",
                cursor="",
                font=("Segoe UI", 9),
            )

    def _knoepfe_zustand(self, aktiv: bool) -> None:
        zustand = "normal" if aktiv else "disabled"
        for knopf in (self.ja_knopf, self.nein_knopf, self.anders_knopf, self.spaeter_knopf):
            knopf.configure(state=zustand)

    def _kontext_klick(self, _event=None) -> None:
        if self._aktueller_link and entscheidungen.kontext_ref_ist_sicherer_link(self._aktueller_link):
            try:
                self._link_oeffnen(self._aktueller_link)
            except Exception:  # noqa: BLE001 - Browserfehler fangen
                self._meldung("Link konnte nicht im Browser geöffnet werden.")

    def _antwort_im_hintergrund_zustellen(self, karte: entscheidungen.Entscheidungskarte) -> None:
        def _lauf() -> None:
            try:
                entscheidungen.antwort_zustellen(karte)
            except Exception:  # noqa: BLE001 - Best-Effort im Hintergrund
                pass

        if self._zustellen_async:
            threading.Thread(target=_lauf, daemon=True, name="orbitdesk-entscheidung-zustellung").start()
        else:
            _lauf()

    def entscheiden(self, entscheidung: str, *, feedback: str = "") -> bool:
        """Speichert `ja`, `nein` oder `anders` für die aktuelle Karte und zeigt die nächste."""
        karte = self._aktuell
        if karte is None:
            return False
        try:
            entschieden = entscheidungen.antworten(
                karte.karte_id,
                entscheidung,
                feedback=feedback,
                inkl_sensibel=False,
                pfad=self._pfad,
            )
        except (entscheidungen.EntscheidungFehler, OSError) as fehler:
            self._meldung(f"Entscheidung fehlgeschlagen: {fehler}")
            return False
        except Exception as fehler:  # noqa: BLE001 - Tk-Thread bleibt stabil
            self._meldung(f"Entscheidung fehlgeschlagen ({type(fehler).__name__}).")
            return False
        self._antwort_im_hintergrund_zustellen(entschieden)
        self._meldung(f"{entschieden.thema}: Entscheidung „{entschieden.entscheidung}“ gespeichert.")
        self.aktualisieren()
        return True

    def anders_entscheiden(self) -> bool:
        """Fragt Freitext-Feedback ab und speichert `anders` (Abbruch lässt Karte offen)."""
        karte = self._aktuell
        if karte is None:
            return False
        try:
            if self._feedback_abfragen is not None:
                text = self._feedback_abfragen(karte)
            else:
                text = simpledialog.askstring(
                    "Anders entscheiden",
                    f"Rückmeldung an den Agenten für „{karte.thema}“:",
                    parent=self,
                )
        except tk.TclError:
            self._meldung("Feedback-Dialog konnte nicht geöffnet werden.")
            return False
        if text is None or not text.strip():
            self._meldung("Abgebrochen – Karte bleibt offen.")
            return False
        return self.entscheiden("anders", feedback=text.strip())

    def spaeter_schieben(self) -> bool:
        """Schiebt die aktuelle Karte ans Stapelende (bleibt offen)."""
        karte = self._aktuell
        if karte is None:
            return False
        try:
            entscheidungen.spaeter(karte.karte_id, inkl_sensibel=False, pfad=self._pfad)
        except (entscheidungen.EntscheidungFehler, OSError) as fehler:
            self._meldung(f"Verschieben fehlgeschlagen: {fehler}")
            return False
        except Exception as fehler:  # noqa: BLE001 - Tk-Thread bleibt stabil
            self._meldung(f"Verschieben fehlgeschlagen ({type(fehler).__name__}).")
            return False
        self._meldung(f"{karte.thema}: nach hinten geschoben (bleibt offen).")
        self.aktualisieren()
        return True

    def tastenkuerzel_verarbeiten(self, taste: str) -> bool:
        """Verarbeitet `j`, `n`, `a`, `s` (case-insensitive), wenn eine Karte aktiv ist."""
        if self._aktuell is None:
            return False
        k = (taste or "").strip().lower()
        if k == "j":
            return self.entscheiden("ja")
        if k == "n":
            return self.entscheiden("nein")
        if k == "a":
            return self.anders_entscheiden()
        if k == "s":
            return self.spaeter_schieben()
        return False

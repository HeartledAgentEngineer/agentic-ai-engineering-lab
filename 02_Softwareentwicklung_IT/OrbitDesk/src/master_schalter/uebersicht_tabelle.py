"""Lesende Themenübersicht mit einem Editor für die ausgewählte Zeile."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from dataclasses import dataclass, field
from typing import Callable

from . import anzeige, pruefer_wahl, rollen_anzeige, uebersicht_modell as um, uebersicht_stil as st
from .github_workflow import IssueBezug
from .uebersicht_entwurf import EntwurfsVerwaltung

FELDER = ("master", "pruefer", "ausfuehrer", "modell", "arbeitsweise", "auto")
SPALTEN = (
    ("thema", "Thema", 150), ("status", "Aktivität", 165), ("besitz", "Aktueller Master", 125),
    ("pruefer", "Prüfer und Modell", 185), ("ausfuehrer", "Ausführer", 110),
    ("modell", "Ausführermodell", 145), ("issue", "GitHub-Issue", 110), ("auto", "Automatik", 105),
)
FELD_TITEL = {
    "master": "Master-Regel", "pruefer": "Prüfer", "ausfuehrer": "Ausführer",
    "modell": "Ausführermodell", "arbeitsweise": "Arbeitsweise", "auto": "Auto-Freigabe",
}
ISSUE_STATUS = {"OPEN": "Offen", "CLOSED": "Geschlossen"}


@dataclass
class ThemaZeilenWidgets:
    thema: str
    frame: ttk.Frame
    felder: dict[str, ttk.Combobox] = field(default_factory=dict)
    details: ttk.Label | None = None
    werte: dict[str, tuple[str | bool | None, ...]] = field(default_factory=dict)
    modell_liste: um.ModellListe | None = None
    aktion_knopf: ttk.Button | None = None
    goal_knopf: ttk.Button | None = None


class ThemenTabelle(ttk.Frame):
    """Statuswerte bleiben sichtbar, Eingaben sind an genau ein Thema gebunden."""

    def __init__(self, master: tk.Misc, *, aendern: Callable[[str, str, str | bool | None], None],
                 uebergabe_anfordern: Callable[[str, str, str], None] | None = None,
                 goal_oeffnen: Callable[[str], None] | None = None,
                 entwurf_speichern: Callable[[], None] | None = None,
                 workflow_oeffnen: Callable[[], None] | None = None, **kwargs) -> None:
        super().__init__(master, **kwargs)
        self._aendern = aendern
        self._uebergabe_anfordern = uebergabe_anfordern
        self._goal_oeffnen = goal_oeffnen
        self._entwurf_speichern = entwurf_speichern
        self.zeilen: dict[str, ThemaZeilenWidgets] = {}
        self._issue_bezuege: dict[str, IssueBezug] = {}
        self._letzte_zeilen: tuple[um.ThemaZeile, ...] = ()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(0, weight=1)
        self.uebersicht = ttk.Treeview(self, columns=tuple(sp[0] for sp in SPALTEN), show="headings",
                                      selectmode="browse", height=7, style=st.TABELLE)
        self.uebersicht.grid(row=0, column=0, sticky="nsew")
        for id_, titel, breite in SPALTEN:
            self.uebersicht.heading(id_, text=titel, anchor="w")
            self.uebersicht.column(id_, width=breite, minwidth=breite, stretch=False)
        self.ybar = ttk.Scrollbar(self, orient="vertical", command=self.uebersicht.yview)
        self.ybar.grid(row=0, column=1, sticky="ns")
        self.xbar = ttk.Scrollbar(self, orient="horizontal", command=self.uebersicht.xview)
        self.xbar.grid(row=1, column=0, sticky="ew")
        self.uebersicht.configure(yscrollcommand=self.ybar.set, xscrollcommand=self.xbar.set)
        self.uebersicht.bind("<<TreeviewSelect>>", self._thema_gewaehlt)

        kopf = ttk.Frame(self, padding=(0, 8, 0, 0))
        kopf.grid(row=2, column=0, sticky="ew")
        self._detail_titel = ttk.Label(kopf, text="Thema auswählen, um die Einstellungen zu öffnen",
                                       style=st.KARTE_GEDAEMPFT)
        self._detail_titel.pack(side="left")
        self.zur_liste_knopf = ttk.Button(
            kopf, text="Zur Themenliste", style=st.KNOPF_KLEIN, command=self._zur_themenliste,
        )
        if workflow_oeffnen is not None:
            ttk.Button(kopf, text="Issues und Worktrees …", style=st.KNOPF_KLEIN,
                       command=workflow_oeffnen).pack(side="right")
        self.canvas = tk.Canvas(self, background=st.FLAECHE, highlightthickness=0, borderwidth=0)
        self.canvas.grid(row=3, column=0, sticky="ew")
        self.inhalt = ttk.Frame(self.canvas)
        self.inhalt.columnconfigure(0, weight=1)
        self._fenster = self.canvas.create_window((0, 0), window=self.inhalt, anchor="nw")
        self.inhalt.bind("<Configure>", self._editor_hoehe)
        self.canvas.bind("<Configure>", lambda event: self.canvas.itemconfigure(self._fenster, width=event.width))
        self.canvas.grid_remove()

    def _editor_hoehe(self, event: tk.Event) -> None:
        self.canvas.configure(height=event.height)

    def _zur_themenliste(self) -> None:
        auswahl = self.uebersicht.selection()
        if auswahl:
            self.uebersicht.selection_remove(*auswahl)
        self._thema_gewaehlt()
        self.uebersicht.focus_set()

    def _thema_gewaehlt(self, _event=None) -> None:
        auswahl = self.uebersicht.selection()
        thema = auswahl[0] if auswahl else ""
        for name, zeile in self.zeilen.items():
            if name == thema:
                zeile.frame.grid()
            else:
                zeile.frame.grid_remove()
        if thema in self.zeilen:
            issue = self._issue_bezuege.get(thema)
            bezug = f" · {issue.repo}#{issue.nummer}" if issue else ""
            self._detail_titel.configure(text=f"Einstellungen für {thema}{bezug}")
            if not self.zur_liste_knopf.winfo_manager():
                self.zur_liste_knopf.pack(side="left", before=self._detail_titel, padx=(0, 8))
            self.canvas.grid()
        else:
            self.zur_liste_knopf.pack_forget()
            self._detail_titel.configure(text="Thema auswählen, um die Einstellungen zu öffnen")
            self.canvas.grid_remove()

    def issue_zuordnungen_anwenden(self, bezuege: dict[str, IssueBezug]) -> None:
        if bezuege != self._issue_bezuege:
            self._issue_bezuege = bezuege
            self._statuszeilen(self._letzte_zeilen)
            self._thema_gewaehlt()

    def _statuszeilen(self, zeilen: tuple[um.ThemaZeile, ...]) -> None:
        ids = set(self.uebersicht.get_children())
        for index, zeile in enumerate(zeilen):
            issue = self._issue_bezuege.get(zeile.thema)
            issue_text = "—"
            if issue:
                status = ISSUE_STATUS.get(issue.status, "Status unbekannt")
                issue_text = f"#{issue.nummer} · {status}"
            besitz = (rollen_anzeige.FAMILIEN.get(zeile.besitz, zeile.besitz)
                      if zeile.besitz_bestaetigt else "Nicht bestätigt")
            ausfuehrer, _, modell = zeile.ausfuehrer.partition(" · ")
            if ausfuehrer.startswith("Workflow → "):
                ausfuehrer, _, modell = ausfuehrer.partition(" → ")
                if " / " not in modell:
                    familie, aufgeloest = rollen_anzeige._familie_modell(modell)
                    if familie is not None:
                        ausfuehrer, modell = f"{rollen_anzeige.FAMILIEN[familie]} · Matrix", aufgeloest
            werte = (zeile.thema, zeile.aktivitaet, besitz, zeile.pruefer, ausfuehrer,
                     modell or "—", issue_text, self._auto_text(zeile))
            if zeile.thema in ids:
                ids.remove(zeile.thema)
                self.uebersicht.item(zeile.thema, values=werte)
                self.uebersicht.move(zeile.thema, "", index)
            else:
                self.uebersicht.insert("", index, iid=zeile.thema, values=werte)
        if ids:
            self.uebersicht.delete(*ids)

    @staticmethod
    def _auto_text(zeile: um.ThemaZeile) -> str:
        punkt = "●" if zeile.auto_zustand in (anzeige.AUTO_WIRKSAM, anzeige.AUTO_WARTET) else "○"
        return f"{punkt} {zeile.auto}"

    @staticmethod
    def _werte(zeile: um.ThemaZeile, kataloge: tuple[um.KatalogAnsicht, ...]) -> dict[str, tuple[tuple[str, ...], tuple[str | bool | None, ...], str, bool]]:
        ml = um.modell_liste(zeile, kataloge)
        katalog = next((k for k in kataloge if k.anbieter == zeile.worker_wert), None)
        if zeile.worker_wert in ("claude", "codex"):
            gueltig = {kennung for kennung, _ in katalog.modelle} if katalog and katalog.geprueft else set()
            eintraege = tuple((text, wert) for text, wert in ml.eintraege
                              if wert is None or wert in gueltig)
        else:
            eintraege = ml.eintraege
        modelle = tuple(text for text, _ in eintraege)
        modellwerte = tuple(wert for _, wert in eintraege)
        # Pruefer: alle Harnesse + verfuegbare Modelle aus den Katalogen
        pruefer_eintraege = um.pruefer_liste(zeile, kataloge)
        pruefer_texte = [text for text, _ in pruefer_eintraege]
        pruefer_werte = tuple(wert for _, wert in pruefer_eintraege)
        pruefer_aktuell = next(
            (text for text, wert in pruefer_eintraege if wert == zeile.pruefer_wert),
            pruefer_wahl.anzeige_name(zeile.pruefer_wert),
        )
        if getattr(zeile, "pruefer", "") and zeile.pruefer not in ("Automatisch", "automatisch"):
            if zeile.pruefer_wert == "automatisch":
                pruefer_label = f"Auto ({zeile.pruefer})"
                pruefer_aktuell = pruefer_label
                if "Automatisch" in pruefer_texte:
                    pruefer_texte[pruefer_texte.index("Automatisch")] = pruefer_label
                elif pruefer_label not in pruefer_texte:
                    pruefer_texte.insert(0, pruefer_label)

        # Ausfuehrer: zeige konkreten Worker / Modell
        ausfuehrer_aktuell = um.AUSFUEHRER_TEXTE.get(zeile.worker_wert, zeile.worker_wert)
        ausfuehrer_texte = list(um.AUSFUEHRER_TEXTE[v] for v in um.AUSFUEHRER_WERTE)
        if getattr(zeile, "ausfuehrer", "") and zeile.ausfuehrer not in ("Workflow", "workflow"):
            if zeile.worker_wert == "workflow":
                wf_label = zeile.ausfuehrer if zeile.ausfuehrer.startswith("Workflow") else f"Workflow ({zeile.ausfuehrer})"
                ausfuehrer_aktuell = wf_label
                if "Workflow" in ausfuehrer_texte:
                    ausfuehrer_texte[ausfuehrer_texte.index("Workflow")] = wf_label
                elif wf_label not in ausfuehrer_texte:
                    ausfuehrer_texte.insert(0, wf_label)

        return {
            "master": (tuple(um.MASTER_TEXTE[v] for v in um.MASTER_WERTE), um.MASTER_WERTE, um.MASTER_TEXTE.get(zeile.master_wert, zeile.master_wert), False),
            "pruefer": (tuple(pruefer_texte), pruefer_werte, pruefer_aktuell, False),
            "ausfuehrer": (tuple(ausfuehrer_texte), um.AUSFUEHRER_WERTE, ausfuehrer_aktuell, False),
            "modell": (modelle, modellwerte, ml.aktuell, ml.gesperrt),
            "arbeitsweise": (tuple(um.ARBEITSWEISE_TEXTE[v] for v in um.ARBEITSWEISE_WERTE), um.ARBEITSWEISE_WERTE, um.ARBEITSWEISE_TEXTE.get(zeile.arbeitsweise, zeile.arbeitsweise), False),
            "auto": (tuple(um.AUTO_TEXTE[v] for v in um.AUTO_WERTE), um.AUTO_WERTE, um.AUTO_TEXTE.get(zeile.paar_aktiv, ""), zeile.paar_aktiv is None),
        }

    def aktualisieren(self, snap: um.Uebersicht, *, entwuerfe: EntwurfsVerwaltung,
                      beschaeftigt: bool = False) -> None:
        self._letzte_zeilen = snap.themen
        self._statuszeilen(snap.themen)
        vorhanden = {t.thema for t in snap.themen}
        for thema in tuple(self.zeilen):
            if thema not in vorhanden:
                self.zeilen.pop(thema).frame.destroy()
        for zeile in snap.themen:
            row = self.zeilen.get(zeile.thema)
            if row is None:
                frame = ttk.Frame(self.inhalt)
                row = ThemaZeilenWidgets(zeile.thema, frame)
                row.frame.grid(row=0, column=0, sticky="ew")
                for spalte in range(3):
                    frame.columnconfigure(spalte, weight=1, uniform="feld")
                for index, feld in enumerate(FELDER):
                    block, spalte = divmod(index, 3)
                    ttk.Label(frame, text=FELD_TITEL[feld], anchor="w").grid(
                        row=block * 2, column=spalte, sticky="ew", padx=2,
                    )
                    box = ttk.Combobox(frame, style=st.KOMBI, state="disabled", width=20)
                    box.grid(row=block * 2 + 1, column=spalte, sticky="ew", padx=2, pady=(2, 5))
                    box.bind("<<ComboboxSelected>>", lambda event, k=feld, r=row: self._auswahl(r, k, event.widget))
                    row.felder[feld] = box

                btn = ttk.Button(frame, text="—", style=st.KNOPF_KLEIN, state="disabled")
                btn.grid(row=4, column=0, sticky="w", padx=2, pady=2)
                row.aktion_knopf = btn
                btn_goal = ttk.Button(frame, text="Goal …", style=st.KNOPF_KLEIN,
                                      command=lambda t=zeile.thema: self._goal_klick(t))
                btn_goal.grid(row=4, column=1, sticky="w", padx=2, pady=2)
                row.goal_knopf = btn_goal
                row.details = ttk.Label(frame, anchor="w", wraplength=770)
                row.details.grid(row=5, column=0, columnspan=3, sticky="ew")
                self.zeilen[zeile.thema] = row
            gewuenscht = entwuerfe.zeile(zeile.thema)
            einstellungen = self._werte(gewuenscht, snap.kataloge)
            row.modell_liste = um.modell_liste(gewuenscht, snap.kataloge)
            assert row.details is not None
            warnungen = []
            if zeile.pruefer_warnung:
                warnungen.append("Achtung: gleiche Prüferfamilie wie Master")
            if zeile.auto_zustand == anzeige.AUTO_WARTET:
                warnungen.append("Auto-Freigabe aktiv, derzeit nicht wirksam")
            if row.modell_liste and row.modell_liste.hinweis:
                warnungen.append(row.modell_liste.hinweis)
            if thema_wechselt := (zeile.thema in getattr(snap, "wechsel_themen", ())):
                warnungen.append("Wechsel läuft – wartet auf Abschluss")
            if not getattr(snap, "wechsel_pruefbar", False):
                warnungen.append("Wechselstatus nicht prüfbar – Auswahl gesperrt")
            if zeile.wartet_auf:
                warnungen.append(zeile.wartet_auf)
            if zeile.gebundene_chats:
                chat_teile = [
                    f"{w} · {z} ({t})" if t else f"{w} · {z}"
                    for w, z, t in zeile.gebundene_chats
                ]
                warnungen.append("Gebundene Chats: " + ", ".join(chat_teile))
            row.details.configure(text=" · ".join((self._auto_text(zeile), *warnungen)),
                                  style=st.KARTE_GEDAEMPFT)
            row.details.grid()
            for feld in FELDER:
                texte, werte, aktuell, gesperrt = einstellungen[feld]
                box = row.felder[feld]
                offen = box.focus_get() is box
                if not offen:
                    box.configure(values=texte)
                    box.set(aktuell)
                    row.werte[feld] = werte
                elif tuple(box.cget("values")) != texte:
                    # Ein offenes Menü kann keine neuen Indizes bekommen: bis zum nächsten sicheren Refresh sperren.
                    box.configure(state="disabled")
                erlaubt = (snap.schreiben and getattr(snap, "wechsel_pruefbar", False)
                           and not thema_wechselt and not beschaeftigt and not gesperrt)
                if not offen or tuple(box.cget("values")) == texte:
                    box.configure(state="readonly" if erlaubt else "disabled")
            if row.aktion_knopf is not None:
                master_neu = gewuenscht.master_wert
                master_alt = zeile.master_wert
                hat_entwurf = any(a.thema == zeile.thema for a in entwuerfe.aenderungen())
                if master_neu != master_alt and snap.schreiben and not beschaeftigt and not thema_wechselt:
                    row.aktion_knopf.configure(
                        text="Übergabe …", state="normal", style=st.KNOPF_AKZENT,
                        command=lambda t=zeile.thema, a=master_alt, n=master_neu: self._uebergabe_klick(t, a, n))
                elif hat_entwurf and snap.schreiben and not beschaeftigt and not thema_wechselt and self._entwurf_speichern:
                    row.aktion_knopf.configure(
                        text="Speichern …", state="normal", style=st.KNOPF_AKZENT,
                        command=self._speichern_klick)
                else:
                    row.aktion_knopf.configure(text="—", state="disabled", style=st.KNOPF_KLEIN, command=lambda: None)
            if row.goal_knopf is not None:
                if zeile.goal_titel:
                    kurztitel = zeile.goal_titel[:14] + "…" if len(zeile.goal_titel) > 15 else zeile.goal_titel
                    row.goal_knopf.configure(text=f"🎯 v{zeile.goal_version}: {kurztitel}",
                                             state="normal", command=lambda t=zeile.thema: self._goal_klick(t))
                else:
                    row.goal_knopf.configure(text="🎯 Goal anlegen …", state="normal",
                                             command=lambda t=zeile.thema: self._goal_klick(t))
        self._thema_gewaehlt()

    def _auswahl(self, row: ThemaZeilenWidgets, feld: str, box: ttk.Combobox) -> None:
        if row.thema not in self.zeilen or box.current() < 0:
            return
        werte = row.werte.get(feld, ())
        index = box.current()
        if index >= len(werte):
            return
        wert = werte[index]
        self._aendern(row.thema, feld, wert)

    def _uebergabe_klick(self, thema: str, alt: str, neu: str) -> None:
        if self._uebergabe_anfordern:
            self._uebergabe_anfordern(thema, alt, neu)

    def _goal_klick(self, thema: str) -> None:
        if self._goal_oeffnen:
            self._goal_oeffnen(thema)

    def _speichern_klick(self) -> None:
        if self._entwurf_speichern:
            self._entwurf_speichern()

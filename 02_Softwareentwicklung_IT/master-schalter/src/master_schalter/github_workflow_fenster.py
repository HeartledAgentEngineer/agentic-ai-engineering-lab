"""Lesende GitHub-Tafel im OrbitDesk-Fensterstil (wiederverwendbares Panel + Toplevel-Fenster)."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
from threading import Thread
import tkinter as tk
from tkinter import ttk
from typing import Callable
import webbrowser

from . import github_workflow as wf, uebersicht_stil as st, uebergabe

ABFRAGE_INTERVALL_MS = 120_000
_STATUS = {"OPEN": "Offen", "CLOSED": "Geschlossen", "DRAFT": "Entwurf", "MERGED": "Gemergt"}


def _zeit(text: str) -> str:
    if not text:
        return "—"
    try:
        zeit = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return zeit.astimezone().strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return "—"


def _laden() -> wf.Stand:
    return wf.aufnahme(uebergabe.haupt_wurzel(uebergabe.repo_wurzel()))


def _nummern(nummern) -> str:
    return ", ".join(f"#{nr}" for nr in nummern) or "—"


class WorkflowPanel(ttk.Frame):
    """Wiederverwendbare GitHub-/Worktree-Tafel (lädt strikt asynchron über Hintergrund-Thread + Queue)."""

    def __init__(self, eltern: tk.Misc, *, laden: Callable[[], wf.Stand] = _laden,
                 themen_laden: Callable[[], tuple[str, ...]] = lambda: (),
                 starten: bool = True) -> None:
        super().__init__(eltern, padding=st.ABSTAND_GROSS, style=st.KARTE)
        self._laden = laden
        self._themen_laden = themen_laden
        self._stand: wf.Stand | None = None
        self._poll_id: str | None = None
        self._auto_id: str | None = None
        self._geladen = False
        self._antwort: Queue[wf.Stand | None] = Queue()
        self._links: dict[tuple[ttk.Treeview, str], str] = {}

        kopf = ttk.Frame(self, style=st.KARTE)
        kopf.pack(fill="x", pady=(0, 8))
        self.titel = tk.StringVar(master=self, value="GitHub-Workflow")
        ttk.Label(kopf, textvariable=self.titel, style=st.KARTE_TITEL).pack(side="left")
        self.aktualisieren = ttk.Button(kopf, text="Aktualisieren", style=st.KNOPF, command=self.neu_laden)
        self.aktualisieren.pack(side="right")
        self.zuweisen = ttk.Button(kopf, text="Thema zuweisen", style=st.KNOPF,
                                   command=self.thema_zuweisen)
        self.zuweisen.pack(side="right", padx=(0, 8))
        self.info = tk.StringVar(master=self, value="Noch keine Abfrage")
        ttk.Label(self, textvariable=self.info, style=st.KARTE_GEDAEMPFT,
                  wraplength=720, justify="left").pack(fill="x", pady=(0, 8))

        self.reiter = ttk.Notebook(self)
        self.reiter.pack(fill="both", expand=True)
        self.issues = self._tabelle("Issues", (
            ("Issue", 68), ("Status", 96), ("Titel", 300), ("Zugewiesen", 130),
            ("Pull Requests", 110), ("Erstellt", 145), ("Geschlossen / aktualisiert", 154),
        ))
        self.prs = self._tabelle("Pull Requests", (
            ("PR", 64), ("Status", 128), ("Titel", 235), ("Branch → Ziel", 230),
            ("Issues", 88), ("Autor", 100), ("Zeitpunkt", 142),
        ))
        self.git = self._tabelle("Branches & Worktrees", (
            ("Art", 87), ("Name / Arbeitsordner", 390), ("Branch", 162),
            ("Status", 198), ("Pull Requests", 110),
        ))
        self.aufraeumen = self._tabelle("Aufräumverlauf", (
            ("Beobachtet", 145), ("Entfernt", 125), ("Name / Arbeitsordner", 430), ("PR nach main", 145),
        ))
        self.bind("<Destroy>", self._bei_destroy, add="+")
        if starten:
            self.neu_laden()

    def _bei_destroy(self, event: tk.Event) -> None:
        if event.widget is self:
            self.stoppen()

    def _tabelle(self, titel: str, spalten: tuple[tuple[str, int], ...]) -> ttk.Treeview:
        tab = ttk.Frame(self.reiter, padding=st.ABSTAND, style=st.KARTE)
        tab.rowconfigure(0, weight=1)
        tab.columnconfigure(0, weight=1)
        self.reiter.add(tab, text=titel)
        namen = tuple(str(i) for i in range(len(spalten)))
        ansicht = ttk.Treeview(tab, columns=namen, show="headings", selectmode="browse", style=st.TABELLE)
        for name, (label, breite) in zip(namen, spalten):
            ansicht.heading(name, text=label, anchor="w")
            ansicht.column(name, width=breite, minwidth=breite // 2, stretch=False)
        vertikal = ttk.Scrollbar(tab, orient="vertical", command=ansicht.yview)
        horizontal = ttk.Scrollbar(tab, orient="horizontal", command=ansicht.xview)
        ansicht.configure(yscrollcommand=vertikal.set, xscrollcommand=horizontal.set)
        ansicht.grid(row=0, column=0, sticky="nsew")
        vertikal.grid(row=0, column=1, sticky="ns")
        horizontal.grid(row=1, column=0, sticky="ew")
        ansicht.bind("<Double-1>", lambda e: self._link_oeffnen(ansicht, ansicht.identify_row(e.y)))
        ansicht.bind("<Return>", lambda _e: self._link_oeffnen(ansicht, ansicht.focus()))
        return ansicht

    def _zeile(self, tabelle: ttk.Treeview, werte: tuple, link: str = "") -> None:
        zeile = tabelle.insert("", "end", values=werte)
        if link:
            self._links[tabelle, zeile] = link

    def _link_oeffnen(self, ansicht: ttk.Treeview, zeile: str) -> None:
        if url := self._links.get((ansicht, zeile)):
            webbrowser.open(url)

    def stoppen(self) -> None:
        for attr in ("_poll_id", "_auto_id"):
            id_ = getattr(self, attr, None)
            if id_ is not None:
                try:
                    self.after_cancel(id_)
                except tk.TclError:
                    pass
                setattr(self, attr, None)

    def bei_erstem_oeffnen_laden(self) -> None:
        """Startet genau einmal asynchrones Laden, wenn der eingebettete Reiter erstmals geöffnet wird."""
        if not self._geladen and self._poll_id is None:
            self._geladen = True
            self.neu_laden()

    def neu_laden(self) -> None:
        if self._poll_id is not None:
            return
        self._geladen = True
        if self._auto_id is not None:
            self.after_cancel(self._auto_id)
            self._auto_id = None
        self.aktualisieren.state(["disabled"])
        self.info.set("Lese GitHub und die lokalen Git-Arbeitsordner …")

        def laden() -> None:
            try:
                self._antwort.put(self._laden())
            except Exception:  # jeder Fehler im Ladefaden muss die Oberfläche freigeben (#230)
                self._antwort.put(None)

        Thread(target=laden, daemon=True).start()
        self._poll_id = self.after(100, self._abholen)

    def _abholen(self) -> None:
        try:
            stand = self._antwort.get_nowait()
        except Empty:
            self._poll_id = self.after(100, self._abholen)
            return
        self._poll_id = None
        self._auto_id = self.after(ABFRAGE_INTERVALL_MS, self.neu_laden)
        self.aktualisieren.state(["!disabled"])
        if stand is None:
            self.info.set("Workflow konnte nicht gelesen werden. Die vorherige Anzeige bleibt sichtbar.")
            return
        self.anzeigen(stand)

    def anzeigen(self, stand: wf.Stand) -> None:
        self._stand = stand
        self._links.clear()
        for tabelle in (self.issues, self.prs, self.git, self.aufraeumen):
            tabelle.delete(*tabelle.get_children())
        self.titel.set(
            f"GitHub-Workflow · {stand.repo}" if stand.repo else "GitHub-Workflow",
        )
        self.info.set(" · ".join((f"Stand {_zeit(stand.zeit)}", *stand.fehler)))
        basis = f"https://github.com/{stand.repo}/" if stand.repo else ""
        prs = stand.prs or ()
        issue_bezug: dict[int, list[int]] = {}
        branch_bezug: dict[str, list[wf.PullRequest]] = {}
        for pr in prs:
            for nr in pr.issues:
                issue_bezug.setdefault(nr, []).append(pr.nummer)
            if pr.branch and not pr.gabel:
                branch_bezug.setdefault(pr.branch, []).append(pr)

        for i in sorted(stand.issues or (), key=lambda i: (i.status == "OPEN", i.zeit), reverse=True):
            self._zeile(self.issues, (f"#{i.nummer}", _STATUS.get(i.status, i.status), i.titel,
                                      ", ".join(i.zugewiesen) or "—", _nummern(issue_bezug.get(i.nummer, ())),
                                      _zeit(i.erstellt), _zeit(i.zeit)), f"{basis}issues/{i.nummer}" if basis else "")
        for p in sorted(prs, key=lambda p: (p.status in ("OPEN", "DRAFT"), p.zeit), reverse=True):
            status = "In main gemergt" if p.status == "MERGED" and p.ziel == "main" else _STATUS.get(p.status, p.status)
            self._zeile(self.prs, (f"#{p.nummer}", status, p.titel, f"{p.branch} → {p.ziel}",
                                   _nummern(p.issues), p.autor or "—", _zeit(p.zeit)),
                        f"{basis}pull/{p.nummer}" if basis else "")

        for w in stand.worktrees or ():
            aktivitaet = {True: "Lokale Änderungen", False: "Keine lokalen Änderungen"}.get(w.lokale_aenderungen, "")
            self._zeile(self.git, ("Worktree", str(Path(w.pfad)), w.branch or "—",
                                   " · ".join(filter(None, (aktivitaet, w.hinweis))) or "Status unbekannt",
                                   _nummern(p.nummer for p in branch_bezug.get(w.branch, ()))))
        lokal, remote = set(stand.lokale_branches or ()), set(stand.remote_branches or ())
        for branch in sorted(lokal | remote, key=str.casefold):
            am_pc = "Lokal" if branch in lokal else "Lokal unbekannt" if stand.lokale_branches is None else ""
            auf_github = "GitHub" if branch in remote else "GitHub unbekannt" if stand.remote_branches is None else ""
            self._zeile(self.git, ("Branch", branch, "—", " + ".join(filter(None, (am_pc, auf_github))),
                                   _nummern(p.nummer for p in branch_bezug.get(branch, ()))))

        for e in stand.abgaenge:
            verknuepft = branch_bezug.get(e.branch or e.name, ())
            pr = _nummern(p.nummer for p in verknuepft if p.status == "MERGED" and p.ziel == "main")
            self._zeile(self.aufraeumen, (_zeit(e.beobachtet), e.art, e.name, pr))

    def thema_zuweisen(self) -> None:
        """Ordnet das ausgewählte, aktuell geladene Issue einem lokalen Thema zu."""
        auswahl = self.issues.selection()
        stand = self._stand
        if not auswahl or stand is None or not stand.repo:
            self.info.set("Bitte zuerst ein Issue aus dem aktuellen Repository auswählen.")
            return
        try:
            nummer = int(str(self.issues.item(auswahl[0], "values")[0]).removeprefix("#"))
            themen = tuple(x for x in self._themen_laden() if isinstance(x, str) and x.strip())
        except (IndexError, ValueError, OSError):
            self.info.set("Themen oder ausgewähltes Issue konnten nicht gelesen werden.")
            return
        if not themen:
            self.info.set("Es sind keine Themen für die Zuordnung verfügbar.")
            return

        ober = self.winfo_toplevel()
        dialog = tk.Toplevel(ober)
        dialog.title("Thema zuweisen")
        dialog.transient(ober)
        dialog.grab_set()
        rahmen = ttk.Frame(dialog, padding=st.ABSTAND_GROSS, style=st.KARTE)
        rahmen.pack(fill="both", expand=True)
        ttk.Label(rahmen, text=f"Issue #{nummer} · {stand.repo}", style=st.KARTE_TITEL).pack(anchor="w")
        thema = tk.StringVar(master=dialog, value=themen[0])
        ttk.Combobox(rahmen, textvariable=thema, values=themen, state="readonly", width=42).pack(
            fill="x", pady=st.ABSTAND,
        )

        def speichern() -> None:
            try:
                aktuell = self._stand
                wf.issue_zuordnen(thema.get(), stand.repo or "", nummer,
                                  issues=stand.issues or (), repo_aktuell=(aktuell.repo or "") if aktuell else "",
                                  stand_zeit=stand.zeit)
            except (OSError, ValueError) as fehler:
                self.info.set(f"Zuordnung konnte nicht gespeichert werden: {fehler}")
                return
            self.info.set(f"Thema {thema.get()} ist lokal Issue #{nummer} zugeordnet.")
            dialog.destroy()

        ttk.Button(rahmen, text="Zuordnen", style=st.KNOPF, command=speichern).pack(anchor="e")


class WorkflowFenster:
    """Dünner Toplevel-Wrapper um `WorkflowPanel` (100 % abwärtskompatibel zu bestehenden Aufrufern/Tests)."""

    def __init__(self, eltern: tk.Misc, *, laden: Callable[[], wf.Stand] = _laden,
                 themen_laden: Callable[[], tuple[str, ...]] = lambda: (),
                 starten: bool = True) -> None:
        self.fenster = tk.Toplevel(eltern)
        self.fenster.title("OrbitDesk · GitHub-Workflow")
        self.fenster.geometry("1160x660")
        self.fenster.minsize(760, 420)
        self.fenster.configure(background=st.GRUND)
        self.fenster.protocol("WM_DELETE_WINDOW", self.schliessen)
        self.panel = WorkflowPanel(self.fenster, laden=laden, themen_laden=themen_laden, starten=starten)
        self.panel.pack(fill="both", expand=True)

        # Öffentliche Attribute direkt delegieren
        self.titel = self.panel.titel
        self.aktualisieren = self.panel.aktualisieren
        self.zuweisen = self.panel.zuweisen
        self.info = self.panel.info
        self.reiter = self.panel.reiter
        self.issues = self.panel.issues
        self.prs = self.panel.prs
        self.git = self.panel.git
        self.aufraeumen = self.panel.aufraeumen
        self._links = self.panel._links

    @property
    def _poll_id(self) -> str | None:
        return self.panel._poll_id

    @_poll_id.setter
    def _poll_id(self, wert: str | None) -> None:
        self.panel._poll_id = wert

    @property
    def _auto_id(self) -> str | None:
        return self.panel._auto_id

    @_auto_id.setter
    def _auto_id(self, wert: str | None) -> None:
        self.panel._auto_id = wert

    def neu_laden(self) -> None:
        self.panel.neu_laden()

    def anzeigen(self, stand: wf.Stand) -> None:
        self.panel.anzeigen(stand)

    def thema_zuweisen(self) -> None:
        self.panel.thema_zuweisen()

    def schliessen(self) -> None:
        self.panel.stoppen()
        self.fenster.destroy()

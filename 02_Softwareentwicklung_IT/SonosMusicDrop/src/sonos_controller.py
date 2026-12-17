"""Sonos-Steuerung via soco – Gruppen, Stereopaare, Ducking, Pause, Sofort-Stopp.

Grundregeln
-----------
* Transport-Befehle (play/pause/stop/play_uri) gehen IMMER an
  ``group.coordinator`` – nie an eine einzelne Box. So bleiben Gruppen und
  Stereopaare intakt und die Sonos-App am Handy synchron.
* Ducking nutzt die Gruppen-Lautstärke (``GroupRenderingControl``). Vor dem
  Absenken wird ``SnapshotGroupVolume`` aufgerufen: Sonos merkt sich dabei das
  Lautstärke-Verhältnis aller Boxen. Danach wird OHNE neuen Snapshot gesenkt
  und wieder angehoben – dadurch kehren alle Boxen exakt in ihr ursprüngliches
  Verhältnis zurück (soco's ``group.volume``-Setter würde bei jedem Schritt neu
  snapshotten und das Verhältnis bei Rundung/Clipping verfälschen).
* Jede Gruppe hat einen eigenen Worker-Thread mit Befehls-Queue, damit
  UPnP-Aufrufe nie den 50-ms-Audio-Loop blockieren und neue Befehle laufende
  Rampen sofort abbrechen.
"""
from __future__ import annotations

import logging
import queue
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

import soco
import soco.config
from soco.discovery import scan_network

from .recovery import RecoveryStore

# soco cached GET-Antworten (z. B. GetGroupVolume) mehrere Sekunden lang – für
# korrektes Ducking/Restore brauchen wir immer die echten Live-Werte.
soco.config.CACHE_ENABLED = False
# Im LAN antwortet Sonos in < 100 ms. 20 s Default-Timeout würde bei schlafenden
# Akku-Boxen (Roam/Move) Discovery und Befehle unnötig lange blockieren.
soco.config.REQUEST_TIMEOUT = 3.0

log = logging.getLogger("sonos")

PLAYING_STATES = {"PLAYING", "TRANSITIONING"}

# Erst nach so vielen Fehlschlägen am Stück gilt eine Gruppe als OFFLINE; davor
# NO_RESPONSE ("antwortet nicht") – Roam/Move schlafen ohne Musik gern kurz.
OFFLINE_AFTER_FAILS = 3
# Frühestens so oft wird die Topologie automatisch neu eingelesen (s)
AUTO_REDISCOVER_MIN_S = 30.0

# Zustandsbefehle ersetzen sich gegenseitig (nur der neueste zählt). Alle anderen
# Befehle (Paar-Lautstärke, Balance, Seiten-Probe) werden nie verworfen.
STATE_COMMANDS = {"duck", "restore", "restore_instant", "pause", "resume"}


def _collapse_commands(batch: list[tuple]) -> list[tuple[str, tuple]]:
    """Reihenfolge behalten, aber von den Zustandsbefehlen nur den letzten ausführen."""
    last_state = max((i for i, c in enumerate(batch) if c[0] in STATE_COMMANDS), default=-1)
    return [(c[0], tuple(c[1:])) for i, c in enumerate(batch)
            if c[0] not in STATE_COMMANDS or i == last_state]


@dataclass
class PairMember:
    """Eine Box innerhalb einer Gruppe (bei Stereopaaren: L- und R-Seite)."""
    uid: str
    ip: str
    name: str
    side: str = "?"            # "L" / "R" / "?" (aus Channel der Topologie)
    visible: bool = True
    mic: bool | None = None    # Mikrofon vorhanden? None = unbekannt
    volume: int | None = None  # Kanal-Lautstärke (LF/RF), vom Poller gefüllt
    master: int | None = None  # echte Lautstärke des Paars (Master), vom Poller gefüllt
    separate: bool = False     # Sonos meldet diese Box als eigene (unsichtbare) Gruppe
    battery: int | None = None  # Akkustand in % (nur Akku-Boxen; None = unbekannt)
    charging: bool = False      # Box lädt gerade (USB/Kabel/Ladeschale)
    model: str | None = None    # Modellname (z. B. "Sonos Roam SL"), vom Poller gefüllt


@dataclass
class StereoPair:
    """Ein Stereopaar innerhalb einer Gruppe (auch in Multiroom-Gruppen)."""
    key: str                    # "uidA|uidB" – stabil
    primary_uid: str            # Gerät für Kanal-Lese-/Schreibzugriffe
    members: list[PairMember] = field(default_factory=list)  # genau 2 (L und R)


def _format_track_info(track: dict | None) -> str:
    """Formatiert soco-Track-Metadaten als 'Interpret – Titel' (ohne rohe Stream-URIs)."""
    if not track or not isinstance(track, dict):
        return ""
    title = str(track.get("title") or "").strip()
    artist = str(track.get("artist") or "").strip()
    if title.startswith(("x-rincon", "x-sonos", "http://", "https://", "zp-")):
        title = ""
    if artist and title:
        return f"{artist} – {title}"
    return title or artist


def _extract_album_art(track: dict | None, coordinator_ip: str = "") -> str:
    """Extrahiert die Album-Cover-URL (Spotify/Sonos) aus den soco-Track-Metadaten."""
    if not track or not isinstance(track, dict):
        return ""
    art = str(track.get("album_art") or "").strip()
    if not art:
        return ""
    if art.startswith("/") and coordinator_ip:
        return f"http://{coordinator_ip}:1400{art}"
    if art.startswith(("http://", "https://")):
        return art
    return ""


@dataclass
class GroupInfo:
    uid: str            # UID des Coordinators (stabil, solange Gruppe besteht)
    name: str
    label: str          # z. B. "Wohnzimmer (+2 Boxen)"
    member_names: list[str]
    coordinator_ip: str
    transport_state: str = "UNKNOWN"
    volume: int | None = None
    ducked: bool = False
    paused_by_us: bool = False
    current_track: str = ""
    album_art_url: str = ""
    members: list[PairMember] = field(default_factory=list)
    pairs: list[StereoPair] = field(default_factory=list)


@dataclass
class _GroupRuntime:
    group: Any                          # soco.groups.ZoneGroup
    info: GroupInfo
    cmd_queue: "queue.Queue[tuple]" = field(default_factory=queue.Queue)
    thread: threading.Thread | None = None
    # Serialisiert UPnP-Zugriffe von Worker und Poller auf diese Gruppe
    io_lock: threading.Lock = field(default_factory=threading.Lock)
    # Vom Poller vorbereitet: Snapshot ist gesetzt, Lautstärke bekannt (für < 50 ms Attack)
    snapshot_volume: int | None = None
    snapshot_ts: float = 0.0
    # Master-Lautstärke jeder einzelnen Box (uid -> Wert), vom Poller vorab gelesen.
    # None, wenn nicht alle Boxen antworteten -> Restore fällt auf die Gruppen-Rampe zurück.
    snapshot_masters: dict | None = None
    # Ducking-Zustand
    ducked: bool = False
    saved_volume: int | None = None
    saved_masters: dict | None = None   # Spreizung der Boxen vor dem Ducking
    ducked_target: int | None = None
    paused_by_us: bool = False
    alive: bool = True
    busy: bool = False
    # Status-Abfragen, die hintereinander gescheitert sind (Akku-Boxen schlafen gern)
    fail_count: int = 0
    # Letzter Akku-Abruf (nur alle paar Minuten je Gruppe)
    battery_ts: float = float("-inf")
    # Paar-Partner, die Sonos als eigene unsichtbare Gruppe meldet: uid -> soco-Gerät
    partners: dict = field(default_factory=dict)

    @property
    def coordinator(self):
        return self.group.coordinator


def _visible_members(group) -> list:
    members = []
    for m in group.members:
        try:
            if m.is_visible:
                members.append(m)
        except Exception:
            pass
    return members or [group.coordinator]


def _make_label(group) -> tuple[str, list[str]]:
    visible = _visible_members(group)
    names = [m.player_name for m in visible]
    name = group.coordinator.player_name
    extra = len(visible) - 1
    hidden = len(group.members) - len(visible)  # Stereopaar-/Sub-/Surround-Partner
    parts = []
    if extra > 0:
        parts.append(f"+{extra} {'Box' if extra == 1 else 'Boxen'}")
    if hidden > 0:
        parts.append("Stereopaar" if hidden == 1 else f"{hidden} gekoppelte Boxen")
    label = f"{name} ({', '.join(parts)})" if parts else name
    return label, names


_SIDE_BY_CHANNEL = {"LF": "L", "RF": "R"}


def _channel_map_uids(group) -> list[str]:
    """Alle UIDs, die in den Kanal-Maps der Gruppenmitglieder genannt werden."""
    out: list[str] = []
    for m in group.members:
        cm = getattr(m, "_channel_map", "") or ""
        for teil in cm.split(";"):
            if ":" in teil:
                u = teil.split(":", 1)[0]
                if u not in out:
                    out.append(u)
    return out


def _stereo_pairs(group, infos: list[dict]) -> list[StereoPair]:
    """Stereopaare der Gruppe aus dem ChannelMapSet der Mitglieder.

    Das Kanal-Set nennt pro Paar genau zwei UUIDs (z. B. ``A:RF,RF;B:LF,LF``)
    und funktioniert damit auch, wenn mehrere Paare zu einer Multiroom-Gruppe
    zusammengefasst sind.
    """
    by_uid = {r["uid"]: r for r in infos}
    paare: dict[tuple, list[str]] = {}
    for m in group.members:
        cm = getattr(m, "_channel_map", "") or ""
        uuids = [teil.split(":", 1)[0] for teil in cm.split(";") if ":" in teil]
        uuids = [u for u in uuids if u in by_uid]
        if len(uuids) == 2:
            paare[tuple(sorted(uuids))] = uuids
    out = []
    for _key, uuids in paare.items():
        members = [PairMember(**by_uid[u]) for u in uuids]
        if {mm.side for mm in members} == {"L", "R"}:
            out.append(StereoPair(key="|".join(sorted(uuids)), primary_uid=uuids[0],
                                  members=members))
    return out


def _pair_members(group) -> list[dict]:
    """L/R-Seiten + Mikrofon-Flag der Mitglieder aus der soco-Topologie.

    soco legt die Roh-Attribute ``Channel`` (z. B. ``"LF,LF"``) und
    ``MicEnabled`` als private Felder ab – hier bewusst defensiv gelesen.
    """
    out = []
    for m in group.members:
        try:
            chan = (getattr(m, "_channel", "") or "").split(",")[0]
            mic_raw = getattr(m, "_mic_enabled", None)
            out.append({
                "uid": m.uid,
                "ip": m.ip_address,
                "name": m.player_name,
                "side": _SIDE_BY_CHANNEL.get(chan, "?"),
                "visible": bool(getattr(m, "is_visible", True)),
                "mic": None if mic_raw in (None, "") else (mic_raw == "1"),
            })
        except Exception:
            continue
    return out


class SonosController:
    """Verwaltet alle Sonos-Gruppen im LAN."""

    def __init__(self, duck_volume_percent: int = 15, restore_ramp_seconds: float = 0.8,
                 static_ips: list[str] | None = None, recovery: RecoveryStore | None = None) -> None:
        self.duck_volume_percent = duck_volume_percent
        self.restore_ramp_seconds = restore_ramp_seconds
        self.static_ips = static_ips or []
        self.recovery = recovery
        self.selected_uids: set[str] = set()      # leer = alle Gruppen
        self.excluded_uids: set[str] = set()      # z. B. Gruppen, die gerade den PC-Stream spielen
        self.ignore_transport_state = False       # nur für Tests: auch gestoppte Gruppen dimmen
        self._groups: dict[str, _GroupRuntime] = {}
        self._lock = threading.RLock()
        self._pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="sonos-io")
        self._poller_stop = threading.Event()
        self._poller: threading.Thread | None = None
        # Wird von der Engine gesetzt (asynchrone Discovery); None = kein Auto-Refresh
        self.request_rediscover: Callable[[], None] | None = None
        self._last_auto_rediscover = float("-inf")

    # ------------------------------------------------------------------
    # Topologie
    # ------------------------------------------------------------------
    def discover(self, timeout: float = 3.0) -> list[GroupInfo]:
        """Gruppen im WLAN finden (Multicast; Fallbacks: bekannte IPs, Netz-Scan)."""
        zones: set = set()
        for ip in self.static_ips:
            try:
                zones.add(soco.SoCo(ip))
            except Exception as exc:
                log.warning("Sonos-IP %s nicht erreichbar: %s", ip, exc)
        if not zones:
            zones = soco.discover(timeout=timeout) or set()
        if not zones:
            # Multicast kann nach langer Laufzeit schweigen (Boxen begrenzen
            # M-SEARCH): erst die zuletzt bekannten Boxen direkt per TCP fragen.
            zones = self._probe_known()
        if not zones:
            log.info("Multicast-Discovery ohne Ergebnis – scanne Netz …")
            zones = scan_network(include_invisible=False, max_threads=64,
                                 scan_timeout=1.5) or set()
            if not zones:  # zweiter Versuch: ARP-Eintraege brauchen manchmal laenger
                zones = scan_network(include_invisible=False, max_threads=64,
                                     scan_timeout=1.5) or set()
        if not zones:
            log.warning("Keine Sonos-Geräte gefunden.")

        groups = {}
        # Boxen aus Gruppen ohne sichtbares Mitglied: uid -> (soco-Gerät, Roh-Info)
        orphans: dict[str, tuple] = {}
        for z in zones:
            try:
                for g in z.all_groups:
                    # Gruppen ohne sichtbares Mitglied (z. B. der "Slave" eines Stereopaars,
                    # den manche Firmware-Stände als eigene Gruppe melden) nicht steuern –
                    # aber merken, um sie unten ihrem Paar-Partner zuzuordnen.
                    if not any(m.is_visible for m in g.members):
                        devs = {m.uid: m for m in g.members}
                        for r in _pair_members(g):
                            orphans[r["uid"]] = (devs[r["uid"]], {**r, "separate": True})
                        continue
                    groups[g.coordinator.uid] = g
                break  # all_groups liefert bereits die komplette Topologie
            except Exception as exc:
                log.warning("Topologie von %s nicht lesbar: %s", z.ip_address, exc)

        with self._lock:
            old = self._groups
            new: dict[str, _GroupRuntime] = {}
            for uid, g in groups.items():
                label, names = _make_label(g)
                roh = _pair_members(g)
                # Getrennt gemeldete Paar-Partner über die Kanal-Map zurückholen
                partners = {}
                for puid in _channel_map_uids(g):
                    if puid in orphans and all(r["uid"] != puid for r in roh):
                        partners[puid] = orphans[puid][0]
                        roh.append(orphans[puid][1])
                pairs = _stereo_pairs(g, roh)
                if pairs and "Stereopaar" not in label:
                    label = (label[:-1] + ", Stereopaar)") if label.endswith(")") \
                        else f"{label} (Stereopaar)"
                info = GroupInfo(uid=uid, name=g.coordinator.player_name, label=label,
                                 member_names=names, coordinator_ip=g.coordinator.ip_address,
                                 members=[PairMember(**r) for r in roh],
                                 pairs=pairs)
                rt = old.pop(uid, None)
                if rt is not None:
                    # Laufzustand (Ducking!) übernehmen, Gruppenobjekt aktualisieren
                    alt_akku = {m.uid: (m.battery, m.charging, m.model)
                                for m in rt.info.members
                                if m.battery is not None or m.model is not None}
                    info.current_track = rt.info.current_track
                    info.album_art_url = rt.info.album_art_url
                    rt.group, rt.info, rt.partners = g, info, partners
                    # Akkustände/Modellnamen auf die frischen Objekte übertragen (Anzeige
                    # darf beim Topologie-Refresh nicht leer werden) und sofort neu abfragen
                    for m in rt.info.members + [mm for p in rt.info.pairs for mm in p.members]:
                        if m.uid in alt_akku:
                            m.battery, m.charging, m.model = alt_akku[m.uid]
                    rt.battery_ts = float("-inf")
                else:
                    rt = _GroupRuntime(group=g, info=info, partners=partners)
                    rt.thread = threading.Thread(target=self._worker, args=(rt,),
                                                 name=f"sonos-{info.name}", daemon=True)
                    rt.thread.start()
                new[uid] = rt
            # Gleichnamige Gruppen eindeutig machen (für Auswahl-Menüs)
            seen: dict[str, int] = {}
            for rt in new.values():
                seen[rt.info.label] = seen.get(rt.info.label, 0) + 1
            for rt in new.values():
                if seen[rt.info.label] > 1:
                    rt.info.label = f"{rt.info.label} · {rt.info.coordinator_ip}"
            for rt in old.values():  # verschwundene Gruppen beenden
                rt.alive = False
                rt.cmd_queue.put(("quit",))
            self._groups = new
        self._refresh_states()
        return self.groups()

    def _known_ips(self) -> list[str]:
        """Zuletzt bekannte Box-IPs (Koordinator + Mitglieder aller Gruppen)."""
        ips: list[str] = []
        with self._lock:
            for rt in self._groups.values():
                for ip in [rt.info.coordinator_ip] + [m.ip for m in rt.info.members]:
                    if ip and ip not in ips:
                        ips.append(ip)
        return ips

    def _probe_known(self, timeout: float = 0.8) -> set:
        """Notfall-Erkennung: bekannte Boxen direkt per TCP ansprechen.

        Heilt schweigende Multicast-Erkennung ohne App-Neustart (gemessen:
        Direktkontakt auf Port 1400 klappt auch dann, wenn SSDP nicht antwortet).
        """
        found: set = set()
        try:
            for ip in self._known_ips()[:8]:
                s = socket.socket()
                s.settimeout(timeout)
                try:
                    s.connect((ip, 1400))
                except OSError:
                    continue
                finally:
                    s.close()
                found.add(soco.SoCo(ip))
        except Exception as exc:  # Notfallweg darf die Erkennung nie stoppen
            log.warning("Notfall-Erkennung über bekannte IPs fehlgeschlagen: %s", exc)
        if found:
            log.info("Erkennung: %d bekannte Box(en) direkt erreicht", len(found))
        return found

    def groups(self) -> list[GroupInfo]:
        with self._lock:
            out = []
            for rt in self._groups.values():
                rt.info.ducked = rt.ducked
                rt.info.paused_by_us = rt.paused_by_us
                out.append(rt.info)
            return sorted(out, key=lambda i: i.label.lower())

    def _targets(self) -> list[_GroupRuntime]:
        with self._lock:
            return [rt for uid, rt in self._groups.items()
                    if (not self.selected_uids or uid in self.selected_uids)
                    and uid not in self.excluded_uids]

    def get_runtime(self, uid: str) -> _GroupRuntime | None:
        with self._lock:
            return self._groups.get(uid)

    # ------------------------------------------------------------------
    # Status-Poller (Transport-State + Lautstärke + Vorab-Snapshot, jede Sekunde)
    # ------------------------------------------------------------------
    SNAPSHOT_MAX_AGE_S = 2.5
    BATTERY_REFRESH_S = 20.0          # Akkustand der Boxen: so oft neu abfragen

    def start_poller(self, interval: float = 1.0) -> None:
        if self._poller and self._poller.is_alive():
            return
        self._poller_stop.clear()

        def run():
            while not self._poller_stop.wait(interval):
                self._refresh_states()

        self._poller = threading.Thread(target=run, name="sonos-poller", daemon=True)
        self._poller.start()

    def _refresh_states(self) -> None:
        def one(rt: _GroupRuntime):
            # Läuft gerade ein Befehl für diese Gruppe, überspringen wir die Runde.
            if not rt.io_lock.acquire(blocking=False):
                return
            try:
                c = rt.coordinator
                state = c.get_current_transport_info()["current_transport_state"]
                if not rt.ducked:
                    # Snapshot schon jetzt setzen und Lautstärke merken: beim Sprachbeginn
                    # genügt dann ein einziger SetGroupVolume-Aufruf (~30 ms statt ~85 ms).
                    self._grc(rt).SnapshotGroupVolume([("InstanceID", 0)])
                    rt.snapshot_volume = self._get_group_volume(rt)
                    rt.snapshot_masters = self._read_masters(rt)
                    rt.snapshot_ts = time.monotonic()
                    rt.info.volume = rt.snapshot_volume
                else:
                    rt.info.volume = self._get_group_volume(rt)
                rt.info.transport_state = state
                rt.fail_count = 0
                try:
                    getter = getattr(c, "get_current_track_info", None)
                    if getter is not None:
                        t_info = getter()
                        rt.info.current_track = _format_track_info(t_info)
                        rt.info.album_art_url = _extract_album_art(t_info, rt.info.coordinator_ip)
                except Exception as exc:
                    log.debug("Track-Info %s nicht lesbar: %s", rt.info.name, exc)
            except Exception as exc:
                rt.fail_count += 1
                rt.snapshot_volume = rt.snapshot_masters = None
                rt.info.transport_state = ("OFFLINE" if rt.fail_count >= OFFLINE_AFTER_FAILS
                                           else "NO_RESPONSE")
                log.debug("Status %s fehlgeschlagen (%d×): %s", rt.info.name, rt.fail_count, exc)
                if rt.fail_count >= OFFLINE_AFTER_FAILS:
                    self._maybe_rediscover()
                rt.io_lock.release()
                return
            # Paar-Details getrennt: ein streikender Paar-Partner macht die Gruppe nicht offline
            try:
                for pair in rt.info.pairs:
                    geraet = self._member_device(rt, pair.primary_uid)
                    for mitglied in pair.members:
                        ch = "LF" if mitglied.side == "L" else "RF"
                        try:
                            mitglied.volume = self._get_channel_volume(geraet, ch)
                        except Exception:
                            mitglied.volume = None
                    # Echte Lautstärke des Paars: Master der Seiten (ein Abruf genügt –
                    # beide Seiten eines Paars teilen sich die Lautstärke).
                    master = None
                    for mitglied in pair.members:
                        try:
                            master = self._get_master_volume(self._member_device(rt, mitglied.uid))
                            break
                        except Exception:
                            continue
                    for mitglied in pair.members:
                        mitglied.master = master
            except Exception as exc:
                log.debug("Paar-Status %s fehlgeschlagen: %s", rt.info.name, exc)
            finally:
                rt.io_lock.release()
            # Akku der Boxen – gedrosselt und außerhalb des io_lock (schlafende
            # Akku-Boxen laufen sonst in den Timeout und blockieren Steuerbefehle)
            if time.monotonic() - rt.battery_ts >= self.BATTERY_REFRESH_S:
                rt.battery_ts = time.monotonic()
                self._refresh_battery(rt)

        with self._lock:
            rts = list(self._groups.values())
        list(self._pool.map(one, rts))

    def _refresh_battery(self, rt: _GroupRuntime) -> None:
        """Akkustand jeder Box lesen (Roam/Move). Antwortet eine Box nicht (schlaeft),
        bleibt der letzte bekannte Stand stehen."""
        for uid, dev in self._box_devices(rt).items():
            treffer = [m for p in rt.info.pairs for m in p.members if m.uid == uid]
            treffer += [m for m in rt.info.members if m.uid == uid]
            if treffer and all(m.model is None for m in treffer):
                try:  # Modellname einmalig holen ("Sonos Roam" vs "Sonos Roam SL")
                    modell = (dev.get_speaker_info() or {}).get("model_name")
                    for m in treffer:
                        m.model = modell
                except Exception as exc:
                    log.debug("Modell %s nicht lesbar: %s", uid, exc)
            try:
                info = dev.get_battery_info() or {}
            except Exception as exc:
                log.debug("Akku %s nicht lesbar: %s", uid, exc)
                continue  # Box schläft / Firmware ohne Akku-Info: alten Wert behalten
            level = info.get("Level")
            if level is None:
                continue
            for m in treffer:
                m.battery = int(level)
                m.charging = str(info.get("PowerSource", "BATTERY")).upper() != "BATTERY"

    def _maybe_rediscover(self) -> None:
        """Topologie neu einlesen (gedrosselt) – z. B. nach Coordinator-Wechsel im Paar."""
        now = time.monotonic()
        if self.request_rediscover is None or now - self._last_auto_rediscover < AUTO_REDISCOVER_MIN_S:
            return
        self._last_auto_rediscover = now
        log.info("Gruppe antwortet wiederholt nicht – lese Sonos-Topologie neu ein")
        try:
            self.request_rediscover()
        except Exception as exc:
            log.warning("Automatische Topologie-Suche fehlgeschlagen: %s", exc)

    def stop(self, timeout: float = 4.0) -> None:
        """Beenden – vorher alles zurücksetzen, was wir verändert haben."""
        self._poller_stop.set()
        self.release_all()
        self.wait_idle(timeout)
        with self._lock:
            for rt in self._groups.values():
                rt.alive = False
                rt.cmd_queue.put(("quit",))
        # Nicht auf hängende Status-Abfragen (z. B. schlafende Akku-Box) warten
        self._pool.shutdown(wait=False, cancel_futures=True)

    def wait_idle(self, timeout: float = 5.0) -> bool:
        """Warten, bis alle Worker ihre Befehle (inkl. Rampen) abgearbeitet haben."""
        deadline = time.monotonic() + timeout
        time.sleep(0.02)
        with self._lock:
            rts = list(self._groups.values())
        while time.monotonic() < deadline:
            if all(not rt.busy and rt.cmd_queue.empty() for rt in rts):
                return True
            time.sleep(0.02)
        return False

    # ------------------------------------------------------------------
    # Öffentliche Befehle (nicht blockierend)
    # ------------------------------------------------------------------
    def duck(self) -> None:
        for rt in self._targets():
            rt.cmd_queue.put(("duck",))

    def restore(self) -> None:
        for rt in self._targets():
            rt.cmd_queue.put(("restore",))

    def pause(self) -> None:
        for rt in self._targets():
            rt.cmd_queue.put(("pause",))

    def resume(self) -> None:
        for rt in self._targets():
            rt.cmd_queue.put(("resume",))

    def release_all(self) -> None:
        """Alles rückgängig machen, was wir verursacht haben (z. B. bei Bypass)."""
        with self._lock:
            rts = list(self._groups.values())
        for rt in rts:
            if rt.ducked:
                rt.cmd_queue.put(("restore",))
            if rt.paused_by_us:
                rt.cmd_queue.put(("resume",))

    def stop_now(self, uids: list[str] | None = None) -> None:
        """Sofort-Stopp: parallel und direkt (an der Queue vorbei) an alle Coordinatoren."""
        with self._lock:
            rts = [self._groups[u] for u in uids if u in self._groups] if uids else self._targets()
        for rt in rts:
            _drain(rt.cmd_queue)
            rt.paused_by_us = False  # Benutzer will Stille – nicht automatisch fortsetzen
        futures = [self._pool.submit(rt.coordinator.stop) for rt in rts]
        for rt, f in zip(rts, futures):
            try:
                f.result(timeout=3)
                rt.info.transport_state = "STOPPED"
            except Exception as exc:
                log.warning("Stopp für %s fehlgeschlagen: %s", rt.info.name, exc)
            if rt.ducked:  # Lautstärke wiederherstellen, damit der nächste Start nicht leise ist
                rt.cmd_queue.put(("restore_instant",))

    def play_uri(self, uid: str, uri: str, title: str = "PC Audio") -> None:
        rt = self.get_runtime(uid)
        if rt is None:
            raise KeyError(uid)
        rt.coordinator.play_uri(uri, title=title, force_radio=True)

    def set_balance(self, uid: str, pair_key: str, links: int, rechts: int) -> None:
        """Kanal-Aussteuerung des Stereopaars setzen (Links = LF, Rechts = RF)."""
        rt = self.get_runtime(uid)
        if rt is None:
            raise KeyError(uid)
        rt.cmd_queue.put(("balance", pair_key, int(links), int(rechts)))

    def set_pair_volume(self, uid: str, pair_key: str, wert: int) -> None:
        """Echte Lautstärke des Stereopaars setzen (Master beider Seiten)."""
        rt = self.get_runtime(uid)
        if rt is None:
            raise KeyError(uid)
        rt.cmd_queue.put(("pair_vol", pair_key, int(wert)))

    def test_side(self, uid: str, pair_key: str, side: str, seconds: float = 3.0) -> None:
        """Nur eine Seite hören lassen: die ANDERE wird kurz stummgeschaltet
        (Originalwerte werden danach exakt wiederhergestellt)."""
        rt = self.get_runtime(uid)
        if rt is None:
            raise KeyError(uid)
        rt.cmd_queue.put(("seiten_probe", pair_key, side, float(seconds)))

    def blink(self, uid: str, pair_key: str, side: str, times: int = 3) -> None:
        """Status-LED genau dieser Box blinken lassen (Welche Box ist welche?)."""
        rt = self.get_runtime(uid)
        if rt is None:
            raise KeyError(uid)
        rt.cmd_queue.put(("blink", pair_key, side, int(times)))

    def set_group_volume(self, uid: str, wert: int) -> None:
        """Gesamtlautstärke einer Sonos-Gruppe setzen (alle Boxen der Gruppe)."""
        rt = self.get_runtime(uid)
        if rt is None:
            raise KeyError(uid)
        rt.cmd_queue.put(("group_vol", int(wert)))

    def set_all_volume(self, wert: int) -> None:
        """Gesamtlautstärke aller gesteuerten/verbundenen Sonos-Gruppen setzen."""
        with self._lock:
            rts = self._targets() or list(self._groups.values())
        for rt in rts:
            rt.cmd_queue.put(("group_vol", int(wert)))

    def next_track(self, uid: str | None = None) -> None:
        """Zum nächsten Song springen (Skip)."""
        with self._lock:
            if uid is not None:
                rt = self._groups.get(uid)
                rts = [rt] if rt is not None else []
            else:
                rts = self._targets() or list(self._groups.values())
        for rt in rts:
            rt.cmd_queue.put(("next_track",))

    def previous_track(self, uid: str | None = None) -> None:
        """Zum vorherigen Song springen."""
        with self._lock:
            if uid is not None:
                rt = self._groups.get(uid)
                rts = [rt] if rt is not None else []
            else:
                rts = self._targets() or list(self._groups.values())
        for rt in rts:
            rt.cmd_queue.put(("prev_track",))

    def toggle_play_pause(self, uid: str | None = None) -> None:
        """Manuelles Start/Pause über den Player-Button im Dashboard."""
        with self._lock:
            if uid is not None:
                rt = self._groups.get(uid)
                rts = [rt] if rt is not None else []
            else:
                rts = self._targets() or list(self._groups.values())
        for rt in rts:
            rt.cmd_queue.put(("toggle_play",))

    # ------------------------------------------------------------------
    # Worker
    # ------------------------------------------------------------------
    def _worker(self, rt: _GroupRuntime) -> None:
        while rt.alive:
            batch = [rt.cmd_queue.get()]
            rt.busy = True
            while True:
                try:
                    batch.append(rt.cmd_queue.get_nowait())
                except queue.Empty:
                    break
            if any(c[0] == "quit" for c in batch):
                return
            for name, args in _collapse_commands(batch):
                try:
                    t0 = time.perf_counter()
                    with rt.io_lock:
                        getattr(self, f"_do_{name}")(rt, *args)
                    log.debug("%s %s: %.0f ms", rt.info.name, name, (time.perf_counter() - t0) * 1000)
                except Exception as exc:
                    log.warning("Sonos %s/%s fehlgeschlagen: %s", rt.info.name, name, exc)
            rt.busy = rt.cmd_queue.qsize() > 0

    @staticmethod
    def _state_cmd_pending(rt: _GroupRuntime) -> bool:
        """Wartet ein neuer Zustandsbefehl (Ducken/Restore/Pause/Weiter)?"""
        with rt.cmd_queue.mutex:
            return any(c[0] in STATE_COMMANDS for c in rt.cmd_queue.queue)

    @staticmethod
    def _grc(rt: _GroupRuntime):
        return rt.coordinator.groupRenderingControl

    def _get_group_volume(self, rt) -> int:
        return int(self._grc(rt).GetGroupVolume([("InstanceID", 0)])["CurrentVolume"])

    def _set_group_volume(self, rt, vol: int) -> None:
        self._grc(rt).SetGroupVolume([("InstanceID", 0), ("DesiredVolume", max(0, min(100, int(vol))))])

    # ---- Stereopaar: Kanäle (Links/Rechts) --------------------------------
    @staticmethod
    def _member_device(rt, uid: str):
        for m in rt.group.members:
            if m.uid == uid:
                return m
        if uid in rt.partners:  # getrennt gemeldeter Paar-Partner
            return rt.partners[uid]
        raise KeyError(f"Mitglied {uid} nicht in der Gruppe")

    def _get_channel_volume(self, geraet, channel: str) -> int:
        return int(geraet.renderingControl.GetVolume(
            [("InstanceID", 0), ("Channel", channel)])["CurrentVolume"])

    def _set_channel_volume(self, geraet, channel: str, vol: int) -> None:
        geraet.renderingControl.SetVolume(
            [("InstanceID", 0), ("Channel", channel),
             ("DesiredVolume", max(0, min(100, int(vol))))])

    def _get_master_volume(self, geraet) -> int:
        return int(geraet.renderingControl.GetVolume(
            [("InstanceID", 0), ("Channel", "Master")])["CurrentVolume"])

    def _set_master_volume(self, geraet, vol: int) -> None:
        geraet.renderingControl.SetVolume(
            [("InstanceID", 0), ("Channel", "Master"),
             ("DesiredVolume", max(0, min(100, int(vol))))])

    def _box_devices(self, rt: _GroupRuntime) -> dict:
        """Alle physischen Boxen der Gruppe (inkl. unsichtbarer und getrennt gemeldeter
        Paar-Partner): uid -> soco-Gerät."""
        boxen = {m.uid: m for m in rt.group.members}
        boxen.update(rt.partners)
        return boxen

    def _read_masters(self, rt: _GroupRuntime) -> dict | None:
        """Master-Lautstärke jeder Box; None, sobald eine Box nicht antwortet
        (eine halbe Liste würde beim Restore Boxen auf dem Duck-Ziel stehen lassen)."""
        try:
            return {uid: self._get_master_volume(g) for uid, g in self._box_devices(rt).items()}
        except Exception as exc:
            log.debug("Box-Lautstärken %s nicht lesbar: %s", rt.info.name, exc)
            return None

    def _do_blink(self, rt: _GroupRuntime, pair_key: str, side: str, times: int) -> None:
        pair = next((p for p in rt.info.pairs if p.key == pair_key), None)
        member = next((m for m in (pair.members if pair else []) if m.side == side), None)
        if member is None:
            log.warning("Blinken: Seite %s in %s nicht gefunden", side, rt.info.name)
            return
        dev = self._member_device(rt, member.uid)
        n = max(1, min(6, times))

        def run():
            # Langsam und deutlich: 1,0 s aus / 0,6 s an. Eigener Thread, damit
            # wartende Ducking-Befehle nicht blockiert werden.
            try:
                for _ in range(n):
                    dev.deviceProperties.SetLEDState([("InstanceID", 0),
                                                      ("DesiredLEDState", "Off")])
                    time.sleep(1.0)
                    dev.deviceProperties.SetLEDState([("InstanceID", 0),
                                                      ("DesiredLEDState", "On")])
                    time.sleep(0.6)
            except Exception as exc:
                log.warning("Blinken %s fehlgeschlagen: %s", member.name, exc)
            finally:
                try:
                    dev.deviceProperties.SetLEDState([("InstanceID", 0),
                                                      ("DesiredLEDState", "On")])
                except Exception:
                    pass

        threading.Thread(target=run, name="sonos-blink", daemon=True).start()
        log.info("Blinken: %s %s %d× (Status-LED)", member.name, side, n)

    def _do_duck(self, rt: _GroupRuntime) -> None:
        target = int(self.duck_volume_percent)
        if rt.ducked:
            # Bereits gedimmt (evtl. mitten in der Wiederherstellungs-Rampe) -> zurück aufs Ziel,
            # Originalwert und Snapshot bleiben erhalten.
            self._set_group_volume(rt, target)
            rt.ducked_target = target
            return
        if (not self.ignore_transport_state and rt.info.transport_state not in PLAYING_STATES
                and rt.info.transport_state != "UNKNOWN"):
            return  # läuft nichts -> nichts zu dimmen
        fresh = (rt.snapshot_volume is not None
                 and time.monotonic() - rt.snapshot_ts < self.SNAPSHOT_MAX_AGE_S)
        if fresh:
            current = rt.snapshot_volume       # Snapshot liegt bereits auf dem Gerät
            masters = rt.snapshot_masters
        else:
            self._grc(rt).SnapshotGroupVolume([("InstanceID", 0)])
            current = self._get_group_volume(rt)
            masters = self._read_masters(rt)
        rt.snapshot_volume = rt.snapshot_masters = None
        if current is None or current <= target:
            return
        rt.saved_volume, rt.saved_masters = current, masters
        rt.ducked_target, rt.ducked = target, True
        self._set_group_volume(rt, target)
        if self.recovery:
            eintrag: dict[str, Any] = {"ip": rt.info.coordinator_ip, "volume": current}
            if masters:
                ips = {uid: g.ip_address for uid, g in self._box_devices(rt).items()}
                eintrag["boxes"] = {ips[uid]: v for uid, v in masters.items() if uid in ips}
            self.recovery.put("sonos", rt.info.uid, eintrag)
        log.info("Ducking %s: %d -> %d (%s)", rt.info.name, current, target,
                 "vorbereiteter Snapshot" if fresh else "Live-Snapshot")

    def _do_restore(self, rt: _GroupRuntime, instant: bool = False) -> None:
        if not rt.ducked or rt.saved_volume is None:
            return
        current = self._get_group_volume(rt)
        if rt.ducked_target is not None and abs(current - rt.ducked_target) > 1:
            # Jemand hat während des Duckings (z. B. in der Sonos-App) die Lautstärke
            # verändert -> Benutzerwunsch respektieren, nicht überschreiben.
            log.info("%s: Lautstärke manuell geändert (%d) – kein Restore", rt.info.name, current)
            self._clear_duck(rt)
            return
        duration = 0.0 if instant else max(0.0, self.restore_ramp_seconds)
        if rt.saved_masters:
            fertig = self._restore_boxes(rt, duration)
        else:
            fertig = self._restore_group(rt, current, duration)
        if not fertig:
            return  # neuer Zustandsbefehl (z. B. erneutes Ducking) -> Zustand bleibt
        log.info("Restore %s: -> %d%s", rt.info.name, rt.saved_volume,
                 " (pro Box)" if rt.saved_masters else "")
        self._clear_duck(rt)

    @staticmethod
    def _ramp_values(start: int, end: int, duration: float):
        """Zeitbasierte Rampe: liefert (Anteil, Wert) bis Anteil 1.0 erreicht ist."""
        t_start = time.monotonic()
        while True:
            frac = 1.0 if duration == 0 else min(1.0, (time.monotonic() - t_start) / duration)
            yield frac, round(start + (end - start) * frac)
            if frac >= 1.0:
                return
            time.sleep(0.04)

    def _restore_group(self, rt: _GroupRuntime, start: int, duration: float) -> bool:
        """Alte Rampe über die Gruppenlautstärke (Rückfall ohne Box-Werte)."""
        end, last = int(rt.saved_volume or 0), start
        for _frac, vol in self._ramp_values(start, end, duration):
            if self._state_cmd_pending(rt):
                return False
            if vol != last:
                self._set_group_volume(rt, vol)
                rt.ducked_target = last = vol
        if last != end:
            self._set_group_volume(rt, end)
        return True

    def _restore_boxes(self, rt: _GroupRuntime, duration: float) -> bool:
        """Jede Box auf ihre eigene Lautstärke von vor dem Ducking rampen –
        so bleibt die Spreizung zwischen Paaren und Einzelboxen erhalten."""
        boxen = self._box_devices(rt)
        ziele = {uid: v for uid, v in (rt.saved_masters or {}).items() if uid in boxen}
        start = {}
        for uid in ziele:
            try:
                start[uid] = self._get_master_volume(boxen[uid])
            except Exception:
                start[uid] = int(rt.ducked_target or 0)
        letzte = dict(start)

        def setze(werte: dict) -> None:
            def eine(item):
                uid, v = item
                try:
                    self._set_master_volume(boxen[uid], v)
                    letzte[uid] = v
                except Exception as exc:
                    log.debug("Restore Box %s: %s", uid, exc)
            if len(werte) > 1:
                list(self._pool.map(eine, werte.items()))
            else:
                for item in werte.items():
                    eine(item)

        t_start = time.monotonic()
        while True:
            if self._state_cmd_pending(rt):
                # Abbruch mitten in der Rampe: Gruppenwert merken, damit der nächste
                # Restore das nicht für eine manuelle Änderung hält.
                try:
                    rt.ducked_target = self._get_group_volume(rt)
                except Exception:
                    pass
                return False
            frac = 1.0 if duration == 0 else min(1.0, (time.monotonic() - t_start) / duration)
            werte = {uid: round(start[uid] + (ziel - start[uid]) * frac)
                     for uid, ziel in ziele.items()}
            setze({uid: v for uid, v in werte.items() if v != letzte[uid]})
            if frac >= 1.0:
                break
            time.sleep(0.04)
        rest = {uid: v for uid, v in ziele.items() if letzte[uid] != v}
        if rest:
            setze(rest)
        return True

    def _do_restore_instant(self, rt: _GroupRuntime) -> None:
        self._do_restore(rt, instant=True)

    def _pair_by_key(self, rt: _GroupRuntime, pair_key: str) -> StereoPair:
        for pair in rt.info.pairs:
            if pair.key == pair_key:
                return pair
        raise KeyError(f"Stereopaar {pair_key} nicht gefunden")

    def _do_balance(self, rt: _GroupRuntime, pair_key: str, links: int, rechts: int) -> None:
        pair = self._pair_by_key(rt, pair_key)
        geraet = self._member_device(rt, pair.primary_uid)
        self._set_channel_volume(geraet, "LF", links)
        self._set_channel_volume(geraet, "RF", rechts)
        for mitglied in pair.members:
            mitglied.volume = int(links if mitglied.side == "L" else rechts)
        log.info("Balance %s: L=%d R=%d", rt.info.name, links, rechts)

    def _do_pair_vol(self, rt: _GroupRuntime, pair_key: str, wert: int) -> None:
        """Echte Lautstärke des Paars (Master beider Seiten) setzen."""
        pair = self._pair_by_key(rt, pair_key)
        ziel = max(0, min(100, int(wert)))
        fehler = []
        for mitglied in pair.members:
            try:
                self._set_master_volume(self._member_device(rt, mitglied.uid), ziel)
                mitglied.master = ziel
            except Exception as exc:
                fehler.append(exc)
        if fehler and len(fehler) == len(pair.members):
            raise fehler[0]
        log.info("Lautstärke %s: Paar -> %d %%", rt.info.name, ziel)

    def _do_group_vol(self, rt: _GroupRuntime, wert: int) -> None:
        """Gesamtlautstärke der Gruppe (alle verbundenen Boxen) setzen."""
        ziel = max(0, min(100, int(wert)))
        if rt.ducked:
            # Manuelle Lautstärkeänderung während des Duckings -> Benutzerwunsch gilt direkt
            self._clear_duck(rt)
        self._grc(rt).SnapshotGroupVolume([("InstanceID", 0)])
        self._set_group_volume(rt, ziel)
        rt.info.volume = ziel
        rt.snapshot_volume = ziel
        rt.snapshot_masters = self._read_masters(rt)
        rt.snapshot_ts = time.monotonic()
        if rt.snapshot_masters:
            for pair in rt.info.pairs:
                for mitglied in pair.members:
                    if mitglied.uid in rt.snapshot_masters:
                        mitglied.master = rt.snapshot_masters[mitglied.uid]
        log.info("Gesamtlautstärke %s: -> %d %%", rt.info.name, ziel)

    def _do_next_track(self, rt: _GroupRuntime) -> None:
        """Zum nächsten Track springen und Titel/Cover direkt aktualisieren."""
        c = rt.coordinator
        c.next()
        log.info("Skip (next) %s", rt.info.name)
        try:
            getter = getattr(c, "get_current_track_info", None)
            if getter is not None:
                t_info = getter()
                rt.info.current_track = _format_track_info(t_info)
                rt.info.album_art_url = _extract_album_art(t_info, rt.info.coordinator_ip)
        except Exception:
            pass

    def _do_prev_track(self, rt: _GroupRuntime) -> None:
        """Zum vorherigen Track springen und Titel/Cover direkt aktualisieren."""
        c = rt.coordinator
        c.previous()
        log.info("Zurück (previous) %s", rt.info.name)
        try:
            getter = getattr(c, "get_current_track_info", None)
            if getter is not None:
                t_info = getter()
                rt.info.current_track = _format_track_info(t_info)
                rt.info.album_art_url = _extract_album_art(t_info, rt.info.coordinator_ip)
        except Exception:
            pass

    def _do_toggle_play(self, rt: _GroupRuntime) -> None:
        """Manuelles Play/Pause umschalten (setzt paused_by_us zurück)."""
        c = rt.coordinator
        state = c.get_current_transport_info()["current_transport_state"]
        rt.paused_by_us = False
        if state in PLAYING_STATES:
            try:
                c.pause()
                rt.info.transport_state = "PAUSED_PLAYBACK"
            except Exception:
                c.stop()
                rt.info.transport_state = "STOPPED"
            if rt.ducked:
                self._do_restore(rt, instant=True)
            log.info("Manuell Pause %s", rt.info.name)
        else:
            c.play()
            rt.info.transport_state = "PLAYING"
            log.info("Manuell Play %s", rt.info.name)

    def _do_seiten_probe(self, rt: _GroupRuntime, pair_key: str, side: str,
                         seconds: float) -> None:
        """Seiten-Identifikation: andere Seite kurz auf 0, danach exakt zurück.

        Läuft im Worker-Thread; ein gleichzeitig eintreffendes Ducking wartet
        höchstens ``seconds`` – bewusster Kompromiss für einen seltenen Testklick.
        """
        pair = self._pair_by_key(rt, pair_key)
        geraet = self._member_device(rt, pair.primary_uid)
        stumm = "RF" if side == "L" else "LF"
        originals = {ch: self._get_channel_volume(geraet, ch) for ch in ("LF", "RF")}
        try:
            self._set_channel_volume(geraet, stumm, 0)
            log.info("Seiten-Probe %s: nur %s (%.1fs)", rt.info.name, side, seconds)
            time.sleep(max(0.5, seconds))
        finally:
            for ch, vol in originals.items():
                self._set_channel_volume(geraet, ch, vol)
            log.info("Seiten-Probe %s: zurück (L=%d R=%d)", rt.info.name,
                     originals["LF"], originals["RF"])

    def _clear_duck(self, rt: _GroupRuntime) -> None:
        rt.ducked, rt.saved_volume, rt.ducked_target = False, None, None
        rt.saved_masters = None
        if self.recovery:
            self.recovery.remove("sonos", rt.info.uid)

    def recover(self) -> None:
        """Nach Absturz: gespeicherte Original-Gruppenlautstärken zurücksetzen."""
        if not self.recovery:
            return
        for uid, entry in self.recovery.pending("sonos").items():
            try:
                soco.SoCo(entry["ip"]).groupRenderingControl.SetGroupVolume(
                    [("InstanceID", 0), ("DesiredVolume", int(entry["volume"]))])
                # Danach jede Box auf ihren eigenen Wert (Spreizung der Paare)
                for ip, vol in (entry.get("boxes") or {}).items():
                    try:
                        self._set_master_volume(soco.SoCo(ip), int(vol))
                    except Exception as exc:
                        log.warning("Recovery Box %s fehlgeschlagen: %s", ip, exc)
                log.info("Recovery %s -> %d", entry["ip"], entry["volume"])
                self.recovery.remove("sonos", uid)
            except Exception as exc:
                log.warning("Recovery für %s fehlgeschlagen: %s", entry.get("ip"), exc)

    def _do_pause(self, rt: _GroupRuntime) -> None:
        if rt.paused_by_us:
            return
        state = rt.coordinator.get_current_transport_info()["current_transport_state"]
        if state not in PLAYING_STATES:
            return
        try:
            rt.coordinator.pause()
        except Exception as exc:
            # Manche Quellen (TV/Line-In) lassen sich nicht pausieren -> Fallback Ducking
            log.info("%s: Pause nicht möglich (%s) – nutze Ducking", rt.info.name, exc)
            self._do_duck(rt)
            return
        rt.paused_by_us = True
        rt.info.transport_state = "PAUSED_PLAYBACK"
        log.info("Pause %s", rt.info.name)

    def _do_resume(self, rt: _GroupRuntime) -> None:
        if rt.ducked:
            self._do_restore(rt)
        if not rt.paused_by_us:
            return
        rt.paused_by_us = False
        state = rt.coordinator.get_current_transport_info()["current_transport_state"]
        if state == "PAUSED_PLAYBACK":  # nur fortsetzen, wenn niemand inzwischen gestoppt hat
            rt.coordinator.play()
            rt.info.transport_state = "PLAYING"
            log.info("Play %s", rt.info.name)


def _drain(q: queue.Queue) -> None:
    while True:
        try:
            q.get_nowait()
        except queue.Empty:
            return


def local_ip_towards(remote_ip: str) -> str:
    """Lokale LAN-IP, über die ``remote_ip`` erreicht wird."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((remote_ip, 1400))
        return s.getsockname()[0]
    finally:
        s.close()


# ----------------------------------------------------------------------
# CLI-Test:  python -m src.sonos_controller [--duck] [--stop]
# ----------------------------------------------------------------------
def _cli() -> None:
    import argparse

    p = argparse.ArgumentParser(description="Sonos-Gruppen anzeigen und Ducking testen")
    p.add_argument("--duck", action="store_true", help="Test-Ducking: 3 s absenken, dann zurück")
    p.add_argument("--pause", action="store_true", help="Test-Pause: 3 s pausieren, dann weiter")
    p.add_argument("--stop", action="store_true", help="Sofort-Stopp auf allen Gruppen")
    p.add_argument("--target", type=int, default=15, help="Ducking-Ziel in %% (Default 15)")
    p.add_argument("--force", action="store_true",
                   help="Ducking auch ausführen, wenn gerade nichts spielt (Test)")
    args = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    logging.basicConfig(level=logging.DEBUG, format="%(asctime)s %(name)s %(message)s",
                        datefmt="%H:%M:%S")
    for noisy in ("soco", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)

    ctl = SonosController(duck_volume_percent=args.target)
    ctl.ignore_transport_state = args.force
    t0 = time.perf_counter()
    groups = ctl.discover()
    print(f"\nGefunden in {time.perf_counter() - t0:.1f} s: {len(groups)} Gruppe(n)")
    for g in groups:
        print(f"  • {g.label:40s} Coordinator={g.name} @ {g.coordinator_ip}  "
              f"Status={g.transport_state}  Gruppen-Lautstärke={g.volume}")
        print(f"    Mitglieder: {', '.join(g.member_names)}")

    if args.duck:
        ctl._refresh_states()  # bereitet den Snapshot vor (wie der laufende Poller)
        print(f"\nDucking auf {args.target} % …")
        t0 = time.perf_counter()
        ctl.duck()
        _wait_idle(ctl)
        print(f"  Befehl abgeschlossen nach {(time.perf_counter() - t0) * 1000:.0f} ms")
        ctl._refresh_states()
        for g in ctl.groups():
            print(f"  {g.label}: Lautstärke jetzt {g.volume} (ducked={g.ducked})")
        time.sleep(3)
        print("Restore …")
        ctl.restore()
        _wait_idle(ctl)
        ctl._refresh_states()
        for g in ctl.groups():
            print(f"  {g.label}: Lautstärke jetzt {g.volume} (ducked={g.ducked})")
    if args.pause:
        print("\nPause …")
        ctl.pause()
        _wait_idle(ctl)
        time.sleep(3)
        print("Weiter …")
        ctl.resume()
        _wait_idle(ctl)
    if args.stop:
        t0 = time.perf_counter()
        ctl.stop_now()
        print(f"\nSofort-Stopp gesendet ({(time.perf_counter() - t0) * 1000:.0f} ms)")
    ctl.stop()


def _wait_idle(ctl: SonosController, extra: float = 0.0) -> None:
    ctl.wait_idle()
    time.sleep(extra)


if __name__ == "__main__":
    _cli()

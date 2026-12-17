# OrbitDesk – Architektur-, Three.js- & State-Machine-Spec

Vorgabe von Sebastian, 16.12.2026. Verbindlich für die Weiterentwicklung der Leitwarte.
Grundsatz: Der Code-Kern spricht Git/GitHub, die Oberfläche übersetzt ins Bild. Keine
Raumschiff-Metaphern in Datenmodell, API oder Zuständen.

## 1. Grundregel (Anti-Drift-Direktive)

- **Backend, State & Datenmodell:** ausschließlich technische Git-/GitHub-Begriffe
  (`worktree`, `branch`, `prNumber`, `ciStatus`, `remoteSynced`). Keine Raumschiff-Metaphern
  im Code-Kern.
- **UI- & Three.js-Layer:** bilden diese technischen Zustände 1:1 auf Hangar, Schutzschild,
  Shuttles und Orbit-Bahnen ab. Keine Business-Logik in Render-Loops oder Animations-Callbacks.
- **Kapselung:** Die Three.js-Szene lebt in einer isolierten Render-Klasse
  (`HangarSceneController`). Sie konsumiert ausschließlich `HangarUiState` (read-only) und meldet
  Nutzerinteraktionen nur über Callbacks zurück (z. B. `onSelectOrbitTarget(missionId, targetProgress)`).

## 2. Repository-Kontext (Monorepo)

- **Lokales Gerät (Hangar):** ein lokales Git-Monorepo mit einem zentralen `main`-Branch. Projekte
  liegen als eigene Ordner (`projectScope`) darin; aktive Aufgaben laufen isoliert in eigenen
  `git worktree`-Verzeichnissen pro Branch.
- **Public Lab-Repo auf GitHub:** zentrales Remote für Issues, Branches, PRs und GitHub Actions (CI).
- **Public Schaufenster-Repo auf GitHub:** kuratierte, abgenommene Meilensteine nach PR-Merge
  (vorerst außerhalb der Hangar-Animation).

## 3. 3-Layer-Hybrid-Architektur (Fotorealismus bei minimaler GPU-Last)

Der gesamte Hangar wird **nicht** in 3D nachgebaut. Drei getrennte Schichten greifen ineinander:

| Layer (z-Index) | Technologie | Inhalt & Zweck |
| :--- | :--- | :--- |
| **Layer 1 (Hintergrund)** | Statisches Bild (WebP) | Vorgerenderter fotorealistischer Hangar inkl. Weltraum/Planet hinter dem Kraftfeld |
| **Layer 2 (3D-Szene)** | **Three.js** (transparenter WebGL-Canvas) | Elliptische 3D-Orbit-Bahnen, 3D-Shuttles (`.glb`), Triebwerks-Glow, farbige Schweife, Landeanflug rechts & Kran-Abtransport |
| **Layer 2b (optional Maske)** | Transparentes PNG/WebP-Overlay | Freigestellter Schutzschild-Rahmen, damit Orbit-Shuttles sauber dahinter fliegen und rechts durch das Kraftfeld eintreten |
| **Layer 3 (Vordergrund-UI)** | Natives **HTML / CSS / DOM** | Halbtransparentes Display unten (Links: Auftragsliste, Mitte: Gelandete Missionen, Rechts: AI Mission Agent & Voice/Comms). **Kein UI-Text in WebGL rendern.** |

## 4. Fotorealismus- & Ressourcen-Guardrails (Pflicht für Three.js)

Die App läuft stundenlang als Leitwarte neben IDE und lokalen KI-Agenten. Harte Effizienzregeln:

- **Shuttles ohne GPU-Fresser:** ein einziges schlankes Low-Poly-Shuttle-Asset (`.glb` mit
  gebackenen PBR-Maps: Albedo, Normal, Roughness, Metalness) wird für alle Shuttles geteilt;
  Unterscheidung über Projektfarbe, Schweif und Kennung.
- **Licht & Metallglanz:** eine kleine, vorgebackene HDRI/Environment-Map (`PMREMGenerator`)
  plus ein `DirectionalLight` (passend zur Hangar-Beleuchtung) für realistische Rumpf-Reflexe.
- **Kein Echtzeit-Schattenwurf:** `renderer.shadowMap.enabled = false`. Beim Landen rechts
  stattdessen eine weiche Schatten-Plane (Blob-Shadow mit Alpha-Verlauf) auf dem Hangarboden.
- **Kein schweres Post-Processing:** kein UnrealBloom, kein SSAO. Triebwerks-Glühen,
  Schutzschild-Schimmer und Projekt-Schweife über additive Glow-Sprites und leichte Ribbon-Meshes.
- **Harte Performance-Deckel:**
  - Renderer: `alpha: true`, `antialias: true`, `powerPreference: 'default'`.
  - Pixel-Ratio: `renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5))`.
  - **Adaptives Frame-Pacing:** im ruhigen `IN_ORBIT`-Betrieb 30 FPS; nur während Interaktion
    (Drag/Klick) oder Lande-/Kran-Animation kurz 60 FPS.
  - **Idle-Pause:** bei verdecktem Tab oder minimiertem Fenster (`document.hidden` /
    `visibilitychange`) den `requestAnimationFrame`-Loop vollständig pausieren.
  - **Memory-Hygiene:** beim Entfernen von Meshes/Schweifen konsequent `.dispose()` auf
    Geometrien und Materialien.

## 5. Deterministische Shuttle-Zustandsmaschine (Uhrzeigersinn-Loop)

Räumlicher Fluss: **Links (Beladen/Start) → Orbit (Links nach Rechts) → Rechts (Landen/Ausräumen)
→ Kran nach hinten (aus dem Sichtfeld)**

| State (`MissionState`) | Technischer Auslöser (Git / GitHub) | Visuelle Position & Animation | UI-Panel im Display |
| :--- | :--- | :--- | :--- |
| `BACKLOG` | Offenes Issue ohne Worktree | Kein Shuttle im Sichtfeld | Links: Auftragsliste |
| `LOADING_LEFT` | Worktree + Branch werden angelegt | Shuttle taucht links auf, belädt und startet | Links: Status `STARTING` |
| `IN_ORBIT` | Worktree aktiv (Commits / `git push`) | elliptische 3D-Bahn (links nach rechts), Schweif in Projektfarbe | Links: Status `ACTIVE` |
| `APPROACH_RIGHT` | PR `open` (CI läuft / Review) | Einflug rechts durchs Schutzschild (bei `ciStatus === 'FAILURE'`: Warteposition + Alert) | Mitte: Approaching / Rechts: CI-Log |
| `UNLOADING_RIGHT` | PR `merged` in `main` (oder lokaler Direkt-Merge) | Shuttle parkt rechts auf der Rampe (mit Boden-Blob-Shadow), wird ausgeräumt | Mitte: Unloading / Syncing |
| `CRANE_EXIT` | Pull fertig + Timer (Default 6 s) oder Worktree-Cleanup | Kran hebt das Shuttle nach hinten aus dem Sichtfeld | Mitte: Eintrag in Gelandete Missionen |

**Übergangsregeln:**

1. `git fetch` ändert niemals den `MissionState`, sondern aktualisiert nur `remoteAheadCount`.
2. Ein lokaler Direkt-Merge (ohne PR) springt von `IN_ORBIT` direkt auf `UNLOADING_RIGHT` → `CRANE_EXIT`.
3. Kein Rückwärtssprung von rechts nach links: Jedes gelandete Shuttle verlässt die Bühne über `CRANE_EXIT`.

## 6. Entkoppelte Queue-Architektur

- **Git-Merge-Queue (Backend/GitHub):** serialisiert Merges auf den gemeinsamen `main`.
- **Rampen-Animations-Queue (Frontend, FIFO):** die rechte Rampe zeigt immer maximal ein aktives
  Shuttle in `APPROACH_RIGHT` / `UNLOADING_RIGHT` / `CRANE_EXIT`. Mehrere kurz aufeinander folgende
  PRs warten im Orbit vor dem Schutzschild und landen nacheinander — ohne Git auszubremsen.

## 7. Orbit-Flugphysik, Projektfarbe & Interaktion

- **Bahnform:** elliptische 3D-Kurve (`CatmullRomCurve3` / Ellipse) über dem Planeten hinter dem
  Schutzschild, parametrisiert über `progress` (0.0 links bis 1.0 rechts).
- **Farbe & Schweif:** jedes Projekt hat eine feste `projectColor`; Bahn-Streifen und
  Fade-Out-Ribbon-Schweif tragen diese Farbe.
- **Striktes Vorwärts-Heading + Banking:** Nase immer entlang der Bahntangente, in Kurven leichte
  Neigung. Kein Rückwärtsflug, kein Zappeln.
- **Autonome Warteschleifen (`HOLDING_LOOP`):** in `IN_ORBIT` darf ein Shuttle in ruhigen
  Zufallsintervallen eine enge Vorwärts-Schleife fliegen; bricht sofort sauber ab bei Klick oder
  State-Wechsel.
- **Interaktive Steuerung per Raycasting:**
  - Klick oder Ziehen auf einem Orbit-Streifen setzt `targetProgress` für das gewählte Shuttle.
  - Ziel voraus (`targetProgress > progress`): sanft vorwärts beschleunigen.
  - Ziel zurück (`targetProgress < progress`): `REPOSITION_LOOP` — geschwungene Vorwärts-Wendeschleife
    nach links hinter das Ziel, dann vorwärts auf die Zielposition.

## 8. Datenmodell (Vertrag)

Die Spec führt das Modell als TypeScript. Die Leitwarte ist heute ES5 in
`src/master_schalter/leitwarte_ui.py` ohne Build-Schritt. Bis zu einer anderen Entscheidung gilt:
**die Namen und Strukturen aus diesem Modell sind verbindlich**, auch in JavaScript
(`missionState`, `ciStatus`, `orbit.progress`, `targetProgress`, `maneuver`).

```ts
export type MissionState =
  | 'BACKLOG'
  | 'LOADING_LEFT'
  | 'IN_ORBIT'
  | 'APPROACH_RIGHT'
  | 'UNLOADING_RIGHT'
  | 'CRANE_EXIT';

export type CiStatus = 'NONE' | 'PENDING' | 'SUCCESS' | 'FAILURE';

export type FlightManeuver = 'CRUISE' | 'HOLDING_LOOP' | 'REPOSITION_LOOP';

export interface OrbitPosition {
  laneIndex: number;              // Bahn-Ebene im Orbit
  progress: number;               // 0.0 (links) bis 1.0 (rechts)
  targetProgress: number | null;  // Durch Klick/Drag gesetztes Ziel
  maneuver: FlightManeuver;       // Aktuelles Flugmanöver
  loopAngle: number;              // 0..2*PI während HOLDING_LOOP / REPOSITION_LOOP
}

export interface ShuttleMission {
  id: string;
  issueId: string;
  title: string;
  projectScope: string;           // Ordnername im Monorepo
  projectColor: string;           // Hex-Farbe für Bahn-Streifen & Schweif
  branchName: string | null;
  worktreePath: string | null;
  state: MissionState;
  prNumber: number | null;
  ciStatus: CiStatus;
  remoteSynced: boolean;
  orbit: OrbitPosition;
}

export interface HangarUiState {
  missions: ShuttleMission[];
  activeLandingMissionId: string | null;
  landingQueueIds: string[];      // FIFO-Queue für die rechte Rampe
  remoteAheadCount: number;       // Ergebnis aus git fetch (rein informativ)
  craneDelayMs: number;           // Default: 6000
}
```

## 9. Umsetzungs-Reihenfolge (strikt stufenweise)

1. **Sprint 1 (Vertical Slice):** 3-Layer-Layout (Hangar-Bild + transparenter Three.js-Canvas +
   HTML-Display unten), Flugbahnen, Projekt-Schweife, Klick-Wendeschleifen (`REPOSITION_LOOP`),
   rechte FIFO-Landung, Performance-Guardrails (30/60 FPS, Visibility-Pause) mit einer leichten
   Platzhalter-Geometrie. Die Daten kommen aus der bestehenden `/api/board`-Quelle; eigene
   Mock-Daten nur für Animationen, die es noch nicht gibt.
2. **Sprint 2 (Feinschliff):** Platzhalter gegen das finale Low-Poly-`.glb` mit PBR-Maps,
   PMREM-Environment, additivem Triebwerks-Glow und Boden-Blob-Shadow tauschen; Kamera pixelgenau
   auf das Hangar-Bild kalibrieren.
3. **Sprint 3 (Git-/GitHub-Anbindung):** Worktrees/Branches und PR-/CI-Status vollständig an den
   `HangarUiState` anbinden (heute teilweise vorhanden).

## 10. Arbeitsweise für dieses Projekt (Shuttle-Zyklus)

Verbindlich, weil es der Ablauf ist, den Sebastian auch im Bild wiederfindet:

1. **Ein Issue, ein Branch, ein Arbeitsbaum, ein Shuttle.** Nie zwei Issues in einem Baum,
   nie zwei Bäume für ein Issue. Der Hauptordner bleibt auf `main` und wird dort nicht bebaut.
2. **Beladen:** Issue übernehmen, Arbeitsbaum `wt-orbitdesk-<kurz>-<nr>` ab `origin/main`,
   Branch `<typ>/orbitdesk-<kurz>-<nr>`. Erst danach Code.
3. **Flug:** Arbeit im Baum, kleine Scheiben. Prüfbefehl grün → Push → Pull Request mit
   `Closes #<nr>`. Kein Direkt-Commit auf `main`.
4. **Landung:** CI grün (alle Pflicht-Checks) plus Gegenprüfung nach Risikostufe, dann Merge.
   Das Issue schließt mit dem Merge.
5. **Abräumen:** Branch löschen (lokal und remote), Arbeitsbaum auf `main` zurücksetzen und
   sauber stehen lassen (Flottenmodell, ein Schreibtisch je Projekt); nur überzählige oder alte
   Bäume werden entfernt — bei offenen Änderungen erst als Patch sichern. Danach im Hauptordner
   `git pull --ff-only`. Erst dann wird das nächste Issue geladen.
6. **Pause statt Abbruch:** Wird ein Issue gestoppt, bleibt der Baum stehen; die Fortsetzung
   passiert in genau diesem Baum — auch wenn der Harness wechselt.
7. **Warteschlange:** Weitere Issues warten, bis das laufende abgeräumt ist. Es gibt keine
   Parallelarbeit am selben Baum und keinen Rückweg über einen alten Branch.

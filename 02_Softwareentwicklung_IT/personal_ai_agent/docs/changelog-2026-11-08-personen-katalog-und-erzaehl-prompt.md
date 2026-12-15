# Änderungsprotokoll: Personen-Katalog Aggregation & Geschichten-Perspektiven

**Datum:** 08.11.2026  
**Bereich:** `02_Softwareentwicklung_IT/personal_ai_agent`  
**Autor:** Antigravity  

---

## 1. Ausgangslage & Problem

1. **Personen-Katalog:**
   - Gesichter, die im Bild-Editor oder im Erzählmodus benannt wurden, landeten in `bild_korrekturen.json` oder `zugeordnete_gesichter.json`.
   - Der Personen-Katalog (`/api/gruppen/personen` via `gruppen_quiz.personen()`) aggregierte primär `bestaetigte_namen.json`. Personen, die nur in `bild_korrekturen.json` oder manuellen Zuordnungen existierten, tauchten im Katalog nicht auf.
   - Der Aufruf der Detailansicht (`gruppen_quiz.person()`) oder das Umbenennen (`gruppen_quiz.umbenennen()`) brach mit Fehlermeldungen ab (*„Keine benannte Person mit diesem Namen“*), wenn keine Quiz-Gruppe in `bestaetigte_namen.json` vorlag.

2. **Geschichten-Prompt:**
   - Wurde ein Foto von vor 2013 ohne Sebastian in der „Ich-Form“ erzählt (z. B. nur mit Bruder Daniel), übernahm die KI fälschlicherweise die Identität des Bruders (*„Ich, Daniel...“*).
   - Wurden Vor- und Nachname eingepflegt, formulierte die KI steife Passiv-Floskeln (*„...wurde Vorname Nachname genannt“*).
   - Fotos vor 2013/2014 entstanden ohne eigenes Smartphone (Sony Xperia T erst ab 2013/2014) über die Familienkamera/Elternhandys. Der Entstehungskontext fehlte der KI.

---

## 2. Änderungen

### Backend
1. **`backend/app/services/gruppen_quiz.py`**:
   - `personen()`: Aggregiert lückenlos alle drei Quellen (`bestaetigte_namen.json`, `zugeordnete_gesichter.json`, `bild_korrekturen.json`). Berechnet für Personen ohne Quiz-Gruppe aus den normalisierten Bounding-Boxen (`bbox_norm`) mittels `_pixel_aus_norm` das pixelgenaue Vorschaubeispiel (`fileid`, `index`, `bbox`, `breite`, `hoehe`, `aufnahme: None`).
   - `person(name)`: Sucht bei fehlender Quiz-Gruppe tolerant in `_profile_laden()`, `_korrekturen_lesen()` und `zugeordnet_lesen()`. Liefert `ok: True` mit Profil und Vorschlägen zurück.
   - `umbenennen(alt, neu)`: Prüft die Existenz der Person über alle vier Quellen (`namen`, `vorgaben_daten`, `korrekturen`, `profile`). Benennt Rahmen in `bild_korrekturen.json`, manuelle Zuordnungen und das Profil atomar um.

2. **`backend/app/services/geschichte_erzaehlen_ki.py`**:
   - `_perspektive_zeile(perspektive, ist_ich_im_bild)`: Strikte Rollenklarheit. Das „Ich“ ist immer der Erzähler selbst (zur Wahrung des PII-Schutzes neutral formuliert, um PII-Shield-Leaks zu vermeiden). Ist der Erzähler nicht im Bild, blickt er als Beobachter und Familienmitglied zurück.
   - `baue_nachricht(...)`:
     - Rollenklarheitsregel: Untersagt Identitätsübernahme anderer Personen.
     - Natürliche Namensnennung: Verbot von bürokratischen Vollnamen-Wiederholungen und „wurde genannt“-Floskeln.
     - Fotografen-Heuristik (< 2013): Erkennt Aufnahmen vor 2013 und gibt den elterlichen Entstehungskontext (Mama/Papa/Familienkamera) an.

### Tests
- `backend/tests/test_personen_katalog_quellen.py` (3 neue Tests):
  - `test_personen_aggregiert_bild_korrekturen_und_zugeordnete`
  - `test_person_detail_fuer_bild_korrektur_person`
  - `test_umbenennen_fuer_bild_korrektur_person`
- `backend/tests/test_geschichte_erzaehlen_ki.py` (3 neue Tests):
  - `test_perspektive_ich_ohne_sebastian_im_bild`
  - `test_natuerliche_namensnennung_regel`
  - `test_fotografen_heuristik_vor_2013`
- Gesamtergebnis: 118 Tests via `tor.py` grün (Exit-Code 0).

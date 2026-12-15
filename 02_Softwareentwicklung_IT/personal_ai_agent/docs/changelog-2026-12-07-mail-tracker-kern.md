# Mail-Tracker Schritt 1: Kern des Bewerbungstrackers (07.12.2026)

Issue #284, Epic #283. Plan: `.hermes/plans/mail-bewerbungstracker.md` (Fassung 2, lokal).

## Was neu ist

Paket `backend/app/services/mail/`. Es enthält noch keinen echten Postfach-Adapter, keine CLI und keinen Zeittakt; das kommt in den Schritten 2 bis 6.

| Datei | Aufgabe |
|---|---|
| `modelle.py` | `MailKopf` (lebt nur im Speicher), `Ordner`, `AdapterErgebnis`, Adapter-Schnittstelle |
| `tracker_db.py` | SQLite-Schema (Plan §3), `transaktion()` mit `BEGIN IMMEDIATE`, `secure_delete` |
| `status.py` | Status nur vorwärts, Endzustände, Gleichstandsregel, Vergleichsdatum nachziehen |
| `einstufung.py` | Regeln, Maskierung, Modell nur bei Zweifel (`zdr_modell`) |
| `zuordnung.py` | eindeutige Zuordnung Mail → Bewerbung |
| `mitteilung.py` | Zustellung mit gespeicherten Zuständen, höchstens zwei Anzeigen |
| `lauf.py` | Lauf-Sperre, Ablauf je Konto und Ordner, Bericht |
| `attrappe.py` | Attrappen-Adapter für Tests und spätere Probeläufe |

## Was gespeichert wird und was nicht

Gespeichert werden nur Kennungen (Mail-Schlüssel, Message-ID, In-Reply-To), ein Hash der References, das Maildatum, die Einstufung, die Zuordnung und das Protokoll. **Nie** gespeichert werden Betreff, Mailtext, Absenderadresse oder Rohmail. Ein Test liest die Datenbankdatei roh und prüft das.

## Eigene Entscheidungen beim Bau (nicht wörtlich im Plan)

1. **Relevanzfilter.** Eine Mail aus dem Posteingang wird nur bearbeitet, wenn sie im Bewerbungsordner liegt, einen Bewerbungsbezug hat (z. B. „Bewerbung“, „application“, „Vorstellungsgespräch“) oder per Message-ID oder Verlauf an eine bekannte Mail anschließt. Alle anderen Mails werden **ignoriert**: Sie werden nicht gespeichert und gehen nie ans Modell. Ohne diesen Filter landete jeder Newsletter als „unklar“ auf der Prüfliste.
2. **Firmenabgleich.** Der Firmenname wird normalisiert: Kleinschrift, Umlaute umschrieben, Rechtsformen wie GmbH, AG oder SE entfernt. Alle übrigen Wörter müssen als ganze Wörter in Absender oder Betreff stehen. So passt „Nordlicht Software GmbH“ auf `jobs@nordlicht-software.example`. Es gibt keinen unscharfen Vergleich. Treffen mehrere Firmen zu, entscheidet nur noch die Stelle.
3. **Kopien werden nicht ans Modell geschickt.** Eine Dublette oder eine Weiterleitung mit bekanntem Original wird nur nach Regeln eingestuft und als Beleg angehängt.
4. **Fehlermeldung beim dritten Fehler in Folge.** Die Meldung kommt genau einmal, beim dritten Fehler, nicht bei jedem weiteren. Ihre Kennung ist `bewerbung-fehler-<konto>`.
5. **Prozessprüfung der Lauf-Sperre.** Unter Windows läuft die Prüfung über `OpenProcess` und `GetExitCodeProcess`, nie über `os.kill(pid, 0)`, denn das sendet dort ein Abbruchsignal. Unter Android/Termux bleibt es bei `os.kill(pid, 0)`.

## Planprüfung

Prüfer ist Codex mit `gpt-6-astra` (OpenAI-GPT-Familie), Planer ist Claude.

Runde 16 fand einen Fehler: Eine verspätet abgeholte Rückfrage konnte eine neuere Einladung verdrängen. Er ist behoben, gleichrangige neuere Belege ziehen jetzt das Vergleichsdatum nach. Die Abnahmefälle sind `test_gleichrangiger_neuerer_beleg_zieht_datum_nach` und `test_verspaetete_rueckfrage_verdraengt_neuere_einladung_nicht`.

## Prüfung

`backend/.venv/Scripts/python.exe -m pytest tests/test_mail_tracker_regeln.py tests/test_mail_tracker_lauf.py -q` → 53 grün. Volltest siehe PR.

## Prüfung PR #330 (Ergebnisprüfung, Runde 1) und Fix-Runde 1 — 09./10.12.2026

Prüfer: Codex (`gpt-6-astra`, OpenAI-GPT-Familie); Urteil **EINWAND** mit drei
P1-Befunden (Protokoll `.hermes/pruefkreis/mail-tracker-pr330.md`). Codex war
danach im 5-h-Limit; die Fix-Runde führte Hermes aus (Worker laut
Master-Schalter: `aufgeloester_worker = hermes`, DeepSeek V4.1 Flash).

Behebungen:
1. **Laufsperre atomar** (`lauf.py`): Die Übernahme einer verwaisten Sperre
   schafft die alte Sperre jetzt per `os.rename` ATOMAR beiseite und prüft den
   Beute-Inhalt erneut — wer eine frisch angelegte fremde Sperre erwischt, legt
   sie unversehrt zurück und meldet „läuft schon“. Vorher waren Inhaltsvergleich
   und Löschen getrennt; zwei Prozesse konnten gleichzeitig übernehmen.
   Tests: `test_uebernahme_rueckt_fremde_neue_sperre_unversehrt_zurueck`,
   `test_uebernahme_laesst_keine_beute_datei_zurueck`.
2. **Relevanzfilter kennt den aktuellen Abruf** (`lauf.py`): Verweise auf
   Message-IDs des laufenden Abrufs gelten als bekannt, obwohl gespeichert erst
   später wird — die Antwort auf eine neue Bewerbungsmail geht nicht mehr
   verloren. Test: `test_antwort_im_selben_abruf_ist_relevant`.
3. **„Leider“ allein ist keine Absage** (`einstufung.py`): „leider“ steht nicht
   mehr in der Absage-Wortliste (konkrete Wendungen wie „leider müssen wir
   Ihnen mitteilen“ bleiben); zusätzlich hebeln Verzögerungs-Signale
   („verzögert“, „dauert noch“, …) eine Absage auf, solange kein hartes
   Absage-Wort fällt. Tests: `test_verzoegerung_ist_keine_absage`,
   `test_verzoegerung_muster_mit_leider_wendung_bleibt_zweifel`,
   `test_harte_absage_bleibt_trotz_leider_wendung`.

Beleg: `pytest tests/test_mail_tracker_regeln.py tests/test_mail_tracker_lauf.py -q`
→ **59 grün**; alle Mail-Tests (`-k mail`) → **71 grün**. Re-Prüfung durch eine
andere Modellfamilie steht offen (Codex war im Limit; Prüflauf folgt).

# Changelog 22.11.2026: Erzähler-Modus der KI-Geschichte bleibt in der dritten Person

## Befund (Sebastian)
Im Modus „Erzähler“ schrieb die KI-Anlassgeschichte teils Ich-Sätze. Sie erwähnte Sebastian auch dann,
wenn er beim Anlass nicht dabei war (z. B. ein Familienurlaub ohne ihn).

## Ursache
`geschichte_erzaehlen_ki.baue_nachricht` stellte im Erzähler-Modus nur die Perspektivzeile um
(„neutrale Erzählersicht“). Alle übrigen Vorgaben liefen unverändert in Ich-Form mit:
- „Meine Erinnerung ist der Kern: übernimm jede inhaltliche Aussage …“
- „Rollenklarheit: Das 'Ich' ist immer der Erzähler …“, Beispiel „mein Bruder“
- Entstehungskontext „Der Erzähler hatte damals noch kein eigenes Smartphone …“
- „Meine Erinnerung dazu: …“

Die Notizen hat Sebastian in Ich-Form eingesprochen, und das Modell sollte sie sinngetreu übernehmen.
Dabei rutschten die Ich-Sätze und er selbst in die Geschichte. Der zweite Prompt in `erzaehl_service`
(`GESCHICHTE_SYSTEM_PROMPT`) wird nirgends benutzt und ist nicht beteiligt.

## Änderung
Im Erzähler-Modus bekommt das Modell eigene Regeln. Am Ich-Modus ändert sich nichts.
- Die Erinnerungen bleiben der Kern. Sie stammen vom Verfasser in Ich-Form und werden in die dritte Person
  umgeschrieben: kein „ich/mich/mir/mein/wir/uns/unser“.
- Ist der Verfasser nicht unter den Personen auf den Bildern, gilt: Er war nicht dabei und wird nicht
  erwähnt, auch nicht als Erzähler oder Beobachter.
- Der Entstehungskontext (vor 2013) nennt nur noch, dass die Fotos von den Eltern stammen.
- Die Notiz heißt „Erinnerungen des Verfassers (Ich-Form, in die dritte Person umschreiben)“.

## Prüfung
- `tests/test_geschichte_erzaehler_perspektive.py`: 6 Tests, davon 4 vorher rot. Nur erfundene Daten.
- Geschichten-Tests (`test_geschichte_erzaehlen_ki`, `test_erzaehlen_ki_einbindung`, `test_erzaehlen_ki_geschichte`,
  `test_erzaehlen_geschichte_trennung`, `test_erzaehlen_bilder_info_erweitert`): grün.
- Geprüft ist die Nachricht an das Modell, nicht seine Antwort. Ob das Modell sich daran hält, zeigt erst ein
  neues Erzeugen der Geschichte am Handy.

## Nicht Teil dieser Änderung
Sebastians zweiter Wunsch: Ort und die benannten Personen sollen stärker in die Geschichte. Das ist eine
Gestaltungsfrage (wie viel Ortswissen darf ergänzt werden, Personen je Bild zuordnen) und kommt nach seiner Entscheidung.

"""Unabhaengige Abnahmetests fuer readFREE: Vorlese-Normalisierung und Aufwandsschaetzung."""
from __future__ import annotations

import math
import unicodedata

import pytest

import kern
from kern import Aktion, Auswahl, Vorleser, entscheide, normalisiere, stueckeln


def _hat_steuer_oder_formatzeichen(text: str) -> bool:
    return any(unicodedata.category(ch).startswith('C') for ch in text)


@pytest.mark.parametrize(
    'eingabe',
    [
        'Text\x00mit\x07Null\x08und\x1fSteuer.',
        'DEL\x7f und C1\x80 bis \x9f Test.',
        '\x1b[31mFehler:\x1b[0m \x1b]0;Titel\x07Text.',
        '\ufeffWeich\u00adTrenn\u200bZero\u200dJoin\u202eBidi\u2066Iso\u2069Ende.',
        'Wort1\u00a0Wort2\tWort3\vWort4\fWort5.',
        'Absatz eins.\r\n\u0085Absatz\u2028zwei\u2029drei.',
    ],
)
def test_alle_bloecke_und_normalisiere_sind_frei_von_steuer_und_formatzeichen(eingabe: str) -> None:
    norm = normalisiere(eingabe)
    assert norm
    assert norm == norm.strip()
    assert '  ' not in norm
    assert not _hat_steuer_oder_formatzeichen(norm)

    bloecke = stueckeln(eingabe)
    assert bloecke
    for block in bloecke:
        assert block
        assert block == block.strip()
        assert '  ' not in block
        assert not _hat_steuer_oder_formatzeichen(block)


def test_ansi_escape_sequenzen_hinterlassen_keine_restklammern() -> None:
    assert stueckeln('\x1b[1;31mWarnung:\x1b[0m Alles gut.') == ['Warnung: Alles gut.']
    assert stueckeln('\x1b]0;Titel\x07Erster Satz.') == ['Erster Satz.']
    assert stueckeln('\x1b]8;;https://example.invalid\x1b\\Hinweis\x1b]8;;\x1b\\ folgt.') == ['Hinweis folgt.']


def test_weiche_trennstriche_und_unsichtbare_zeichen_verbinden_woerter_sauber() -> None:
    text = 'Sicher\u00adheits\u00adpruefung mit \ufeffZero\u200bWidth.'
    assert stueckeln(text) == ['Sicherheitspruefung mit ZeroWidth.']


def test_nul_sentinel_im_eingabetext_wird_nicht_zu_abkuerzung_verfaelscht() -> None:
    bloecke = stueckeln('Hallo \x000\x00 Welt.')
    assert bloecke == ['Hallo 0 Welt.']
    assert 'z. B.' not in bloecke[0]


def test_nur_steuer_und_formatzeichen_ergibt_leere_ausgabe_und_hinweis() -> None:
    text = '\x00\x07\x1b[31m\x1b[0m\u00ad\u200b\ufeff  \r\n\t'
    assert normalisiere(text) == ''
    assert stueckeln(text) == []
    assert entscheide(False, '', text) is Aktion.HINWEIS


def test_entscheide_erkennt_identischen_text_trotz_ansi_und_nbsp() -> None:
    auswahl = '\x1b[32mHallo\x1b[0m\u00a0Welt.\ufeff'
    assert entscheide(True, 'Hallo Welt.', auswahl) is Aktion.STOPPEN


def test_abkuerzungen_und_blockgrenzen_bleiben_nach_normalisierung_erhalten() -> None:
    absaetze = [
        'Dr. Beispiel\u00a0erklaert z. B. einen langen Ablauf\u00adpunkt fuer den Test.',
        'Dieser zweite Abschnitt folgt, d. h. er enthaelt mehr Text ' + ' '.join(f'Satz {i}.' for i in range(25)),
    ]
    text = '\r\n\r\n'.join(absaetze)
    bloecke = stueckeln(text)
    assert len(bloecke) >= 2
    assert len(bloecke[0]) <= kern.ERST_MAX
    assert all(len(b) <= kern.FOLGE_MAX for b in bloecke)
    assert 'z. B. einen' in ' '.join(bloecke)
    assert all(not _hat_steuer_oder_formatzeichen(b) for b in bloecke)


@pytest.mark.parametrize(('erst_max', 'folge_max'), [(0, 10), (10, 0), (-5, 10), (10, -1)])
def test_stueckeln_lehnt_ungueltige_blockgrenzen_ab(erst_max: int, folge_max: int) -> None:
    with pytest.raises(ValueError):
        stueckeln('Ein kurzer Satz.', erst_max=erst_max, folge_max=folge_max)


def test_schaetze_vorlese_aufwand_ohne_preis_ist_deterministisch() -> None:
    text = '\x1b[34mHallo\x1b[0m\u00a0Welt.\r\n\r\n' + ' '.join(
        f'Erfundener Satz Nummer {i} fuer die Ausgabe.' for i in range(12)
    )
    bloecke = stueckeln(text)
    erster = kern.schaetze_vorlese_aufwand(text)
    zweiter = kern.schaetze_vorlese_aufwand(text)
    assert isinstance(erster, kern.VorleseAufwand)
    assert erster == zweiter
    assert erster.roh_zeichen == len(text)
    assert erster.normalisierte_zeichen == len(normalisiere(text))
    assert erster.tts_zeichen == sum(len(b) for b in bloecke)
    assert erster.bloecke == len(bloecke)
    assert erster.erster_block_zeichen == len(bloecke[0])
    assert erster.geschaetzte_kosten_usd is None


def test_schaetze_vorlese_aufwand_berechnet_kosten_und_weist_ungueltige_preise_ab() -> None:
    aufwand = kern.schaetze_vorlese_aufwand('Hallo\u00ad Welt.', preis_pro_1m_zeichen_usd=15.0)
    assert aufwand.tts_zeichen == len('Hallo Welt.')
    assert aufwand.geschaetzte_kosten_usd == pytest.approx(aufwand.tts_zeichen * 15.0 / 1_000_000)

    leer = kern.schaetze_vorlese_aufwand('\x00\x1b[31m\x1b[0m\u200b', preis_pro_1m_zeichen_usd=15.0)
    assert leer.bloecke == 0
    assert leer.tts_zeichen == 0
    assert leer.erster_block_zeichen == 0
    assert leer.geschaetzte_kosten_usd == 0.0

    for ungueltig in (-0.01, math.nan, math.inf, -math.inf, True, False):
        with pytest.raises(ValueError):
            kern.schaetze_vorlese_aufwand('Hallo Welt.', preis_pro_1m_zeichen_usd=ungueltig)


def test_vorleser_reicht_nur_bereinigte_bloecke_an_sitzung_weiter() -> None:
    sitzungen = []
    hinweise = []

    class DummyAnzeige:
        def start(self, rechteck):
            pass

        def fortschritt(self, nr, gesamt):
            pass

        def pause(self, pausiert):
            pass

        def verbergen(self):
            pass

        def hinweis(self, text, rechteck=None):
            hinweise.append(text)

    class DummySitzung:
        laeuft = True
        pausiert = False

        def __init__(self, bloecke):
            self.bloecke = list(bloecke)

        def starten(self):
            pass

        def stoppen(self):
            self.laeuft = False

        def pause_umschalten(self):
            self.pausiert = not self.pausiert

    auswahlen = iter(
        [
            Auswahl('\x1b[31mHallo\x1b[0m \x000\x00\u00adWelt.'),
            Auswahl('\x00\x1b[31m\x1b[0m\u200b\u00ad'),
        ]
    )

    def fabrik(bloecke, _melde):
        s = DummySitzung(bloecke)
        sitzungen.append(s)
        return s

    vorleser = Vorleser(lambda: next(auswahlen), lambda t: t, fabrik, DummyAnzeige())
    vorleser.tastendruck()
    assert len(sitzungen) == 1
    assert sitzungen[0].bloecke == ['Hallo 0Welt.']
    assert all(not _hat_steuer_oder_formatzeichen(b) for b in sitzungen[0].bloecke)

    sitzungen[0].laeuft = False
    vorleser.tastendruck()
    assert len(sitzungen) == 1
    assert len(hinweise) == 1

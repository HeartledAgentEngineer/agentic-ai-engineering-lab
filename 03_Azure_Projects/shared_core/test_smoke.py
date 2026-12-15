"""Smoke-Test für azure_free_core — nach Bootstrap und pip install ausführen.

Aus 03_Azure_Projects:

    ./.venv/Scripts/python.exe shared_core/test_smoke.py --schluessel             (still, nur Bytes)
    ./.venv/Scripts/python.exe shared_core/test_smoke.py --schluessel --mit-ton   (über Lautsprecher)

--schluessel: Speech und Vision im Schlüsselmodus (die F0-Ressourcen haben noch keine
eigene Subdomain für Entra); Foundry bleibt schlüsselfrei, außer AZURE_FOUNDRY_AUTH_MODE
ist ausdrücklich gesetzt (Umgebung oder .env).

Prüft die sieben Pakete, die .env und ruft dann wirklich die kostenlosen
F0-Dienste auf: OCR an einem im Speicher erzeugten Testbild („Hallo Azure F0"),
deutsche Sprachausgabe und die LLM-Glättung. Exit-Code 0 = alles grün.
"""

from __future__ import annotations

import argparse
import asyncio
import importlib.util
import os
import sys
from io import BytesIO
from pathlib import Path

HIER = Path(__file__).resolve().parent
if str(HIER) not in sys.path:
    sys.path.insert(0, str(HIER))

PAKETE = (
    ("azure.cognitiveservices.speech", "azure-cognitiveservices-speech"),
    ("azure.ai.vision.imageanalysis", "azure-ai-vision-imageanalysis"),
    ("azure.identity", "azure-identity"),
    ("openai", "openai"),
    ("httpx", "httpx"),
    ("dotenv", "python-dotenv"),
    ("PIL", "pillow"),
)

ZUGANG_PFLICHT = ("AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION", "AZURE_VISION_KEY", "AZURE_VISION_ENDPOINT")


def pakete_pruefen() -> list[str]:
    """Pip-Namen der Pakete, die in diesem Interpreter fehlen."""
    fehlend: list[str] = []
    for modul, paket in PAKETE:
        try:
            vorhanden = importlib.util.find_spec(modul) is not None
        except (ModuleNotFoundError, ValueError):
            vorhanden = False
        if not vorhanden:
            fehlend.append(paket)
    return fehlend


def _schrift(groesse: int):
    from PIL import ImageFont

    for pfad in (
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(pfad, groesse)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=groesse)  # Pillow >= 10.1
    except TypeError:
        return ImageFont.load_default()


def testbild_erzeugen() -> bytes:
    """Dummy-Bild im Arbeitsspeicher mit dem Text „Hallo Azure F0" (keine Datei auf der Platte)."""
    from PIL import Image, ImageDraw

    bild = Image.new("RGB", (640, 240), "white")
    zeichner = ImageDraw.Draw(bild)
    zeichner.text((40, 80), "Hallo Azure F0", fill="black", font=_schrift(64))
    puffer = BytesIO()
    bild.save(puffer, format="PNG")
    return puffer.getvalue()


def _schluesselmodus_setzen(umgebung) -> None:
    """--schluessel: Speech and Vision with key; Foundry stays keyless.

    Foundry is pinned to Entra unless AZURE_FOUNDRY_AUTH_MODE is set explicitly,
    so a leftover global AZURE_AUTH_MODE=key cannot switch Foundry to key mode.
    """
    umgebung["AZURE_SPEECH_AUTH_MODE"] = "key"
    umgebung["AZURE_VISION_AUTH_MODE"] = "key"
    if not umgebung.get("AZURE_FOUNDRY_AUTH_MODE"):
        umgebung["AZURE_FOUNDRY_AUTH_MODE"] = "entra"


def _fehlertext(fehler: Exception, details: bool) -> str:
    """Default: only the error class. --details adds the core's message: for a Speech cancellation that
    includes the reason and the SDK's error_details verbatim; other SDK/HTTP errors are already reduced
    to class + status by the core."""
    return f"{type(fehler).__name__}: {fehler}" if details else f"{type(fehler).__name__} (Details mit --details)"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Smoke-Test für azure_free_core (setzt eingerichtete F0-Ressourcen voraus)."
    )
    parser.add_argument("--mit-ton", action="store_true", help="Sprachausgabe über den Standard-Lautsprecher abspielen")
    parser.add_argument(
        "--schluessel",
        action="store_true",
        help=(
            "Speech und Vision mit Schlüssel statt Entra (F0-Ressourcen ohne eigene Subdomain); "
            "Foundry bleibt Entra, außer AZURE_FOUNDRY_AUTH_MODE ist ausdrücklich gesetzt"
        ),
    )
    parser.add_argument(
        "--details",
        action="store_true",
        help="Meldung des Kerns zusätzlich zur Fehlerklasse ausgeben (bei Speech-Abbruch inkl. SDK-error_details im Wortlaut; andere SDK-/HTTP-Fehler bleiben auf Klasse und Status gekürzt; nur lokal nutzen)",
    )
    args = parser.parse_args(argv)

    import azure_free_core as core

    ergebnisse: list[tuple[str, str, str]] = []

    def erfasse(schritt: str, status: str, detail: str = "") -> None:
        ergebnisse.append((schritt, status, detail))
        print(f"  [{status}] {schritt}" + (f" — {detail}" if detail else ""))

    print("Azure Free Core — Smoke-Test")
    print()

    fehlende_pakete = pakete_pruefen()
    if fehlende_pakete:
        erfasse(
            "Pakete",
            "FEHLER",
            "fehlt: " + ", ".join(fehlende_pakete)
            + "  →  (aus 03_Azure_Projects) uv pip install --python .venv/Scripts/python.exe -r shared_core/requirements_azure.txt",
        )
    else:
        erfasse("Pakete", "ok", f"{len(PAKETE)} von {len(PAKETE)} vorhanden")

    env_fehler = ""
    try:
        geladen = core.load_env()
    except core.ConfigurationError as fehler:  # e.g. python-dotenv missing; already listed above
        geladen, env_fehler = None, str(fehler)
    if args.schluessel:
        # After load_env: an explicit AZURE_FOUNDRY_AUTH_MODE in the .env must win, like in the server.
        _schluesselmodus_setzen(os.environ)
    if geladen:
        erfasse(".env", "ok", f"geladen: {geladen}")
    elif env_fehler and "python-dotenv" in fehlende_pakete:
        # Already reported (with install hint) by the package check above.
        erfasse(".env", "übersprungen", "python-dotenv fehlt (siehe Pakete)")
    elif env_fehler:
        erfasse(".env", "FEHLER", env_fehler)
    else:
        erfasse(".env", "FEHLER", "nicht gefunden — zuerst bootstrap_azure_f0.py ausführen")

    fehlend_env = [name for name in ZUGANG_PFLICHT if not (os.environ.get(name) or "").strip()]
    if not fehlend_env:
        erfasse("Zugangsdaten Azure", "ok", "Speech- und Vision-Schlüssel aus der .env geladen")
    else:
        erfasse("Zugangsdaten Azure", "FEHLER", "fehlt: " + ", ".join(fehlend_env))

    def bereit(*namen: str) -> bool:
        return not fehlende_pakete and geladen is not None and not [
            n for n in namen if not (os.environ.get(n) or "").strip()
        ]

    if not bereit("AZURE_VISION_KEY", "AZURE_VISION_ENDPOINT"):
        erfasse("OCR (Vision F0)", "übersprungen", "Voraussetzung fehlt (Pakete oder .env)")
    else:
        try:
            text = core.extract_text_from_image_azure(testbild_erzeugen())
            if "hallo" in text.lower():
                erfasse("OCR (Vision F0)", "ok", f'erkannt: "{text.strip()}"')
            else:
                erfasse("OCR (Vision F0)", "FEHLER", f'Text nicht wie erwartet erkannt: "{text.strip()}"')
        except Exception as fehler:  # noqa: BLE001 — der Smoke-Test soll alles sichtbar machen
            erfasse("OCR (Vision F0)", "FEHLER", _fehlertext(fehler, args.details))

    if not bereit("AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"):
        erfasse("Sprachausgabe (Speech F0)", "übersprungen", "Voraussetzung fehlt (Pakete oder .env)")
    else:
        try:
            audio = core.speak_text_azure_ssml(
                "Hallo Azure, dies ist ein Test der Sprachausgabe.", play=args.mit_ton
            )
            if args.mit_ton:
                erfasse("Sprachausgabe (Speech F0)", "ok", f"abgespielt mit {core.DEFAULT_SPEECH_VOICE}")
            elif audio and len(audio) > 2000:
                erfasse("Sprachausgabe (Speech F0)", "ok", f"{len(audio)} Audio-Bytes erzeugt (still)")
            else:
                erfasse("Sprachausgabe (Speech F0)", "FEHLER", f"zu wenig Audiodaten: {len(audio or b'')} Bytes")
        except Exception as fehler:  # noqa: BLE001
            erfasse("Sprachausgabe (Speech F0)", "FEHLER", _fehlertext(fehler, args.details))

    probe = "Ähm, also ich wollte nur kurz sagen, dass, äh, der Test morgen läuft, ja."
    try:
        ergebnis = asyncio.run(core.smooth_dictation_text(probe))
        hinweis = " (Ausweichweg)" if ergebnis.is_fallback else ""
        erfasse("LLM-Glättung", "ok", f'{ergebnis.provider} / {ergebnis.model}{hinweis} → "{ergebnis.text}"')
    except Exception as fehler:  # noqa: BLE001
        erfasse("LLM-Glättung", "FEHLER", _fehlertext(fehler, args.details))

    fehler_zeilen = [e for e in ergebnisse if e[1] == "FEHLER"]
    uebersprungen = [e for e in ergebnisse if e[1] == "übersprungen"]
    print()
    if fehler_zeilen:
        print(f"Ergebnis: {len(fehler_zeilen)} Schritt(e) mit FEHLER — siehe oben. Exit 1.")
        return 1
    if uebersprungen:
        print(f"Ergebnis: keine Fehler, {len(uebersprungen)} Schritt(e) übersprungen. Exit 0.")
        return 0
    print("Ergebnis: alle Schritte ok. Exit 0.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

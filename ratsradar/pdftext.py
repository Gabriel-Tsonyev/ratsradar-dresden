"""PDF der Vorlage laden (nur von oparl.dresden.de) und Text lokal ziehen."""
import logging
import time
import urllib.parse
import urllib.request
from pathlib import Path

from pypdf import PdfReader

from . import config
from .oparl import oeffne as oparl_oeffne

MIN_ZEICHEN = 200

logging.getLogger("pypdf").setLevel(logging.ERROR)


def lade(url: str, ziel: Path, *, oeffne=oparl_oeffne, pause_s: float = 0.0) -> Path:
    url = url.replace("http://", "https://", 1)
    if urllib.parse.urlsplit(url).hostname != config.OPARL_HOST:
        raise ValueError(f"PDF nur von {config.OPARL_HOST}")
    if ziel.exists() and ziel.stat().st_size > 0:
        return ziel
    time.sleep(pause_s)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "ratsradar/0.1"})
    with oeffne(req, timeout=120) as r:
        daten = r.read()
    tmp = ziel.with_suffix(".part")
    tmp.write_bytes(daten)
    tmp.replace(ziel)
    return ziel


def text(pfad: Path) -> tuple[str | None, str | None]:
    try:
        seiten = PdfReader(str(pfad)).pages
        inhalt = "\n".join((s.extract_text() or "") for s in seiten)
    except Exception:  # defekte oder verschluesselte Datei: Kennzeichen statt Absturz
        return None, "pdf_defekt"
    inhalt = " ".join(inhalt.split())
    if len(inhalt) < MIN_ZEICHEN:
        return None, "pdf_ohne_text"
    return inhalt, None

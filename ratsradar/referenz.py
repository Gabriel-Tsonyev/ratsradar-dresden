"""Referenz-Labels fuer die Stichprobe von einem zweiten Modell (Entscheidung Gabriel, 05.12.2026).

Gabriel hat sich gegen das Labeln von Hand entschieden. Die Referenz kommt deshalb von Opus 5.5 mit hohem
Effort, nach demselben Codebuch und aus demselben Material wie die Klassifikation. Die Messung ist damit eine
Uebereinstimmung zweier Modelle, keine Trefferquote gegen menschliche Labels; so steht es auch im README.

Aufruf: python -m ratsradar.referenz  -> labels/stichprobe_opus.csv (labels/stichprobe.csv bleibt unberuehrt)
"""
import csv
from pathlib import Path

from . import config, pdftext
from .klassifikation import klassifiziere as _klassifiziere

REFERENZ_MODELL = "claude-opus-5-5"
REFERENZ_EFFORT = "high"


class ReferenzGestoppt(RuntimeError):
    """Stopp-Regel 2 fuer den Referenzlauf."""


def _text(z: dict) -> str | None:
    if not z.get("pdf_pfad") or z.get("ohne_volltext") == "1":
        return None
    t, _ = pdftext.text(Path(z["pdf_pfad"]))
    return t


def erzeuge(quelle: Path, ziel: Path, *, klassifiziere=_klassifiziere) -> dict:
    with open(quelle, encoding="utf-8-sig", newline="") as f:
        zeilen = list(csv.DictReader(f))
    fertig = {}
    if ziel.exists():
        with open(ziel, encoding="utf-8", newline="") as f:
            fertig = {z["oparl_id"]: z for z in csv.DictReader(f) if z["label_mobilitaet"]}
    aus = []
    neu = 0
    for z in zeilen:
        if z["oparl_id"] in fertig:
            aus.append(fertig[z["oparl_id"]])
            continue
        e = klassifiziere(z["titel"], z["vorlagentyp"], _text(z), modell=REFERENZ_MODELL, effort=REFERENZ_EFFORT)
        if e.fehler:
            _schreibe(aus + [{**x, "label_mobilitaet": "", "label_unterthema": ""} for x in zeilen[len(aus):]], ziel)
            raise ReferenzGestoppt(f"{z['oparl_id']}: {e.fehler}, Lauf angehalten nach {neu} neuen Labels")
        aus.append({**z, "label_mobilitaet": "1" if e.mobilitaet else "0", "label_unterthema": e.unterthema})
        neu += 1
        _schreibe(aus + [{**x, "label_mobilitaet": "", "label_unterthema": ""} for x in zeilen[len(aus):]], ziel)
    return {"neu": neu, "gesamt": len(aus)}


def _schreibe(zeilen: list[dict], ziel: Path) -> None:
    ziel.parent.mkdir(parents=True, exist_ok=True)
    tmp = ziel.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(zeilen[0]))
        w.writeheader()
        w.writerows(zeilen)
    tmp.replace(ziel)


if __name__ == "__main__":
    print(erzeuge(config.LABELS / "stichprobe.csv", config.LABEL_DATEI))

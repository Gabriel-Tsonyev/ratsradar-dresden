"""Geschichtete Stichprobe fuer die Messung und Label-Datei fuer Gabriel.

Aufruf: python -m ratsradar.stichprobe  -> laedt die PDFs der 100 Vorlagen und schreibt labels/stichprobe.csv
"""
import csv
import random
import sqlite3
from pathlib import Path

from . import config, db, pdftext
from .muster import ist_kandidat
from .oparl import AdresseAbgelehnt

JE_SCHICHT = 50
ENTWICKLUNG_JE_SCHICHT = 15
SPALTEN = ["oparl_id", "satz", "schicht", "titel", "vorlagentyp", "pdf_pfad", "ohne_volltext",
           "label_mobilitaet", "label_unterthema"]


def ziehe(vorlagen: list[dict], *, startwert: int = config.STARTWERT) -> list[dict]:
    geordnet = sorted(vorlagen, key=lambda v: v["oparl_id"])
    kandidaten = [v for v in geordnet if ist_kandidat(v["titel"])]
    rest = [v for v in geordnet if not ist_kandidat(v["titel"])]
    if len(kandidaten) < JE_SCHICHT:
        raise ValueError(f"nur {len(kandidaten)} Kandidaten nach Titel-Muster, noetig {JE_SCHICHT} (Stopp-Regel 5)")
    if len(rest) < JE_SCHICHT:
        raise ValueError(f"nur {len(rest)} Vorlagen ohne Muster-Treffer, noetig {JE_SCHICHT}")
    zufall = random.Random(startwert)
    auswahl = []
    for schicht, menge in (("kandidat", kandidaten), ("zufall", rest)):
        gezogen = zufall.sample(menge, JE_SCHICHT)
        for i, v in enumerate(gezogen):
            auswahl.append({**v, "schicht": schicht, "satz": "entwicklung" if i < ENTWICKLUNG_JE_SCHICHT else "test"})
    return auswahl


def schreibe_labeldatei(auswahl: list[dict], pfad: Path) -> None:
    if pfad.exists():
        raise FileExistsError(f"{pfad} existiert schon, gelabelte Datei wird nie ueberschrieben")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with open(pfad, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=SPALTEN, extrasaction="ignore")
        w.writeheader()
        for a in auswahl:
            w.writerow({**a, "label_mobilitaet": "", "label_unterthema": ""})


def pdf_pfad(oparl_id: str) -> Path:
    return config.PDF / (oparl_id.rstrip("/").rsplit("/", 1)[-1] + ".pdf")


def grundgesamtheit(con: sqlite3.Connection) -> list[dict]:
    zeilen = con.execute("""select oparl_id, titel, vorlagentyp, volltext_url, volltext_quelle from vorlage
                            where im_umfang = 1 and datum between ? and ?""", (config.ZEITRAUM_VON, config.ZEITRAUM_BIS))
    return [dict(zip(("oparl_id", "titel", "vorlagentyp", "volltext_url", "volltext_quelle"), z)) for z in zeilen]


def main() -> None:
    con = db.verbinde(config.DB_PFAD)
    auswahl = ziehe(grundgesamtheit(con))
    for a in auswahl:
        pfad = pdf_pfad(a["oparl_id"])
        kennzeichen = "keine_datei"
        if a["volltext_url"]:
            try:
                pdftext.lade(a["volltext_url"], pfad, pause_s=1.0)
                _, kennzeichen = pdftext.text(pfad)
            except AdresseAbgelehnt:  # Sperre, kein Netzfehler
                kennzeichen = "adresse_abgelehnt"
            except Exception as e:  # Abruf gescheitert: Vorlage gilt als ohne Volltext, Grund im Protokoll
                kennzeichen = f"abruf_{type(e).__name__}"
        a["pdf_pfad"] = str(pfad) if pfad.exists() else ""
        a["ohne_volltext"] = int(kennzeichen is not None)
    schreibe_labeldatei(auswahl, config.LABELS / "stichprobe.csv")
    ohne = sum(a["ohne_volltext"] for a in auswahl)
    print(f"Stichprobe: {len(auswahl)} Vorlagen, davon ohne Volltext {ohne}")


if __name__ == "__main__":
    main()

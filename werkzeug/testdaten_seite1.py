"""Baut tests/daten/papers_seite1.json aus der Probe-Seite vom 04.12.2026, Titel und Dateinamen als Platzhalter.

Aufruf: python -I -X utf8 werkzeug/testdaten_seite1.py <oparl-paper-page1.json>
"""
import json
import sys
from pathlib import Path

seite = json.load(open(sys.argv[1], encoding="utf-8"))
for i, p in enumerate(seite["data"], 1):
    p["name"] = f"PLATZHALTER_TITEL_{i}"
    for datei in [p.get("mainFile"), *(p.get("auxiliaryFile") or [])]:
        if datei:
            datei["name"] = f"PLATZHALTER_DATEI_{i}"
            datei["fileName"] = f"platzhalter_{i}.pdf"
ziel = Path(__file__).resolve().parent.parent / "tests" / "daten" / "papers_seite1.json"
ziel.parent.mkdir(parents=True, exist_ok=True)
ziel.write_text(json.dumps(seite, ensure_ascii=False, indent=1), encoding="utf-8")
print("geschrieben:", ziel, "| eintraege:", len(seite["data"]),
      "| typen:", sorted({p["paperType"] for p in seite["data"]}))

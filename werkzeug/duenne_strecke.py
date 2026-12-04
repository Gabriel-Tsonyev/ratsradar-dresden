"""Aufgabe 1 Schritt 6: fuenf erfundene Titel ueber das echte Modell, Zeit und Token je Aufruf.

Aufruf: .venv/Scripts/python -I -X utf8 werkzeug/duenne_strecke.py
Schreibt daten/duenne_strecke.json (nicht im Repository).
"""
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ratsradar import config  # noqa: E402
from ratsradar.klassifikation import befehl, eingabe, klassifiziere  # noqa: E402

TITEL = [
    ("Sanierung des Radwegs an der Beispielstrasse, 2. Bauabschnitt", "Vorlage OB", True),
    ("Wirtschaftsplan 2027 des Eigenbetriebs Kindertageseinrichtungen", "Vorlage OB", False),
    ("Neuordnung der Parkgebuehren in der Innenstadt", "Antrag Stadtrat", True),
    ("Benennung einer Grundschule im Stadtteil Musterdorf", "Vorlage OB", False),
    ("Verlaengerung der Strassenbahnlinie 99 bis zum Beispielplatz", "Vorlage OB", True),
]

zeilen = []
for titel, typ, erwartet in TITEL:
    rohzeit = time.time()
    # Rohaufruf parallel nur fuer Cache-Felder und Schluessel der Antwort
    r = subprocess.run(befehl(), input=eingabe(titel, typ, None), capture_output=True, text=True,
                       encoding="utf-8", cwd=str(config.DATEN / "leer"), timeout=300, shell=True)
    sek = round(time.time() - rohzeit, 2)
    out = json.loads(r.stdout) if r.returncode == 0 else {}
    u = out.get("usage") or {}
    zeilen.append({
        "erwartet": erwartet,
        "exit": r.returncode,
        "sekunden": sek,
        "antwort_schluessel": sorted(out),
        "structured_output": out.get("structured_output"),
        "input_tokens": u.get("input_tokens"),
        "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
        "cache_read_input_tokens": u.get("cache_read_input_tokens"),
        "output_tokens": u.get("output_tokens"),
        "total_cost_usd": out.get("total_cost_usd"),
    })
    print(json.dumps(zeilen[-1], ensure_ascii=False))

# Einmal ueber die eigentliche Funktion, um den Weg Ende zu Ende zu pruefen
e = klassifiziere(*TITEL[0][:2], None)
print("klassifiziere:", e)

ergebnis = {"stand": time.strftime("%Y-%m-%d %H:%M"), "modell": config.MODELL, "aufrufe": zeilen,
            "klassifiziere": e.__dict__,
            "mittel_sekunden": round(sum(z["sekunden"] for z in zeilen) / len(zeilen), 2)}
config.DATEN.mkdir(exist_ok=True)
(config.DATEN / "duenne_strecke.json").write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")
print("mittel_sekunden:", ergebnis["mittel_sekunden"])

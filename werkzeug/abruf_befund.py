"""Aufgabe 2 Schritt 6: Sortierung der Listen, Wirkung von modified_since, grobe Seitenzahl.

Gibt nur Daten, Zaehlwerte und URL-Muster aus, keine Titel.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ratsradar import config  # noqa: E402
from ratsradar.oparl import hole_json  # noqa: E402

feld = {"papers": "date", "meetings": "start", "agendaitems": "modified"}
for liste in ("papers", "meetings", "agendaitems"):
    dateien = sorted((config.ROH / liste).glob("*.json"))[:5]
    print(f"--- {liste}")
    for d in dateien:
        s = json.loads(d.read_text(encoding="utf-8"))
        werte = [x.get(feld[liste]) for x in s["data"]]
        mod = [x.get("modified") for x in s["data"]]
        print(d.name, "| feld min/max:", min(filter(None, werte), default=None), max(filter(None, werte), default=None),
              "| modified min/max:", min(mod), max(mod))
    erste = json.loads(dateien[0].read_text(encoding="utf-8"))
    print("links:", erste["links"])

body = hole_json(config.OPARL_START)["data"][0]
print("body keys:", sorted(body))
start = body["paper"]
ohne = hole_json(start)
mit = hole_json(start + ("&" if "?" in start else "?") + "modified_since=2026-11-25T00:00:00%2B01:00")
print("ohne Filter: ids", [x["id"].rsplit("/", 1)[-1] for x in ohne["data"]][:5], "| next:", ohne["links"].get("next"))
print("mit Filter:  ids", [x["id"].rsplit("/", 1)[-1] for x in mit["data"]][:5], "| next:", mit["links"].get("next"))
print("mit Filter modified min:", min(x["modified"] for x in mit["data"]) if mit["data"] else None,
      "| anzahl:", len(mit["data"]), "| pagination:", mit.get("pagination"))

"""Wie viele Vorlagen im Umfang haben Hauptdatei, nur Anlagen oder gar keine Datei? Je Jahr, aus roh/papers."""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ratsradar import config  # noqa: E402
from ratsradar.db import im_umfang  # noqa: E402

z = collections.defaultdict(collections.Counter)
aus = collections.Counter()
gesehen = set()
for d in sorted((config.ROH / "papers").glob("*.json")):
    for p in json.loads(d.read_text(encoding="utf-8"))["data"]:
        if p["id"] in gesehen:
            continue
        gesehen.add(p["id"])
        if not im_umfang(p.get("paperType")):
            aus[p.get("paperType")] += 1
            continue
        j = (p.get("date") or "????")[:4]
        if p.get("mainFile"):
            z[j]["haupt"] += 1
        elif p.get("auxiliaryFile"):
            z[j]["nur_anlage"] += 1
        else:
            z[j]["keine"] += 1
print("Jahr haupt nur_anlage keine")
for j in sorted(z):
    print(j, z[j]["haupt"], z[j]["nur_anlage"], z[j]["keine"])
print("ausgeschlossen:", dict(aus.most_common()))

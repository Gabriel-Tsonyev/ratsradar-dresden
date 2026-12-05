"""Zaehlt je Wortstamm, wie viele Titel im Umfang und Zeitraum ihn enthalten. Gibt keine Titel aus.

Aufruf: python -X utf8 werkzeug/stamm_treffer.py stamm1 stamm2 ...
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ratsradar import config  # noqa: E402
from ratsradar.muster import normiere  # noqa: E402

titel = [normiere(t or "") for (t,) in sqlite3.connect(config.DB_PFAD).execute(
    "select titel from vorlage where im_umfang = 1 and datum between ? and ?", (config.ZEITRAUM_VON, config.ZEITRAUM_BIS))]
staemme = [normiere(s) for s in sys.argv[1:]]
print("Titel im Zeitraum:", len(titel))
for s in staemme:
    print(f"{s}: {sum(s in t for t in titel)}")
print("vereinigt:", sum(any(s in t for s in staemme) for t in titel))

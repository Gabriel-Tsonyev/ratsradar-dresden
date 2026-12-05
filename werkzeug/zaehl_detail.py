"""Verdichtung des Zaehlberichts je Jahr fuer Freigabepunkt 1. Nur Zaehlwerte."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ratsradar import config  # noqa: E402

c = sqlite3.connect(config.DB_PFAD)
b = json.loads((config.DATEN / "zaehlbericht.json").read_text(encoding="utf-8"))
print("Jahr | Vorlagen | im Umfang | davon mit Hauptdatei | davon mit Beratung | TOP-Ergebnis gefuellt (TOPs mit Vorlage)")
for j, n, u, h, ber in c.execute("""
  select substr(datum,1,4), count(*), sum(im_umfang),
         sum(im_umfang and hauptdatei_url is not null),
         sum(im_umfang and exists(select 1 from beratung b where b.vorlage_id = v.oparl_id))
  from vorlage v group by 1 order by 1"""):
    g = c.execute("""select count(t.ergebnis), count(*) from vorlage v join beratung b on b.vorlage_id = v.oparl_id
                     join top t on t.oparl_id = b.top_id where substr(v.datum,1,4) = ? and v.im_umfang = 1""", (j,)).fetchone()
    print(j, n, u, h, ber, f"{g[0]}/{g[1]}")
print("Typen (Top 25):")
for t, n, u in b["je_vorlagentyp"][:25]:
    print(" ", u, n, t)
print("Typen gesamt:", len(b["je_vorlagentyp"]))
print("Ergebniswerte TOPs mit Vorlage:", b["ergebniswerte_tops_mit_vorlage"])
print("Ergebniswerte alle TOPs (Top 15):", dict(list(b["ergebniswerte"].items())[:15]))
print("gefuellt je Jahr:", b["anteil_ergebnis_gefuellt_je_jahr"])

"""Schreibt die Tabelle vorlage (und beratung) aus roh/papers neu, ohne Netz. Nach Schemaaenderungen."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from ratsradar import config, db  # noqa: E402

con = db.verbinde(config.DB_PFAD)
n = 0
for d in sorted((config.ROH / "papers").glob("*.json")):
    n += db.schreibe_vorlagen(con, json.loads(d.read_text(encoding="utf-8")))
print("geschrieben:", n)
for zeile in con.execute("""select volltext_quelle, count(*) from vorlage
                            where im_umfang = 1 and datum between ? and ? group by 1""",
                         (config.ZEITRAUM_VON, config.ZEITRAUM_BIS)):
    print(zeile)
print("im Umfang und Zeitraum:", con.execute("select count(*) from vorlage where im_umfang = 1 and datum between ? and ?",
                                             (config.ZEITRAUM_VON, config.ZEITRAUM_BIS)).fetchone()[0])
